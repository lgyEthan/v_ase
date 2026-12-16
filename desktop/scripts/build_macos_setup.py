"""Build the native v_ase setup app around a notarized macOS product archive."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


def installer_script(digest, cycles):
    """Only the package path crosses the AppleScript argument boundary."""
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid SHA-256")
    prepare = ""
    flags = ""
    if cycles:
        choice = plistlib.dumps([dict(choiceIdentifier="cycles", choiceAttribute="selected",
                                     attributeSetting=1)]).decode()
        prepare = f'/usr/bin/printf %s {shlex.quote(choice)} > "$stage/choices.xml"\n'
        flags = ' -applyChoiceChangesXML "$stage/choices.xml"'
    # Recheck the bytes in a private, root-owned directory. Neither the
    # data on a writable copy of the DMG nor a path can change the payload.
    # Swift replaces the token with a fresh UUID. Only the installer status
    # is readable outside the private stage. Fail closed on any collision.
    body = f"""
set -eu
umask 077
run=/private/tmp/org.v-ase.setup.__RUN_UUID__
/bin/mkdir -m 0711 "$run"
stage="$run/private"
status="$run/progress"
trap '/bin/rm -f "$stage/installer.pkg" "$stage/choices.xml" "$status"; /bin/rmdir "$stage" "$run"' EXIT
/bin/mkdir -m 0700 "$stage"
echo COPY > "$status"
/bin/chmod 0644 "$status"
/bin/cp -X "$src" "$stage/installer.pkg"
echo VERIFY >> "$status"
hash=$(/usr/bin/shasum -a 256 "$stage/installer.pkg")
[ "${{hash%% *}}" = "{digest}" ] || {{ echo 'Package verification failed.' >&2; exit 1; }}
{prepare}echo INSTALL >> "$status"
export NSUnbufferedIO=YES
/usr/sbin/installer -verboseR -pkg "$stage/installer.pkg" -target /{flags} >> "$status"
"""
    # Keep literal newlines for AppleScript and shell here. Quote only
    # backslashes and double quotes for the enclosing AppleScript string.
    encoded = body.replace("\\", "\\\\").replace('"', '\\"')
    return ('on run argv\nset cmd to "src=" & quoted form of (item 1 of argv) & "'
            + encoded + '"\nreturn do shell script cmd with administrator privileges\nend run\n')


def config(digest, version, cycles):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", version):
        raise ValueError("Invalid version")
    return f"""enum SetupConfig {{
    static let version = "{version}"
    static let cycles = {str(cycles).lower()}
    static let standard = {json.dumps(installer_script(digest, False))}
    static let withCycles = {json.dumps(installer_script(digest, cycles))}
}}
"""


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def build(pkg, output, identity):
    pkg, output = Path(pkg), Path(output)
    if (pkg.name != "Install v_ase.pkg" or pkg.is_symlink() or not pkg.is_file()
            or output.exists() or output.name != "Install v_ase.app"
            or not identity.startswith("Developer ID Application: ")):
        raise ValueError("Expected a signed Install v_ase.pkg, new Install v_ase.app and Developer ID.")
    run("xcrun", "stapler", "validate", pkg)
    run("spctl", "--assess", "-t", "install", pkg)
    scripts = Path(__file__).resolve().parent
    with TemporaryDirectory(prefix="vase-setup-") as tmp:
        work = Path(tmp)
        run("xar", "-xf", pkg.resolve(), "Distribution", cwd=work)
        product = ET.parse(work / "Distribution")
        choices = [item.get("choice") for item in product.findall("choices-outline/line")]
        if choices not in (["desktop"], ["desktop", "cycles"]):
            raise ValueError("Unexpected package choices")
        archs = product.find("options").attrib["hostArchitectures"].split(",")
        minimum = product.find("volume-check/allowed-os-versions/os-version").attrib["min"]
        version = product.find('pkg-ref[@id="org.v-ase.desktop.installer.app"][@version]').attrib["version"]
        contents = output / "Contents"
        resources = contents / "Resources"
        macos = contents / "MacOS"
        resources.mkdir(parents=True)
        macos.mkdir()
        shutil.copyfile(pkg, resources / pkg.name)
        shutil.copyfile(scripts.parent / "assets/icon.icns", resources / "icon.icns")
        with (resources / pkg.name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        source = work / "SetupConfig.swift"
        source.write_text(config(digest, version, "cycles" in choices))
        binaries = []
        for arch in archs:
            if arch not in ("arm64", "x86_64"):
                raise ValueError("Unexpected architecture")
            binary = work / arch
            run("xcrun", "swiftc", "-O", "-target", f"{arch}-apple-macosx{minimum}",
                scripts / "MacSetup.swift", source, "-o", binary)
            binaries.append(binary)
        run("xcrun", "lipo", "-create", *binaries, "-output", macos / "Setup")
        info = dict(CFBundleName="Install v_ase", CFBundleDisplayName="Install v_ase",
                    CFBundleIdentifier="org.v-ase.desktop.setup", CFBundlePackageType="APPL",
                    CFBundleIconFile="icon.icns", CFBundleExecutable="Setup",
                    CFBundleVersion=version, CFBundleShortVersionString=version,
                    CFBundleDevelopmentRegion="en", CFBundleLocalizations=["en", "ko"],
                    LSMinimumSystemVersion=minimum, NSHighResolutionCapable=True)
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        run("codesign", "--options", "runtime", "--timestamp", "--sign", identity, output)
        run("codesign", "--verify", "--deep", "--strict", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pkg", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--application-identity", required=True)
    args = parser.parse_args()
    build(args.pkg, args.output, args.application_identity)
