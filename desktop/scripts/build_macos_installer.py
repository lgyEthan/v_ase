"""Build a single macOS installer with a required app pair and optional offline Cycles."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

APP_ID = "org.v-ase.desktop"
APP_PACKAGE_ID = f"{APP_ID}.installer.app"
LAUNCH_ID = f"{APP_ID}.installer.launch"
CYCLES_ID = f"{APP_ID}.installer.cycles"
CYCLES_LOCATION = "/Library/Application Support/org.v-ase.desktop/Cycles"
APP_LOCATION = "/Applications"
HELPER_LOCATION = f"{APP_LOCATION}/v_ase"
INVENTORY_LOCATION = "/Library/Application Support/org.v-ase.desktop/Installer"
UNINSTALLER = "Uninstall v_ase.app"
UNINSTALL_ID = f"{APP_ID}.uninstall"
PACKAGE_GUARD = Path(__file__).with_name("macos_package_guard.sh")
ARCHITECTURES = {("arm64",), ("x86_64",), ("arm64", "x86_64")}


@dataclass(frozen=True)
class Choice:
    id: str
    title: str
    explanation: str
    package_id: str
    filename: str
    version: str
    required: bool = False


def product(title, architecture, minimum_macos, choices):
    root = ET.Element("installer-gui-script", minSpecVersion="2")
    ET.SubElement(root, "title").text = title
    ET.SubElement(root, "options", customize="always", hostArchitectures=architecture,
                  **{"allow-external-scripts": "no"})
    ET.SubElement(root, "domains", enable_anywhere="false", enable_currentUserHome="false",
                  enable_localSystem="true")
    # This expression runs inside Installer, with no system.run or shell.
    # A second copy from an older nested preview needs explicit resolution.
    ET.SubElement(root, "installation-check", script="canInstall()")
    ET.SubElement(root, "script").text = """
function canInstall() {
    function conflict(path) {
        my.result.type = "Fatal";
        my.result.message = "Check " + path + " before installing. Move the existing item to a safe location and reopen this installer.";
        return false;
    }
    var nested = "/Applications/v_ase/v_ase.app";
    if (system.files.fileExistsAtPath(nested)) return conflict(nested);
    var bundles = %s;
    for (var i = 0; i < bundles.length; i++) {
        var path = bundles[i][0];
        if (!system.files.fileExistsAtPath(path)) continue;
        var info = system.files.plistAtPath(path + "/Contents/Info.plist");
        if (!info || info.CFBundleIdentifier !== bundles[i][1]) return conflict(path);
        if (system.compareVersions(info.CFBundleShortVersionString, %s) > 0) {
            my.result.type = "Fatal";
            my.result.message = "A newer version is installed in " + path + ".";
            return false;
        }
    }
    return true;
}
""" % (json.dumps([[f"{APP_LOCATION}/v_ase.app", APP_ID],
                   [f"{HELPER_LOCATION}/{UNINSTALLER}", UNINSTALL_ID]]),
       json.dumps(choices[0].version))
    allowed = ET.SubElement(ET.SubElement(root, "volume-check"), "allowed-os-versions")
    ET.SubElement(allowed, "os-version", min=minimum_macos)
    outline = ET.SubElement(root, "choices-outline")
    for choice in choices:
        ET.SubElement(outline, "line", choice=choice.id)
        flags = ({"start_selected": "true", "start_enabled": "false",
                  "selected": "true", "enabled": "false"} if choice.required
                 else {"start_selected": "true" if choice.id == "launch" else "false", "start_enabled": "true"})
        if choice.id == "cycles":
            # An unrelated renderer at the destination must never be overwritten.
            flags["enabled"] = (f'!system.files.fileExistsAtPath("{CYCLES_LOCATION}") || '
                                f'system.files.fileExistsAtPath("{INVENTORY_LOCATION}/cycles.mtree")')
        item = ET.SubElement(root, "choice", id=choice.id, title=choice.title,
                             description=choice.explanation, start_visible="true", **flags)
        ET.SubElement(item, "pkg-ref", id=choice.package_id)
        ET.SubElement(root, "pkg-ref", id=choice.package_id, version=choice.version).text = choice.filename
    # PackageKit handles open apps before touching either bundle. Never spawn
    # an executable from the transient Installer Scripts directory.
    close = ET.SubElement(ET.SubElement(root, "pkg-ref", id=APP_PACKAGE_ID), "must-close")
    for identifier in (APP_ID, UNINSTALL_ID):
        ET.SubElement(close, "app", id=identifier)
    return ET.ElementTree(root)


def app_choices(version, cycles_version=None):
    choices = [Choice("desktop", "v_ase", "Update v_ase in Applications. Find the removal tool in Applications → v_ase.",
                      APP_PACKAGE_ID, "desktop.pkg", version, required=True)]
    if cycles_version is not None:
        choices.append(Choice("cycles", "Cycles renderer", "Optional offline CPU and GPU renderer. You can add it later with this installer. Leaving this unchecked keeps any installed renderer.",
                              CYCLES_ID, "cycles.pkg", cycles_version))
    choices.append(Choice("launch", "Launch v_ase after installation",
                          "Open the installed app in your desktop session. Clear this box to open it later.",
                          LAUNCH_ID, "launch.pkg", version))
    return choices


def distribution(version, architecture, minimum_macos, include_cycles):
    return product("Install v_ase", architecture, minimum_macos,
                   app_choices(version, "5.4.0" if include_cycles else None))


def app_info(app):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    if app.name != "v_ase.app" or info["CFBundleIdentifier"] != APP_ID:
        raise ValueError("Expected a packaged v_ase.app.")
    return info


def architectures(executable):
    return tuple(sorted(subprocess.check_output(
        ["/usr/bin/lipo", "-archs", executable], text=True,
    ).split()))


def inventory(root, output):
    data = subprocess.check_output(["/usr/sbin/mtree", "-c", "-k", "type,link,sha256digest", "-p", root],
                                   env={"LC_ALL": "C"})
    # Do not ship the developer's computer name or local build path.
    output.write_bytes(b"".join(line for line in data.splitlines(keepends=True) if not line.startswith(b"#")))


def stage_component(root, source, destination, record):
    """Install a payload and its removal inventory in the same transaction."""
    target = root / destination.lstrip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["/usr/bin/ditto", source, target], check=True)
    state = root / INVENTORY_LOCATION.lstrip("/")
    state.mkdir(parents=True, exist_ok=True)
    state.chmod(0o755)
    spec = state / f"{record}.mtree"
    inventory(target, spec)
    spec.chmod(0o644)
    return target.relative_to(root).as_posix()


def build_component(work, filename, identifier, version, payload, bundles=()):
    # Both inventories and binaries are owned by the same package receipt.
    # In particular an app-only reinstall must never replace cycles.mtree.
    args = ["/usr/bin/pkgbuild", "--root", payload, "--filter", "^$",
            "--install-location", "/", "--ownership", "recommended"]
    if bundles:
        settings = work / f"{filename}.plist"
        settings.write_bytes(plistlib.dumps([{
            "RootRelativeBundlePath": path, "BundleIsRelocatable": False,
            # Same-version review builds must replace their predecessor too.
            "BundleIsVersionChecked": False, "BundleHasStrictIdentifier": True,
            "BundleOverwriteAction": "upgrade",
        } for path in bundles]))
        args.extend(["--component-plist", settings])
    subprocess.run([*args, "--identifier", identifier, "--version", version,
                    work / filename], check=True)


def build_product(work, output, title, host, minimum, choices, identity):
    specification = work / f"{output.stem}.xml"
    product(title, host, minimum, choices).write(specification, encoding="utf-8", xml_declaration=True)
    sign = ["--sign", identity, "--timestamp"] if identity else []
    subprocess.run(["/usr/bin/productbuild", "--distribution", specification, "--package-path", work,
                    *sign, output], check=True)


def verify_code(binary, *, deep=False):
    options = ["--deep"] if deep else []
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", *options, binary], check=True)


def cycles_metadata(directory, arch):
    manifest = json.loads((directory / "cycles-addon.json").read_text())
    platform_name = {"arm64": "darwin-arm64", "x86_64": "darwin-x64"}.get(",".join(arch))
    engine = directory / "cycles"
    libraries = sorted((directory / "lib").glob("*.dylib"))
    version = manifest["engine"].removeprefix("Cycles ")
    if (not platform_name or manifest["platform"] != platform_name or not re.fullmatch(r"\d+\.\d+\.\d+", version)
            or not engine.is_file() or not libraries or not (directory / "LICENSES").is_dir()
            or not (directory / "source").is_dir()):
        raise ValueError("Expected the complete Cycles distribution for the application architecture.")
    for file in [engine, *libraries]:
        if architectures(file) != arch:
            raise ValueError(f"Unexpected Cycles architecture: {file}")
        verify_code(file)
    return version


def build(app, destination, cycles_dir=None, installer_identity=None, *,
          uninstaller):
    info = app_info(app)
    arch = architectures(app / "Contents/MacOS" / info["CFBundleExecutable"])
    if arch not in ARCHITECTURES:
        raise ValueError(f"Unexpected Mac architecture: {arch}")
    host = ",".join(arch)
    version = info["CFBundleShortVersionString"]
    minimum = info.get("LSMinimumSystemVersion", "15.0")
    if installer_identity and not installer_identity.startswith("Developer ID Installer: "):
        raise ValueError("A Developer ID Installer identity is required for product signing.")
    if (app / "Contents/Resources/cycles-optional").exists():
        raise ValueError("The optional Cycles payload must be separate from v_ase.app.")
    verify_code(app, deep=True)
    cycles_version = cycles_metadata(cycles_dir, arch) if cycles_dir else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.suffix != ".pkg":
        raise ValueError("Choose a new .pkg output path.")
    helper = plistlib.loads((uninstaller / "Contents/Info.plist").read_bytes())
    if (uninstaller.name != UNINSTALLER or helper["CFBundleIdentifier"] != UNINSTALL_ID
            or helper["CFBundleShortVersionString"] != version
            or architectures(uninstaller / "Contents/MacOS" / helper["CFBundleExecutable"]) != arch):
        raise ValueError("Expected the matching v_ase uninstaller.")
    verify_code(uninstaller, deep=True)
    if installer_identity:
        team = installer_identity.rsplit("(", 1)[-1].rstrip(")")
        if not re.fullmatch(r"[A-Z0-9]{10}", team):
            raise ValueError("Invalid Developer ID team.")
        for bundle in (app, uninstaller):
            subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R",
                            f'=anchor apple generic and certificate leaf[subject.OU] = "{team}"',
                            bundle], check=True)

    with TemporaryDirectory(prefix="installer-components-", dir=destination.parent) as temporary:
        work = Path(temporary)
        application = work / "application"
        main = stage_component(application, app, f"{APP_LOCATION}/{app.name}", "app")
        removal = stage_component(application, uninstaller, f"{HELPER_LOCATION}/{UNINSTALLER}", "uninstaller")
        build_component(work, "desktop.pkg", APP_PACKAGE_ID, version, application, (main, removal))
        if cycles_dir:
            addon = work / "renderer"
            stage_component(addon, cycles_dir, CYCLES_LOCATION, "cycles")
            build_component(work, "cycles.pkg", CYCLES_ID, cycles_version, addon)

        # A deselected launch choice installs no script or persistent helper.
        scripts = work / "launch-scripts"
        scripts.mkdir()
        postinstall = scripts / "postinstall"
        shutil.copyfile(Path(__file__).with_name("macos_launch_after_install.sh"), postinstall)
        postinstall.chmod(0o755)
        subprocess.run(["/usr/bin/pkgbuild", "--nopayload", "--scripts", scripts,
                        "--identifier", LAUNCH_ID, "--version", version, work / "launch.pkg"], check=True)

        products = work / "products"
        products.mkdir()
        build_product(work, products / destination.name, "Install v_ase", host, minimum,
                      app_choices(version, cycles_version), installer_identity)
        shutil.move(products / destination.name, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cycles-directory", type=Path, help="Include a complete signed offline Cycles distribution.")
    parser.add_argument("--installer-identity", help="Developer ID Installer identity.")
    parser.add_argument("--uninstaller", required=True, type=Path, help="Matching signed Uninstall v_ase.app.")
    args = parser.parse_args()
    build(args.app.resolve(), args.output.resolve(), args.cycles_directory, args.installer_identity,
          uninstaller=args.uninstaller.resolve())


if __name__ == "__main__":
    main()
