---
name: visualizing-atomic-structures-with-v-ase
description: Inspect, edit, analyze and render atomic structures, trajectories and scalar fields in the shared v_ase GUI through MCP tools. Use for ASE-compatible scientific visualization and human-editable atomistic figures.
---

# Atomic structures with v_ase

Preserve LAMMPS IDs and types. Check all shared ID mappings and supply wrapped image flags as a complete ix, iy, iz triple. See references/trajectories.md for tilted cells and references/volumetric.md for mesh orientation. Verify units. MSD uses laboratory-frame displacements including drift. Prefer explicit unwrapped paths, then complete image flags, then MIC if requested. Exclude geometrically matched or interpolated paths from transport analysis. Record the saved interval, fit range, time origins and limitations. Fit diffusivity only on request. Verify CIF occupancy before analysis and preserve constraints in the project if Direct-coordinate masks cannot encode them. Report the surface normal and vacuum threshold in eV/Å and use the same calculation for both the Fermi energy and vacuum potential.
For guest repeats and cell matching, see `references/structures.md`. Scene offsets only affect display. Check the matched coordinates, signed strain, layer gap and nearest periodic contact before applying.
Check `relaxation.status`, `message` and `warning` after ordinary or rigid relaxation. Only `converged` means convergence. Stored single points use overlap removal only. See `references/native-tools.md` for UTF-8, desktop folders and export paths.
Use the live document's structured state. MCP, the CLI and native adapters share one backend.
This Skill describes v_ase 0.6.9. Use the Skill bundled with the installed runtime or the matching release tag. Register MCP separately.
See `references/agent-setup.md` for the optional `npx skills` installer. Keep personal client configuration outside shared projects and release artifacts.
To attach to a desktop document, use Help → Copy agent connection URL and the normal CLI/HTTP contract. Keep the app open and preserve the user's Python environment.
On either Mac DMG, double-click **Install v_ase** for offline Cycles and a checked launch option. See `references/cli-and-environments.md` for /Applications/v_ase.app, removal, file associations and signing status.
Users choose the default app for `.vase` and `.vasp`. Check Windows signing separately from Apple notarization.
Teach pointer previews first. The selection centroid is the default pivot. Exact inputs are optional.
Section plots keep equal physical scales on both axes during zoom and resize.
For side-by-side structures use the GUI's Overlays → Add as Overlay.
See `references/structures.md` for frame scope and host/guest matching.

Angles are in degrees. Atom and frame indices are zero-based in the API.
Report independent trajectory counts separately from frame counts. Treat WebGL context loss or an undersized drawing buffer as a failed capture.
Check zero-sample RDF counts and identify the CN center after a label change. An empty CSV export request retains total-only mode. Two one-based ranges mirror the GUI. RDF uses inclusive saved-frame numbers and an MSD fit uses inclusive lag points with lag zero at point 1. See `references/rdf.md`, `references/trajectories.md` and `references/crystallinity.md`.
Pause playback before analysis. Use float64 trajectory coordinates for quantitative work. Use `vase_calculate_msd` and `vase_calculate_crystallinity` for reads. The `interpolate-frames` operation changes the source timeline and requires Edit mode and current guards.
Check structure length units before interpreting coordinates and displacements, particularly for LAMMPS data in file-native or reduced units.
Colorscale `scope:"selected"` captures saved index targets, even when `indices` is
omitted; it never follows later GUI selection changes. Targets survive shorter
frames and element changes by index, resuming when absent indices return. The GUI
also captures label members as indices; `atomColorScaleTargetLabel` is only a UI
annotation, not a dynamic label selector or a physical constraint. Video exports accept
MOV/AVI/GIF, inclusive zero-based `startFrame`/`endFrame`, and GIF `loop`.
The render-area guide stays on the editable canvas; picking uses the editing
camera. World lock (`followViewport:false`) is the default. The optional
**Lock camera to viewport** toggle (`true`) applies editing-view deltas without
recapturing the composition. The viewport and Renderer camera icons toggle the
same visibility as Objects: enabling fits the saved view beside the right panel;
disabling also releases viewport lock and clears camera selection. The saved
output pose/scale remain intact. **Align camera to current view**
deliberately replaces the output pose. Selected-camera G/R/S moves, rotates or
scales the composition; in Viewport lock its screen rectangle stays stationary.
Escape restores pose/scale. Camera Undo/Redo preserves physical magnification
across viewport sizes; transferring a document retains the render camera and
complete history. In world lock, orbiting immediately reveals the saved
render-plane outline without changing the composition. Both Viewport and Renderer expose 2D/3D;
materials and lighting controls are disabled in flat mode. Flat bonds are unlit,
with crisp side outlines and no false seam between color halves.
GUI A/B/C views use the actual unit-cell vectors with repeated-key reversal;
X/Y/Z remains Cartesian. GUI cell views project global Z for screen up (Y/X
fallback at a pole), rather than introducing roll from other cell vectors.
Orthographic drawing includes the visible canvas axis guides in its temporary
depth range; guide extents never alter saved camera optics or bypass atom
occlusion. Verify the actual canvas shaft in an oblique C view, not the gizmo.
Desktop tab navigation uses Command+Option+Left/Right on Mac, Ctrl+Alt+Left/Right
on Windows and Command/Ctrl+1–8 / 9 (last). Alt/Option alone still steps frames.
Build → Rigid translation exposes ordinary Cartesian/fractional movement first,
without relaxation. A rigid shift retains constraints but bypasses their
per-atom projection; use `move-selection` for constraint-enforced motion.
Background structure reads and appearance rebuilds preserve active physical
transform previews. Older reads cannot override newer edits or optimizer events.
Registry run completion survives late start
responses; a completed mode can be run again before explicit Finish or Cancel.
Optimizer and collaboration notifications retain their order within each
server, including when other local viewers open or close.
`translate-all` accepts `frameScope:"current"|"all"` (default
all); Edit `delete-selection` accepts the same field (default current). The GUI
asks deletion scope for trajectories. All-frame deletion uses identical base
indices even across element/count changes, skips absent indices and is one
complete undo action. Inspect structure identity before choosing all frames. Command/Ctrl+A selects all. For semantic camera control,
use the existing compose-view cell-direction contract, not synthetic key events.
Scene visibility is shared by viewport and rendering. With
`vase_style_scene(show_atoms=false)`, bonds, cell and constraint marks remain
available while the atom glyphs are hidden. `display.showConstraints`
controls scientific marks independently of `applyConstraints` enforcement; hidden
marks stay hidden in images/video. FixedLine length and thickness track live mapped
radii, including interpolated trajectory samples, without requiring a reload.
Near-zero marks shrink with the atom rather than leaving a floating line.
FixedPlane fills the local plane between
the atom and its outer ring, with a pale cyan face at 30% opacity and narrow,
opaque darker rims. Selection expands both ring radii by 0.18 atom radii, preserving face width
and thickness around the yellow outline. Actual depth and alpha blending
resolve overlaps. Publication restores the nonselected ring when selection is hidden. Face/rim/normal
position and size track `atomVisualRadius`, including interpolated property
radii; zero-radius atoms hide their marks. Selection/hover reveals a dashed
normal with X ends. All marks obey actual depth in 3D, flat 2D, and exports.
Faces follow atoms during `G`; there are no scene-sized sheets or foreground decals.
The first view accounts for the right panel,
but panel toggles never recenter user/saved views.
`.vase` opens without import/mode prompts, restoring saved Edit/View mode,
frame, cameras, appearance, selection and panel presentation in a new tab when
another document is open. Ordinary GUI File → Open and drops also default to a
new tab when a document contains work; replacement/append require an explicit
choice. In the desktop app, a zero-byte new-tab import reports the filename.
An unavailable selection asks the user to choose the file again. An empty tab
opens one file directly. Multi-file GUI opening offers separate tabs or one new
trajectory; the latter imports structures only, has no source save authority,
and starts unsaved. See the grouped-import safeguards in `references/cli-and-environments.md`.
**Replace structure only** keeps the active tab's presentation and project
destination when importing frames. Saved View labels restore to compatible
frames on project reopen, including when the document is opened in Edit mode.
For a `newDocument` readiness timeout in a controlled browser, use the
document-preserving GUI fallback in `references/collaboration.md`.
Desktop Command/Ctrl+W closes the active document. The last document leaves
an empty tab. Use Command/Ctrl+W from that tab to close its window. Unsaved
changes still open the save decision.
Right-click a timeline dot to copy a frame. In Edit mode use **Delete frames** or **Interpolate frames**.
The **Selected atoms** inspector scopes label and appearance changes to
compatible indices across all frames or to the current frame, with a
confirmation for the current-frame change. Use **Per-label appearance** for
renaming a label across the whole trajectory by name. When selecting labels,
read the selection count in the footer.
To align a physical cell and its atoms with the Cartesian axes, use
`to-new-cell` in Edit or **Build → Cell matrix**. The operation affects every
editable frame and can reflect a left-handed cell. Use the structure guide
for precision and geometry details.
For rotation/scaling, choose **Selection centroid** for the coordinate average or
**Center of mass** for the mass-weighted pivot. The semantic names are
`centroid` (default in both interfaces) and `com`. Pass `com` explicitly
when replaying an older mass-weighted script. Check committed coordinates after Enter.
Periodic Voronoi uses SciPy in double precision. For a quantitative surface
use mesh step 1 and disable both smoothing and smearing.
Atom rotation in the left toolbar requires **Edit structure** and selected
atoms. Its disabled hint explains the next step. To change the viewpoint, use
**Orbit camera** in either mode or the semantic `compose-view` operation.
In the human Renderer panel (Command/Ctrl+Shift+A), an **Output scale** edit
zooms the live view and updates the output in **Viewport** and **Physical
scale**. Camera and output options remain explicit in semantic calls.
With the camera selected, **S** plus **X/Y/Z** resizes the frame along the
projected world axis. **Fix ratio** is optional and starts off.
For floating graphs, resize with the lower-right grip to snap a right or
bottom edge to another graph. Energy and distribution limits apply as typed.

For a ChatGPT plugin, use its registered MCP connection. The person's computer
runs v_ase; cloud-side localhost is not that computer. Consult the setup guide
only for a missing connection, not before ordinary figure work.
A reachable tunnel alone does not establish GUI readiness. Keep a GUI browser
connected for scene operations; CLI/MCP-owned backends survive closing that tab.

## Start with the decision the task needs

- **Figure refinement:** `vase_scene_snapshot()` reads a compact summary of the
  actual render camera, framing, atom mode, bond visibility, selection and
  readiness. Do not request coordinates or every profile for a two-setting edit.
- **Identify a motif or exact bonds:** request `sections:["atoms","bonds"]`,
  filter `elements`, `labels` or `indices`, and use bounded pages. World positions
  include visual translation and periodic `cellOffset`; screen coordinates use
  the stated output dimensions. `intersectsFrustum` does not establish occlusion.
- **Physical edits or scientific analysis:** `vase_describe(profile="structure")`
  supplies physical identity, cell, PBC and constraints. Add arrays only when the
  requested calculation needs them. Use the appropriate short workflow below.
- **No loaded structure:** discover files and `load-structure`. Replacing a
  populated document requires user intent; a new workspace tab preserves it.

Use `vase_search_tools(query="specific feature", limit=4)` for an unknown
feature or exact tool name. Search results are short; use the exact returned
tool name. Call `vase_tool_schema(names=[...])` only if the host has not already
loaded the needed schema. Never print `ALL_TOOLS`, match namespace boilerplate,
load the full catalog or reread a long reference to find one parameter.

## Make the smallest sufficient change

Use the initially available `vase_style_scene` for common display toggles.
In flat 2D, use `flat_outline_width` in Å for the shared atom and ribbon
outline. Use the bond thickness when changing the overall ribbon width.
For related advanced visual/frame changes, use one `vase_apply_scene` transaction.
Its typed `patch` contains `display`, `frame`, `camera`, `render_area`, `quality`,
`selection`, `plane_selection` or `clear_selections`. Omitted fields survive.
Override maps merge by default, including existing fields within a pair style;
arrays explicitly replace their lists. `map_mode="replace"` replaces only maps
that were supplied. Physical coordinates, cells, species and stored arrays are
outside this transaction; use their dedicated tools for authorized physical work.

A flat figure with hidden bonds needs only `vase_style_scene`:

```json
{
  "expected_document_id": "DOCUMENT_ID_FROM_SNAPSHOT",
  "expected_revision": 12,
  "atom_display_mode": "2d",
  "show_bonds": false
}
```

`12` is illustrative: use the revision actually returned by the current document.
**Hiding bonds does not require resetting cutoffs, ranges or pair styles.**
Use `configure-bonds` to change a bonding policy or exact edge list, not to toggle
visibility. Pair and endpoint overrides can supersede a global style; inspect
renderer-resolved bond segments rather than forcing an inactive fallback value.
For an exact motif use `index_pairs` (raw API: exact `indexPairs`); this preserves
visual label identities. Do not invent visual labels to select one edge.

Inputs use snake_case. Responses and raw CLI/HTTP/JavaScript use camelCase.
User-defined labels, array IDs and map keys retain their spelling. Native tool names are
not raw operation names: mode and selection are top-level raw `apply` fields;
translation is `operation:{name:"move-selection",vector:[...]}`. Read the
focused apply schema when moving between native tools and CLI. Use
`documentId` plus scene `revision` (legacy describe: `collaboration.revision`)
for `expected_document_id` and `expected_revision`. Every ordinary edit needs
both guards. Readiness/stop tools document their exceptions for advancing frames.

The transaction returns `applied`, changed paths, readiness and the new revision.
Use those values directly. Read another focused snapshot only if a receipt is
truncated, a relevant result is absent, or a human event changed the document.
A failed transaction reports `rolled_back` or `unknown`; do not claim completion
from a successful transport response alone. The person may work in another app: all
tools work with v_ase minimized, so never ask for their keyboard, mouse or front window.

## Render the scene you inspected

Render with the requested dimensions and camera source. Omitted dimensions use
the current image profile. `options.selection_appearance="publication"` is the
default: atom selection outlines are suppressed and plane borders are neutral,
without clearing live selections. Set `include_plane_borders=false` to omit
plane borders, or `selection_appearance="interactive"` when selected appearance
is intentionally part of the image. Scientific constraint markings remain when `display.showConstraints` is enabled;
live selection outlines are independent of `showOverlays`. Constraint visibility is independent of physical enforcement.

`vase_select_volumetric_planes(plane_ids=[])` explicitly deselects planes.
Clearing atom selection alone does not clear plane selection. A scene patch with
`clear_selections=true` clears atoms, replicas, planes and light/render-area handles.
Selecting nonempty plane IDs follows GUI rules and clears atom selection and the
light handle. Do not request both atom and nonempty plane selections in one patch.
Do not add and delete dummy planes to affect their selection appearance.

The render waits for tracked frame/field/color/vector work. Inspect
`vase_scene_readiness` when it reports pending, stale or failed work; fix that
specific cause instead of guessing camera angles or changing unrelated styles.
Pause playback before an exact figure. Rendering does not start a calculator.

Multi-atom geometry is shown automatically only for an intentionally ordered
selection. A marquee, label, Select all, paste or default semantic selection is
bulk and reports a count without distance/angle/torsion. To request geometry
through the raw selection contract, provide 2–32 explicit ordered indices or
periodic references with `selection.intent="measure"`. For the native adapter,
pass the intent inside its `selection` argument, for example
`vase_set_selection(selection={indices:[0,1],intent:"measure"}, expected_document_id=..., expected_revision=...)`.
A single selected atom uses the footer beside Hover: current label, Cartesian
X/Y/Z, stored properties and forces; no floating note, element, mass or fractional
coordinate boilerplate. GUI selected appearance edits immediately create a label
(`Element_2`, then an unused suffix), unless a new label was explicitly committed.
The first split and gesture are one Undo action; an existing label requires a
merge confirmation and then inherits its settings. Per-label rows mirror the
resulting actual radius, color, opacity and material. Native explicit per-index
overrides remain supported; they do not implicitly use this GUI auto-label rule.
For human refinement, the desktop has horizontal document tabs across the top,
the v_ase logo, a Scene-only sidebar, one toolbar, a framed stage and a 320 px
inspector. Style / Build / Analyze / Render are labeled workspaces. Find tools
(Command+F / Ctrl+F) searches every route and command regardless of category;
the inspector title opens only the current category's tool list. Global search includes Water, Isosurfaces
and project/default settings. View only (lock) and Edit
structure (pencil) are exclusive access modes, separate from Camera navigation
and Display & guides. The desktop uses native menus without a duplicate in-app
ellipsis menu; browser/notebook hosts have one bounded opaque command menu.
Desktop File → Export POSCAR… / Export ASE Pickle… export real elements, never
display labels. Tutorial (browser ⋯ ▸ Tutorial) uses a separate `?tutorial=`
workspace with disposable samples. **×** collapses a step. Exit tutorial is on the progress bar. **Show me** demonstrates
a step. **Next** also skips it. Lesson 4 copies a C₆₀ frame to a tab. Use `vase_start_tutorial` and screen `tutorial`.
For practice use `vase_describe(practice=true)` and keep `practice=true` on document tools.
Use its own document and revision guards. Check actual artifacts after export.
See `references/native-tools.md`. The interface language
(Settings ▸ General: English by default, 한국어, or Follow system; the tutorial
has its own language choice) changes only visible text; semantic tools, ids,
schemas and saved files are unchanged, so never match UI labels to drive the
app. Settings (desktop Settings…, Ctrl+, / ⌘,; browser ⋯ ▸ Preferences ▸
Settings…) is a human dialog for language, theme and viewport defaults; agents
use set-interface-theme and set-personal-visual-default instead.
**Style → Visual presets** groups JSON export/import and **Apply to Open
Tab…**. The tab picker applies portable appearance to the chosen document.
Undo that change in the destination tab.
Documents and scene rows are presentation controls; native semantic tools remain
the primary agent interface. The direct/notebook workspace retains its original
app and file handles when additional documents are opened.
Categories sit above the inspector; access modes sit at stage left. Camera
popups use measured bounds beside a stationary axis gizmo. Grid rays avoid
far-clip precision loss; scientific guide settings still control exact output.

CIF is available explicitly and by filename inference. Unknown expanded H-M
names with supplied symmetry operations use that table; names without operations
still fail rather than becoming P1. `cif_site_label` retains original site labels;
O-H1 does not imply an added hydrogen. For polyhedra initial discovery,
`automatic=true` replaces rules with one mixed-ligand rule per center element.
Compare covalent, distance, exact, crystalnn and voronoi. Check CN, hull vertices and warnings. `bonded_only` is off by default and filters periodic sites
through bond definitions independently of drawn lines. Verify counts and hulls;
read the Polyhedra reference below for the criterion and limits.
Each tool has a name and purpose. Keyboard focus reveals toolbar tooltips;
pointer hover is delayed. Hints stay within the window without a second native
bubble.
Interface appearance and palettes belong to chrome. Use
`vase_set_interface_theme(theme="system", palette="graphite")`, or the semantic
`set-interface-theme` operation with required `theme` (system/light/dark) and
optional `palette` (graphite/slate/stone/moss). Graphite is the neutral default;
Moss retains the optional green palette. Both preferences persist locally and
update parent/child surfaces together. They never set the scientific viewport
background, camera, atoms, lighting or image output. Existing saved backgrounds
remain intact; use display/render controls to change them explicitly. Offline
HTML preserves the selected interface appearance independently of its image
background. Reduced-motion settings remove presentation travel.
Sliders keep exact number fields
and native step constraints. Compact dropdowns shorten long selected values
before their arrow; open the native list for complete option text. Expandable
titles wrap beside their disclosure arrow. Style includes Atoms, Bonds, Cell, Polyhedra and Display & guides. Both the
scene navigator and inspector occupy separate desktop areas. The canvas gains
real space when panels close, while coordinates, camera direction and pixels per
Å remain unchanged. The canvas Camera menu retains direction, rotation, grid and
lighting controls. Escape in the color list closes only that list and restores
its trigger. The Cell panel reads the loaded cell/PBC. Image exposes exact size,
framing preview, format, background and transparency. Open Render → Renderer
for shared lighting, quality and camera controls. Check the lower-left status
for the active compute device. GPU availability depends on the renderer.
The viewport checks the scene and graphics support before accepting GPU Path
Tracing. Read the warning if it keeps the previous renderer.
The image result offers Save a copy of the completed image. Analysis charts retain
quantity/unit titles in compact layouts; RDF uses distance in Å and g(r) or finite
pair probability. These presentation labels do not change calculations or CSV data.
Overlays starts expanded. Click an Energy or Distribution graph to open the
shared inspector. Use **Data series** for curve appearance and legend names,
and graph-wide typography, tick formatting and live **Axis limits**. A pure
label rename keeps calculated distribution values. HTML **Include graph**
captures the visible floating Distribution alongside Energy when enabled.
Reopen embedded project HTML to recover the Distribution with its plotted
bounds and legend visibility. The offline Plotly Distribution follows the
trajectory. **Reset saved view** restores the camera, plot bounds and legend
on the current frame. Save compresses the embedded viewer and curves while
retaining the Finder poster. Resave older HTML projects to update the Finder
thumbnail. Blender exports the visible Render Area camera or the
active viewport camera, with editable Sun and surface properties. Atom spheres
use Shade Smooth and the Blender scene contains no graph overlays.
The inspector, result drawer and bond-column separators accept arrow keys,
Shift for larger steps, Home/End and double-click reset. Keyboard steps commit
immediately. Escape, pointer cancellation or focus loss restores the starting
size only during a pointer/touch drag. After a committed key step, Escape keeps
the size. In an inspector field, one Escape returns keyboard focus to the
viewport with the panel open. In the idle viewport, Escape toggles the
inspector. These presentation
gestures are not coordinate edits. Dialogs isolate background controls, take
keyboard focus before the first entry frame and restore focus on close. Blocking
work also isolates keyboard, pointer and parent
document actions, including before a delayed progress surface appears. Each
operation owns its progress and cleanup; overlapping tasks keep the workspace
isolated until all finish. See [human refinement](references/collaboration.md#human-interface-refinement).
Appearance labels use expandable groups for element/radius/opacity/material;
multiple groups may remain expanded across refreshes. Summary selection and
visibility do not expand the group. Appearance selection/visibility checkboxes retain form focus, including `.click()`
activation. Delete/Backspace there do not edit scientific atoms. A background
appearance refresh preserves an unfinished label and caret only while its atom
binding and stored value are unchanged; Enter commits it. Authoritative edits
or membership changes replace obsolete drafts. Read semantic state for committed
labels; a visible unfinished draft is not an authoritative structure edit.
The viewport icon toolbar groups
selection/measurement, selected-object transforms, orbit and creation. The
toolbar becomes a horizontal strip below the structure in narrow windows;
Fit view stays above. Scroll overflowing tools to reach either end. Expanded
camera rotation controls stay inside the viewport; closed controls remain inert.
Command search supports Up/Down from its query through visible results, Home/End,
Enter to open and Escape to return to its opener. The inactive Add atoms form
uses the inspector's heading; an active insertion session retains its badge
and exit controls. The Orbit
tool uses primary-button drag to rotate and Shift-drag to pan, without requiring
an atom selection. Transform
buttons require an editable selection, then drag to apply; switching tools or
Cancel/Escape cancels a provisional transform. Keyboard G/R/S is still modal. During R/S, use **Pivot** in the viewport
controls if the inspector is collapsed. For semantic commensurate rotation, `axis` is the
string `"Z"` (the default), not a three-number vector; explicit indices also
select the guest layer so subsequent styling preserves its preview.
Search and the document-menu launcher above the canvas expose File/Edit/View/Preferences/Help/Reset.
Bonds defaults to editable pair specifications; reset restores suggested cutoffs.
The Scene Bonds count tracks the current bond definitions even when the eye is off.
The legacy automatic bonding mode remains readable through the semantic API,
while the GUI converts its suggestions to explicit editable pairs. Do not confuse
these visual bond cutoffs with the independent relaxation-calculator cutoffs. F fits the real camera when the
viewport has focus. On narrow screens the workbench stacks below the viewport. Project
Save reuses a retained writable browser or explicitly opened server project
target, Save As chooses a new one, and a download-only browser creates a copy rather than
silently overwriting the source. A changed tab uses Save/Discard/Cancel on close.
HTML Save retains the editing view's scale and uses the output camera for the poster.
External changes to an opened server project are conflicts, not implicit
overwrite permission. Do not assume uploaded raw structures are writable
project destinations. A direct/notebook editor adopts a multi-tab workspace in
place so the original document and writable browser handle survive opening a
new tab. Loading a project clears the previous document's commensurate preview
and restores the saved atom/bond visibility. A project opened in a new tab retains its `.vase` or editable-HTML
format and HTML output profile; a browser upload without write authority still
saves a download copy in that original format. Browser-handle saves recheck the
source after rendering/serialization and reject a detected external change.
Dirty state includes edits to noncurrent trajectory frames and returns clean
when Undo restores the saved scientific content and visual settings. The
identity also changes for field imports, combinations and removals. Save,
Close and Replace settle pending physical edits; invalid scientific inputs
block Save before a destination is selected. Renderer Undo/Redo restores an
editable HTML project's separate output profile. A child-tab reload retains
its project provenance, including a new target adopted by Save As. The
Image, Video and Interactive HTML GUI routes have format-specific draft controls;
Cancel in their export dialogs leaves the saved project profile unchanged. The
Style → Volumetric data route imports, names, combines and styles datasets.
Scene → Volumetric data opens individual layers. Analyze → Volumetric data
provides 2D slices, a planar average and LOCPOT vacuum levels. Amber marks the selected averaging interval. The black line and turquoise plane mark one height.
To cut through atoms at a fixed `hkl`, pass `through_indices` to the add or update plane tool, not a computed `offset_angstrom`.
Each plane has its own plot layout, extent and annotation controls. Use the
graph header to reset zoom or reveal that graph’s settings in the inspector.
Style → Vector layers provides force visibility, style,
and availability. The Scene rows for Force vectors and Displacements open it.
Analyze → Displacements sets the reference, MIC and arrow origin. At 1× with `displacementAnchor: reference` the tip reaches the current atom.
Unavailable comparisons clear arrows without blocking renders.
Renderer → Quality finishes existing surface meshes, not their isovalue or data.
The top-level workspace exposes Fullscreen editing / Keyboard Lock when supported;
normal browser tabs may reserve ⌘W/⌘N on macOS or Ctrl+W/Ctrl+N on Windows/Linux, so visible File-menu actions
remain the reliable fallback. The editor exposes an optional `display.atomRadiusMapping`
definition. Use scalar field `index` for zero-based ASE row order, or choose a numeric field from the catalog and lock finite range limits;
its factors multiply manual size without changing physical atom radii or bond
cutoffs. Inspect every output artifact visually before relying on a mapped-size
figure. The focused
`set-atom-radius-mapping` operation can configure the field,
current-frame or trajectory fit, transform, output multipliers, exponent and
frozen base-atom scope atomically. Inspect the appearance-focused state for the
effective mapping and readiness before rendering. For example, apply
`{"operation":{"name":"set-atom-radius-mapping","field":"array::fraction::scalar","rangeMode":"current","minMultiplier":0,"maxMultiplier":1}}`.

`vase_render` returns an artifact URI plus exact camera/options/dimensions.
For a CPU still with optional Cycles enabled, pass `renderMode: "cycles"`
and `renderComputeDevice: "cpu"` in the render options. The viewport can stay
in Modeling. One-off render arguments do not commit the full image profile to a project.
For a deliverable that must reproduce on reopening, commit the output profile
through the GUI Renderer or `load-settings`, then export the project and render
again with omitted options. A fixed Studio profile uses raw
`imageExportProfile.options.renderModeSelection="studio"`; `current` follows
the viewport. See the [rendering guide](references/deterministic-rendering.md#model-output-figures).
Use `vase_inspect_image(uri=...)` for final visual QA: MCP returns image content.
Native-function hosts embed validated artifact bytes as image input. Never print
Base64 or count a file path as image inspection. Use one final render when the
state establishes the result; add a draft only when visual composition needs it.

For same-document human lighting refinement, open Camera, then its lighting
sphere; the popup preserves the axis target and uses a scrollable compact form
in short windows. See the controls in the
[scene guide](references/scene-workflow.md#human-lighting-controls).

## Collaboration and retry

The person and agent share one document. Consume `vase_events` when relevant,
review human changes, and preserve the newer revision. Do not repeatedly poll
unchanged state during an isolated edit, force stale commands, or reuse indices
after a topology change. Frame-dependent IDs and scalar fields must be discovered
for the relevant frame.

For uncertain mutation replies, an optional `request_id` may be reused with
**identical arguments**. A changed plan or revision gets a new ID. Receipt replay
is bounded to the live document (up to 128 entries / 8 MiB), not a durable
exactly-once guarantee across reloads. Large replay responses may be compact.
A replay can refer to an earlier revision; inspect current state before new work.

Do not infer equilibrium from repulsive overlap removal, chemical bonds from
visual edges, or a physical DFT quantity from a synthetic scalar field. Keep the
user's scientific provenance and requested constraints. Use new export names
unless replacement was requested. Existing user authorization continues to apply.
For preparation or analysis, report the chosen boundary convention and search
limits. A step-limited optimizer is not converged; inspect its returned status
and final force. Feature-specific numerical limits are in the focused guides.

## Focused workflows

Use `vase_read_guide(topic=...)` only when its workflow is needed. An optional
exact `section` reads that heading; `offset`/`nextOffset` page a long excerpt.
Parameter definitions belong in tools, not copied JSON manuals.

| Topic | Use when | Bundled reference |
| --- | --- | --- |
| scene | Scene patches, projection, selection, rollback | [Scene workflow](references/scene-workflow.md) |
| rendering | Reference figures, cameras and effective bonds | [Deterministic rendering](references/deterministic-rendering.md) |
| polyhedra | 2D/3D faces, periodic ligand sites, connectors, color and opacity | [Polyhedra](references/polyhedra.md) |
| structures | Load, build, edit, measure lattice parameters, wrap, transform and replicate | [Structures](references/structures.md) |
| trajectories | Frames, atom-index matching (permutation), saved energy, ASE NEB fits and tangents, graph PNG/CSV, scalar colors, vectors | [Trajectories](references/trajectories.md) |
| volumetric | DFT grids, charge density differences, signed surfaces, sections and density profiles | [Volumetric data](references/volumetric.md) |
| crystallinity | Periodic order maps, linked trajectory curve and histogram | [Local crystallinity](references/crystallinity.md) |
| rdf | Bulk, partial-PBC and finite distributions, floating plots and CSV | [RDF](references/rdf.md) |
| interfaces | Commensurate cells, registry maps and rigid translations | [Interfaces](references/interfaces.md) |
| insertion | Cell fractions or Cartesian Å, atoms, molecules and repulsion | [Insertion](references/insertion.md) |
| constraints | Fixed atoms, directional constraints and relaxation | [Constraints](references/constraints.md) |
| exports | Project, image, movie, geometry and scientific tables | [Exports](references/exports.md) |
| collaboration | Multiple documents and human refinement | [Collaboration](references/collaboration.md) |
| setup | MCP/native integration or transport recovery | [Native tools](references/native-tools.md) |
| errors | Typed failures and targeted recovery | [Safety and errors](references/safety-and-errors.md) |

Reserve `semantic-api.md` and `workflows-and-examples.md` for legacy workflows. Keep release and evaluation procedures separate from visualization.

## Water surface

Use `display.waterSurface` to visualize detected H₂O as a smooth envelope.
Read [water surface](references/water-surface.md) for molecule IDs, captured selections, trajectory topology, cached surfaces, interpolation, quality and export limits.
The surface preserves atom coordinates and does not generate dynamics.

Clear optimization movies with `retain:"initial"` to restore their first frame,
`"displayed"` to keep the viewed frame, or `"final"` (default). Initial restoration
keeps the active mode and any atoms placed before that run. It is not Cancel
placement or Exit Relaxation. The GUI exposes optional relaxation directly in
Build → Add atoms; ordinary relaxation shares the same controls/calculator.
Queued steps or completion from a cleared run cannot recreate its movie or
overwrite the retained geometry. Starting again creates a fresh timeline.

Command/Ctrl+F opens command search across all workspaces. Escape returns to
the actual search opener.
