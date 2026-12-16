"""Make a read-only disk image containing exactly one stapled v_ase installer."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time


def finder_layout(volume, name):
    from ds_store import DSStore
    from mac_alias import Alias

    artwork = volume / ".background.tiff"
    subprocess.run(["/usr/bin/xcrun", "swift", Path(__file__).with_name("MacDiskImage.swift"),
                    artwork], check=True)
    # Keep the RGB defaults even for an image background. Without them
    # Finder may fall back to its 48-point default for the whole icon view.
    # WindowBounds includes the 32-point title bar above the 328-point artwork.
    with DSStore.open(str(volume / ".DS_Store"), "w+") as store:
        store["."]["bwsp"] = dict(
            WindowBounds="{{260, 365}, {408, 360}}", ShowToolbar=False,
            ShowStatusBar=False, ShowTabView=False, ShowSidebar=False, ContainerShowSidebar=False,
        )
        store["."]["icvp"] = dict(
            viewOptionsVersion=1, arrangeBy="none", iconSize=128.0, textSize=16.0,
            gridOffsetX=0.0, gridOffsetY=0.0, gridSpacing=100.0, labelOnBottom=True,
            showIconPreview=True, showItemInfo=False,
            backgroundColorRed=1.0, backgroundColorGreen=1.0, backgroundColorBlue=1.0,
            backgroundType=2, backgroundImageAlias=Alias.for_file(str(artwork)).to_bytes(),
        )
        store["."]["vSrn"] = ("long", 1)
        store[name]["Iloc"] = (204, 152)


def detach(volume):
    for attempt in range(6):
        try:
            subprocess.run(["/usr/bin/hdiutil", "detach", volume], check=True)
            return
        except subprocess.CalledProcessError:
            if attempt == 5:
                raise
            time.sleep(2)


def build(installer, output, identity):
    if (installer.name != "Install v_ase.app" or installer.is_symlink()
            or not installer.is_dir() or output.exists() or output.suffix != ".dmg"):
        raise ValueError("Supply Install v_ase.app and a new .dmg destination.")
    package = installer / "Contents/Resources/Install v_ase.pkg"
    if not package.is_file() or package.is_symlink():
        raise ValueError("Missing nested installer.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", installer], check=True)
    for target, kind in ((package, "install"), (installer, "execute")):
        subprocess.run(["/usr/bin/xcrun", "stapler", "validate", target], check=True)
        subprocess.run(["/usr/sbin/spctl", "--assess", "--type", kind, target], check=True)
    if not identity.startswith("Developer ID Application: "):
        raise ValueError("Expected Developer ID Application for signing the disk image.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="vase-media-") as directory:
        work = Path(directory)
        media = work / "media"
        media.mkdir()
        # Finder image aliases refer to an on-volume file ID. Write the
        # layout on the final filesystem before converting it to read-only.
        image = work / "staging.dmg"
        size = (package.stat().st_size >> 20) + 128
        subprocess.run(["/usr/bin/hdiutil", "create", "-size", f"{size}m", "-nospotlight",
                        "-volname", "Install v_ase", "-fs", "HFS+", "-layout", "SPUD", image], check=True)
        subprocess.run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-noautoopen",
                        "-mountpoint", media, image], check=True)
        try:
            subprocess.run(["/usr/bin/ditto", installer, media / installer.name], check=True)
            finder_layout(media, installer.name)
        finally:
            detach(media)
        subprocess.run(["/usr/bin/hdiutil", "convert", image, "-format", "UDZO",
                        "-imagekey", "zlib-level=6", "-o", output], check=True)
    subprocess.run(["/usr/bin/codesign", "--timestamp", "--sign", identity, output], check=True)
    subprocess.run(["/usr/bin/hdiutil", "verify", output], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--application-identity", required=True)
    args = parser.parse_args()
    build(args.installer, args.output, args.application_identity)
