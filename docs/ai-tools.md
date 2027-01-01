# MCP and native function tools

For ChatGPT web/app, use the [personal local tunnel setup](chatgpt-local.md).
ChatGPT cannot call your computer's loopback address directly.

v_ase provides typed tools for the shared human GUI. The tools use the
same scientific operations and revision stream as the CLI and JavaScript
interface. v_ase does not run a model or require a model API key.

```{contents} On this page
:local:
:depth: 1
```

## Install and connect an MCP client

Install v_ase and its MCP adapter in a Python environment:

```bash
python -m pip install "v_ase-gui[mcp]"
```

If you already use the desktop app, connect through its bundled Python. [Matching runtime and Skill instructions](agent-setup.md).

Add this stdio server to your MCP host's configuration. Use the absolute path
to `v_ase` if the host does not inherit your terminal's environment:

```json
{
  "mcpServers": {
    "v_ase": {
      "command": "v_ase",
      "args": ["mcp", "--discovery", "all"]
    }
  }
}
```

The MCP process starts an empty editable GUI and opens its page behind your windows when the AI first uses it. Its stderr reports the human URL;
stdout contains only MCP messages. Keep the MCP connection open while using its
GUI. Stopping an owned MCP server stops that GUI process; exported files remain.
Add `--file STRUCTURE` to open a file, and `--interactive` to open it in Edit.
Use `--no-browser` when a browser is opened separately by the agent or user.

An existing GUI can instead be shared with the MCP host:

```bash
v_ase gui STRUCTURE --cli
v_ase mcp --connect COMMAND_URL --discovery all
```

Replace `COMMAND_URL` with the first process's JSON handshake value, and open
its `human_url`. The first process stays running. Closing the connected MCP
adapter does not close the existing GUI. Workspace-only actions are advertised
only for workspace connections; a document endpoint controls that document.
The GUI and adapter must have the
same tool contract; a mismatch is rejected before an edit.

### Files an agent can read

An agent connected to the desktop app reads files only from the folder you
choose. Pick it with **Help → Choose AI files folder…** before you connect. The
choice stays after a restart, and **Stop sharing AI folder** takes it back. Give
the agent paths relative to that folder.

Use the command and arguments under `typed_tools.mcp` in the
[connection handshake](ai-cli.md) as they are, including the Python path.

Exports return the path they were written to. If the default folder is not
writable, v_ase uses `~/v_ase-artifacts`. Set `--artifact-dir PATH` to insist on
one folder.

## Keep working in another app

The AI needs neither your keyboard and mouse nor the front of your screen. It works
through the document, also while the v_ase window is minimized or covered, and it
clicks and types only inside the v_ase page.

- Windows that a command opens, such as the tutorial, stay below the app you use.
  When v_ase is minimized, they open minimized.
- Full screen waits until you come back to v_ase.
- An MCP server that opens its own page in your browser does so in the background, when
  the AI first uses it.

## Discover only the tools needed

`v_ase mcp` registers all callable tools by default. Use the host's deferred
schema loading, bounded `vase_search_tools` results (four by default, at most
eight), and `vase_tool_schema` for at most four exact definitions. Registering
the catalog does not require printing its complete schemas into model context.

`--discovery progressive` remains available for clients verified to rebuild
callable bindings after a list-change notification during the same turn. In an
observed code-host integration, a server notification alone did not create the
new `configure_bonds` function binding. Use the default `all` mode unless the
client has been verified to handle late tool registration. Search
results and server initialization alone are insufficient proof of this capability.

For example, search for `configure_bonds`, read its schema, then call
`vase_configure_bonds` with `index_pairs` or label `pairs`. Neither a shell
command nor an operation-name JSON wrapper is needed. Tool inputs use
`snake_case`; GUI state and the compatibility HTTP/JavaScript API retain their
existing `camelCase` field names. User-defined atom labels and map keys are
preserved exactly.

[Tools by feature](ai-tools-reference.md) maps scientific workflows to the
catalog. A missing tool is not permission to call a hidden browser function.

## Read, edit, verify

Load the canonical Skill once at the start of a Skill-based agent workflow.
Installing the MCP server makes its guide tools available; it does not by itself
put the Skill in the agent's context. Use the client's installed Skill or
`vase_read_guide(topic="skill", max_characters=12000)`, following `nextOffset`
if needed. Read additional references only for the task's relevant feature.

For figures, start with `vase_scene_snapshot()` and use `vase_style_scene` for
small toggles or `vase_apply_scene` for related changes. See the
[scene transaction guide](ai-scene.md) for readiness, rollback, effective styles
and bounded geometry. For physical work use focused structure state.

Legacy `vase_describe(profile="summary")` includes `documentId`
and `collaboration.revision`. Pass these as `expected_document_id` and
`expected_revision` to editing tools. Use `structure`, `appearance`, `bonding`,
`render`, or `analysis` for a focused follow-up. Coordinates and property arrays
are opt-in.

Each edit returns `mutation.changedPaths`, the resulting revision, and a state
fingerprint. GUI edits and agent edits appear in the same document. Consume
`vase_events(after=CURSOR, timeout=0)` between decisions. When the event buffer
reports a gap, read current state instead of replaying guessed edits.

Keep one browser connection per document/workspace. Duplicate windows are
rejected before semantic dispatch so one edit cannot run twice.

A tab switch is rejected even if the new tab happens to have the same revision
number. Concurrent agent edits are serialized in the GUI before revision
validation. After a conflict, describe again, review the human's change, and
re-plan. Never remove a revision guard to force an ordinary edit through.

Stopping playback or optimization is an interruption: these controls require
the document ID but allow the revision to be omitted because the running
process keeps advancing it. The same holds for `vase_exit_relaxation_mode`; with
`keep=false` after the last step it checks a given revision, so that later work of the
person is not taken back. Use `vase_pause_playback` before analyzing a movie.
This exception does not allow a stale coordinate or appearance edit.

An error names its outcome. `not_applied` means that nothing changed. `unknown` means
that the document changed before the error, or that a command may still be at work
after its time limit (`code` is `timeout`); describe the document before you repeat it.
Describing waits for the end of the running command. A command that still waited in
line at its time limit is given up, answers `not_applied` and never runs later.

Optional `request_id` values allow an
identical mutation to replay its retained receipt. The live-document cache is
bounded to 128 entries / 8 MiB; reload, restart or eviction ends retention. A
different payload/revision gets a new ID. Inspect current state before new work
after an uncertain reply; a receipt may refer to an earlier human-edited revision.

## Reuse files and visual settings

`vase_files` lists paths relative to the GUI launch directory.
`vase_load_structure` replaces a tab from a structure or project. Pass its
`path` exactly as returned by `vase_files`, relative to the GUI launch
directory. Use the same path convention with `vase_append_structure` to add
frames or scalar grids.
`vase_load_settings` restores a saved visual-settings JSON file (up to 64 MiB)
without replacing atomic coordinates. Absolute and escaping paths are rejected.
`vase_export_settings` records the source document and scientific identity.
Loading that snapshot into the same unchanged document restores its full visual
state. Another document applies the portable preset and keeps its own indexed
styles, manual bonds and field layers. For an older snapshot without origin
metadata, set `same_document=true` only after checking the original structure
and atom order.

## Render and export resources

`vase_render(width=1600, height=1250)` and every `vase_export_*` tool save a
unique file under `v_ase-artifacts` by default. Choose an output directory with
`--artifact-dir PATH`. Existing files are never replaced.

Open the returned path to use the exported file. MCP clients can also read the
returned resource link for artifacts created by the active connection. To
preview an exported image inside the client, call `vase_inspect_image(uri=...)`.
Publication mode removes selection highlighting from the export and preserves
the live selection.

## Use local Streamable HTTP

A host that uses HTTP can connect to a separate loopback MCP endpoint:

```bash
v_ase mcp --connect COMMAND_URL --transport streamable-http --port 8766
```

Connect the MCP host to `http://127.0.0.1:8766/mcp`. This server binds to loopback
and uses the SDK's Host/Origin checks. It is a local desktop interface, without
public deployment authentication. A cloud model service cannot reach the
computer's loopback address directly; use a local function runner or an
appropriately authenticated deployment integration. Do not change the GUI's
binding to expose private structures to the internet.

## Use native function calling

The native adapter needs the normal v_ase installation and no MCP or model SDK:

```python
from v_ase.ai_tools import FunctionTools

with FunctionTools(command_url, artifact_dir="figures") as vase:
    # Supply only these definitions to your model's function-calling API.
    tools = vase.function_tools(["vase_describe", "vase_configure_bonds", "vase_render"])

    # A provider returns the tool name and JSON arguments as structured fields.
    result = vase.call_function(tool_call.name, tool_call.arguments)
```

`function_tools()` returns Responses-style function definitions with
`strict=True`. Your application runs the model loop and returns `result` as the
corresponding function output. v_ase never handles the model's credentials.
Other providers can reuse `definitions()` and `call(name, arguments)`.

The native adapter also provides `initial_definitions()` for explicit host-managed
loading and `deferred_function_tools()` for core functions plus small feature
namespaces. For a Responses host supporting hosted search:

```python
tools = vase.deferred_function_tools() + [{"type": "tool_search"}]
```

The host supplies tool search and loads returned definitions before further calls.
Each namespace contains at most eight deferred functions and a short feature
description. A native image
inspection result with `delivery="image"` requires the host to embed validated
artifact bytes as image input; do not serialize them as text.

Strict providers require every declared field. An optional non-null parameter
uses `null` to mean omission. An optional nullable field uses `null` to omit it,
or `{"value": null}` to explicitly clear it. Dynamic label/index maps use
arrays of `{"key": ..., "value": ...}` entries, with unique keys. The dispatcher
restores the canonical dictionary and validates all original conditions before
execution. This preserves the distinction between no change and an explicit
scientific null.

Use `function_tools(strict=False)` with `call_function(..., strict=False)` for
providers that accept the complete JSON Schema directly. Both modes perform
local validation. Unknown fields, wrong vector lengths, non-finite numbers,
missing parameters and invalid cross-field combinations fail before dispatch.

## Trajectory analysis and interpolation

Pause playback and inspect the current document before choosing indices.
Use `response_profile="analysis"` for RDF data and check the returned units.

| Tool | Range and interpretation |
| --- | --- |
| `vase_calculate_rdf` and `vase_export_rdf_csv` | Set `convention`, `include_coordination`, `group_by` and `frames`. With `frames="range"`, `start` and `end` are one-based and inclusive. Set `stride` explicitly. Compare valid counts for each partial and CN. An empty export request preserves the current range, group and pair mode, including total-only `none`. |
| `vase_calculate_msd` | Reads the stored trajectory. `frame` selects the cohort from a zero-based frame. Fit bounds are one-based lag points with zero lag at 1. Omit both for the curve alone. |
| `vase_calculate_crystallinity` | Pass up to 32 zero-based frame indices, or 16 with `detail=true`. Compare revisions across batches. The default is averaged degree 6 with 12 nearest neighbors including ties. |
| `vase_interpolate_frames` | In Edit mode supply current `expected_document_id` and `expected_revision`. Use inclusive zero-based `start_frame` and `end_frame`. `images` counts both endpoints for each adjacent pair. Check atom correspondence and choose `mic` explicitly. |

Interpolation changes the trajectory. Undo restores the source frames. Keep
interpolated images out of transport analysis. Local order statistics do not
identify a phase without independent calibration.

## Scientific interpretation

Typed arguments prevent syntax and type mistakes; they do not establish a
physical model's validity. Check PBC, coordinate basis, units, constraints and
frame identity. Repulsion removes overlaps but does not establish equilibrium.
Commensurate matching is a bounded geometric search; a common cell is not an
energy minimum. RDF normalization and scalar-grid integration retain the
assumptions explained in their feature guides.

Rotation and physical scaling default to the arithmetic centroid of the
editable selection. To reproduce earlier mass-weighted scripts, explicitly
pass `pivot="com"` to either operation. The explicit `origin`,
`cell`, `active`, and Cartesian pivot choices remain available.

The design follows the official [MCP tool contract](https://modelcontextprotocol.io/specification/2025-11-25/server/tools),
[official Python SDK](https://py.sdk.modelcontextprotocol.io/), and
[OpenAI function-calling contract](https://developers.openai.com/api/docs/guides/function-calling).

## MCP tutorial practice

Use `vase_app_state` to find lesson IDs. Start a lesson with `vase_start_tutorial`
using the main document ID and revision. Read `vase_ui_snapshot(screen="tutorial")`
and click Start with `vase_ui_act`. For the exercise, call `vase_describe(practice=true)`.
Pass `practice=true` to each document tool and use the practice ID and revision
for edits. Refresh them after Next, a tab change or a conflict. Omitting the flag
targets the main document. For controls use `screen="tutorial-editor"` with the
main document guards. For a dialog save, give `save_path` relative to the shared
folder. Existing files require explicit overwrite permission. Check `savedTo` or
the returned artifact. For image, project and RDF saving, check `step.output`. A dialog review alone leaves the MCP task open.
Use `vase_render` and `vase_export_project` for actual files.
For a planar average, wait for the plot and hover over `#density-graph-plot`
on the editor screen. Check the tutorial step after the graph has loaded.

`vase_measure(atoms=[1,2,3,4,5])` returns four distances, three angles and two
torsions. Use `vase_set_selection` with `intent="measure"` inside `selection` to
show an ordered path of 2–32 visible points. For a LAMMPS dump, preview the known
unit style and relative `data_path` with `vase_lammps_settings`, then apply the
same choices with `vase_configure_lammps` before computing partial RDFs.

The [HTTP and JavaScript interface](ai-cli.md) has operations for the same work.
Use `start-tutorial`, `open-panel`, `set-language` and `set-full-screen` for the
interface. `save-document` binds a file. `duplicate-frame` and `delete-frames`
edit a trajectory in Edit mode. `seek-relaxation-frame` selects a stored step.
Use `add-structure-overlay`, `change-structure-overlay`, `calculate-overlay-rdf`
and `remove-structure-overlay` with IDs from `vase_structure_overlays`.
`configure-lammps` applies settings across the trajectory.
