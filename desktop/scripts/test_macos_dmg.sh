#!/bin/bash
# Exercise the shipped package on an empty, disposable GitHub-hosted Mac.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
app=/Applications/v_ase.app
support="/Library/Application Support/org.v-ase.desktop"
[[ ! -e "$app" && ! -e /Applications/v_ase && ! -e "$support" ]]
out="$V_ASE_SMOKE_DIR/installed"
mkdir -p "$out"
mount=$(mktemp -d)
hdiutil attach -readonly -nobrowse -noautoopen -mountpoint "$mount" "$1"
trap 'hdiutil detach "$mount"' EXIT
setup="$mount/Install v_ase.app"
pkg="$setup/Contents/Resources/Install v_ase.pkg"
codesign --verify --deep --strict "$setup"
lipo "$setup/Contents/MacOS/Setup" -verify_arch "$(uname -m)"
xcrun stapler validate "$setup"
spctl --assess -vv -t execute "$setup"
xcrun stapler validate "$pkg"
spctl --assess -vv -t install "$pkg"
python - <<'PY' > "$out/choices.xml"
import plistlib, sys
plistlib.dump([dict(choiceIdentifier="cycles", choiceAttribute="selected", attributeSetting=1)], sys.stdout.buffer)
PY
sudo /usr/sbin/installer -verboseR -pkg "$pkg" -target / -applyChoiceChangesXML "$out/choices.xml" 2>&1 | tee "$out/installer.log"
grep -q 'installer:%' "$out/installer.log"
lipo "$support/Cycles/cycles" -verify_arch "$(uname -m)"
codesign --verify --deep --strict "/Applications/v_ase/Uninstall v_ase.app"
cmp signed-app/v_ase.app/Contents/Resources/app.asar "$app/Contents/Resources/app.asar"
python desktop/scripts/verify_macos.py "$app" --team-id B89YQRGQ6C --notarized
V_ASE_SMOKE_DIR="$out" V_ASE_SMOKE_VISUAL_REPEATS=2 python desktop/scripts/test_packaged.py --app "$app"
codesign --verify --deep --strict "$app"
