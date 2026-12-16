# CLI And Environments

The optional desktop app's native **Help → Copy agent connection URL** copies
its loopback command URL. Use the same `v_ase api` commands as a browser GUI.
The app owns its Python process; quitting stops it and restarting changes the
URL. Its private dependencies do not replace pip/Conda/Jupyter environments.
A cloud agent still needs the documented MCP/tunnel setup; its own localhost
cannot reach a person's desktop app.

For desktop installation and current download versions, use the
[step-by-step user guide](https://v-ase.readthedocs.io/en/latest/desktop.html).
Choose a DMG for Apple silicon or Intel (macOS 15+) or the Windows x64 EXE
installer (Windows 10/11). On a Mac DMG run Install v_ase
and optionally select Cycles renderer. Both Mac installers show elapsed time and the current stage.
The package installation percentage follows macOS Installer. Rerun the same installer to add Cycles.
Quit v_ase before an in-place update of /Applications/v_ase.app.
Use /Applications/v_ase/Uninstall v_ase.app to remove individual components
and optionally clear current-user settings.
On drag-install disk images copy the app to Applications. Windows users
can launch from the finish page. Both interactive installers default to
launching v_ase. On macOS clear Launch v_ase beside Close on the completion screen to
keep the app closed. On Windows clear **Launch v_ase** before clicking Finish. ZIPs require full
extraction; the Windows ZIP does not install file associations. Check the
guide and release notes for the current platform-specific signing status and
checksums. Check the signing status for the specific installer before explaining a first-launch prompt.
The app shows a start-up window while its Python engine loads. A first-run
card offers the guided tutorial; progress is stored by step id in the user
preferences (`/api/tutorial/progress`), so updates show only new steps. The
tutorial window's sample documents are disposable and never prompt to save.
The guide follows actions within a step. Use the bottom category bar to
revisit an exercise, or choose **Next** after examining a completed result.
The interface starts in English; the user may choose 한국어 or Follow system in
Settings ▸ General (desktop Settings…, Ctrl+, / ⌘,), and the tutorial language
separately. Every window and the desktop menu bar follow at once. Only visible
text changes. Cycles appears as a renderer only when
it is installed or a verified one-step install exists for the platform.

`.vase` is declared in the app/installer, but existing OS defaults may remain.
The user can choose v_ase through Mac Get Info → Open with → Change All or
Windows Open with / Default apps. `.vasp` and other supported extensions are
secondary Open With candidates and can be assigned manually; their existing
defaults are retained.
Extensionless POSCAR/CONTCAR should use File → Open (All files if filtered),
with Reader → POSCAR / CONTCAR if auto-detection is ambiguous. OS opening and
desktop drag-and-drop show the normal import dialog, with a new tab selected by
default when the current document contains work. A zero-byte selection opened
in a new tab reports the filename. Choose the file again if the GUI reports
that the selection is unavailable. Save complete editor state as
`.vase`/project HTML, and export POSCAR separately for VASP. Setting a default
app does not convert file contents.

Choose **Replace structure only** to load new frames while retaining the
receiving tab's settings, mode, cameras, and save destination.

## Contents

1. Installation
2. Entry Points
3. Input Formats
4. Output And Lifecycle
5. Local, WSL, And Remote Use
6. Runtime Constraints

## Installation

Match the runtime, MCP adapter and Skill to the same version. To install the runtime and MCP adapter from PyPI:

```bash
python -m pip install "v_ase-gui[mcp]"
```

For current GitHub source, use a fresh Python environment and the same Skill ref:

```bash
python -m pip install "v_ase-gui[mcp] @ git+https://github.com/lgyEthan/v_ase.git@main"
```

To run from a local build, install its wheel or use
`python -m pip install '.[mcp]'` from its checkout. Load the canonical Skill
from the same checkout or the bundled runtime.

If replacing a snapshot with the same version string, use a fresh environment
or `--force-reinstall`. Inspect the live tool contract and source origin.

To include Rhino export:

```bash
python -m pip install "v_ase-gui[mcp,rhino]"
```

Runtime dependencies are ASE, matscipy, FastAPI, Uvicorn, NumPy, SciPy,
scikit-image, Plotly, Matplotlib, and Pillow. matscipy provides
the compiled pair-search backend used by RDF, finite pair distributions,
repulsion, and exported bond topology. No Node.js runtime, API key, or hosted
account is required.

Binary dependency markers keep supported interpreters on compatible ABI
families: Python 3.10-3.12 resolves NumPy 1.x with matscipy 1.1.x, while Python
3.13 and newer resolves NumPy 2.x with matscipy 1.2 or newer. A
`numpy.dtype size changed` failure occurs before any structure parsing. Repair
the complete environment with the same interpreter instead of replacing NumPy
alone:

```bash
python -m pip install --upgrade --force-reinstall "v_ase-gui[mcp]"
```

v_ase uses the `AGPL-3.0-or-later` license. Preserve the license and source
offer when redistributing v_ase or operating a modified version for users over
a network.

Verify the active executable and import:

```bash
v_ase --version
python -c "from v_ase.visualize import view; print(callable(view))"
```

If the command is missing, run `python -m pip show v_ase-gui` and compare that
Python's environment with `which v_ase` on Unix or `where v_ase` on Windows.

## Entry Points

Open an empty workspace:

```bash
v_ase gui
```

This filename-free workspace starts in Edit so a cell and atoms can be created
from scratch. A filename starts in View unless `--interactive` is supplied.
When a human uses **Open File**, each structure load explicitly offers View or
Edit. With existing content, **Open in new tab** is the GUI default, independent
of file picker, native menu or drop entry. Replacement/append remain explicit;
the guarded semantic `load-structure` command still replaces its target and is
not changed by this GUI default. A new empty document opens directly because
there is no prior structure to append or preserve. A multi-file chooser offers
one new tab per file (e.g. **Open 15 tabs**) or every file's frames in one new
trajectory tab. Natural filename sorting spans unconfirmed OS event bursts;
manual ordering is preserved when later files arrive. The trajectory owns no
source save handle and starts unsaved, leaving prior documents untouched.

Open a structure or all trajectory frames:

```bash
v_ase gui STRUCTURE
```

Terminal-oriented API session for an automation agent to launch itself:

```bash
v_ase gui STRUCTURE --cli
```

Interactive atom editing:

```bash
v_ase gui STRUCTURE --interactive
```

Interactive atom editing controlled through the same live agent bridge:

```bash
v_ase gui STRUCTURE --interactive --cli
```

Use this combined form for structural agent workflows such as batch atom
insertion. The human and agent still share one document; `--interactive`
chooses Edit mode and `--cli` exposes the structured transport.

Useful options:

| Option | Meaning |
| --- | --- |
| `--index :` | Read all frames |
| `--index -1` | Read the last frame |
| `--format FORMAT` | Force a reader for an ambiguous filename |
| `--volumetric-precision fp32|fp64` | Choose scalar-grid import precision; FP64 uses twice the grid memory |
| `--no-browser` | Print the URL without launching a browser |
| `--no-block` | Keep the server alive until interrupted |
| `--stream-frames` | Load trajectory coordinates frame by frame |
| `--remote-python ABSOLUTE_PATH` | For `HOST:/path` input, launch through that exact remote Python instead of remote `PATH` discovery |
| `--show-bonds` / `--hide-bonds` | Override startup bond visibility |
| `--hide-cell` / `--hide-axes` | Hide viewport guides at startup |

`--cli` is not an embedded AI model. It implies a nonblocking, no-browser
session and prints one JSON handshake as the first stdout line. Later stdout
lines are compact revisioned NDJSON events from the live GUI. Keep the process
alive until work is complete.

From an agent shell, launch `v_ase gui ... --cli` as a persistent process.
When the command runner yields output or returns a session/process handle,
parse the first stdout line and move on immediately; never wait for this
server command to finish before calling `v_ase api`. Retain the handle to poll
later NDJSON events and stop it at the end. Use the runner's native
long-running-process mechanism rather than a platform-specific shell trick
when one is available.

After final `describe`, render, and export verification, terminate the
persistent CLI process while the human GUI is still open, then close the GUI.
Closing the GUI first may stop its local server and make the still-running CLI
event poller print a reconnect notice.

`--cli` does not consume natural language or structured commands from stdin.
The first stdout line is the startup handshake, later stdout lines are
`v_ase.collaboration.v1` events, and status goes to stderr. After parsing the
handshake, an external agent opens `human_url` and sends structured HTTP JSON
through the handshake's `command_url`:

```bash
v_ase api "$COMMAND_URL" schema
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" schema --operation-schema compose-view
v_ase api "$COMMAND_URL" schema --params '{"query":"scene-snapshot"}'
v_ase api "$COMMAND_URL" query --params '{"name":"scene-snapshot"}'
v_ase api "$COMMAND_URL" apply --params-file command.json
v_ase api "$COMMAND_URL" render --params-file render.json --save preview.png
```

Bare schema/state calls use compact progressive disclosure. Use
`describe --profile structure --include-positions`, `appearance`, `bonding`,
`render`, or `analysis` only when needed. `apply` returns summary plus exact
changed paths unless `--response-profile` requests another profile.
Use `--save` for render/export data URLs. It refuses to replace an existing
file unless `--force` is explicitly passed. Without `--save`, the CLI omits
the Base64 payload and returns compact metadata by default; use
`--print-data-url` only when a caller explicitly needs the raw URL. The user may speak natural
language to the external agent and refine the same GUI; v_ase itself receives
file/CLI arguments and semantic API objects only.

Python API:

```python
from v_ase.visualize import view

editor = view(atoms_or_frames, block=False)
print(editor.url)
```

For a scalar-field path, choose import precision explicitly when double
precision is scientifically required:

```python
editor = view(
    "CHGCAR",
    volumetric_precision="fp64",
    block=False,
)
```

In Jupyter Notebook or JupyterLab, use `view(atoms_or_frames)` as the cell's
final expression. It detects the active kernel and renders one view-only
interactive model below the cell without launching an external browser. When
retaining the handle, call `display(editor)` explicitly.

Switch the process-local display target without restarting the kernel:

```python
%v_ase inline
view(atoms_or_frames)

%v_ase browser
editor = view(atoms_or_frames, block=False)

%v_ase auto
```

The magic is registered when `v_ase` or `v_ase.visualize` is imported. Use
`%v_ase auto` restores automatic active-kernel detection: notebook kernels
display inline and ordinary Python opens the external browser. Use
`%load_ext v_ase.notebook` to register the magic explicitly. Per-call
`notebook=True` / `"inline"` or `notebook=False` / `"browser"` overrides the
current magic preference.

## Input Formats

ASE-readable structures and trajectories are supported. Common inputs include:

- POSCAR, CONTCAR, and arbitrary filenames forced with `--format POSCAR`;
- XDATCAR and `vasprun.xml`;
- XYZ and extended XYZ;
- ASE `.traj`;
- LAMMPS dump/`lammpstrj` and LAMMPS data;
- CIF and other formats registered by ASE;
- self-contained `.vase` projects.

CLI paths and **Open File > Auto detect** share one filename resolver. Standard
VASP basenames accept `.`, `_`, or `-` calculation suffixes: for example,
`POSCAR_1`, `CONTCAR-final`, and `XDATCAR_2` select the same readers in both
entry points. This rule also covers browser Replace, Add to trajectory, and
Open in new tab. An explicit `--format` or GUI Reader always takes precedence.

Volumetric inputs may be opened directly or loaded into an existing document:

- VASP `CHGCAR`/`CHG`, `LOCPOT`, `PARCHG`, and `ELFCAR`, including
  calculation suffixes separated by `.`, `_`, or `-`;
- Gaussian Cube;
- XSF `DATAGRID_3D` blocks;
- Quantum ESPRESSO scalar data exported by `pp.x` as Cube or XSF.

Use `--format` when the filename does not identify the reader:

```bash
v_ase gui ABCD --format vasprun.xml
v_ase gui INPUT --format lammps-data
v_ase gui GRID --format CHGCAR
v_ase gui charge.dat --format qe-cube
```

For a LAMMPS dump, set `--lammps-units real` (or the actual simulation style)
when there is no usable `ITEM: UNITS` declaration. The CLI value overrides the
header. In Python the equivalent is `lammps_units="real"`. Report file-native
or reduced values with their corresponding units.

For semantic `load-volumetric`, relative paths are resolved inside the
directory where `v_ase gui` was launched. This keeps an agent inside the same
local or remote working directory as the DFT calculation.

The semantic state keeps visual labels separate from ASE chemical symbols.
Custom labels such as `O_bridge` remain labels while the backend element can
remain `O`.

For VASP 5/6 POSCAR and CONTCAR inputs, repeated entries in the explicit
species header are retained as ordered visual identities. `Cu O O` with counts
`160 15 1` is described as labels `Cu`, `O_1`, and `O_2` in exact file/index
order, while both oxygen blocks keep chemical symbol `O`. Preserve these
labels unless the user explicitly asks to merge them: they may represent
different POTCARs, magnetic groups, or a core-hole target.

## Output And Lifecycle

The human GUI uses the operating-system save picker before expensive encoding.
The semantic API returns binary exports as data URLs with filename, MIME type,
and byte count. `v_ase api ... --save OUTPUT` decodes them directly.

Main outputs:

- structure: POSCAR or ASE pickle;
- image: PNG by default, or JPEG, PDF, and lossless WebP;
- trajectory movie: MOV/H.264, AVI/MPEG-4 or animated GIF;
- editable scene: Blender Python, Rhino 3DM, or OBJ bundle;
- shareable view or save file: one offline HTML document with an optimized
  Quick Look poster and optional embedded `.vase` recovery;
- complete session: `.vase`;
- reusable appearance: visual settings JSON.
- analysis table: total and pairwise RDF as CSV.

Use `.vase` as the canonical editable project. Use HTML when the recipient
should inspect the saved 3D scene and trajectory in a browser without
installing v_ase. HTML always includes the renderer and browser scene data.
Set **Embed editable .vase project** when lossless recovery is required; this
adds a Base64 copy of the archive and allows `v_ase gui FILE.html`. Disable it
for a smaller view-only file. On macOS, Finder/Quick Look displays the embedded
optimized poster without running the browser renderer or requiring v_ase.

The terminal remains occupied while the browser document is active unless
`--no-block` or `--cli` is used. Close the document or stop the process after
the export has been verified.

## Local, WSL, And Remote Use

Loopback ports are selected automatically when `--port` is omitted.

In WSL or a headless environment, `gio` may report `Operation not supported`.
The server is still valid. v_ase always prints the complete
`http://127.0.0.1:...` URL before waiting, including when a WSL browser command
reports success but no tab appears. Ctrl+click it or paste it into the local
browser; keep the terminal process running.

Use `HOST:/absolute/server/path/FILE` to keep parsing and trajectory storage on
an SSH host. For example, with a host configured as `physics`:

```bash
v_ase gui physics:/absolute/server/path/trajectory.extxyz
```

No explicit port is needed. The local launcher starts the remote backend and
the local forward on one SSH connection, which pins both ends to the same login
node even when a cluster alias is load balanced. The source file itself is
never downloaded.

The remote process owns source-file I/O, ASE parsing, trajectory caching,
volumetric sampling/isosurface generation, and backend calculations. The local
browser owns UI interaction and WebGL rendering. Only requested frame or
derived rendering payloads cross the encrypted tunnel. v_ase must therefore be
installed remotely so that the Python backend and ASE dependencies execute
next to the data.

Current View-mode XDATCAR files are indexed by coordinate byte offset and
native ASE `.traj` files use their random-access container. Startup reads only
the first selected frame; later frames are parsed remotely on demand. Do not
download a remote trajectory as a performance workaround. An uncommon
XDATCAR header that the fast path cannot prove safe is sent to ASE's compatible
reader automatically. Edit mode may materialize the trajectory because
physical topology operations require editable ASE frame objects.

If the remote `v_ase` entry point is not available to a non-interactive SSH
shell, select its Python executable directly for one launch:

```bash
v_ase gui physics:/absolute/server/path/trajectory.extxyz \
  --remote-python /home/user/miniconda3/envs/vase/bin/python
```

For a stable host environment, persist the same exact executable locally:

```bash
v_ase remote configure physics \
  --python /home/user/miniconda3/envs/vase/bin/python
v_ase remote show physics
v_ase gui physics:/absolute/server/path/trajectory.extxyz
```

Precedence is transient `--remote-python`, saved exact-host mapping, then the
remote `PATH` entry point. Remove a mapping with `v_ase remote remove physics`.
These commands never source `.bashrc`, activate Conda, copy the remote source,
or store SSH credentials. Configure the exact `USER@HOST`/alias string used to
the left of `:`; differently written hosts are intentionally separate.

The launcher reads remote `v_ase gui --help` and passes only supported options.
Treat an upgrade warning as a request to update before opening large
trajectories or using a newly added backend feature:

```bash
ssh physics 'python -m pip install --upgrade v_ase-gui'
```

`ERR_CONNECTION_RESET` immediately after remote startup indicates a local
launcher older than 0.2.17 on a load-balanced cluster. Upgrade the local
installation; do not copy the source file locally as a workaround.

An explicit feature that cannot be preserved is never silently removed. For
example, requesting FP64 volumetric data from a remote CLI without
`--volumetric-precision` stops with an upgrade instruction.

Manual tunnel fallback:

```bash
ssh -L 8765:127.0.0.1:REMOTE_PORT physics
```

Then open the forwarded local URL. Do not expose the Uvicorn listener directly
to an untrusted network.

## Runtime Constraints

- Local coding agents, Claude Code, ChatGPT desktop agents, Gemini-based agents, agentic
  IDEs, and other local models can control the same live browser API when they
  have local shell and browser access. Follow `agent-setup.md`; do not assume a
  vendor-specific skill directory when one is not documented.
- A hosted chat environment without shell or browser access can read this skill
  but cannot operate v_ase directly.
- A sandbox without package installation must already contain v_ase and its
  dependencies.
- Video export requires browser canvas capture. The desktop app includes a
  video encoder. A standalone Python installation can use a system encoder.
- 3DM export uses the optional `rhino3dm` dependency (8.x or 9.x).
- Volumetric input is bounded by `V_ASE_MAX_VOLUMETRIC_POINTS`. Keep the
  default safety limit unless the machine has enough memory for the complete
  grid and extracted surface. The backend keeps the scalar grid and sends only
  an aligned binary mesh to the browser; identical mesh requests use a bounded
  cache.
- Very large trajectories should use `--stream-frames`; do not preload every
  coordinate into an agent context.
- Per-atom colorscale catalogs include finite numeric LAMMPS atom columns.
  Full-trajectory range fitting uses one bounded scalar cache when eligible
  and otherwise computes extrema in the backend.

## Compatibility connection sequence

### Start the CLI bridge

Install the matching Python source channel described under Installation above:

```bash
python -m pip install "v_ase-gui[mcp] @ git+https://github.com/lgyEthan/v_ase.git@main"
```

Start the terminal-oriented API session yourself:

```bash
v_ase gui --cli
v_ase gui STRUCTURE --cli
v_ase gui STRUCTURE --interactive --cli
```

The filename-free form opens a scratch document directly in Edit. Use the combined file form for physical atom edits while retaining the structured CLI/API bridge and the same human GUI.

This is a persistent server/event-stream process, not a finite command. Start
it with the agent runtime's long-running process facility. As soon as the
runner yields the first output or a process/session handle, read the first
stdout line and continue with separate `v_ase api` commands; do **not** wait
for `v_ase gui ... --cli` to exit. Keep its handle so stdout events can be
polled and terminate it only after verification and handoff are complete.

The user gives natural-language instructions to the external agent, not to
v_ase. `--cli` does not contain an LLM, parse natural language, or accept
commands from stdin. It launches the normal local v_ase application without
opening a browser and exposes a structured loopback API.

Read the first stdout line as JSON. It identifies `human_url`, `command_url`,
schema/skill/state/event URLs, supported methods, protocol, scope, and installed
skill path. It also states `accepts_natural_language:false` and
`stdin_commands:false`. Keep reading later stdout as revisioned NDJSON.

Open `human_url` in a browser and wait for the viewport to load. Then call the
live API from another terminal:

```bash
v_ase api "$COMMAND_URL" ready
v_ase api "$COMMAND_URL" schema
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" schema --operation-schema OPERATION_NAME
```

No API key or external service is required. The loopback URL contains a session
identifier; do not publish it while a private structure is open.
The `v_ase api` command accepts structured JSON only. It is not an LLM and does
not accept natural-language instructions.

The shared document has three required bidirectional links:

```text
user <-> external agent       natural-language request and feedback
external agent <-> v_ase CLI structured operations, exact state, revisions
user <-> v_ase GUI           live inspection and direct visual refinement
```

Treat all three links as a required feedback cycle, not a one-way handoff.
Every Agent command must become visible in `human_url`. Every later human GUI
edit must be consumed as a revision event, followed by a fresh `describe`
before the Agent sends another mutation.

The bare CLI `schema` and `describe` calls are deliberately compact. Repeat
`--operation-schema` for related operations, and request one state profile with
`--profile structure|appearance|bonding|render|analysis` only when needed.
Use `--include-positions` only for coordinate-dependent work. Do not repeatedly
load the complete schema, capabilities payload, or `full` state. Rendered pixels
remain the final authority for visual-quality checks.

Desktop windows close independently. Windows Alt+F4 closes its active window;
explicit Quit checks every open window before stopping the shared backend.
Dragging a desktop document title bar aligns nearby v_ase window edges on
the same display. Keep dragging to release the snap.

Desktop structure extensions are Open With candidates (Mac Alternate rank for recommended secondary handlers,
Windows OpenWithProgids). Only `.vase` is a native default type; existing user
choices take precedence. Document icons are paper-shaped castle marks, separate
from the application castle. The first file in an empty document has no
replacement/append prompt. Extensionless POSCAR/CONTCAR remain available via Open.

Saved `.vase` projects open immediately using their stored Edit/View mode and
presentation, in a new internal tab if needed. Generic JSON/XML/HTML/MD/log
extensions are not OS document associations; import compatible content with
File → Open instead. Desktop Command/Ctrl+W closes the active document. The
last document leaves an empty tab. Press Command/Ctrl+W again to close its
window. Unsaved documents offer Save, Discard or Cancel. Browser and notebook
workspaces keep their internal empty tab.


### Multiple files in the GUI

File → Open, OS open events and dropped groups share one window-owned queue.
Separate tabs is the default; each project restores its own saved mode and
runtime file handle. One trajectory imports every frame as structures into a
new unsaved document without source handles or inherited project appearance.
The visible order starts with natural filename sorting and can be rearranged.
Scalar fields are rejected from trajectory groups; use separate tabs.
Imports stage in fresh sessions. Failure/cancellation removes the entire staged
group and never replaces an existing tab. Cancellation finishes any in-flight
upload before cleanup. Unconfirmed group dialogs absorb late OS file events.
A .vase opened by itself still needs no import dialog.
This is a GUI workflow; semantic load-file/append-file contracts are unchanged.

Internal desktop tabs use Command+Option+Left/Right (Mac) or Ctrl+Alt+Left/Right
(Windows); Command/Ctrl+1–8 selects a positional tab and 9 the last. These are
distinct from Alt/Option-only frame stepping. Browser reservation can limit
internal tab chords. GUI deletion in Edit asks current/all frame scope;
semantic `delete-selection` defaults to current and must explicitly use
`frameScope:"all"` for identical-index deletion across every frame. Missing
indices in shorter frames are skipped, even when elements change. Undo restores
the whole chosen scope, including labels, arrays and constraints.
