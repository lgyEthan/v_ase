"""Build the signed native removal companion without a second Electron runtime."""

import argparse
from pathlib import Path
import plistlib
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_macos_installer import PACKAGE_GUARD, UNINSTALLER, UNINSTALL_ID, app_info, architectures


def build(app, destination, identity=None, *, cycles=None):
    info = app_info(app)
    if destination.name != UNINSTALLER or destination.exists():
        raise ValueError(f"Choose a new {UNINSTALLER} destination.")
    if identity and not identity.startswith("Developer ID Application: "):
        raise ValueError("Use a Developer ID Application identity.")
    sources = sorted((Path(__file__).resolve().parents[1] / "macos").glob("*.swift"))
    minimum = info.get("LSMinimumSystemVersion", "15.0")
    executable = "Uninstall v_ase"
    with TemporaryDirectory(prefix="vase-uninstaller-") as tmp:
        work = Path(tmp)
        bundle = work / UNINSTALLER / "Contents"
        (bundle / "MacOS").mkdir(parents=True)
        resources = bundle / "Resources"
        resources.mkdir()
        icon = app / "Contents/Resources/icon.icns"
        if icon.is_file():
            shutil.copyfile(icon, resources / "icon.icns")
        if cycles:
            from build_macos_installer import inventory
            inventory(cycles, resources / "cycles.mtree")
        (bundle / "Info.plist").write_bytes(plistlib.dumps({
            "CFBundleIdentifier": UNINSTALL_ID, "CFBundleName": executable,
            "CFBundleExecutable": executable, "CFBundlePackageType": "APPL",
            "CFBundleIconFile": "icon.icns", "CFBundleVersion": info["CFBundleVersion"],
            "CFBundleShortVersionString": info["CFBundleShortVersionString"],
            "LSMinimumSystemVersion": minimum, "NSHighResolutionCapable": True,
            "CFBundleDevelopmentRegion": "en", "CFBundleLocalizations": ["en", "ko"],
            "NSPrincipalClass": "NSApplication",
        }))
        # Never execute an external script from an admin-writable location as root.
        guard = PACKAGE_GUARD.read_text()
        generated = work / "Guard.swift"
        generated.write_text('let ownershipChecks = ###"""\n' + guard + '\n"""###\n')
        binaries = []
        for arch in architectures(app / "Contents/MacOS" / info["CFBundleExecutable"]):
            binary = work / arch
            subprocess.run(["/usr/bin/xcrun", "swiftc", "-O", "-j", "2", "-swift-version", "5",
                            "-module-cache-path", work / "module-cache", "-target", f"{arch}-apple-macosx{minimum}", "-framework", "AppKit",
                            *sources, generated, "-o", binary], check=True)
            binaries.append(binary)
        output = bundle / "MacOS" / executable
        if len(binaries) == 1:
            shutil.copy2(binaries[0], output)
        else:
            subprocess.run(["/usr/bin/lipo", "-create", *binaries, "-output", output], check=True)
        subprocess.run(["/usr/bin/codesign", "--force", "--options", "runtime",
                        *(["--timestamp"] if identity else []), "--sign", identity or "-", bundle.parent], check=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", bundle.parent], check=True)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(bundle.parent, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--application-identity")
    parser.add_argument("--cycles-directory", type=Path)
    args = parser.parse_args()
    build(args.app, args.output, args.application_identity, cycles=args.cycles_directory)
