"""Wrap a built v_ase application in a macOS Installer package."""

import argparse
import json
from pathlib import Path
import plistlib
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


APP_ID = "org.v-ase.desktop"
CYCLES_ID = f"{APP_ID}.cycles"
CYCLES_LOCATION = "/Library/Application Support/v_ase/renderers/cycles"


def distribution(version, architecture, minimum_macos, include_cycles):
    root = ET.Element("installer-gui-script", minSpecVersion="2")
    ET.SubElement(root, "title").text = "v_ase"
    ET.SubElement(root, "options", customize="allow" if include_cycles else "never",
                  hostArchitectures=architecture)
    ET.SubElement(root, "domains", enable_anywhere="false", enable_currentUserHome="true",
                  enable_localSystem="true")
    allowed = ET.SubElement(ET.SubElement(root, "volume-check"), "allowed-os-versions")
    ET.SubElement(allowed, "os-version", min=minimum_macos)
    outline = ET.SubElement(root, "choices-outline")
    ET.SubElement(outline, "line", choice="desktop")
    desktop = ET.SubElement(root, "choice", id="desktop", title="v_ase", start_enabled="false",
                            start_selected="true")
    ET.SubElement(desktop, "pkg-ref", id=APP_ID)
    ET.SubElement(root, "pkg-ref", id=APP_ID, version=version).text = "desktop.pkg"
    if include_cycles:
        ET.SubElement(outline, "line", choice="cycles")
        addon = ET.SubElement(root, "choice", id="cycles", title="Cycles renderer",
                              description="Optional path tracer with CPU and GPU rendering.",
                              start_selected="false")
        ET.SubElement(addon, "pkg-ref", id=CYCLES_ID)
        ET.SubElement(root, "pkg-ref", id=CYCLES_ID).text = "cycles.pkg"
    return ET.ElementTree(root)


def build(app, destination, cycles_dir=None, installer_identity=None):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    if info["CFBundleIdentifier"] != APP_ID or app.name != "v_ase.app":
        raise ValueError("Expected a packaged v_ase.app.")
    arch = subprocess.check_output(
        ["/usr/bin/lipo", "-archs", app / "Contents/MacOS" / info["CFBundleExecutable"]], text=True,
    ).strip()
    if arch not in ("arm64", "x86_64", "x86_64 arm64", "arm64 x86_64"):
        raise ValueError(f"Unexpected Mac architecture: {arch}")
    version = info["CFBundleShortVersionString"]
    minimum = info.get("LSMinimumSystemVersion", "15.0")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="installer-components-", dir=destination.parent) as temporary:
        work = Path(temporary)
        application_payload = work / "application"
        application_payload.mkdir()
        subprocess.run(["/bin/cp", "-cpR", app, application_payload], check=True)
        component_settings = work / "application.plist"
        component_settings.write_bytes(plistlib.dumps([{
            "RootRelativeBundlePath": app.name,
            "BundleIsRelocatable": False,
            "BundleOverwriteAction": "upgrade",
        }]))
        subprocess.run(
            ["/usr/bin/pkgbuild", "--root", application_payload, "--component-plist", component_settings,
             "--install-location", "/Applications",
             "--identifier", APP_ID, "--version", version, work / "desktop.pkg"],
            check=True,
        )
        if cycles_dir:
            manifest = json.loads((cycles_dir / "cycles-addon.json").read_text())
            expected_platform = {"arm64": "darwin-arm64", "x86_64": "darwin-x64"}.get(arch)
            if (not expected_platform or manifest["platform"] != expected_platform
                    or not (cycles_dir / "cycles").is_file() or not (cycles_dir / "LICENSES").is_dir()):
                raise ValueError("Choose a verified Cycles build for the application architecture.")
            subprocess.run(
                ["/usr/bin/pkgbuild", "--root", cycles_dir, "--install-location", CYCLES_LOCATION,
                 "--identifier", CYCLES_ID, "--version", manifest["engine"].removeprefix("Cycles "),
                 work / "cycles.pkg"],
                check=True,
            )
        xml = work / "distribution.xml"
        distribution(version, arch.replace(" ", ","), minimum, cycles_dir is not None).write(
            xml, encoding="utf-8", xml_declaration=True,
        )
        sign = ["--sign", installer_identity] if installer_identity else []
        subprocess.run(
            ["/usr/bin/productbuild", "--distribution", xml, "--package-path", work, *sign, destination],
            check=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cycles-directory", type=Path, help="Add an optional offline Cycles component.")
    parser.add_argument("--installer-identity", help="Developer ID Installer identity.")
    args = parser.parse_args()
    build(args.app.resolve(), args.output.resolve(), args.cycles_directory, args.installer_identity)


if __name__ == "__main__":
    main()
