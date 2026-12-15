"""Exercise Installer choices and ownership guards without installing on the host."""

import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from desktop.scripts import build_macos_installer as mac

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS Installer tools")


def fixture_component(destination, text="verified component"):
    destination.mkdir(parents=True)
    (destination / "payload").write_text(text)


@pytest.fixture
def managed(tmp_path):
    volume = tmp_path / "volume"
    app = volume / "Applications/v_ase.app"
    cycles = volume / mac.CYCLES_LOCATION.lstrip("/")
    projects = volume / "Users/local/Projects"
    profile = volume / "Users/local/Library/Application Support/v_ase"
    fixture_component(projects, "project")
    fixture_component(profile, "preferences")
    (volume / "Applications").mkdir()
    (volume / "Library/Application Support").mkdir(parents=True)
    scripts = volume / mac.INVENTORY_LOCATION.lstrip("/")
    scripts.mkdir(parents=True)

    def guard(action, component, *, receipt=True):
        return subprocess.run(
            ["/bin/sh", "-eu", "-c", """
                implementation=$1
                shift
                . "$implementation"
                receipt_exists() { [ "$1" = "$expected_receipt" ]; }
                forget_receipt() { printf '%s\n' "$1"; }
                expected_receipt=$5
                guard_component "$1" "$2" "$3" "$4"
            """, "ownership-test", mac.PACKAGE_GUARD, action, component, volume, scripts,
             (mac.APP_PACKAGE_ID if component == "app" else mac.CYCLES_ID) if receipt else ""],
            capture_output=True, text=True,
        )

    return volume, app, cycles, projects, profile, scripts, guard


def test_only_exact_managed_app_can_be_removed(managed):
    _, app, cycles, projects, profile, scripts, guard = managed
    fixture_component(app)
    fixture_component(cycles)
    mac.inventory(app, scripts / "app.mtree")
    assert guard("remove", "app", receipt=False).returncode != 0
    extra = app / "personal.txt"
    extra.write_text("personal file")
    assert guard("remove", "app").returncode != 0
    assert extra.read_text() == "personal file"
    extra.unlink()
    (app / "payload").write_text("replacement file")
    assert guard("remove", "app").returncode != 0
    (app / "payload").write_text("verified component")
    (app / "unexpected symlink").symlink_to(projects, target_is_directory=True)
    assert guard("remove", "app").returncode != 0
    (app / "unexpected symlink").unlink()
    removed = guard("remove", "app")
    assert removed.returncode == 0, removed.stderr
    assert removed.stdout.strip() == mac.APP_PACKAGE_ID
    assert not app.exists()
    assert cycles.is_dir()
    assert (projects / "payload").read_text() == "project"
    assert (profile / "payload").read_text() == "preferences"


def test_unmanaged_cycles_collision_and_symlink_are_untouched(managed):
    _, _, cycles, projects, _, scripts, guard = managed
    fixture_component(cycles)
    assert guard("check-remove", "cycles", receipt=False).returncode != 0
    assert guard("remove", "cycles").returncode != 0
    assert (cycles / "payload").read_text() == "verified component"
    shutil.rmtree(cycles)
    cycles.symlink_to(projects, target_is_directory=True)
    mac.inventory(projects, scripts / "cycles.mtree")
    assert guard("check-remove", "cycles").returncode != 0
    assert guard("remove", "cycles").returncode != 0
    assert cycles.is_symlink()
    assert (projects / "payload").read_text() == "project"


def test_managed_cycles_can_be_reinstalled_and_removed_separately(managed):
    _, app, cycles, _, profile, scripts, guard = managed
    fixture_component(app)
    fixture_component(cycles)
    mac.inventory(cycles, scripts / "cycles.mtree")
    assert guard("check-remove", "cycles").returncode == 0
    assert guard("check-remove", "cycles", receipt=False).returncode != 0
    (scripts / "cycles.mtree").chmod(0o666)
    assert guard("check-remove", "cycles").returncode != 0
    (scripts / "cycles.mtree").chmod(0o644)
    removed = guard("remove", "cycles")
    assert removed.returncode == 0, removed.stderr
    assert removed.stdout.strip() == mac.CYCLES_ID
    assert not cycles.exists()
    assert (app / "payload").is_file()
    assert (profile / "payload").is_file()


def test_installer_in_process_checks(tmp_path):
    dist = mac.distribution("0.6.6", "arm64", "15.0", True)
    js = dist.findtext("script")
    assert "system.run" not in js
    cycles = dist.find("choice[@id='cycles']").get("enabled")
    test = tmp_path / "preflight.js"
    test.write_text(js + "\nfunction canInstallCycles() { return " + cycles + "; }\n" + r"""
const assert = require("node:assert/strict");
let disk = {};
const my = {result:{}};
const system = {
    files: {fileExistsAtPath: p => p in disk, plistAtPath: p => disk[p]},
    compareVersions: (a,b) => a.localeCompare(b, undefined, {numeric:true})
};
assert(canInstall());
const app = "/Applications/v_ase.app";
disk[app] = true;
assert(!canInstall());
const info = disk[app + "/Contents/Info.plist"] = {CFBundleIdentifier:"foreign", CFBundleShortVersionString:"0.6.6"};
assert(!canInstall());
info.CFBundleIdentifier = "org.v-ase.desktop";
assert(canInstall());
info.CFBundleShortVersionString = "0.6.2";
assert(canInstall());
info.CFBundleShortVersionString = "0.6.10";
assert(!canInstall());
disk = {"/Applications/v_ase/v_ase.app": true};
assert(!canInstall());
assert(canInstallCycles());
disk["/Library/Application Support/org.v-ase.desktop/Cycles"] = true;
assert(!canInstallCycles());
disk["/Library/Application Support/org.v-ase.desktop/Installer/cycles.mtree"] = true;
assert(canInstallCycles());
""")
    run("node", test)


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True)


def test_native_packages_expose_choices_and_keep_cycles_separate(tmp_path):
    app = tmp_path / "v_ase.app"
    executable = app / "Contents/MacOS/v_ase"
    executable.parent.mkdir(parents=True)
    info = {"CFBundleExecutable": "v_ase", "CFBundleIdentifier": mac.APP_ID, "CFBundleName": "v_ase",
            "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
            "CFBundleShortVersionString": "0.6.6", "LSMinimumSystemVersion": "15.0"}
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    source = tmp_path / "smoke.c"
    source.write_text("int main(void) { return 0; }\n")
    run("/usr/bin/clang", "-arch", "arm64", source, "-o", executable)
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    cycles = tmp_path / "Cycles"
    fixture_component(cycles / "LICENSES", "fixture license")
    fixture_component(cycles / "source", "fixture source")
    (cycles / "lib").mkdir()
    shutil.copy2(executable, cycles / "cycles")
    run("/usr/bin/clang", "-arch", "arm64", "-dynamiclib", source, "-o", cycles / "lib/fixture.dylib")
    for binary in (cycles / "cycles", cycles / "lib/fixture.dylib"):
        run("/usr/bin/codesign", "--force", "--sign", "-", binary)
    (cycles / "cycles-addon.json").write_text(json.dumps({"platform": "darwin-arm64", "engine": "Cycles 5.4.0"}))
    output = tmp_path / "products/Install v_ase.pkg"
    helper = tmp_path / mac.UNINSTALLER
    shutil.copytree(app, helper)
    info["CFBundleIdentifier"] = mac.UNINSTALL_ID
    (helper / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    run("/usr/bin/codesign", "--force", "--sign", "-", helper)
    mac.build(app, output, cycles, uninstaller=helper)
    assert list(output.parent.iterdir()) == [output]
    expanded = tmp_path / "expanded"
    run("/usr/sbin/pkgutil", "--expand-full", output, expanded)
    distribution = ET.parse(expanded / "Distribution")
    assert distribution.find("options").get("customize") == "always"
    expected = {"desktop": ("true", "false"), "cycles": ("false", "true"), "launch": ("true", "true")}
    assert [line.get("choice") for line in distribution.findall("choices-outline/line")] == list(expected)
    assert {item.get("id"): (item.get("start_selected"), item.get("start_enabled"))
            for item in distribution.findall("choice")} == expected
    desktop = expanded / "desktop.pkg"
    addon = expanded / "cycles.pkg"
    assert {item.get("id") for item in distribution.findall("pkg-ref/must-close/app")} == {
        mac.APP_ID, mac.UNINSTALL_ID}
    launcher = expanded / "launch.pkg"
    script = launcher / "Scripts/postinstall"
    assert ET.parse(launcher / "PackageInfo").find("scripts/postinstall") is not None
    assert script.read_bytes() == Path(mac.__file__).with_name("macos_launch_after_install.sh").read_bytes()
    run("/bin/sh", "-n", script)
    assert not (launcher / "Payload").is_dir() or not list((launcher / "Payload").iterdir())
    for pkg in (desktop, addon):
        info = ET.parse(pkg / "PackageInfo")
        assert info.getroot().get("install-location") == "/"
        assert not (pkg / "Scripts").exists()
        assert not info.findall("scripts/*")
    info = ET.parse(desktop / "PackageInfo")
    assert {item.get("id") for item in info.findall("upgrade-bundle/bundle")} == {mac.APP_ID, mac.UNINSTALL_ID}
    assert len(info.findall("strict-identifier/bundle")) == 2
    assert not info.findall("relocate/bundle")
    main = desktop / "Payload/Applications/v_ase.app"
    removal = desktop / "Payload/Applications/v_ase" / mac.UNINSTALLER
    renderer = addon / "Payload" / mac.CYCLES_LOCATION.lstrip("/")
    assert (main / "Contents/MacOS/v_ase").is_file()
    assert (removal / "Contents/Info.plist").is_file()
    assert not (main / "Contents/Resources/cycles-optional").exists()
    assert (renderer / "cycles").is_file()
    assert (renderer / "LICENSES/payload").is_file()
    assert (renderer / "source/payload").is_file()
    for pkg, records in [(desktop, {"app": main, "uninstaller": removal}), (addon, {"cycles": renderer})]:
        state = pkg / "Payload" / mac.INVENTORY_LOCATION.lstrip("/")
        assert {f.stem for f in state.iterdir()} == set(records)
        for name, path in records.items():
            spec = state / (name + ".mtree")
            assert not spec.stat().st_mode & 0o022
            assert not run("/usr/sbin/mtree", "-p", path, "-f", spec).stdout


def lifecycle(installation, action, *args):
    assert action == "remove"
    return subprocess.run(
        ["/bin/sh", "-eu", "-c", """
            . "$1"
            shift
            receipt_exists() { return 0; }
            forget_receipt() { printf '%s\n' "$1"; }
            remove_selection "$@"
        """, "lifecycle", mac.PACKAGE_GUARD, installation[0], *args],
        capture_output=True, text=True,
    )


def install(managed):
    volume, app, cycles, _, _, scripts, _ = managed
    helper = app.parent / "v_ase" / mac.UNINSTALLER
    for kind, target in (("app", app), ("uninstaller", helper), ("cycles", cycles)):
        fixture_component(target, kind)
        mac.inventory(target, scripts / f"{kind}.mtree")
    return helper


@pytest.mark.parametrize("parts", [("cycles",), ("app",), ("cycles", "app")])
def test_uninstaller_lifetime_and_shared_receipt(managed, parts):
    _, app, cycles, projects, profile, _, _ = managed
    helper = install(managed)
    result = lifecycle(managed, "remove", *parts)
    assert result.returncode == 0, result.stderr
    assert app.exists() == ("app" not in parts)
    assert cycles.exists() == ("cycles" not in parts)
    assert helper.exists() == (len(parts) == 1)
    assert (mac.APP_PACKAGE_ID in result.stdout) == (len(parts) == 2)
    if len(parts) == 1:
        result = lifecycle(managed, "remove", "app" if app.exists() else "cycles")
        assert result.returncode == 0, result.stderr
    assert not helper.exists() and not app.exists() and not cycles.exists()
    assert (profile / "payload").read_text() == "preferences"
    assert (projects / "payload").read_text() == "project"


def test_removal_preflights_all_components(managed):
    _, app, cycles, _, _, _, _ = managed
    helper = install(managed)
    (helper / "user.vase").write_text("keep")
    result = lifecycle(managed, "remove", "cycles", "app")
    assert result.returncode != 0
    assert app.exists() and cycles.exists() and (helper / "user.vase").read_text() == "keep"


def test_different_app_in_same_folder_preserved(managed):
    volume, app, cycles, _, _, _, _ = managed
    helper = install(managed)
    unknown = helper.parent / "v_ase.app"
    fixture_component(unknown, "unmanaged installation")
    assert lifecycle(managed, "remove", "cycles", "app").returncode == 0
    assert not app.exists() and not helper.exists() and not cycles.exists()
    assert (unknown / "payload").read_text() == "unmanaged installation"


def test_profile_cleanup_is_per_key_and_conserves_documents(tmp_path):
    # Use the exact Swift file shipped in the companion with disposable Library
    # roots. The test does not invoke the privileged removal path.
    main = tmp_path / "main.swift"
    main.write_text(r'''
import Foundation
let ownershipChecks = ""
let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let all: [Component] = [.settings, .presets, .progress, .cache]
for mask in 0..<16 {
    let user = UserStore(library: root.appendingPathComponent("User\(mask)/Library"))
    let kept = user.profile.appendingPathComponent("structure.vase")
    let cache = user.profile.appendingPathComponent("Cache")
    try fm.createDirectory(at: cache, withIntermediateDirectories: true)
    let gpu = user.partition.appendingPathComponent("GPUCache")
    let pref = user.partition.appendingPathComponent("Preferences")
    try fm.createDirectory(at: gpu, withIntermediateDirectories: true)
    try Data("{}".utf8).write(to: pref)
    try Data("project".utf8).write(to: kept)
    let external = root.appendingPathComponent("cycles")
    try Data("external".utf8).write(to: external)
    try fm.createDirectory(at: user.renderer, withIntermediateDirectories: true)
    try Data("\"\(external.path)\"".utf8).write(to: user.renderer.appendingPathComponent("executable.json"))
    var state: [String: Any] = ["schema": "v_ase.user_preferences.v1", "future_option": 5]
    for option in all { for key in option.keys { state[key] = ["saved": true] } }
    try JSONSerialization.data(withJSONObject: state).write(to: user.preferences)
    let selected = Set(all.enumerated().compactMap { mask & (1 << $0.offset) != 0 ? $0.element : nil })
    try user.remove(selected.union([.cycles]))
    let after = try user.read()
    for option in all {
        for key in option.keys { precondition((after[key] == nil) == selected.contains(option)) }
    }
    precondition(after["future_option"] != nil && exists(kept) && exists(external))
    precondition(exists(cache) != selected.contains(.cache))
    precondition(exists(gpu) != selected.contains(.cache))
    precondition(exists(pref) != selected.contains(.settings))
}
let user = UserStore(library: root.appendingPathComponent("Links/Library"))
try fm.createDirectory(at: user.profile, withIntermediateDirectories: true)
let cache = user.profile.appendingPathComponent("Cache")
try fm.createSymbolicLink(at: cache, withDestinationURL: root)
do { try user.remove([.cache]); fatalError("linked cache was accepted") } catch {}
try fm.removeItem(at: cache)
try fm.createDirectory(at: cache, withIntermediateDirectories: true)
let document = cache.appendingPathComponent("experiment.vase")
try Data("keep".utf8).write(to: document)
do { try user.remove([.cache]); fatalError("misplaced document was removed") } catch {}
precondition(exists(document))
''')
    binary = tmp_path / "profile"
    run("/usr/bin/xcrun", "swiftc", "-j", "2", "-module-cache-path", tmp_path / "modules",
        mac.PACKAGE_GUARD.parents[1] / "macos/Removal.swift", main, "-o", binary)
    run(binary, tmp_path)


def test_keep_removal_tool_while_per_user_engine_remains(managed):
    _, app, cycles, _, _, _, _ = managed
    helper = install(managed)
    assert lifecycle(managed, "remove", "cycles").returncode == 0
    assert lifecycle(managed, "remove", "app-keep-helper").returncode == 0
    assert helper.exists() and not app.exists() and not cycles.exists()
    assert lifecycle(managed, "remove", "uninstaller").returncode == 0
    assert not helper.exists()

def test_launch_component_only_opens_on_the_interactive_boot_volume(tmp_path):
    # Use stubs to record the command and user. Never launch the installed app.
    path = Path(mac.__file__).with_name("macos_launch_after_install.sh")
    script = path.read_text().replace("app=/Applications/v_ase.app", 'app="$PWD"')
    script = script.replace("/usr/bin/stat -f '%u' /dev/console", 'echo "$TEST_UID"')
    script = script.replace("/bin/launchctl print", "true").replace("/bin/launchctl asuser", "echo asuser")
    def simulate(volume="/", uid="502", cli=""):
        return subprocess.run(["/bin/sh", "-c", script, "postinstall", "", "", volume],
                              cwd=tmp_path, capture_output=True, text=True, check=True,
                              env={"TEST_UID": uid, "COMMAND_LINE_INSTALL": cli}).stdout.strip()
    assert simulate() == f"asuser 502 /usr/bin/sudo -n -H -u #502 -- /usr/bin/open {tmp_path}"
    assert simulate(cli="1") == simulate(uid="0") == simulate(volume="/Volumes/Other") == ""
