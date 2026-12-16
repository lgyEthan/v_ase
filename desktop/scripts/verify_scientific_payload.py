"""Compare an app's complete v_ase payload with the published release wheel."""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import platform
from pathlib import Path
import re
from urllib.request import urlopen
from zipfile import ZipFile


def wheel_package_files(wheel: ZipFile) -> dict[str, bytes]:
    files = {
        name.removeprefix("v_ase/"): wheel.read(name)
        for name in wheel.namelist()
        if name.startswith("v_ase/") and not name.endswith("/")
    }
    if "_version.py" not in files or "static/index.html" not in files:
        raise ValueError("Incomplete scientific wheel payload")
    return files


def verify_package_files(
    package: Path, expected: dict[str, bytes], *, include_caches: bool = False, source: str = "the selected wheel",
) -> None:
    paths = (path for path in package.rglob("*") if path.is_file())
    if not include_caches:
        paths = (path for path in paths if "__pycache__" not in path.parts and path.suffix != ".pyc")
    actual = {path.relative_to(package).as_posix() for path in paths}
    if actual != set(expected):
        details = sorted((actual ^ set(expected)))[:8]
        raise ValueError(f"Bundled scientific file list differs from {source}: {details}")
    for name, data in expected.items():
        path = package / name
        if not path.resolve().is_relative_to(package.resolve()) or path.read_bytes() != data:
            raise ValueError(f"Bundled scientific file differs from {source}: {name}")


def verify_checkout_files(checkout: Path, expected: dict[str, bytes]) -> None:
    import tomllib

    source = checkout / "v_ase"
    config = tomllib.loads((checkout / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = ["**/*.py", *config["tool"]["setuptools"]["package-data"]["v_ase"]]
    actual = {
        path.relative_to(source).as_posix()
        for pattern in patterns for path in source.glob(pattern) if path.is_file()
    }
    if actual != set(expected):
        details = sorted((actual ^ set(expected)))[:8]
        raise ValueError(f"Checkout and wheel contain different scientific files: {details}")
    for name, data in expected.items():
        path = source / name
        candidate = path.read_bytes()
        if path.suffix in {".py", ".md", ".yaml", ".html", ".css", ".js", ".mjs"} or path.name.endswith("_LICENSE"):
            candidate = candidate.replace(b"\r\n", b"\n")
            data = data.replace(b"\r\n", b"\n")
        if candidate != data:
            raise ValueError(f"Checkout and wheel differ: {name}")


def verify_third_party_payload(app: Path, runtime: Path) -> None:
    mac = app.suffix == ".app"
    resources = runtime.parent
    license_dir = resources if mac else app.parent
    required = (
        resources / "THIRD-PARTY-NOTICES.md",
        license_dir / "LICENSE.electron.txt",
        license_dir / "LICENSES.chromium.html",
    )
    for notice in required:
        if not notice.is_file() or notice.stat().st_size == 0:
            raise ValueError(f"Missing packaged license notice: {notice.name}")
    forbidden = ("ffmpeg", "ffmpeg.exe", "ffmpeg-", "imageio_ffmpeg")
    for path in runtime.rglob("*"):
        name = path.name.lower()
        if name in forbidden[:2] or name.startswith(forbidden[2:]):
            raise ValueError(f"Unexpected bundled FFmpeg file: {path.relative_to(runtime)}")

    video = resources / "video"
    required_video = ("ffmpeg" if mac else "ffmpeg.exe", "COPYING.GPLv2", "LICENSE.md",
                      "x264-COPYING", "build-video-encoder.sh", "SOURCES.sha256", "configuration.txt")
    for name in required_video:
        if not (video / name).is_file() or not (video / name).stat().st_size:
            raise ValueError(f"Missing packaged video resource: {name}")
    configuration = (video / "configuration.txt").read_text(encoding="utf-8")
    if "--enable-nonfree" in configuration or not all(
        option in configuration for option in ("--enable-gpl", "--enable-libx264", "--disable-network")
    ):
        raise ValueError("Unexpected packaged encoder configuration")
    sources = (video / "SOURCES.sha256").read_text(encoding="utf-8").splitlines()
    found = set()
    for entry in sources:
        digest, name = entry.split(maxsplit=1)
        match = re.fullmatch(r"(ffmpeg)-[0-9.]+\.tar\.xz|(x264)-[0-9a-f]{40}\.tar\.gz", name)
        if not match or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Unexpected video source archive entry: {name}")
        archive = (video / name).resolve()
        if not archive.is_relative_to(video.resolve()) or not archive.is_file():
            raise ValueError(f"Missing packaged video source: {name}")
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Packaged video source digest mismatch: {name}")
        found.add(match[1] or match[2])
    if len(sources) != 2 or found != {"ffmpeg", "x264"}:
        raise ValueError("The packaged video encoder does not have both corresponding sources")

    inventory = json.loads((runtime / "third-party-python.json").read_text(encoding="utf-8"))
    records = {item["name"].lower(): item for item in inventory["distributions"]}
    for name in ("ase", "matscipy", "certifi", "mdapy"):
        record = records[name]
        if not record["notices"] or any(
            not (runtime / relative).resolve().is_relative_to(runtime)
            or not (runtime / relative).is_file() for relative in record["notices"]
        ):
            raise ValueError(f"Missing installed license notice: {name}")
        source = record["source_distribution"]
        archive_root = runtime / "third-party-sources"
        archive = (runtime / source["archive"]).resolve()
        if not archive.is_relative_to(archive_root) or not archive.is_file():
            raise ValueError(f"Missing packaged source archive: {name}")
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != source["sha256"]:
                raise ValueError(f"Packaged source archive digest mismatch: {name}")


def verify(app: Path, version: str, wheel: Path | None = None) -> dict:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a release version")
    runtime = (app / "Contents/Resources/python" if app.suffix == ".app"
               else app.parent / "resources/python").resolve(strict=True)
    packages = [*runtime.glob("lib/python*/site-packages/v_ase"),
                *runtime.glob("Lib/site-packages/v_ase")]
    if len(packages) != 1:
        raise ValueError("Expected one bundled scientific package")
    package = packages[0]
    if not package.resolve().is_relative_to(runtime):
        raise ValueError("The bundled scientific package resolves outside the app runtime")
    filename = f"v_ase_gui-{version}-py3-none-any.whl"
    if wheel is not None:
        if wheel.name != filename:
            raise ValueError("Explicit wheel does not match the expected release version")
        payload = wheel.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        wheel_source = "the supplied wheel"
    else:
        wheel_source = "PyPI"
        with urlopen(f"https://pypi.org/pypi/v-ase-gui/{version}/json", timeout=60) as response:
            metadata = json.load(response)
        wheels = [item for item in metadata["urls"] if item["filename"] == filename
                  and item["packagetype"] == "bdist_wheel" and not item.get("yanked")]
        if len(wheels) != 1 or not wheels[0]["url"].startswith("https://files.pythonhosted.org/"):
            raise ValueError("Expected the unique published wheel")
        with urlopen(wheels[0]["url"], timeout=120) as response:
            payload = response.read()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != wheels[0]["digests"]["sha256"]:
            raise ValueError("Published wheel digest mismatch")
    with ZipFile(BytesIO(payload)) as wheel:
        expected = wheel_package_files(wheel)
    verify_package_files(package, expected, include_caches=True, source=wheel_source)
    verify_third_party_payload(app, runtime)
    return {"version": version, "wheel": filename, "wheelSha256": digest,
            "scientificFilesMatched": len(expected), "payload": f"identical to {wheel_source}"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("app", type=Path, nargs="?")
    parser.add_argument("--version", default=json.loads((root / "package.json").read_text())["version"])
    parser.add_argument("--wheel", type=Path, help="Verify with the exact release wheel before publication")
    args = parser.parse_args()
    if args.app is None:
        pattern = "*/v_ase.app" if platform.system() == "Darwin" else "win-unpacked/v_ase.exe"
        candidates = list((root / "dist").glob(pattern))
        if len(candidates) != 1:
            raise SystemExit("Expected one packaged application")
        args.app = candidates[0]
    print(json.dumps(verify(args.app, args.version, args.wheel), indent=2))
