"""Release payload identity must detect changed code despite equal versions."""
from io import BytesIO
import hashlib
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

import pytest


def payload_fixture(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "desktop/scripts/verify_scientific_payload.py"
    spec = importlib.util.spec_from_file_location("desktop_payload_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = tmp_path / "v_ase.app"
    package = app / "Contents/Resources/python/lib/python3.11/site-packages/v_ase"
    package.mkdir(parents=True)
    runtime = app / "Contents/Resources/python"
    for name in ("THIRD-PARTY-NOTICES.md", "LICENSE.electron.txt", "LICENSES.chromium.html"):
        (runtime.parent / name).write_text("license")
    video = runtime.parent / "video"
    video.mkdir()
    for name in ("ffmpeg", "COPYING.GPLv2", "LICENSE.md", "x264-COPYING", "build-video-encoder.sh"):
        (video / name).write_text("video fixture")
    (video / "configuration.txt").write_text("--enable-gpl --enable-libx264 --disable-network")
    sources = []
    for name in ("ffmpeg-9.1.tar.xz", f"x264-{'a' * 40}.tar.gz"):
        archive = video / name
        archive.write_bytes(name.encode())
        sources.append(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}")
    (video / "SOURCES.sha256").write_text("\n".join(sources))
    (runtime / "LICENSE").write_text("license")
    archives = runtime / "third-party-sources"
    archives.mkdir()
    distributions = []
    for name in ("ase", "matscipy", "certifi", "mdapy"):
        archive = archives / (name + ".tar.gz")
        archive.write_bytes(name.encode())
        distributions.append({
            "name": name, "notices": ["LICENSE"],
            "source_distribution": {
                "archive": archive.relative_to(runtime).as_posix(),
                "sha256": hashlib.sha256(name.encode()).hexdigest(),
            },
        })
    (runtime / "third-party-python.json").write_text(json.dumps({"distributions": distributions}))
    files = {
        "_version.py": b'__version__ = "0.4.14"\n',
        "static/index.html": b"<!doctype html><title>v_ase</title>",
        "static/main.js": b"current scientific UI",
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w") as wheel:
        for name, data in files.items():
            target = package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            wheel.writestr("v_ase/" + name, data)
    blob = buffer.getvalue()
    metadata = {"urls": [{"filename": "v_ase_gui-0.4.14-py3-none-any.whl",
                          "packagetype": "bdist_wheel", "url": "https://files.pythonhosted.org/test.whl",
                          "digests": {"sha256": hashlib.sha256(blob).hexdigest()}}]}
    monkeypatch.setattr(module, "urlopen", lambda url, timeout: BytesIO(
        json.dumps(metadata).encode() if url.endswith("/json") else blob))
    return module, app, package


def test_desktop_payload_accepts_the_complete_matching_wheel(tmp_path, monkeypatch):
    module, app, _ = payload_fixture(tmp_path, monkeypatch)
    assert module.verify(app, "0.4.14")["scientificFilesMatched"] == 3


@pytest.mark.parametrize("change", ["modified", "extra", "missing"])
def test_desktop_payload_rejects_drift_with_an_unchanged_version(tmp_path, monkeypatch, change):
    module, app, package = payload_fixture(tmp_path, monkeypatch)
    target = package / "static/main.js"
    if change == "modified":
        target.write_bytes(b"old scientific UI")
    elif change == "extra":
        (package / "unexpected.py").write_text("unexpected = True")
    else:
        target.unlink()
    with pytest.raises(ValueError, match="differs from PyPI"):
        module.verify(app, "0.4.14")


def test_desktop_payload_rejects_altered_sources_and_bundled_encoder(tmp_path, monkeypatch):
    module, app, _ = payload_fixture(tmp_path, monkeypatch)
    runtime = app / "Contents/Resources/python"
    archive = runtime / "third-party-sources/ase.tar.gz"

    archive.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest mismatch: ase"):
        module.verify(app, "0.4.14")
    archive.write_bytes(b"ase")

    (runtime / "ffmpeg-macos-x86_64").touch()
    with pytest.raises(ValueError, match="Unexpected bundled FFmpeg"):
        module.verify(app, "0.4.14")


def test_desktop_payload_rejects_nonfree_encoder_and_mismatched_video_sources(tmp_path, monkeypatch):
    module, app, _ = payload_fixture(tmp_path, monkeypatch)
    video = app / "Contents/Resources/video"
    configuration = video / "configuration.txt"
    original = configuration.read_text()
    configuration.write_text(original + " --enable-nonfree")
    with pytest.raises(ValueError, match="Unexpected packaged encoder configuration"):
        module.verify(app, "0.4.14")
    configuration.write_text(original)
    (video / "ffmpeg-9.1.tar.xz").write_bytes(b"mismatching source")
    with pytest.raises(ValueError, match="video source digest mismatch"):
        module.verify(app, "0.4.14")
