"""Check the installer without authorizing a package or launching v_ase."""
import hashlib
import plistlib
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from desktop.scripts import build_macos_setup as setup

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS setup")


@pytest.mark.parametrize("cycles", [False, True])
def test_setup_stages_pinned_package_only(tmp_path, cycles):
    pkg = tmp_path / "A user's $(false) 폴더.pkg"
    pkg.write_bytes(b"example bytes")
    digest = hashlib.sha256(pkg.read_bytes()).hexdigest()
    command = setup.installer_script(digest, cycles).replace("__RUN_UUID__", str(uuid.uuid4()))
    assert "with administrator privileges" in command
    # Replace the installation command with read-only checks, and never
    # request administrator credentials. Inspect precisely the XML we staged.
    check = '/bin/cat \\"$stage/choices.xml\\"' if cycles else '/bin/cat \\"$stage/installer.pkg\\"'
    script = command.split("/usr/sbin/installer")[0] + check + '"\nreturn do shell script cmd\nend run\n'
    assert "administrator privileges" not in script and "/usr/sbin/installer" not in script
    args = ["osascript", "-e", script, pkg]
    result = subprocess.run(args, capture_output=True, check=True)
    if cycles:
        assert plistlib.loads(result.stdout) == [
            dict(choiceIdentifier="cycles", choiceAttribute="selected", attributeSetting=1)
        ]
    else:
        assert result.stdout.strip() == pkg.read_bytes()
    pkg.write_bytes(b"modified")
    result = subprocess.run(args, capture_output=True)
    assert result.returncode != 0
    assert b"Package verification failed" in result.stderr


def test_setup_rejects_invalid_constants():
    with pytest.raises(ValueError):
        setup.config("invalid", "0.6.7", False)
    with pytest.raises(ValueError):
        setup.config("0" * 64, '1.0"', False)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_setup_streams_progress_and_keeps_installer_exit_status(tmp_path, exit_code):
    pkg = tmp_path / "Install v_ase.pkg"
    pkg.write_bytes(b"test payload")
    token = str(uuid.uuid4())
    report = Path("/private/tmp") / ("org.v-ase.setup." + token) / "progress"
    script = setup.installer_script(hashlib.sha256(pkg.read_bytes()).hexdigest(), False)
    assert "/usr/sbin/installer -verboseR" in script
    # Run the exact staging and reporting pipeline without privilege or a live install.
    stand_in = tmp_path / "installer"
    stand_in.write_text("#!/bin/sh\necho 'installer:%30.50'\nsleep 0.6\n"
                        f"echo 'installer:%100.00'\nexit {exit_code}\n")
    script = (script.replace("__RUN_UUID__", token).replace(" with administrator privileges", "")
              .replace("/usr/sbin/installer", f"/bin/sh '{stand_in}'"))
    assert "administrator privileges" not in script and "/usr/sbin/installer" not in script
    with subprocess.Popen(["osascript", "-e", script, pkg], stderr=subprocess.PIPE) as process:
        for _ in range(100):
            if report.is_file() and "installer:%30.50" in report.read_text():
                break
            time.sleep(.02)
        assert process.poll() is None
        assert report.read_text().splitlines() == ["COPY", "VERIFY", "INSTALL", "installer:%30.50"]
        assert report.parent.stat().st_mode & 0o777 == 0o711
        assert (report.parent / "private").stat().st_mode & 0o777 == 0o700
        assert (process.wait(timeout=5) == 0) == (exit_code == 0)
    assert not report.parent.exists()


def test_dmg_keeps_finder_icon_view_settings(tmp_path, monkeypatch):
    ds_store = pytest.importorskip("ds_store")
    from desktop.scripts.build_macos_dmg import finder_layout

    # The shipping image is HFS+. Temporary test paths on APFS can have
    # 64-bit file IDs that cannot be encoded in an HFS+ alias.
    from types import SimpleNamespace
    from mac_alias import Alias

    def artwork_alias(path):
        assert Path(path).name == ".background.tiff" and Path(path).stat().st_size > 0
        return SimpleNamespace(to_bytes=lambda: b"test-hfs-alias")

    monkeypatch.setattr(Alias, "for_file", artwork_alias)
    name = "Install v_ase.app"
    (tmp_path / name).mkdir()
    finder_layout(tmp_path, name)
    with ds_store.DSStore.open(str(tmp_path / ".DS_Store"), "r") as store:
        options = store["."]["icvp"]
        assert options["iconSize"] == 128
        assert options["textSize"] == 16
        assert options["backgroundType"] == 2 and options["backgroundImageAlias"]
        assert all(options[f"backgroundColor{c}"] == 1 for c in ("Red", "Green", "Blue"))
        assert store[name]["Iloc"] == (204, 152)
        assert "{408, 360}" in store["."]["bwsp"]["WindowBounds"]
        assert store["."]["vSrn"] == (b"long", 1)
