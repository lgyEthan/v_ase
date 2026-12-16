# v_ase Desktop

Native macOS and Windows windows around the v_ase GUI. Scientific
editing, rendering, serialization and Python/Jupyter APIs stay in the Python
distribution. The host adds OS file dialogs, guarded native file handles,
document shortcuts, single-instance file opening and safe Quit.

## Pre-publication Windows check

`Verify desktop source before publication` runs on `main` and candidate branches,
using the current source in
Windows Electron before the version exists on PyPI. It checks native selection
and constraint pixels, panel scrolling at 100/125/150% zoom, shortcuts, saved
projects and window lifecycles. These are validation files, never distributable
installers. The normal three-platform packaging workflow below still installs
and verifies the exact published wheel before any public desktop promotion.

Each desktop release bundles the published scientific wheel for its version.
To develop against a release, install its checkout in a Python environment and run
the host with `VASE_DEV_PYTHON` pointing to that environment. Running the normal
runtime preparation helper still installs the published wheel; it does not
turn a host build into a new scientific release. Do not label a source test or
an ad-hoc local app as a new published/notarized desktop installer.

Local candidates use a wheel built from the checkout and bundle DScribe for
SOAP trajectory matching. Run `python scripts/prepare_runtime.py --wheel PATH`
with the freshly built local wheel. Set a private label such as `0.0.1i`
through `localBuildLabel` in the packaged host metadata. A labeled candidate
uses its own Electron profile and Python preferences, so a running public
release cannot intercept the candidate launch. The profiles of public
releases continue to carry user settings across normal updates.
The desktop lockfile pins the compatible Numba and llvmlite wheels for each Mac
architecture so SOAP matching is also available on Intel Mac.

## Build on the target platform

Use Node.js 22, npm, Python 3.12+ **for the build helper**, and Git. The app bundles
CPython 3.11.16. Targets are macOS arm64/x64 and Windows x64.
Mac builds require Xcode command-line tools, CMake 3.22.1+ and pkg-config.
On Windows, run the video build in the MSYS2 MINGW64 shell with GCC, make and pkgconf.
The finished Mac app requires macOS 15+ because of its bundled scientific and
Rhino wheels. Intel builds also require Xcode tools, Rust and Homebrew
`openssl@3` to compile current `cryptography` with static OpenSSL; that project
no longer publishes Intel Mac wheels. The build checks its linkage and never
downgrades to an older cryptography release to obtain a wheel.

```sh
cd desktop
python scripts/prepare_runtime.py
bash scripts/build_video_encoder.sh runtime/video .cache
npm ci
python scripts/prepare_macos_graphics.py
npm test
npm run smoke
npm run dist
python scripts/test_packaged.py
```

The runtime builder obtains the exact desktop-version wheel from PyPI's release
metadata and verifies its SHA-256 before installing it alongside the pinned
requirements. This avoids a release-day simple-index propagation race; it never
substitutes a local scientific package or changes the published wheel.


The helper verifies a pinned official python-build-standalone archive against
its SHA-256, installs the selected `v_ase-gui[mcp,rhino]` wheel and locked binary
dependencies, runs `pip check`, and checks scientific imports. The full
relocatable Python preserves dynamic ASE readers and package resources. It
never installs into the user's Python environment.
The Mac graphics helper builds digest-pinned Khronos Vulkan Loader 1.4.357.0
sources. Electron 44 omits this library although Chromium 151+ dynamically
requires it for SwiftShader. `after_pack.cjs` puts it in the framework before
signing, including its licenses and source provenance in Resources. The app
does not depend on Homebrew or a system Vulkan installation. Software graphics
is explicitly enabled only for the fixed CI smoke fixture; normal windows use
the platform GPU. See the [upstream report](https://github.com/chromiumembedded/cef/issues/4230).
The helper compares the checkout with the selected wheel before staging,
reinstalls that wheel even if the staged package has the same version, and
compares the installed Python, GUI and Skill files byte-for-byte. The runtime
manifest records the selected wheel's digest and source. The release workflow
additionally compares the packaged data against PyPI and checks the packaged
[third-party notices](THIRD-PARTY-NOTICES.md) and source archives. Video export
uses the executable staged in `runtime/video`. The same source and build
recipes are used for every desktop. `pack` and `dist` require both the staged
scientific runtime and the video resources. Re-run
runtime preparation with a matching local wheel after editing scientific code.

`npm start` runs the development host; `npm run pack` builds an unpacked app.
Output goes to `dist/`; test reports, screenshots and PNGs go to `smoke-output/`.
The packaged test launches outside the repository to catch dependencies on the
developer's checkout or Python installation. The desktop icon is a transparent
derivative of the maintainer's atomic-bead castle and Pinocchio render. Its
approved master and reproducible PNG/ICNS/ICO encoding are documented in
[assets/README.md](assets/README.md). The editor header uses a compact v_ase
wordmark; the atomistic artwork remains the application icon.

`scripts/build_installer_art.py` renders the Windows installer sidebar and
header for each display scale from 100% to 300% (`assets/installer-art/`). The
DPI-aware installer picks the variant that covers each image control, so the
artwork is never enlarged. For Windows, `after_pack.cjs` also applies
`scripts/patch_nsis_progress.cjs` to electron-builder's 7-Zip extraction
template. It adds optional hooks that `assets/installer.nsh` uses for one
progress bar that only moves forward. The patch is idempotent and stops the
build if a future electron-builder template no longer matches.

The same patch makes Cancel work while files are unpacked. The installer
unpacks the app into its temporary folder before electron-builder removes a
previous version. It runs 7-Zip's console program in a child process and reads
its progress, so Cancel stops it at once, deletes the partly unpacked files and
exits with nothing changed. Then Cancel is turned off, the previous version is
removed and the unpacked folders are moved into place. A confirmed Cancel that
arrives during that last step is reported, and the installation completes.
`after_pack.cjs` copies the checksum-verified `7za.exe` that electron-builder
downloads for itself (7-Zip, GNU LGPL) to `.cache/nsis-7za/`. The installer
only runs it from its temporary folder and does not install it. On a
non-Windows build host there is no copy, so the installer uses the 7-Zip
plugin and Cancel waits until unpacking ends.

A rename keeps the permissions of the installer's temporary folder. In an
install for all users, which runs elevated, only Administrators can open files
there, so the moved app would not start. Each item the installer moves is
therefore reset with `icacls <item> /reset /T` to the install folder's
inherited permissions. Only moved items are reset, never other files in the
chosen folder. This adds about 15 s for the 16k files of the app.

The uninstaller adds one page after its welcome page: a box, unticked, to also
delete `%APPDATA%\v_ase` (preferences, tutorial progress, Chromium caches,
`backend.log` and `renderers/cycles`), with its size. The page is skipped when
the folder does not exist and when an update runs the uninstaller with
`--updated`. Ticking it switches on electron-builder's own app data removal
through a `vaseChooseAppData` hook that the patch adds to `uninstaller.nsh`,
just before that removal, and the hook checks `--updated` again. Silent
uninstalls keep electron-builder's `--delete-app-data` switch.

For local source UI validation, point the development host at a prepared Python
environment and give the smoke test its own output/profile directory:

```sh
VASE_DEV_PYTHON=/absolute/path/to/.venv/bin/python \
V_ASE_SMOKE_DIR=/absolute/path/to/review/desktop-smoke \
npm run smoke
```

The development host imports this checkout explicitly. This does not replace an
installed desktop app or publish a package. The shared interface system is in
the Python static assets, including browser, notebook and offline HTML controls.

## Host contract

- `main.cjs` owns Python lifecycle, the exact GUI command registry, native menus,
  single-instance file events and approved external help links. Application
  content and network requests stay on the spawned loopback origin.
- `preload.cjs` exposes narrow IPC only to the trusted top-level workspace.
  Node integration is off; sandbox and context isolation are on. Every file
  operation checks its sender frame and origin.
- `host-adapter.js` installs environment adapters on the existing app. It calls
  published `executeEditorCommand`, `showOpenFileModal`, `openDocumentFromFile`,
  save-picker and `confirmDocumentClose` contracts. Native handles stay in
  parent-owned runtime provenance, never project archives.
- `file-vault.cjs` accepts paths only from main-process file dialogs or OS file
  events. Renderer code uses opaque tokens. Reads/writes are chunked; Save
  checks external-change fingerprints, fsyncs a sibling temporary file, then
  atomically replaces the target. Cancelling never truncates the original.
- Files use the existing upload/reader API. Desktop integration does not relax
  the Python server's launch-directory boundary.

The host does not fork `v_ase/static/`, scientific code, schemas or serialization.
Browser and notebook entry points remain available. Custom calculator packages
and Blender installations are not incorporated into the private runtime.

## Verification and delivery

Node tests cover file authority, external changes, interrupted saves, duplicate
writes, read bounds and ownership. Electron tests use the bundled backend and
renderer, native menus and keyboard input, project opening, dirty Save, Save As,
selection, exact PNG rendering, internal New/Close and Node isolation. Inspect
screenshots as well as `result.json`. Run the source and packaged checks described
below against the same release commit.
Packaged checks parse the complete JSON report and require every regression
flag; an empty or truncated file fails even when the process exits with zero.
Node lifecycle tests exercise last-window closure, explicit Quit and cancelled
closure through the real main-process handlers. Only one quit request may be
issued, so a cancelled `will-quit` event cannot be bypassed by a duplicate.
Packaged Mac checks inspect the actual application/document icon resources and
Owner/Alternate file-type ranks: only `.vase` is owned; supported structure
formats are offered in Open With without replacing their defaults. The
disposable Windows CI runner installs and uninstalls the NSIS package,
checks every Open With registration, and verifies that structure-file
defaults are unchanged. The native smoke starts a real secondary Electron
process from another working directory and passes a relative path with
spaces and Unicode. It also verifies that an unavailable file in a native
Open selection does not prevent the remaining files from opening.
Multi-window checks keep destination windows visible, as in normal use, and
verify physical pixels per angstrom alongside camera pose and document state.
The OS may fit a new window to its work area, so raw orthographic zoom/span are
not required to match between different viewport heights. The transfer restore must not replay the history-only camera over the document
camera after its scale has been adapted to the destination. Retain
`detached-state.json` with each platform's evidence.
The numeric-input test waits for queued display callbacks before taking its
transfer baseline, then compares every undo action before and after the move.
It also waits for actual native Control+A key delivery before inserting replacement
text: Electron queues key events separately from its asynchronous text-insertion
IPC, so sending both without a delivery barrier tests their race instead of editing.
The native About dialog must report `app.getVersion()`, not a hard-coded release.
Software-rendered CI allows up to 60 seconds for each readiness condition;
the same assertions apply, and normal GPU smoke retains its 10-second limit.
The cold native-window initialization guard is 120 seconds only in explicit
software-rendered smoke, matching the harness's transfer/open wait. The normal
desktop window deadline stays 60 seconds. A timeout names its loading, document
initialization or state-restoration phase; it never counts as a successful transfer.
The desktop smoke also checks all 26 workbench routes at 1440, 1024 and 390
pixel widths for clipped controls and unit overlap, and counts oxygen-colored
pixels in the export to reject a blank WebGL image. Windows starts isolated
Python with explicit UTF-8 mode so Unicode GUI source does not depend on the
system ANSI code page.

Pixel checks allow up to 15 seconds for the native compositor to present a new
selection frame; their required visible-pixel thresholds remain unchanged.
Axis checks also require the visible shaft at its projected camera position
before capturing the hidden control. This prevents a previous camera bitmap
from becoming the baseline. Release builds repeat the visual cycle ten times
in both source and packaged checks, including the final signed Mac apps.
Native tab clicks first wait for a real pointer move to reach the top document
from the editor iframe, then inject the press and release. Hit testing, tab
activation and document recovery remain mandatory assertions.
After batch import, tests first require the import queue to finish, the new
editor to acknowledge recovery and the tab strip to leave its modal-inert
state. A published tab count alone does not mean its editor is ready for input.

For stability review, set `V_ASE_SMOKE_VISUAL_REPEATS=10` and use a fresh
`V_ASE_SMOKE_DIR` for each process. Each cycle checks both 2D and 3D, exact
FixedPlane ring geometry/opacity, visible constraint and selection pixels,
axes, native checkbox hit testing and scientific state invariance. It explicitly
sends Backspace/Delete after checkbox activation. The first failed cycle aborts;
`repeated-visuals.json` retains requested/completed counts. A rerun does not erase
or satisfy an earlier failure.

Smoke windows temporarily receive native focus. `smoke-input.cjs` records and
blocks input that the harness did not send, before it reaches desktop shortcuts
or scientific editing. Tested input still uses Electron's `sendInputEvent` and
the normal host/editor handlers. Missing test key presses or mouse presses and
releases fail the run; consecutive mouse moves may be coalesced. Native
accelerators can consume releases, including Windows Ctrl+O and macOS Command
shortcuts. The smoke guard uses the host's actual command matcher to recognize
those releases; every command keyDown and resulting action remain mandatory.
Text-editing Control+A and ordinary Delete/Backspace releases remain mandatory
on Windows. `native-input-isolation.json` includes all windows, even closed
ones. `input-trace.json`, `complete-input-trace.json`, `failure-state.json` and
`detached-save.json` retain input provenance and model/save state for diagnosis.
This isolation is installed only with `--smoke-test`; normal user input is unchanged.
Native captures/renderer calls have deadlines, and smoke prevents display sleep
and background animation throttling while running, so an unresponsive compositor
fails with evidence instead of waiting indefinitely.

Dispatch `.github/workflows/desktop.yml` with
`gh workflow run desktop.yml --ref RELEASE_REF` at the intended release commit.
The workflow builds a single wheel and sdist for publication, then uses that
exact wheel in all three desktop builds.
Source pushes run source verification instead of packaging an older public wheel.
The packaging workflow tests Apple silicon, Intel Mac and Windows
independently, then repeats tests against each packaged app. It retains build
candidates and evidence as workflow artifacts. It deliberately does **not**
publish those ad-hoc Mac builds: an automatic `--clobber` must never replace a
notarized public app. After **all three** targets pass at the same commit, a
maintainer signs/notarizes the Mac candidates and promotes the verified set
as described below. The PyPI wheel and release tag are not replaced. Release
notes identify the exact desktop build commit and signing record.
`desktop-validation.zip` on the release contains each platform's result JSON,
workspace screenshots and rendered fixture, excluding browser profiles/logs.

Local/CI Mac builds use an ad-hoc signature with electron-builder's standard
Electron entitlements and hardened runtime. Public Mac releases require the
Developer ID and notarization procedure below. Windows publisher signing is a
separate process; an Apple certificate does not sign the Windows installer.
Never describe ad-hoc signing as Apple notarization or disable OS protection.
Packaged tests check the entire
bundle before and after execution with `codesign --verify --deep --strict`; this catches broken resource
signatures that a direct executable launch alone can miss. Ad-hoc signing
does not identify a publisher or replace Apple notarization.
The private Python process runs with `-B` so imports cannot add bytecode caches
inside the signed application, including after repeated launches.

For updates, revise Electron/runtime pins, desktop version, bundled PyPI
version and documentation together; rerun native and packaged checks on every
target. Core updates must first complete the PyPI/GitHub release checklist.
Do not silently rebuild against an untested local Python checkout.

## Sign and notarize macOS

Use a Mac with Command Line Tools, a valid **Developer ID Application** identity
(certificate **and matching private key** in the login keychain), and the Apple
Developer ID G2 intermediate when required by the certificate. Keep trust at
system defaults. Do not export the private key or store an Apple password in
the repository, CI logs, release assets, or command arguments.

Store notarization credentials once through Apple's interactive prompt:

```sh
xcrun notarytool store-credentials vase-notary --apple-id YOUR_APPLE_ID --team-id YOUR_TEAM_ID
security find-identity -v -p codesigning
```

`store-credentials` asks for an app-specific password and saves it in Keychain.
These credentials authorize notarization; the Developer ID private key signs
the app. A successful credentials check is not yet app notarization.

Download both tested CI Mac ZIPs and verify their recorded digests. Extract
each to its own disposable directory with `ditto -x -k`; preserve symlinks.
Do not sign an installed/running app. Run the following from `desktop/` for
**each** architecture; set absolute paths and select `arm64` or `x64`:

```sh
VASE_APP=/absolute/staging/mac-arm64/v_ase.app
VASE_ARCH=arm64
VASE_TAG=vX.Y.Z
VASE_VERSION=${VASE_TAG#v}
VASE_OUTPUT=/absolute/staging/release
VASE_IDENTITY='Developer ID Application: YOUR_NAME (YOUR_TEAM_ID)'
mkdir -p "$VASE_OUTPUT"
node scripts/sign_macos.cjs "$VASE_APP" "$VASE_IDENTITY"
ditto -c -k --sequesterRsrc --keepParent "$VASE_APP" "$VASE_OUTPUT/submission-$VASE_ARCH.zip"
xcrun notarytool submit "$VASE_OUTPUT/submission-$VASE_ARCH.zip" --keychain-profile vase-notary --wait --output-format json
```

GUI tests run on dedicated Macs or CI runners. Keep a personal signing Mac
free of test windows: `desktop-signed-release.yml` verifies the final signed
assets remotely after stapling. Bind its ZIP/DMG SHA-256 inputs to the exact
candidate files in a draft GitHub release, and require both native Mac jobs
before publishing the desktop downloads. Dispatch with `tag` set to the
source release tag. If that release is already public for Python, create a
separate draft named `${VASE_TAG}-desktop-staging`, target the same source
commit, and pass its name as `staging_tag`. `verify_scientific_payload.py` compares every
bundled v_ase file with the published wheel, including its canonical Skill.
Draft visibility requires repository push access, so a download-only staging
job binds all four hashes with that permission. The Mac execution jobs retain
read-only repository access, receive no release token and do not persist
checkout credentials. Their evidence includes all ten visual cycles.

The helper signs nested Mach-O executables/libraries, Electron helpers and
frameworks **inside out**, then the outer app, with secure timestamps and
hardened runtime. It preserves the tested Electron entitlements, including
JIT. `--deep` is used for verification, never for signing. This includes
private Python, extension modules and the bundled Vulkan loader.
Approve the normal `codesign` Keychain prompt locally if shown.

Require **Accepted**; save the returned submission ID and obtain its log with
`xcrun notarytool log SUBMISSION_ID --keychain-profile vase-notary LOG.json`.
If processing is pending, query `notarytool info SUBMISSION_ID` with the same
profile; do not repeatedly resubmit identical bytes. An invalid submission
must be repaired and tested before continuing. Once accepted:

```sh
xcrun stapler staple "$VASE_APP"
xcrun stapler validate "$VASE_APP"
spctl --assess --type execute --verbose=2 "$VASE_APP"
ditto -c -k --sequesterRsrc --keepParent "$VASE_APP" "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.zip"
# VASE_CYCLES points to the complete, signed offline distribution.
# VASE_INSTALLER_IDENTITY is the Developer ID Installer certificate.
HELPER="$VASE_OUTPUT/Uninstall v_ase.app"
PKG="$VASE_OUTPUT/Install v_ase.pkg"
python scripts/build_uninstaller.py "$VASE_APP" "$HELPER" --cycles-directory "$VASE_CYCLES" --application-identity "$VASE_IDENTITY"
ditto -c -k --sequesterRsrc --keepParent "$HELPER" "$VASE_OUTPUT/removal.zip"
xcrun notarytool submit "$VASE_OUTPUT/removal.zip" --keychain-profile vase-notary --wait
xcrun stapler staple "$HELPER"
xcrun stapler validate "$HELPER"
python scripts/build_macos_installer.py "$VASE_APP" "$PKG" --uninstaller "$HELPER" --cycles-directory "$VASE_CYCLES" --installer-identity "$VASE_INSTALLER_IDENTITY"
xcrun notarytool submit "$PKG" --keychain-profile vase-notary --wait
xcrun stapler staple "$PKG"
xcrun stapler validate "$PKG"
SETUP="$VASE_OUTPUT/Install v_ase.app"
python scripts/build_macos_setup.py "$PKG" "$SETUP" --application-identity "$VASE_IDENTITY"
ditto -c -k --sequesterRsrc --keepParent "$SETUP" "$VASE_OUTPUT/setup.zip"
xcrun notarytool submit "$VASE_OUTPUT/setup.zip" --keychain-profile vase-notary --wait
xcrun stapler staple "$SETUP"
xcrun stapler validate "$SETUP"
# Finder layout metadata for the single, double-click installer.
python -m pip install ds-store==1.3.4 mac-alias==2.2.4
python scripts/build_macos_dmg.py "$SETUP" "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.dmg" --application-identity "$VASE_IDENTITY"
xcrun notarytool submit "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.dmg" --keychain-profile vase-notary --wait --output-format json
```

Check **Accepted** before each staple. Keep signed applications and submission
archives outside the disk image. The disk image builder stages only the
stapled installer. PackageKit upgrades `/Applications/v_ase.app` in place and installs
`/Applications/v_ase/Uninstall v_ase.app`. Each component carries its own
removal inventories under `/Library/Application Support/org.v-ase.desktop/Installer`.
Cycles remains optional. Both payload components are script-free.
The signed setup app pins the SHA-256 of the stapled package. It verifies
the private copy before invoking the system installer. Check that Finder opens
in icon view at 128 pt. During setup, check the authorization, copying and
verification messages, then compare the displayed percentage with the
`installer -verboseR` output. The bar must reach 100% only on a successful exit.
The only optional
payload is Cycles. Check both renderer choices with the mounted installer.
After a successful installation, **Launch v_ase** defaults to checked next
to **Close**. Test both states. Only the setup app in the user's session
opens v_ase. Verify that cancellation and failure never open the app.
The interactive Windows finish page defaults to **Launch v_ase**. Record the
old and new CDHashes, elapsed installation time, component receipts and the
result of comparing the user's preference file before first launch.
Keep the **DMG** submission ID and log after acceptance, then run

```sh
xcrun stapler staple "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.dmg"
xcrun stapler validate "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.dmg"
codesign --verify --deep --strict "$VASE_APP"
python scripts/verify_macos.py "$VASE_APP" --team-id YOUR_TEAM_ID --notarized
spctl --assess --type open --context context:primary-signature --verbose=2 "$VASE_OUTPUT/v_ase-$VASE_VERSION-mac-$VASE_ARCH.dmg"
```

ZIPs cannot themselves receive a staple: their enclosed `.app` must already
have one. The DMG and its enclosed app both carry tickets. Run packaged smoke
again on the dedicated `desktop-signed-release.yml` Mac runners after final
stapling; inspect workspace/render images and confirm no
`.pyc` files were created inside the sealed app. Test Intel natively in CI;
on a dedicated Apple-silicon Mac with Rosetta, an additional packaged check uses
`V_ASE_SOFTWARE_GL=1` and record that additional test as **Rosetta**, not a
second physical Intel test. For this additional software-rendered test on a
Retina display, launch the sealed app with `--smoke-test
--force-device-scale-factor=1` and a fresh `V_ASE_SMOKE_DIR`; record the display
scale explicitly. The 0.4.2 Retina-scale Rosetta run exceeded the destination
window readiness timeout, while the standard-scale run and native Intel CI
passed. This test setting does not change the packaged app or its default
display scale. Verify its code signature before and after the run, require
`result.json`, and repeat all native-component checks above. Apple silicon
users should install the native arm64 build.

## Promote verified desktop downloads

1. Require successful native and packaged checks on **all three CI targets**
   at one recorded source commit, plus the final Mac signing checks above.
   Scientific package files must still match the released PyPI wheel.
2. Stage only final Mac DMGs/ZIPs, the same tested Windows EXE/ZIP, the
   corresponding `git archive` desktop source, and sanitized validation
   artifacts. Do not upload submission ZIPs, credentials, browser profiles,
   local logs or builder blockmaps. There is no auto-update feed.
3. Add `mac-notarization.json` with public certificate identity/team, build
   commit, input digests, Apple Accepted submission IDs, final artifact digests,
   ticket/Gatekeeper verification and packaged-check results. Preserve the
   original cross-platform `desktop-validation.zip`; include additional signed
   Mac result JSON/screenshots in a separate validation archive.
4. Compute `desktop-SHA256SUMS.txt` **after stapling**, covering every desktop
   download, source archive and evidence file. Preserve hashes for unchanged
   Windows assets. Sign-only promotion does not modify the Python tag, wheel,
   sdist or package version.
5. Use authenticated `gh release upload "$VASE_TAG" --repo lgyEthan/v_ase`
   with the explicit new asset paths. Upload the checksum file last. Use
   `gh release edit ... --notes-file ...` to preserve core release notes and
   update desktop install links, source provenance, Mac signed/notarized status
   and the distinct unsigned Windows status. Never include credentials.
6. Download the public assets again, compare local hashes with GitHub's digest
   and the checksum file, extract the Mac ZIPs, verify signatures/tickets and
   Gatekeeper assessment, and confirm that the DMG shows only **Install v_ase.app**. Confirm
   the source/evidence links and the online installation guide match delivery.

### Document tabs and gestures

Desktop documents appear in the top horizontal tab strip beside the v_ase logo.
Drag across tabs to reorder; a marker previews the destination. Drag below the
strip to move a document into another window. Escape/pointer cancellation commits
neither action. Scene is a separate collapsible sidebar. The desktop uses the
native menu bar, including Settings… (⌘, / Ctrl+,) and global Find tools (⌘F/Ctrl+F);
there is no redundant in-app ellipsis menu. View only/Edit structure are access
modes. Settings holds the interface language, tutorial language, System/Light/Dark,
Graphite/Slate/Stone/Moss and the viewport defaults for new documents, without
changing scientific rendering. A change reaches every window through the shared
local storage of the app's origin, so no IPC is involved. Geometry checks run under Node and browser-scoped
input; OS-input smoke tests require an idle or dedicated host.
