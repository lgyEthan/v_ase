"""Make a read-only disk image containing exactly one stapled v_ase installer."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


def build(installer, output, identity):
    if (installer.name != "Install v_ase.pkg" or installer.is_symlink()
            or not installer.is_file() or output.exists() or output.suffix != ".dmg"):
        raise ValueError("Supply Install v_ase.pkg and a new .dmg destination.")
    if not identity.startswith("Developer ID Application: "):
        raise ValueError("Expected Developer ID Application for signing the disk image.")
    subprocess.run(["/usr/bin/xcrun", "stapler", "validate", installer], check=True)
    subprocess.run(["/usr/sbin/spctl", "--assess", "--type", "install", installer], check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="vase-media-") as directory:
        work = Path(directory)
        subprocess.run(["/usr/bin/xar", "-xf", installer.resolve(), "Distribution"], cwd=work, check=True)
        choices = ET.parse(work / "Distribution").findall("choices-outline/line")
        if [item.get("choice") for item in choices] not in (["desktop"], ["desktop", "cycles"]):
            raise ValueError("Unexpected Installer choices.")
        media = work / "media"
        media.mkdir()
        subprocess.run(["/usr/bin/ditto", installer, media / installer.name], check=True)
        subprocess.run(["/usr/bin/hdiutil", "create", "-srcfolder", media, "-volname", "Install v_ase",
                        "-fs", "HFS+", "-format", "UDZO", "-imagekey", "zlib-level=6", output], check=True)
    subprocess.run(["/usr/bin/codesign", "--timestamp", "--sign", identity, output], check=True)
    subprocess.run(["/usr/bin/hdiutil", "verify", output], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--application-identity", required=True)
    args = parser.parse_args()
    build(args.installer, args.output, args.application_identity)
