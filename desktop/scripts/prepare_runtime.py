"""Build a relocatable Python runtime; no user Python installation is required."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "20260901"
PYTHON = "3.11.16"
RUNTIMES = {
    ("Darwin", "arm64"): ("aarch64-apple-darwin", "50424fa409e8ae84b82a3052522f64695b47dff2158b70bb7358e0ebd6c085c9"),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin", "167cc15cf4eeb72944a67bbd2f7120c45fded17d5043d5db64b3144d7adc30ae"),
    ("Windows", "AMD64"): ("x86_64-pc-windows-msvc", "6be524fa6752af802146a4adc7d098565425b0b1c166e19a5a7a4c8cccb86bf6"),
}



def published_wheel(root: Path) -> Path:
    """Use the released wheel even while PyPI's simple index is propagating."""
    version = json.loads((root / "package.json").read_text())["version"]
    filename = f"v_ase_gui-{version}-py3-none-any.whl"
    with urlopen(f"https://pypi.org/pypi/v-ase-gui/{version}/json", timeout=60) as response:
        metadata = json.load(response)
    if metadata.get("info", {}).get("version") != version:
        raise SystemExit("Published Python version does not match the desktop version")
    matches = [item for item in metadata.get("urls", [])
               if item.get("filename") == filename and item.get("packagetype") == "bdist_wheel"
               and not item.get("yanked")]
    if len(matches) != 1:
        raise SystemExit("PyPI must expose exactly one non-yanked universal release wheel")
    item = matches[0]
    url = urlsplit(item["url"])
    if url.scheme != "https" or url.netloc != "files.pythonhosted.org":
        raise SystemExit("Unexpected PyPI wheel download host")
    expected = item["digests"]["sha256"]
    destination = root / ".cache" / filename
    destination.parent.mkdir(exist_ok=True)
    if destination.exists() and hashlib.sha256(destination.read_bytes()).hexdigest() == expected:
        return destination
    with urlopen(item["url"], timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit("Published wheel digest mismatch")
    temporary = destination.with_suffix(".download")
    temporary.write_bytes(data)
    temporary.replace(destination)
    print(f"Verified published wheel: {filename} ({expected})", flush=True)
    return destination


def install_ptm(interpreter: Path, runtime: Path, key, environment):
    """Keep the PTM worker's NumPy 2 isolated from the NumPy 1 scientific stack."""
    destination = runtime / "python" / "ptm"
    if destination.exists():
        shutil.rmtree(destination)
    options = ["--only-binary=:all:"]
    if key == ("Darwin", "x86_64"):
        # There is no Intel macOS mdapy wheel. Compile its CPU kernels from
        # the same published source that we include with the installer.
        options += ["--no-binary=mdapy", "--config-settings=cmake.define.MDAPY_METAL=OFF"]
    subprocess.run([
        str(interpreter), "-I", "-m", "pip", "install", "--disable-pip-version-check",
        "--target", str(destination), "--no-compile", *options,
        "mdapy==2.2.1", "numpy==2.3.5", "polars==2.2.0", "polars-runtime-32==2.2.0",
    ], check=True, env=environment)


def relocate_windows_scripts(python_root: Path) -> None:
    """Point distlib launchers at the interpreter next to Scripts after relocation."""
    prefix = "<launcher_dir>\\"
    for path in (python_root / "Scripts").glob("*.exe"):
        data = path.read_bytes()
        # pip appends a shebang and a ZIP containing __main__.py to the PE stub.
        match = re.search(rb'#![^\r\n]*?(pythonw?\.exe)"?(\r?\n)(?=PK\x03\x04)', data, re.I)
        if not match:
            continue
        if prefix.encode("utf-16le") not in data[:match.start()]:
            raise ValueError(f"Launcher does not support relative paths: {path.name}")
        line = b"#!" + prefix.encode("ascii") + b"..\\" + match[1] + match[2]
        path.write_bytes(data[:match.start()] + line + data[match.end():])


def main():
    from verify_scientific_payload import verify_checkout_files, verify_package_files, wheel_package_files

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, help="Exact wheel built from this checkout for an unpublished candidate")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit('Run this build helper with Python 3.12 or newer (the bundled runtime is Python 3.11).')
    version = json.loads((ROOT / "package.json").read_text())["version"]
    key = (platform.system(), platform.machine())
    if key not in RUNTIMES:
        raise SystemExit(f"Build on the target OS and architecture: {key!r} is unsupported")
    wheel = args.wheel.resolve(strict=True) if args.wheel else published_wheel(ROOT)
    if wheel.name != f"v_ase_gui-{version}-py3-none-any.whl":
        raise SystemExit("Scientific wheel filename does not match the desktop package version")
    with ZipFile(wheel) as selected:
        wheel_files = wheel_package_files(selected)
    try:
        verify_checkout_files(ROOT.parent, wheel_files)
    except ValueError as exc:
        raise SystemExit(f"{exc}. Use the matching release checkout or pass a fresh local --wheel.") from exc
    wheel_digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    target, expected = RUNTIMES[key]
    name = f"cpython-{PYTHON}+{RELEASE}-{target}-install_only.tar.gz"
    archive = ROOT / ".cache" / name
    archive.parent.mkdir(exist_ok=True)
    if not archive.exists():
        url = f"https://github.com/astral-sh/python-build-standalone/releases/download/{RELEASE}/{name}"
        print(f"Downloading official Python runtime: {name}", flush=True)
        with urlopen(url, timeout=120) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise SystemExit("Python archive digest mismatch; remove the cached archive and investigate")
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    manifest = runtime / "python" / "v_ase-desktop-runtime.json"
    manifest.unlink(missing_ok=True)
    interpreter = runtime / "python" / ("python.exe" if key[0] == "Windows" else "bin/python3")
    if not interpreter.exists():
        with tarfile.open(archive) as source:
            source.extractall(runtime, filter="data")
    options = ["--only-binary=:all:"]
    environment = dict(os.environ)
    if key == ("Darwin", "x86_64"):
        # Current cryptography no longer publishes Intel Mac wheels. Build the
        # current patched release with static OpenSSL, never downgrade it.
        openssl = subprocess.check_output(["brew", "--prefix", "openssl@3"], text=True).strip()
        if not (Path(openssl) / "lib/libcrypto.a").is_file():
            raise SystemExit("Intel Mac build requires Homebrew openssl@3, Rust and Xcode tools")
        environment.update(OPENSSL_STATIC="1", OPENSSL_DIR=openssl)
        options += ["--no-binary=cryptography"]
    subprocess.run([str(interpreter), "-I", "-m", "pip", "install", *options,
                    "--disable-pip-version-check", str(wheel),
                    "-r", str(ROOT / "requirements-runtime.txt")],
                   check=True, env=environment)
    # A reused build runtime can contain the previously bundled encoder.
    subprocess.run([str(interpreter), "-I", "-m", "pip", "uninstall", "-y", "imageio-ffmpeg"], check=True)
    # Pip may consider a cached installation current when the version is
    # shared by a local candidate and the published wheel.
    subprocess.run([str(interpreter), "-I", "-m", "pip", "install", "--disable-pip-version-check",
                    "--force-reinstall", "--no-deps", str(wheel)], check=True, env=environment)
    subprocess.run([str(interpreter), "-I", "-m", "pip", "check"], check=True)
    subprocess.run([str(interpreter), "-I", "-c",
                    f"from v_ase._version import __version__; assert __version__ == {version!r}; "
                    "import ase, matscipy, skimage, rhino3dm, mcp; "
                    "from dscribe.descriptors import SOAP; print('Runtime verified:', __version__)"], check=True)
    if key == ("Darwin", "x86_64"):
        extension = next((runtime / "python").glob("lib/python3.11/site-packages/cryptography/hazmat/bindings/_rust*.so"))
        links = subprocess.check_output(["otool", "-L", str(extension)], text=True)
        if "libcrypto" in links or "libssl" in links or "/usr/local/" in links or "/opt/homebrew/" in links:
            raise SystemExit(f"Cryptography must not require the build machine's libraries:\n{links}")
        print("Intel cryptography has no external OpenSSL dependency", flush=True)
    package = Path(subprocess.check_output([str(interpreter), "-I", "-B", "-X", "utf8", "-c",
        "import pathlib,v_ase; print(pathlib.Path(v_ase.__file__).parent)"], text=True).strip())
    verify_package_files(package, wheel_files)
    if key[0] == "Windows":
        relocate_windows_scripts(interpreter.parent)
    install_ptm(interpreter, runtime, key, environment)
    subprocess.run([
        str(interpreter), "-I", "-B", str(ROOT / "scripts" / "runtime_licenses.py"),
        "--python-build", RELEASE, "--python-archive-name", name, "--python-archive-sha256", expected,
    ], check=True)
    shutil.copy2(ROOT.parent / "LICENSE", ROOT / "LICENSE")
    temporary = manifest.with_suffix(".tmp")
    temporary.write_text(json.dumps({
        "v_ase": version, "python": PYTHON, "source": name, "sha256": expected,
        "platform": target,
        "wheel_sha256": wheel_digest,
        "wheel_source": "local" if args.wheel else "PyPI",
        "agent_documentation": "Canonical repository Skill with desktop connection guidance",
    }, indent=2) + "\n")
    temporary.replace(manifest)
    try:
        subprocess.run([str(interpreter), "-I", "-B", str(ROOT / "scripts/test_runtime_analysis.py")],
                       check=True, timeout=180)
    except BaseException:
        manifest.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    main()
