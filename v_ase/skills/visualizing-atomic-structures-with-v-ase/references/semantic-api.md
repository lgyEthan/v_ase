# Semantic API

For current MCP tasks use the short workflow guides in SKILL.md. Scene inspection,
transactions, bounded guide reads and publication selection are documented in
`scene-workflow.md`; this long reference is retained for legacy lookup.

## Contents

1. Transport And Connection
2. State
3. Apply Command
4. Camera
5. Selection And Measurement
6. Structure Operations
7. Appearance And Bonds
8. Cell, View, Lighting, And Constraints
9. Trajectory Analysis
10. Volumetric And RDF Analysis
11. Interface Theme And Personal Defaults
12. Rendering
13. Export
14. Multi-Document Control

## Transport And Connection

`v_ase gui STRUCTURE --cli` launches the application. The first stdout line is
the JSON handshake; later stdout lines are revisioned collaboration events.
It does not read commands from stdin and does not accept natural language. An
external agent opens `human_url`, then POSTs commands through `command_url`.
The supported terminal client is:

```bash
v_ase api "$COMMAND_URL" ready
v_ase api "$COMMAND_URL" schema
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" schema --operation-schema configure-bonds
```

Each request sends `{"method":METHOD,"params":VALUE}`. A successful CLI call
writes a JSON envelope to stdout with the semantic value under `result`.
On error, check the exit status and stderr. Use `--params-file` for complex JSON
and `--save OUTPUT` for render/export data URLs. The optional
`window.v_aseAI` object exposes the same method names for controllers that can
reliably evaluate page-main-world JavaScript. Do not require that access.

The examples below use `ai.method(...)` as concise method-and-parameter
notation. A vendor-neutral agent must send the same method and parameter object
with `v_ase api`.

`ready()` returns protocol, readiness, session ID, document name, and current
collaboration revision.
The terminal client's bare `schema` call returns a compact operation/export
index. `schema --operation-schema NAME`, `--export-schema FORMAT`, and
`--schema-method apply|describe|render` return one typed contract. Use
`schema --full-schema` only for compatibility auditing. Bare CLI
`capabilities` returns a compact name/catalog index; pass
`--params '{"profile":"full"}'` only for the broad browser capability catalog.
Neither call is required for an ordinary rendering task. Do not call
unadvertised internal browser methods.

Read [Live Human-Agent Collaboration](collaboration.md) before sharing control
with a human. It defines the NDJSON event fields, multi-tab routing, and
revision conflict behavior.

## State

```bash
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" describe --profile structure --include-positions
```

`describe()` supports `summary`, `structure`, `appearance`, `bonding`, `render`,
`analysis`, and `full` profiles. The CLI defaults to `summary`; direct browser
calls without a profile retain `full` for compatibility. Summary returns
compressed identity groups with inclusive zero-based index ranges, counts,
cell/PBC, selection, calculator/relaxation summaries, revision, and a state
fingerprint. Structure adds constraints and optional positions/per-atom arrays.
Appearance omits inactive all-zero pair tables and summarizes per-index
overrides. Bonding reports active pair policy and exact manual edges. Render
reports the viewport, stored Render Area, image profile, and effective export
camera. Analysis returns current frame-synchronized analysis state.

Before returning, `describe()` drains pending human, agent, and system change
events. Its `collaboration.revision` therefore covers the state in that same
response and can be used immediately as `expectedRevision`.

Use `--include-positions` only with a coordinate-dependent structure or bonding
query. Use `--include-properties` or `--include-overrides` only when complete
per-atom arrays or per-index styles are required.

CLI mutations return summary state plus `mutation.beforeRevision`, `revision`,
before/current fingerprints, exact `changedPaths`, and operation name. Select a
different result with `--response-profile`; browser callers can set top-level
`responseProfile`. `render()` and `export()` return a data URL with format,
MIME type, filename, byte count, and render dimensions where applicable.

## Apply Command

`apply()` accepts any compatible combination:

| Key | Purpose |
| --- | --- |
| `expectedRevision` | Reject a stale mutation instead of overwriting a newer human edit |
| `frame` | Load a zero-based trajectory frame |
| `mode` | `"view"` or `"edit"` |
| `display` | Merge visual settings |
| `quality` | Anti-aliasing and sphere quality |
| `applyConstraints` | Enable or disable constraint enforcement |
| `camera` | Projection, axis, explicit camera, fit, or screen orbit |
| `renderArea` | Enable, follow, capture, or explicitly set the persistent export camera |
| `selection` | Replace or extend atom/replica selection |
| `operation` | One semantic structure or analysis operation |
| `responseProfile` | Focused state returned after mutation; CLI default is `summary` |

Do not send unknown keys. Use focused `schema` calls and `schema_url` as the
current authority. Read `collaboration.revision` immediately before a mutation and pass
it as `expectedRevision`:

```javascript
const before = await ai.describe({includePositions: true});
const after = await ai.apply({
  expectedRevision: before.collaboration.revision,
  selection: {clear: true, indices: [0, 4, 9]}
});
```

If the revision changed, call `describe()` and review the newer human edit
before constructing another command.

## Camera

Deterministic axis views:

```javascript
await ai.apply({camera: {axis: "+Z", fit: "structure"}});
```

Accepted axes are `+X`, `-X`, `+Y`, `-Y`, `+Z`, and `-Z`.

Explicit reproducible camera:

```javascript
await ai.apply({
  camera: {
    projection: "orthographic",
    position: [12, -16, 10],
    target: [2, 2, 1],
    up: [0, 0, 1]
  }
});
```

Screen-relative orbit:

```javascript
await ai.apply({
  camera: {orbit: {direction: "left", degrees: 15}}
});
```

### Persistent Render Area

To frame a large active commensurate proposal, send
`camera:{fit:"commensurate"}` after creating the proposal. This uses the visible
preview bounds, including parent grids and optional atoms. GUI users have
**Fit Preview in View**. Creating a proposal preserves the existing camera;
the halo adapts to the parent-lattice window and is not fixed to one cell.
`analysis.commensurate.currentAngleDeg` reports the active proposal angle.
`rotate-to-commensurate` accepts only the string axis `"Z"` (or `"z"`); omit
`axis` for global Z. Do not supply a numeric vector. Explicit `indices` also
become the selected guest layer, preserving the proposal across style and camera
changes. It requires a proper selected subset with at least one
host atom remaining. Commensurate CSV includes plotted reference candidates;
filter its `within_area_limit` column before treating a row as inside the
current materialization area bound.

Image, video, and standalone HTML share one independently stored Render Area
camera. Capture the current viewport and then keep it fixed while the human
continues editing or orbiting the working view:

```javascript
await ai.apply({
  renderArea: {
    enabled: true,
    followViewport: false,
    fromCurrentView: true
  }
});
```

`fromCurrentView:true` captures and freezes the pose in World lock, taking
precedence over `followViewport` in the same patch. To capture and then follow,
issue the capture first and a separate `followViewport:true` patch afterward.

Set `followViewport:true` for Viewport lock (subsequent view deltas change the output; switching does not replace its pose), or provide an explicit
`renderArea.camera` with `position`, `target`, `up`, `projection`, and the
matching projection fields. `describe().renderArea` reports `enabled`,
`followViewport`, camera, width, and height. The GUI draws an on-screen crop guide when the cameras align, and a world-space wire camera/output-plane outline otherwise.
With `followViewport:false`, editor orbit/zoom/axis changes preserve the output
pose and px/Å. World lock is the default. `enabled:false` also clears
`followViewport` and camera selection; re-enabling does not restore viewport
lock. GUI Align camera to current view is `renderArea:{fromCurrentView:true}`.
GUI camera icons toggle visibility; turning one on additionally aligns/fits the
editing view beside the right panel without changing output scale. API
`enabled:true` only changes visibility and does not move the editing view.
Picking always uses the editing viewport. Use the camera icon (off then on if already visible) to align and fit the editing view without changing output
scale; never infer the crop from an unrelated page screenshot.

Use `describe --profile render` before export. `effectiveRender.source` reports
whether pixels will use an `explicit-request`, active `render-area`, retained
`image-export-profile`, or `viewport` camera. `render` accepts
`cameraSource:"auto"|"viewport"|"render-area"|"image-export"|"explicit"`;
the result returns the exact effective camera used. Video/GIF also defaults to
that saved camera and reports `camera` and `effectiveRender`; an explicit
`options.camera` overrides it. `explicit` requires
`options.camera`. Never compare a viewport camera to pixels produced by a
different stored export camera.

Directions are `left`, `right`, `up`, `down`, `roll-cw`, and `roll-ccw`.
Camera navigation does not enter undo history. `undo` and `redo` are reserved
for structure mutations and visualization settings.

## Selection And Measurement

Base-atom selection uses zero-based indices:

```javascript
await ai.apply({selection: {clear: true, indices: [0, 4, 9]}});
```

Periodic replica selection in View mode uses stable references:

```javascript
await ai.apply({
  selection: {
    clear: true,
    references: [
      {index: 4, cellOffset: [0, 0, 0]},
      {index: 4, cellOffset: [1, 0, 0]}
    ]
  }
});
```

In View, `delete-selection` stores the exact selected reference keys in
`display.hiddenAtomReferences`; matching visual atoms and bonds become hidden
and non-interactive, but ASE topology and structural analysis remain complete.
In Edit, periodic replica selection is mapped and deduplicated to base atom
indices. The primary base atom receives the full selection halo and every
displayed equivalent replica receives a smaller, lower-opacity ring without
changing atom opacity. `delete-selection` physically removes the base atoms.
Obtain human intent before crossing from visual hiding to physical deletion.

Measurements are ordered:

- one atom: label, element, displayed Cartesian/fractional position, and every
  available per-atom property;
- two atoms: direct, MIC, and replica-to-unit-cell distances when applicable;
- three atoms: angle `a1-a2-a3`;
- four atoms: ordered torsion;
- larger selections: total and per-label counts.

Never sort a user-defined two-, three-, or four-atom measurement order.

The GUI resolves one-atom property detail lazily for the active frame. It
includes standard ASE attributes, arbitrary `Atoms.arrays` entries (including
non-numeric values), and already stored per-atom calculator results without
calling the calculator. For a selected replica, use its displayed position and
the base index's property values. Agents that need the machine-readable payload
read `capabilities().atomProperties.baseUrl`, append the documented
`pathTemplate`, and pass the exact current frame index; do not infer values from
another trajectory frame.

## Structure Operations

Pass `operation` as a name string or object:

| Operation | Fields | Effect |
| --- | --- | --- |
| `wrap` | none | Wrap current View frame or all Edit frames |
| `translate-all` | `vector`, `coordinateMode`; optional `frameScope:"current"|"all"` (default all) | Physically move every atom without an optimizer; fractional vectors use each frame cell, constraints are retained but not applied to the rigid shift; leave cell fixed |
| `center-selection-at-origin` | selection/`indices` | Set scene translation so one selected atom or the mass-weighted selected COM lies at Cartesian origin; ASE positions and cell remain unchanged |
| `compose-view` | optional display repetition/translation, motif center, camera basis or orientation preservation, scene mode, target, fit, padding | Reproduce a periodic composition deterministically without changing ASE coordinates or atom count |
| `set-unit-cell` | Cartesian 3 x 3 `cell`; optional three-axis `pbc` | Define or replace the ASE cell without moving atoms; creates a usable scratch document when no structure is loaded |
| `build-bulk` | `formula`; optional `crystalStructure`, `cellMode`, `a`, `b`, `c`, `alpha`, `covera`, `u`, `basis`, `confirmReplace` | Build one periodic frame through installed `ase.build.bulk`; replacing existing content requires prior human approval and `confirmReplace:true` |
| `set-supercell` | `reps` | Materialize repeated cell in every frame |
| `make-supercell` | integer `matrix` | Apply ASE `make_supercell` |
| `to-new-cell` | optional integer or null `decimals` | Align a to +X and ab to XY across editable frames in one undo. Defaults to 13 decimal places. Null keeps full precision. Left-handed cells are reflected. |
| `add-atom` | `label`/`element`, `position` | Add one atom |
| `scatter-atoms` | `entries` or `element`/`label`/`count`; optional `placementMode`, `regularSpacing`, `coordinateBasis`, `pbcAware`, `regions`, `regionMic`, `constrainToDomain`, `seed`, `freezeExisting`, `cutoffBasis`, `cutoffScale`, `pairCutoffs` | Start or append atom populations to one reversible staging session by random, homogeneous, or regular Cartesian placement in an exact multi-region Boolean domain |
| `scatter-molecules` | `molecules` or `molecule`/`label`/`count`; optional atom-placement fields plus `randomOrientation`, `rigidMolecules`, `quantityMode`, `targetDensityGcm3` | Start or append installed ASE G2 molecules to the same staging session by integer count or exact-volume density with optional unbiased orientation and rigid geometry |
| `update-add-atoms-region` | Complete `regions`, or `regionId` plus optional `regionName`, `regionRole`, `bounds`; optional `regionMic`, `constrainToDomain` | Atomically move or reconfigure one or more active insertion regions without moving staged atoms |
| `scale-add-atoms-regions` | `regionIds`, positive `factor`; optional `axis`, `pivot`, `regionMic`, `constrainToDomain` | Scale selected insertion bounds in the region basis about their shared center or explicit pivot; never moves staged atoms |
| `relax-added-atoms` | optional shared calculator fields plus `freezeExisting`, `fmax`, `steps`, `mic`, `constrainToDomain` | Compatibility alias for placement relaxation using the same calculator/cutoff/device/fmax/steps contract as `start-relaxation` |
| `stop-added-atoms` | none | Compatibility alias that requests placement-optimizer stop while retaining current staged positions |
| `finish-add-atoms` | none | Commit staged atoms after optimization is inactive |
| `cancel-add-atoms` | none | Restore the exact structure and history from before scattering |
| `delete-selection` | selection or `indices`; optional `frameScope:"current"|"all"` (default current) | View: hide exact visual references only. Edit: delete unique base atoms, remap arrays/labels/constraints; all uses identical indices regardless of elements and skips absent indices. Complete Undo/Redo |
| `set-visual-label` | View mode `indices`, `label` | Assign an index-scoped visual role while preserving ASE elements and topology |
| `style-atoms` | `indices`, `labels`, and/or `elements`; appearance fields | Apply final color/material/opacity/radius overrides to the selector union without changing structure |
| `configure-bonds` | `pairs` and/or exact `indexPairs`; optional `disableUnspecified`, `clearEndpointOverrides` | Apply an intentional visual-label policy or select exact atom edges without rewriting that policy |
| `set-identity` | selection/`indices`, `label`, optional `element` | Set visual label and optional ASE element |
| `set-constraints` | selection/`indices`; `fixAtoms`; `kind` = `fixed_line`/`fixed_plane`; `vector`; `clearDirectional` | Edit supported constraints |
| `move-selection` | `vector` | Translate selected atoms |
| `rotate-selection` | `axis`, `angleDeg`, optional `pivot` | Rotate selected atoms |
| `scale-selection` | positive `factor`, selection/`indices`; optional `axis`, `pivot`, `applyConstraints` | Scale physical atom coordinates about a pivot in global Cartesian X/Y/Z/all axes without changing atom or bond radii or the cell |
| `rotate-to-commensurate` | `angleDeg`, selection/`indices`; optional `axis`, `pivot`, `strainTolerance`, `maxIndex`, `maxAreaRatio`, `maxAngleDifferenceDeg`, `showAtoms` | Rotate to the nearest validated 2D periodic match and show its bounded common-cell proposal; preview atoms remain off unless requested |
| `load-commensurate-guest` | `path`; optional `format`, `gap`, search controls | Load or replace the guest structure from inside the CLI launch directory; its minimum z is placed 3 Angstrom above host maximum z unless `gap` is supplied |
| `remove-commensurate-guest` | none | Remove the loaded guest without changing the host; a current atom selection can then act as a same-lattice guest |
| `calculate-commensurate` | optional `mode`, `axis`, `angleDeg`, `strainTarget`, `strainTolerance`, `maxIndex`, `maxAreaRatio`, `showAtoms` | Search bounded same-lattice or host/guest integer common cells and open the 3D overview plus the **Strain × atom count** graph; omitting `angleDeg` selects the smallest admissible cell, while supplying it selects the nearest admissible angle |
| `apply-commensurate-cell` | active proposal | Materialize the validated common cell as the ASE unit cell |
| `dismiss-commensurate-cell` | none | Close the proposal and restore the pre-preview camera |
| `calculate-registry-map` | selection/`indices`; optional `metric`, `gridX`, `gridY`, `pairCutoffs`, `hkl` | Sample one primitive periodic `(hkl)` translation cell and open its physical-Angstrom geometry map |
| `start-registry-relaxation` | selection/`indices`; optional `space`, `hkl`, `maxDisplacement` | Enter rigid plane mode by default, or Cartesian 3D mode with a per-axis Angstrom bound, while preserving host, cell, and selected internal geometry |
| `set-registry-translation` | active mode, `coordinates` | Set two plane-lattice coefficients in plane mode or three Cartesian Angstrom components in 3D mode without moving the cell or host |
| `run-registry-relaxation` | optional `fmax`, `steps`, `calculator` | Optimize only the active two- or three-coordinate shared translation and expose an operation-specific movie timeline; no map is required |
| `stop-registry-relaxation` | none | Request the active rigid translation optimizer to stop |
| `finish-registry-relaxation` | none | Commit the rigid translation as one undoable edit and close its timeline |
| `cancel-registry-relaxation` | none | Restore the exact pre-mode coordinates and close its timeline without adding history |
| `undo` / `redo` | none | Traverse structure or visualization-setting history |
| `reset-coordinates` | none | Restore loaded coordinates and original cell |
| `start-relaxation` | `fmax`, `steps`, optional `calculator` | Start ordinary optimization, or route the same shared settings to placement relaxation when an Add session is active |
| `stop-relaxation` | none | Request the active ordinary or Add placement optimizer to stop |
| `clear-relaxation-trajectory` | optional `retain:"final"|"displayed"|"initial"` | Remove the optimization movie, retain final/displayed geometry or restore its first frame, and leave its mode active (initial keeps inserted atoms) |
| `exit-relaxation-mode` | optional `keep` | Stop if needed, then close the optimization timeline; `keep:true` retains current coordinates and `keep:false` restores the exact pre-relaxation baseline |
| `refresh-displacements` | optional `display` | Recompute displacement vectors |
| `load-volumetric` | `path`, optional `format`, `precision` | Load one VASP, Cube, or XSF grid as FP32 or FP64 |
| `show-volumetric` | `datasetId`, `level`, optional surface controls | Build one isosurface |
| `add-volumetric-plane` | `datasetId`, `hkl`, optional plane controls | Add one cell-clipped scalar-field plane |
| `update-volumetric-planes` | `planeIds`, optional plane controls | Atomically edit one or more scalar-field planes |
| `remove-volumetric-planes` | `planeIds` | Atomically remove one or more scalar-field planes |
| `combine-volumetric` | `datasetIds`, `coefficients`, optional `resultName`, `precision` | Create a linear grid combination |
| `remove-volumetric` | `datasetId` | Remove one grid from the document |
| `calculate-rdf` | `cutoff`, `bins`, `pairMode`, `activePairs`, `usePbc`, `convention`, `includeCoordination`, `groupBy`, `frames`, `start`, `end`, `stride` | Same controls for `rdf-csv`. Use one-based inclusive bounds with range. |
| `interpolate-frames` | `startFrame`, `endFrame`, `images`, optional `mic` and `applyConstraints` | Edit mode, zero-based inclusive bounds, images include endpoints. |
| `set-atom-colorscale` | optional `enabled`, `field`, `map`, `customMap`, `reverse`, `scope`, `indices`, `rangeMode`, `minimum`, `maximum`, `gamma` | Lazily color all or selected atoms by a discovered numeric per-atom value with a trajectory-consistent range and preset or custom map; explicit indices freeze a selected subset |
| `set-atom-radius-mapping` | optional `enabled`, `field`, `valueTransform`, `rangeMode`, `minimum`, `maximum`, `minMultiplier`, `maxMultiplier`, `exponent`, `scope`, `indices`, `fit` | Atomically fit or set a scalar-to-radius mapping; `current`/`trajectory` with `fit:true` scans the requested source, and `indices` freezes base-atom scope. Inspect focused appearance readiness before exact rendering. |

`compose-view` accepts periodic atom references as
`{"index": I, "cellOffset": [ia, ib, ic]}`. `centerMotif` converts the
reference centroid to fractional coordinates and applies a visual translation
toward `targetFractional` only on the requested `axes`. `viewFromCellAxis`
accepts `+/-a`, `+/-b`, or `+/-c`; an explicit `viewDirection` is the
target-to-camera vector. `verticalReferences` fixes roll by projecting the
first-to-second atom vector into the image plane. `fit:"displayed"` includes
the actual centered display replicas and `padding` is a fractional border per
edge. `fit:"references"` instead frames `fitReferences`/`fitIndices`, allowing
the visible atom and motif count to match a bounded reference panel without
hiding or deleting the rest of the structure. It never materializes a
supercell.

For a crop-only refinement of an accepted view, send
`preserveOrientation:true` and omit every direction, cell-axis, screen-up, and
vertical-reference field. This preserves the current camera direction and roll
while target and fit change; if no target or fit references are supplied, the
existing target is retained as well. Use `atomDisplayMode:"2d"` when the reference is a
flat diagram: this changes the complete scene to unlit flat atoms, bonds,
vectors, cells, and region guides. Atom interiors are solid and their hard
outline uses only edge anti-aliasing, not a radial border gradient. An unlit
material on 3D spheres is not a 2D composition. Conversely, preserve `3d` when
the reference shows spherical shading.

`style-atoms.radiusAngstrom` is the final visible radius after global scale,
whereas `radiusScale` is the deterministic per-index multiplier; do not send
both. `configure-bonds` accepts `pairs`, exact `indexPairs`, or both. Use
`disableUnspecified:true` only when `pairs` is an intentional complete
label-pair allow-list. With that flag, `pairs:[]` disables the label-pair policies.
For a figure that merely hides bonds, use `display:{showBonds:false}` and preserve
those policies. Use
`clearEndpointOverrides:true` when the requested pair style must replace stale
atom-level bond color/material/opacity overrides from an earlier styling step.
When a reference highlights selected bonds rather than every equivalent
label-pair edge, provide `indexPairs:[[i,j], ...]`. This switches visual bonds
to the exact zero-based atom pairs while retaining label-pair appearance; it
does not change chemical topology.
An index-only request preserves every current label-pair cutoff, range, and
appearance policy. Do not combine it with `pairs:[]` or
`disableUnspecified:true` merely to select exact edges. Do not fabricate a label pair:
only send a non-empty `pairs` entry after focused bonding state
confirms both visual labels and label-specific styling is required. Verify
`mutation.changedPaths`; an index-only request must not modify any
`display.pairwiseBond*` path.
Use
`set-visual-label`, not `set-identity`, to distinguish substrate/layer/site
roles solely for visualization.

### Repulsion Calculator Contract

Ordinary and rigid translation runs start asynchronously. Poll `relaxation.status`
or `analysis.registryRelaxation.status`. A start acknowledgement or `finished`
alone does not prove convergence. Check for `converged`, `steps` (step limit),
`stopped` or `error`. Report `message` on failure and disclose any `warning`.
With a stored single point, the optimizer uses built-in repulsion for overlap
removal. Do not interpret its energies or forces as results from the input model.

The optional `calculator` object on `start-relaxation` and
`run-registry-relaxation` configures only v_ase's built-in repulsion
calculator. Use snake-case fields exactly as returned by the live schema:

```javascript
await applyCurrent({
  operation: {
    name: "start-relaxation",
    fmax: 0.05,
    steps: 300,
    calculator: {
      device: "cpu",
      cpu_threads: 4,
      cutoff_mode: "absolute",
      cutoff_distance: 1.5,
      k_repulsion: 1.0
    }
  }
});
```

Repulsion is independent from visual bond display. In the default
`cutoff_mode:"absolute"`, every enabled `pair_cutoffs[label_i|label_j]` value
is its physical onset in Angstrom; zero disables only that unordered label
pair. Without an explicit table, `cutoff_basis:"covalent"` generates ASE
covalent-radius sums and `cutoff_basis:"vdw"` requests van der Waals sums.
`cutoff_mode:"scaled"` uses
`r_cut,ij = cutoff_scale * pair_cutoffs[label_i|label_j]` for workflows that
need one dimensionless contact multiplier. `cutoff_distance` is the global
absolute fallback when no pair table is supplied. Below either onset,
`E_pair = 0.5 * k_repulsion * (r_cut - r)^2`; energy and force are exactly zero
at and beyond `r_cut`. This is not a hard minimum-separation constraint. Read
`describe --profile structure` after applying the command. For ordinary
document relaxation, verify `calculator.details`. During Add Atoms placement,
verify `addAtoms` instead: its `cutoff_mode`, `cutoff_basis`, `pair_cutoffs`,
`cutoff_scale`, `cutoff_distance`, `k_repulsion`, `requested_device`,
`effective_device`, `cpu_threads`, and `calculator_backend` describe the staged
run. `calculator.detailsScope` is `document`; `placementDetailsPath:"addAtoms"`
identifies the placement settings. The document's original calculator remains
attached to preserve host state and need not match the temporary optimizer.
The required matscipy backend filters enabled label-pair candidates in compiled
code. Treat this as a performance detail: the semantic cutoff table, MIC
behavior, harmonic energy, forces, and disabled-pair behavior above remain the
authoritative contract. Its adapter preserves every periodic cell vector,
expands only finite search directions for partial PBC, and returns zero image
shift on those finite axes even when coordinates are outside their nominal
cell extent. Exported boundary bonds use ASE's exact triclinic `find_mic` for
the final vector.

### ASE Bulk Builder Contract

Read `capabilities().bulkBuilder` before using `build-bulk`:

- `catalogUrl` returns the installed ASE version, working reference materials,
  compatible cell modes, supported prototypes, conditional parameters, and
  exact atom counts for reference builds;
- `previewUrl` accepts backend names (`crystalstructure`, `cell_mode`) and
  returns the exact generated cell/atom count or structured `missing_fields`;
- the semantic operation accepts camel-case `crystalStructure`, `cellMode`,
  and `confirmReplace` plus numeric `a`, `b`, `c`, `alpha`, `covera`, `u`, and
  an `N x 3` fractional `basis`.

Automatic mode uses ASE reference data only for a single reference element.
A compound such as `CuO` therefore needs an explicit compatible prototype and
`a`. Cell modes are `primitive`, `orthorhombic`, or `cubic`; use only modes
listed for the chosen reference/prototype. `c` and `covera` cannot both be
supplied. Preview is nonmutating, while the final operation creates one fully
periodic frame and clears the prior trajectory. Existing atoms or a finite
scratch cell require prior human approval and `confirmReplace:true`. Undo must
restore the complete replaced trajectory and original structure.

### Batch Add Atoms State

The GUI launcher is anchored at the viewport's upper-left below the app
header. Closing the draggable panel restores that anchor, while bottom-left
notifications remain visible.

In the GUI, entering a valid chemical symbol as an atom Label also selects the
matching Type (`O` selects oxygen, for example). A later manual Type choice is
authoritative and permits distinct visual labels. Semantic `scatter-atoms`
operations must still provide both `element` and `label` explicitly; do not
infer the physical element from an arbitrary label in agent code.

`scatter-atoms` accepts mixed populations:

```javascript
await ai.apply({
  mode: "edit",
  operation: {
    name: "scatter-atoms",
    entries: [
      {element: "Li", label: "Li_mobile", count: 24},
      {element: "H", label: "H_probe", count: 8}
    ],
    regionMode: "regions",
    regionMic: true,
    regions: [
      {id: "left-pocket", name: "Left pocket", role: "allow",
       bounds: [1.0, 4.0, 0.5, 7.5, 0.0, 12.0]},
      {id: "right-pocket", name: "Right pocket", role: "allow",
       bounds: [5.0, 8.0, 0.5, 7.5, 0.0, 12.0]},
      {id: "protected-core", name: "Protected core", role: "reject",
       bounds: [3.5, 5.5, 3.0, 5.0, 2.0, 10.0]}
    ],
    constrainToDomain: false,
    placementMode: "homogeneous",
    coordinateBasis: "cartesian",
    pbcAware: true,
    seed: 1847,
    freezeExisting: true,
    cutoffBasis: "covalent",
    cutoffScale: 1.0
  }
});
```

`placementMode:"random"` samples independent fractional coordinates in
`[0,1)` and maps them through the complete ASE cell matrix. The constant
Jacobian makes the Cartesian probability density volume-uniform for
orthorhombic and triclinic cells. `coordinateBasis` does not change that random
density. `placementMode:"homogeneous"` instead uses deterministic
low-discrepancy candidates and maximin selection through 1,024 entities;
larger requests use the bounded-memory low-discrepancy sequence directly. Its
default
`coordinateBasis:"cartesian"` maximizes physical nearest-center distance in
angstrom; `"fractional"` balances normalized cell coordinates. `pbcAware:true`
uses the exact triclinic minimum image for homogeneous spacing.

`placementMode:"regular"` clips one global Cartesian lattice to the exact
Boolean domain. `regularSpacing` is an optional positive Angstrom spacing. An
explicit value is never silently reduced: if too few sites fit, the operation
fails with the available count. When omitted, v_ase reduces an automatic
spacing deterministically until enough sites exist, then chooses a spatially
balanced subset. Periodic filtering is half-open in fractional coordinates so
a boundary site is never duplicated through a neighboring image.

An empty Edit document is valid. Use `set-unit-cell` before scattering into a
periodic cell, or supply at least one finite Allow region for a no-cell model.
Reject-only domains remain invalid without a finite cell because they do not
define bounded volume.

Each `regions` entry requires a stable ID, `role:"allow"|"reject"`, and
`bounds:[xmin,xmax,ymin,ymax,zmin,zmax]` in Å for `basis:"cartesian"` (API
default). For `basis:"fractional"` use a,b,c min/max pairs in cell fractions
for every entry. Scale axes X,Y,Z then address the a,b,c intervals and
explicit pivots use the same units. With a finite cell, the
domain is exactly

```text
cell ∩ (union(Allow), or cell when no Allow exists) \ union(Reject)
```

Overlapping regions are counted once. Cartesian partitions are intersected
with the true cell polyhedron, so the reported `volume_angstrom3` is analytic
for orthogonal and triclinic cells rather than a voxel estimate. Without a
finite cell, at least one Allow region is required. `regionMic:true` generates
lattice-translated region images in periodic directions and clips them to the
primary cell. The viewport clips every piece to the cell, including the
zero-shift piece. Overlapping periodic spans cover one period at most, and
shared fragment edges are emitted once. Legacy `regionMode:"box"`, `bounds`, and
`regionRole:"allowed"|"prohibited"` remain accepted for one-region clients.

Regions are initial-placement definitions. `constrainToDomain` defaults to
`false`, which leaves repulsive placement unconstrained by the combined
domain. With `constrainToDomain:true`, every staged atom must remain inside the
Allow union and outside each Reject region. Rigid molecules use their native
ASE template origin for this efficient membership constraint. `allowEscape`
is the inverse compatibility field.
Change one region atomically without moving staged atoms:

```javascript
await ai.apply({operation: {
  name: "update-add-atoms-region",
  regionId: "protected-core",
  regionName: "Shifted protected core",
  bounds: [4.0, 6.0, 3.0, 5.0, 2.0, 10.0],
  regionRole: "reject",
  regionMic: true,
  constrainToDomain: true
}});
```

Alternatively pass a complete `regions` array to add, remove, or move several
regions in one revision. The GUI Shift-selects rows or overlays, maps `G` to a
shared translation of every selected region, and updates all bounds live. It
rejects `R` because axis-aligned Cartesian min/max boxes have no well-defined
rotated representation in this workflow.

Discover molecules before using `scatter-molecules`:

```javascript
const capabilities = await ai.capabilities();
const water = capabilities.addAtoms.moleculeCatalog.find(
  item => item.name === "H2O"
);
if (!water) throw new Error("The installed ASE catalog does not contain H2O.");

await ai.apply({
  mode: "edit",
  operation: {
    name: "scatter-molecules",
    molecules: [{name: "H2O", label: "water", count: 1}],
    quantityMode: "density",
    targetDensityGcm3: 0.65,
    regionMode: "regions",
    regionMic: true,
    regions: [
      {id: "lower-slit", role: "allow",
       bounds: [1, 7, 0.7, 9.13804859, 0.65, 5.35]},
      {id: "upper-periodic-slit", role: "allow",
       bounds: [1, 7, 0.7, 9.13804859, 6.65, 11.35]},
      {id: "upper-gate", role: "reject",
       bounds: [3, 5, 3.2, 6.6, 8, 10.4]}
    ],
    placementMode: "random",
    pbcAware: true,
    randomOrientation: true,
    rigidMolecules: true,
    freezeExisting: true,
    seed: 1207
  }
});
```

Each molecular anchor is the native coordinate origin of the ASE template.
The region test and placement metric use that anchor; v_ase does not recenter
the molecule before placement. `randomOrientation:true` samples Haar-uniform
proper rotations about the same origin. Per-atom labels retain chemical
identity with the requested molecule label as a suffix. With
`rigidMolecules:true`, internal pair repulsion is excluded, forces are
projected onto rigid translation and rotation, and each accepted position is
projected onto the immutable template geometry. A user or agent may move or
rotate complete staged molecules, but a partial transform that changes an
internal distance is rejected. Set `rigidMolecules:false` for ordinary
atomwise motion.

In `quantityMode:"density"`, each molecule Count is an integer composition
ratio. v_ase reduces the entries to their primitive integer ratio, calculates
the exact accessible volume, converts ASE molar masses with the Avogadro
constant, and selects the nearest complete composition multiplier. It never
creates fractional molecules or rounds species independently. Read
`describe().addAtoms.density.target_g_cm3`,
`actual_g_cm3`, `accessible_volume_angstrom3`, and `molecule_count` before
continuing. If the target is below the first realizable batch, the preview
keeps reporting exact volume and returns a specific density error.

After scattering, read `describe().addAtoms`. It reports `content_kind`,
`entries`, accumulated `new_indices`, `new_count`, `placement_count`,
`last_batch_new_indices`, `last_batch_new_count`, placement and coordinate
modes, region geometry, seed, shared calculator state, temporary fixed host
indices, optimizer status, step, and maximum steps. Molecule-containing
sessions additionally report `molecule_groups`, `molecule_names`, orientation
mode, and rigid mode. In the same session, later `scatter-atoms` or `scatter-molecules` calls append
after region edits or completed relaxation. They retain the first
pre-session structure as the immutable host, and all inserted batches remain
staged/mobile. The highlighted region is an Add Atoms overlay and disappears
after finish or cancel. Existing atoms are temporarily fixed by default only
inside the optimizer copy; this constraint is never added to the committed ASE
object. During staging,
`describe().constraints.fixed_indices` intentionally includes these host
indices as a semantic constraint summary so the GUI and agent can identify the
temporary fixed overlay. It does not mean `session.working_atoms.constraints`
was mutated. The ASE constraints remain unchanged, and the temporary indices
disappear from the summary after finish or cancel. The GUI representation is a
fixed-material surface only: it does not change atom radii, label colors, or
other saved appearance values.

```javascript
await ai.apply({operation: {
  name: "start-relaxation",
  fmax: 0.05,
  steps: 250,
  calculator: {
    device: "cpu",
    cpu_threads: 4,
    cutoff_mode: "absolute",
    cutoff_basis: "covalent",
    pair_cutoffs: {"Cu|Li": 2.10, "Li|Li": 1.80, "H|Li": 1.20},
    k_repulsion: 2.0,
    k_boundary: 5.0
  }
}});
```

Use the common `start-relaxation` operation for both Structure and staged
placement. The optimizer uses the shared Relaxation definition: independent absolute
label-pair contact distances by default, or reference distances times a
contact multiplier in scaled mode. A pair inside its onset receives a soft
harmonic repulsion even when its visual bond is hidden. With `mic:true`, periodic
neighbor vectors are evaluated for the complete structure by the calculator.
The GUI keeps calculator, cutoff, Device, CPU-thread, `fmax`, and step controls
in **Structure > Relaxation**; the Add placement card opens that section.
`device:"cuda"` uses CUDA when available and reports its effective fallback in
`describe().addAtoms`.
Staged atoms are tag 3 in the temporary optimizer;
the baseline host is reconstructed exactly when committing. Poll compact
`describe` state or consume collaboration events until
`addAtoms.is_relaxing` is false. At that point, append another batch with a
scatter operation, or use `finish-add-atoms`. Common `stop-relaxation` and
compatibility `stop-added-atoms` interrupt and retain the latest staged
positions; `cancel-add-atoms` restores the complete pre-session state. The
optimizer frames appear on a temporary `add-atoms` mode timeline. Appending
content resets that timeline for the new topology. Finish or cancel removes
it; neither action converts it into the loaded source trajectory.

Batch atom and molecule insertion deliberately rejects trajectories. Open the
intended frame as a standalone structure in a new document before scattering;
never create one frame with a different atom count silently.

## Per-Atom Colorscales

Do not guess MLIP or calculator field names. Read
`capabilities().atomColorScale.scalarCatalogUrl` to discover the current
frame's field IDs, labels, reductions, components, and units. Read
`colormapCatalogUrl` for every registered Matplotlib map. Each catalog entry
contains a compact `preview` array sampling its complete 0-1 range. Catalog
access is explicitly lazy so an ordinary view incurs no colorscale work.

```javascript
const capabilities = await ai.capabilities();
const scalarCatalog = await fetch(capabilities.atomColorScale.scalarCatalogUrl)
  .then(response => response.json());
const uncertainty = scalarCatalog.fields.find(field => (
  field.source === "array" && field.name === "mlip_uncertainty"
));
await ai.apply({
  operation: {
    name: "set-atom-colorscale",
    enabled: true,
    field: uncertainty.id,
    map: "viridis",
    scope: "selected",
    indices: [0, 1, 2, 3],
    rangeMode: "trajectory",
    gamma: 1.0,
    reverse: false
  }
});
```

For a custom map, use exactly `map:"custom"` and include `customMap`. Stops
must use unique positions in `[0,1]`, start at 0, end at 1 after normalization,
and contain `#RRGGBB` colors. Continuous mode linearly interpolates neighboring
colors; discrete mode holds the left color until the next stop:

```javascript
await ai.apply({
  operation: {
    name: "set-atom-colorscale",
    enabled: true,
    field: "force:norm",
    map: "custom",
    customMap: {
      mode: "continuous",
      stops: [
        {position: 0.0, color: "#17324D"},
        {position: 0.45, color: "#4FB6A6"},
        {position: 1.0, color: "#F2C14E"}
      ]
    },
    rangeMode: "trajectory"
  }
});
```

The browser samples custom maps locally and persists the definition in visual
settings, `.vase`/project HTML, and exports. Do not call the Matplotlib LUT
endpoint for `map:"custom"`.

Coordinates use `position:x`, `position:y`, and `position:z`; stored force
magnitude uses `force:norm`. Numeric multidimensional arrays expose a norm and,
for compact vectors/tensors, individual components. Fast LAMMPS trajectories
also register every finite numeric atom column, including arbitrary `c_*`,
`f_*`, and model-specific scalar names. The operation never asks an attached
calculator to evaluate missing results. Disable it with
`{"name":"set-atom-colorscale","enabled":false}` to restore the pre-existing
atom appearance immediately.

`rangeMode` has three exact meanings:

- `"current"` resolves one finite `vmin`/`vmax` pair from the active frame and
  locks it while the trajectory frame changes;
- `"trajectory"` scans all frames and accumulates one global finite range. A
  bounded frame-by-atom scalar buffer is loaded once and reused during
  playback; inputs beyond that cache budget use a backend extrema scan;
- `"manual"` requires finite `minimum` and `maximum` with
  `maximum > minimum`.

Use `capabilities().atomColorScale.rangeUrl` to inspect a current-frame or
full-trajectory range before applying it. A selected-only scan uses explicit
`indices` when supplied; that fixed subset survives later GUI selection
changes and project save/reopen. Without `indices`, it snapshots the current
selection once; an empty target list maps no atoms. `gamma` is a
contrast transform in the valid range `0.1..5.0`; `1.0` is unchanged. Once a
range is resolved, viewport playback and image, video, HTML, and geometry
exports use that same range. Do not refit each frame during playback.
The full-range load supersedes scheduled next-frame prefetch, so one range scan
must not trigger duplicate frame requests. Disabling the colorscale removes
all per-frame recoloring work and restores the previous visual appearance.
With `scope:"all"`, every visible atom with a finite field value receives a
mapped color; do not interpret a partially colored structure as success.

## Stored Force Vectors

Force arrows are a display operation over force values already present in the
active frame. They never trigger calculator evaluation. Configure them through
`display` in the same revision-safe `apply` call used for other visual state:

```javascript
await ai.apply({
  expectedRevision: before.collaboration.revision,
  display: {
    showForceVectors: true,
    forceVectorStyle: "3d",
    forceVectorScale: 2.5,
    forceVectorThickness: 0.10,
    forceVectorColor: "#c43f5e"
  }
});
```

`forceVectorStyle` is `"3d"` or `"2d"`. Scale is Angstrom of displayed
arrow length per force unit; the renderer uses `scale * |F|` and preserves the
normalized Cartesian direction exactly. Thickness is an Angstrom diameter.
Displayed supercells repeat arrows with their source atoms. Verify both a
known nonzero vector and its rendered direction. If `describe().forces` is
missing or nonfinite, leave the feature unavailable and report that stored
forces are absent rather than attaching or running a calculator.

Atom labels are exact user-facing identifiers, not fixed-width display
abbreviations. Preserve the complete label returned by `describe`; do not
truncate it before `set-identity`, bond-pair, RDF-pair, or export operations.

All physical edits except View-mode wrapping require Edit mode. For a
nonphysical scene offset in either mode, set `display.translation` and
`display.translationMode` instead of calling `translate-all`:

```javascript
await ai.apply({mode: "edit"});
await ai.apply({
  selection: {clear: true, indices: [3, 4, 5]},
  operation: {
    name: "rotate-selection",
    axis: [0, 0, 1],
    angleDeg: 30,
    pivot: "selection",
    applyConstraints: true
  }
});
```

Commensurate search, rotation, and explicit materialization are deliberately
separate. The rigorously supported plane is global XY with rotation about
global Z.

Enabling the workspace without a selection shows only the host primitive cell
and vectors. For a same-lattice twist, select the rotating component; v_ase
then gives that component a separate, rotatable copy of the current cell:

```javascript
const proposed = await ai.apply({
  mode: "edit",
  selection: {clear: true, indices: [0, 1]},
  operation: {
    name: "calculate-commensurate",
    mode: "same-lattice",
    axis: "Z",
    angleDeg: 0,
    strainTolerance: 0.01,
    maxAreaRatio: 16,
    showAtoms: false
  }
});
```

For different lattices, first load or replace the guest from a path confined to
the directory in which `v_ase gui ... --cli` was launched. The default `gap`
is 3 Angstrom, defined as guest minimum z minus host maximum z:

```javascript
await ai.apply({operation: {
  name: "load-commensurate-guest",
  path: "layers/hbn.cif",
  gap: 3.0
}});
const searched = await ai.apply({operation: {
  name: "calculate-commensurate",
  mode: "host-guest",
  axis: "Z",
  angleDeg: 0,
  strainTarget: "guest",
  strainTolerance: 0.01,
  maxAreaRatio: 16,
  showAtoms: false
}});
```

Inspect `searched.analysis.commensurate` and
`searched.analysis.commensurateProposal`. They report the guest, mode, current
angle, references, host/guest matrices and area ratios, crystallographic
notation, selected strain target, cells-only/atom preview counts, and whether
materialization is supported. Candidate rows also expose max principal strain,
mean absolute strain, and host/guest/total atom counts. Use
`rotate-to-commensurate` only after choosing a particular same-lattice
candidate angle. A loaded guest replaces any selected same-lattice guest for
the search. Set `showAtoms:true` only when the human needs the atom/bond halo;
cells-only is clearer and cheaper. Host primitive cells/vectors are black,
guest cells/vectors are orange, and they remain the dominant guides at
unmatched angles. Their parent-grid dimensions remain fixed across angle and
candidate changes. The green common cell appears only when the direct guest
angle resolves a bounded candidate, and only that candidate guide may change
size. GUI enable/select/load actions
preserve the direct angle and must not move or reframe the camera. An explicit
`calculate-commensurate` operation without `angleDeg` retains its documented
smallest-admissible behavior.

The **3D overview** puts rotation on the explicit horizontal x axis, common-cell
area ratio on depth layers, and max principal strain on the vertical axis; its
live plane follows the current guest angle. **Strain × atom count** plots the
Stradi mean absolute strain against actual common-cell atom count and colors
markers by angle. Candidate acceptance always uses max principal strain, so
switching views cannot change the proposal. Export semantic data without
reading pixels:

```bash
v_ase api "$COMMAND_URL" export --save common-cells.csv --params '{
  "format":"commensurate-csv",
  "mode":"host-guest",
  "strainTarget":"guest",
  "strainTolerance":0.01,
  "maxAreaRatio":16
}'
```

Only after explicit user approval and a supported single-structure proposal:

```javascript
await ai.apply({operation: "apply-commensurate-cell"});
```

Use `dismiss-commensurate-cell` to keep the rotated coordinates without
materializing the proposal. Use `remove-commensurate-guest` to discard an
unmaterialized external guest. Never replace this workflow with ordinary
`display.supercell`, `set-supercell`, or one guessed integer matrix; those are
different operations. A match minimizes a bounded cell-boundary mismatch, not
an electronic energy.

Optional planar-translation map after selecting the moving component:

```javascript
const registry = await ai.apply({
  selection: {clear: true, indices: [40, 41, 42, 43]},
  operation: {
    name: "calculate-registry-map",
    metric: "short-contact",
    gridX: 48,
    gridY: 48,
    hkl: [1, 0, 0]
  }
});
```

`metric` is `"short-contact"` or `"bond-strain"`. Bond strain requires at
least one enabled selected-to-host pairwise cutoff. Inspect
`registry.analysis.registryMap`: the optimum and current coordinates are
coefficients of two primitive lattice translations lying in `(hkl)`, and lower
is better. The map includes exact integer and Cartesian bases. While rigid mode
is active, GUI `G` movement is projected into the requested plane and updates
the current marker. Export the calculated grid directly:

```bash
v_ase api "$COMMAND_URL" export --save registry.csv --params '{
  "format":"registry-csv",
  "metric":"short-contact",
  "gridX":48,
  "gridY":48,
  "hkl":[1,0,0]
}'
```

The map is optional. To move or refine the selected component with a real
calculator, activate rigid translation directly. This is not an atomic
relaxation: all selected internal vectors, every host coordinate, and the cell
remain fixed while only two shared plane-lattice coordinates change.

```javascript
await ai.apply({operation: {
  name: "start-registry-relaxation",
  indices: [40, 41, 42, 43],
  hkl: [1, 0, 0]
}});
await ai.apply({operation: {
  name: "set-registry-translation",
  coordinates: [0.125, -0.25]
}});
await ai.apply({operation: {
  name: "run-registry-relaxation",
  fmax: 0.05,
  steps: 100
}});
```

Consume `registry_relax_step` and `registry_relax_finished` events or poll
`describe().analysis.registryRelaxation`. `projected_force` is the norm of the
selected component's net Cartesian force projected into the periodic
interface plane, in `eV/angstrom`; `generalized_gradient` is the derivative
with respect to dimensionless cell-vector coordinates and has energy units.
Use `finish-registry-relaxation` to commit one undoable rigid translation or
`cancel-registry-relaxation` to restore the exact pre-mode coordinates. Both
close the temporary `registry` movie timeline.

For a full three-dimensional rigid search, use Cartesian Angstrom coordinates.
`maxDisplacement` bounds each of x, y, and z independently relative to mode
activation; it is not a spherical radius. The derivative is exactly the
negative selected-component net Cartesian force:

```javascript
await ai.apply({operation: {
  name: "start-registry-relaxation",
  indices: [40, 41, 42, 43],
  space: "cartesian",
  maxDisplacement: 4.0
}});
await ai.apply({operation: {
  name: "set-registry-translation",
  coordinates: [0.2, -0.1, 0.5]
}});
await ai.apply({operation: {
  name: "run-registry-relaxation",
  fmax: 0.05,
  steps: 100
}});
```

This mode is valid without a unit cell or PBC. Verify that every selected atom
receives the same x/y/z shift, all selected pairwise vectors are invariant,
all unselected coordinates and cell values are exact, and `projected_force`
is the full selected net-force norm in `eV/angstrom`.

```javascript
await ai.apply({
  mode: "view",
  display: {
    supercell: [2, 2, 1],
    translationMode: "fractional",
    translation: [0.5, 0, 0]
  }
});
```

Visual translation is an absolute display setting, is evaluated after
supercell repetition, moves atoms/bonds/constraints/analysis overlays together,
and does not alter ASE coordinates or the unit cell. Setting it to `[0,0,0]`
removes the offset.

To align a selected atom or mass-weighted selected center of mass with the
scene origin without calculating the vector manually:

```javascript
await ai.apply({
  selection: {clear: true, indices: [10, 11]},
  operation: {name: "center-selection-at-origin"}
});
```

Describe again and verify only `display.translation` changed. Atom masses come
from ASE; structure positions, cell, labels, constraints, and calculator state
must remain byte-for-byte equivalent where serialized.

`pivot` is `"selection"`, `"active"`, `"origin"`, `"cell"`, or an explicit
three-vector. For `"active"`, the last entry in the explicit `indices` array is
the pivot atom and remains fixed.

Constraint edit:

```javascript
await ai.apply({
  selection: {clear: true, indices: [10, 11]},
  operation: {
    name: "set-constraints",
    fixAtoms: false,
    kind: "fixed_plane",
    vector: [0, 0, 1]
  }
});
```

Use `clearDirectional: true` to remove FixedLine/FixedPlane while preserving
FixAtoms. Constraints are ultimately applied by the ASE backend.

## Appearance And Bonds

Atom settings:

| Setting | Values |
| --- | --- |
| `atomRadiusScale` | positive global radius multiplier |
| `labelRadii` | `{label: radius}` |
| `labelColors` | `{label: "#rrggbb"}` |
| `labelOpacities` | `{label: opacity}` with each value clamped to `0..1` |
| `labelVisible` | `{label: boolean}` |
| `labelMaterials` | `{label: "standard"|"metal"|"rubber"}` |
| `atomRadiusScales` | `{atomIndex: multiplier}`; `1` preserves each label's established radius |
| `atomColors` | `{atomIndex: "#rrggbb"}` |
| `atomOpacities` | `{atomIndex: opacity}` clamped to `0..1` |
| `atomMaterials` | `{atomIndex: material}` |
| `atomBondStyles` | `{atomIndex: {material?, opacity?, color?}}` endpoint overrides |
| `selectedAppearanceAffectsBonds` | boolean GUI default for copying changed material/opacity to connected bond halves |
| `atomDisplayMode` | `"3d"` materials or complete `"2d"` flat scene |

In `"2d"`, atom colors/radii and depth ordering remain authoritative, but
lighting and material response are disabled. Background-aware outlines are
applied to atoms/bonds, FixAtoms receives an X, and vectors, cell edges, and
insertion-region edges use flat camera-facing geometry. Switching back to
`"3d"` restores the stored material and lighting settings without a backend
structure mutation. Per-label and atom-index opacity are visual settings only.
Index overrides are evaluated after label defaults, remain tied to stable atom
indices across compatible trajectory frames, and are not included in personal
defaults intended for unrelated structures. They persist in
visual presets, `.vase`/project HTML, standalone HTML, Blender, OBJ, and 3DM
exports without changing ASE atoms or per-atom arrays.

Saved enabled atom colorscales resolve their stored property catalog and current
frame values during initial project loading. Fresh `.vase` launch does not
require a repeated colorscale command before exact rendering.

Bond settings:

| Setting | Values |
| --- | --- |
| `showBonds` | boolean |
| `bondMode` | `"pairwise"` (default) or `"manual"`; `"auto"` remains a legacy compatibility input |
| `bondCutoffScale` | multiplier retained when converting legacy automatic cutoffs |
| `pairwiseBondRanges` | label-pair `{enabled,max}` records |
| `pairwiseLabelColumnWidth` | resizable pair-label column width in pixels |
| `manualBondPairs` | atom-index pairs |
| `showPeriodicBonds` | include periodic/MIC boundary bonds |
| `bondStyle` | `"cylinder"` or `"flat"` |
| `bondThickness` | bond diameter in Angstrom |
| `bondMaterial` | `"standard"`, `"metal"`, `"rubber"`, or `"unlit"` |
| `bondOpacity` | global opacity clamped to `0.05..1` |
| `bondColorMode` | `"split"` or `"custom"` |
| `bondCustomColor` | `"#rrggbb"` |
| `pairwiseBondStyles` | label-pair appearance records with `style`, `thickness`, `material`, `colorMode`, `color`, and `opacity` |

The GUI normalizes legacy `bondMode:"auto"` into explicit label-pair ranges,
using its saved cutoff scale. New workflows should set `"pairwise"` and explicit
`pairwiseBondRanges`; suggested-cutoff reset is a deliberate UI action.

Pairwise bond keys use visual labels. A pair with `enabled: false` and `max: 0`
is disabled. Appearance overrides use sorted `labelA-labelB` keys and do not
change pair connectivity. `thickness` is the displayed bond diameter in
Angstrom. A pair may use `style:"flat"` while the global scene and all other
bonds remain 3D. Atom-index endpoint material/opacity overrides split a custom
single-color bond only when needed, so each connected half preserves its
selected-atom appearance. Bonds update per frame and during interactive edits.

## Cell, View, Lighting, And Constraints

Use `lightingMode: "gpu-path-tracing"` for hardware-accelerated path tracing and
`lightingMode: "cycles"` when the optional desktop renderer is installed.
For Cycles, set `renderComputeDevice` to `"auto"`, `"gpu"`, or `"cpu"`; for a
still image, set `pathTraceSamples` in the render options.
GPU Path Tracing prepares a scene in a worker. When the camera moves, the
viewport sends the same projection and zoom to the worker at preview resolution.
Once stationary it accumulates samples and reports completion. Graphics feature
or allocation errors are reported in the viewport. Check the active lighting
mode after an error before requesting a render. Apple silicon builds that
include the optional Cycles engine offer activation on first selection.

| Setting | Values |
| --- | --- |
| `supercell` | display repetition `[nx,ny,nz]` |
| `translation` | absolute visual atom offset `[x,y,z]` |
| `translationMode` | `"cartesian"` or `"fractional"` |
| `showCell`, `showAxes`, `showGrid`, `showOverlays` | boolean |
| `cellThickness` | diameter in Angstrom |
| `cellColor` | `"#rrggbb"` |
| `cellMaterial` | `"unlit"`, `"standard"`, or `"metal"` |
| `projectionMode` | `"orthographic"` or `"perspective"` |
| `viewportBackground` | `"white"` or `"dark"` |
| `lightingMode` | `"modeling"`, `"studio"`, or `"studio-shadow"` |
| `sunIntensity` | non-negative number |
| `sunPosition`, `sunTarget` | finite three-vectors |
| `sunGizmo` | boolean |

`viewportBackground` controls the interactive GUI only. It does not rewrite
`imageExport.options.backgroundColor`; set the export color explicitly when
the rendered file must match the viewport.

Transform and commensurate settings:

| Setting | Values |
| --- | --- |
| `rotatePivot` | `"selection"`, `"active"`, `"origin"`, or `"cell"` |
| `commensurateGuide` | show periodic 2D match candidates |
| `commensurateMode` | `"same-lattice"` or `"host-guest"` |
| `commensurateSnap` | snap to a candidate |
| `commensurateStrainTarget` | `"guest"` (default), `"host"` or `"shared"` (midpoint) |
| `commensurateStrainTolerance` | fractional boundary strain |
| `commensurateMaxIndex` | integer search bound |
| `commensurateMaxAreaRatio` | maximum proposed common-cell area ratio; default `16`, valid range `1..128` |
| `commensurateSnapRangeDeg` | angular snap window |
| `commensurateShowAtoms` | include preview atoms and adaptive boundary-bond halo; default false |
| `commensurateGuestAngleDeg` | selected or loaded guest rotation about global Z |
| `commensurateGuestOffset` | guest Cartesian display/materialization offset |
| `registryMetric` | `"short-contact"` or `"bond-strain"` |
| `registryGridX`, `registryGridY` | plane-lattice grid dimensions, 4 through 160 |
| `registryHkl` | nonzero integer Miller triplet defining the periodic translation plane |

Constraint visualization includes FixAtoms, FixScaled, FixedLine, FixedPlane,
and Hookean. FixedLine uses one straight axis through the atom center and never
uses a ring. During `G`, it adds a longer direction guide through the original
position. FixedPlane uses a local ring, crosshair, and normal marker. FixScaled
adopts the line or plane design from its allowed Cartesian degrees of freedom.
These compact per-atom markers remain visible without selection.
Selected atoms retain a yellow sphere outline without a billboard ring, so a
selection cannot be mistaken for a plane constraint.
During an interactive `G` transform, every selected FixedPlane atom
shows a larger permitted-plane surface anchored at its original position.
Hookean active state is a 3D helix after its cutoff.

Interactive atom rotation shows an axis through the selected pivot, a fixed
start reference, and a moving current reference. Commensurate candidates are
separate guides. These overlays are visual state and do not alter the ASE
coordinates returned by `describe()`.

## Trajectory Analysis

Set frames with `apply({frame: n})`. Selection persists when topology permits.

Displacement example:

```javascript
await ai.apply({
  frame: 12,
  operation: {
    name: "refresh-displacements",
    display: {
      showDisplacements: true,
      displacementReferenceMode: "frame",
      displacementReferenceFrame: 0,
      displacementMic: true,
      displacementStyle: "3d",
      displacementScale: 1.0,
      displacementThickness: 0.08,
      displacementColor: "#e58b2a"
    }
  }
});
```

Reference mode is `"previous"` or `"frame"`. Style is `"3d"` or `"2d"`.
Vectors begin at each atom's currently visible position, repeat across the
displayed supercell, and keep their physical value when visual translation
moves both endpoints. The two frames must have compatible length units.
Use `describe().analysis.displacement.units` for the units of its statistics.

Changing `frame` also refreshes every enabled frame-dependent result: RDF,
per-atom colors, force vectors, displacement vectors, and frame-scoped
volumetric surfaces or planes. `describe().analysis.frameSynchronization`
reports the frame currently rendered by each result. A frame with no matching
volumetric grid hides the previous surface instead of reusing stale data.

In the GUI, the first trajectory RDF calculation prepares all ordinary-sized
frame/result combinations. Large frame/bin/partial-curve products retain a
bounded rolling window around the displayed frame. During playback, cached
curves replace one another without closing the Plotly drawer. While a frame
is pending, the old plot is hidden and graph-inclusive exports wait for the
current result. Confirm `describe().analysis.rdf.frame` and frame
synchronization after each requested frame.

## Volumetric And RDF Analysis

Use `load-volumetric` for VASP `CHGCAR`/`CHG`, `LOCPOT`, `PARCHG`, and
`ELFCAR`, or for Gaussian Cube and XSF grids written by Quantum ESPRESSO and
other DFT codes. VASP stem detection accepts `.`, `_`, and `-` suffixes, for
example `PARCHG_band_12`, `LOCPOT.vacuum`, and `CHGCAR-difference`. The path is
resolved inside the directory from which the GUI was launched:

```javascript
await ai.apply({
  operation: {
    name: "load-volumetric",
    path: "charge/CHGCAR",
    precision: "fp64"
  }
});
const state = await ai.describe({includePositions: false});
const densityId = state.analysis.volumetricDatasets.at(-1).id;
```

`load-volumetric` immediately displays the newest dataset at an in-range
default isovalue. Use `show-volumetric` to replace that default with an exact
scientific level, signed/single mode, colors, mesh detail, and opacity.

Use explicit `format` only when the filename is ambiguous. Accepted aliases
include `"chgcar"`, `"locpot"`, `"parchg"`, `"elfcar"`, `"cube"`,
`"qe-cube"`, `"xsf"`, and `"qe-xsf"`. Precision is `"fp32"`/`"float32"`
or `"fp64"`/`"float64"`. When omitted, loading uses the current **Import
precision** setting. Verify `precision` and `memory_bytes` in the returned
dataset descriptor. FP64 preserves double-precision values and uses twice the
grid memory.

Create an isosurface with a finite level and a dataset ID returned by
`describe()`:

```javascript
await ai.apply({
  operation: {
    name: "show-volumetric",
    datasetId: densityId,
    level: 0.015,
    surfaceMode: "signed",
    stepSize: 1,
    smearingSigma: 0.4,
    smoothingIterations: 6,
    opacity: 0.72,
    positiveColor: "#2a9d8f",
    negativeColor: "#d1495b"
  }
});
```

`surfaceMode` is `"single"` or `"signed"` and `stepSize` is `1`, `2`, or
`4`. A smaller step preserves more grid detail and takes more time.
Signed mode interprets `level` as a nonzero magnitude and requests
`+abs(level)` plus `-abs(level)`. If smearing leaves only one sign inside the
displayed scalar range, v_ase keeps that valid surface and reports
`partialSignedSurface: true`; it never silently invents the missing surface.
`smearingSigma` is `0` through `8` grid voxels and filters only a display copy
of the scalar field. It wraps periodic axes and reflects nonperiodic axes.
`smoothingIterations` is an integer from `0` through `30` and fairs only the
extracted mesh while keeping cell-boundary vertices fixed. Set either to `0`
to disable that stage. Smearing can change small-scale topology and the
displayed scalar range, so begin near `0.3` to `0.5` and verify the surface;
do not present a heavily smeared surface as raw data.
`opacity` is `0.05` through `1`; colors are six-digit `#RRGGBB` strings.
Invalid semantic values are rejected rather than rounded or clamped.

GUI opacity/color input and repeated `show-volumetric` commands restyle the
existing mesh immediately; marching cubes is rerun only when the dataset,
isovalue, sign mode, detail, smearing, or smoothing changes. Isosurfaces
repeat with `display.supercell` and move with visual translation. A physical
`set-supercell` operation repeats the stored volumetric grid as well as every
trajectory frame.
Identical mesh requests use a bounded per-dataset LRU cache. The complete
scalar grid stays in the backend and the browser receives an aligned binary
mesh, so agents must validate the dataset summary and mesh metadata rather
than attempting to transfer or decode the full grid through `describe()`.
`reset-coordinates` restores the originally loaded atom frames, cell, and
scalar grids together after a materialized diagonal supercell. Undo and Redo
retain the same atom/grid pairing.

After generation, `describe().analysis.volumetricSurface` reports
`renderedLevels`, `surfaceCount`, `triangleCount`, `displayMinimum`,
`displayMaximum`, `smearingSigma`, `smoothingIterations`, and
`partialSignedSurface`. The source dataset descriptor remains separate under
`analysis.volumetricDatasets`; comparing that descriptor before and after is
the API-level check that display-only refinement did not replace the source.
Bitwise source-array identity is enforced by the package regression suite
because the semantic API intentionally does not transmit full scalar grids.

Every dataset descriptor includes a fixed 256-bin `histogram` of raw values
and an `absolute_histogram` for signed-magnitude thresholds. The GUI draws the
appropriate distribution directly under the isovalue control. Histogram
counts sum to the source voxel count and remain unchanged when the isovalue,
surface mesh, or camera changes.

Add a scalar-field plane with a nonzero reciprocal-space normal:

```javascript
await ai.apply({
  operation: {
    name: "add-volumetric-plane",
    datasetId: densityId,
    planeName: "(1 1 0) section",
    hkl: [1, 1, 0],
    offsetAngstrom: 2.5,
    resolution: 512,
    colormap: "viridis",
    reverse: false,
    autoRange: true,
    opacity: 0.9,
    visible: true
  }
});
const withPlane = await ai.describe({includePositions: false});
const planeId = withPlane.analysis.volumetricPlanes.at(-1).id;
```

`hkl` defines the Cartesian normal through the reciprocal cell and cannot be
`[0,0,0]`. `offsetAngstrom` is the signed distance from the origin along that
unit normal. Here, origin means the volumetric dataset's stored grid origin,
not an inferred atom center or selection center. If omitted, v_ase centers the
plane in the displayed cell or supercell. `resolution` is `128`, `256`, `512`,
or `1024`. The backend clips the plane against the exact triclinic cell,
samples by periodic trilinear interpolation, and returns only a compact 2D
raster and polygon. A displayed supercell is sampled periodically without
materializing a repeated 3D grid.

To put the plane through atoms, pass `throughIndices: [16, 17]` instead of
`offsetAngstrom`. `hkl` stays fixed and the offset is fitted to those atoms by
least squares. One atom is enough. `update-volumetric-planes` accepts it too and
fits each listed plane along its own normal. Do not compute the offset yourself
or send both fields. Selecting atoms in the GUI keeps the edited plane
highlighted in the panel, but `interaction.planeIds` is then empty.

Edit multiple planes as one validated operation:

```javascript
await ai.apply({
  operation: {
    name: "update-volumetric-planes",
    planeIds: [planeId, secondPlaneId],
    colormap: "coolwarm",
    autoRange: false,
    vmin: -0.08,
    vmax: 0.08,
    opacity: 0.82
  }
});
```

Every supplied field is applied to every listed plane. An unknown ID, zero
normal, unsupported resolution/colormap, invalid opacity, or manual
`vmin >= vmax` rejects the entire edit. Use `remove-volumetric-planes` with a
nonempty `planeIds` list to remove them atomically. In the GUI, mixed values
for a multi-selection are blank until the user enters a common replacement.
The **Planes** panel is available in View mode, where hkl, signed distance,
resolution, colormap, range, opacity, visibility, and multi-selection edits
change analysis state without changing ASE atom coordinates. Edit-mode `G`
moves selected planes along their own normals and `R` changes their
normals/hkl. The number input, distance slider, hkl fields, and list label
track an active viewport transform. Interactive movement updates only the
selected plane rasters at low resolution; the configured full resolution is
restored after settling.

`describe().analysis.volumetricPlanes` reports each plane's ID, name, dataset,
visibility, hkl, offset, displayed-cell repetitions, resolution, colormap,
reverse state, automatic/manual range, resolved `vmin`/`vmax`, and opacity.
Verify that descriptor after add/update/remove, then inspect a render for the
cell-clipped map and selected perimeter.

Charge-density differences use a linear combination:

```javascript
await ai.apply({
  operation: {
    name: "combine-volumetric",
    datasetIds: [combinedId, fragmentAId, fragmentBId],
    coefficients: [1, -1, -1],
    resultName: "charge-density difference",
    precision: "fp64"
  }
});
```

`name` is reserved for the operation selector; `resultName` names the resulting
dataset. Never send duplicate `name` keys.
The source grids must have identical dimensions, cell, origin, PBC,
endpoint conventions, and units.
When `precision` is omitted, the output promotes to FP64 if any input is FP64;
otherwise it remains FP32. Do not resample or combine mismatched grids
silently. Use `remove-volumetric` with `datasetId` to discard a dataset.

`calculate-rdf` uses the structure's periodic axes by default. Full 3D PBC
reports `radial-distribution`, a slab or wire reports `periodic-pair-distribution`
in neighbors per atom per Å, and zero periodic axes report `pair-distribution`
with finite unordered-pair probability. Set `usePbc:false` to use Cartesian
distances and finite normalization. Explicit cutoffs may exceed the unique-MIC
radius and include every periodic image inside the sphere. The result reports `analysisKind`,
`title`, `normalization`, `requestedCutoff`, `cutoff`, `uniqueMicCutoff`,
`periodicImageExtent`, and `periodicImageSpan`:

```javascript
await ai.apply({
  operation: {
    name: "calculate-rdf",
    cutoff: 6.0,
    bins: 300,
    pairMode: "active"
  }
});
const result = await ai.describe({includePositions: false});
```

`pairMode` is:

- `"active"`: partial curves for currently enabled pairwise bond labels;
- `"selected"`: partial curves for active bonds whose two endpoints are both
  selected in the live GUI; selection changes update the label-pair filter,
  while each partial curve remains normalized over the complete structure;
- `"all"`: every distinct visual-label pair;
- `"none"`: total RDF only.

Supply `activePairs` explicitly when reproducibility must not depend on the
current bond panel or GUI selection, for example
`[["Cu_surface", "O_ads"]]`. An agent using `pairMode:"selected"` must first
select the intended atoms in the same live document. The total curve is always
present. Partial curves follow the conventional concentration relation:
for a binary system,
`g = c_a^2 g_aa + 2 c_a c_b g_ab + c_b^2 g_bb`.
`bins` must be between 8 and 5000.
For periodic RDF, the GUI adds a dotted `g(r) = 1` reference for the
homogeneous bulk limit. For a sufficiently large amorphous periodic model,
verify that the long-distance total curve fluctuates around one rather than
decaying with radius. For a finite pair distribution, verify that integrating
the total density over a full-distance cutoff gives one, including unordered
pairs exactly on the displayed cutoff, and that an explicit shorter cutoff
integrates to the fraction of unordered pairs inside it.

Export the calculated values without reading Plotly pixels:

```bash
v_ase api "$COMMAND_URL" export --save rdf.csv --params '{
  "format":"rdf-csv",
  "cutoff":6.0,
  "bins":300,
  "pairMode":"all"
}'
```

## Interface Theme And Personal Defaults

Appearance follows System, Light or Dark. Palette independently selects
Graphite (neutral default), Slate, Stone or Moss. These preferences affect only
interface surfaces and controls, preserving the scientific background, camera,
atom appearance and image profile, including an existing saved dark background.

```javascript
await ai.apply({operation: {
  name: "set-interface-theme",
  theme: "system",
  palette: "graphite"
}});
```

`describe().preferences.interfaceTheme` reports the stored preference, resolved
appearance, palette and persistence flags. `theme` is required; `palette` is
optional and retains the current selection when omitted. The GUI offers the
same choices in Settings ▸ Appearance (desktop Settings…, Ctrl+, / ⌘,), which
also holds the viewport defaults for new documents. Parent/editor frames update synchronously. Offline HTML preserves these
chrome choices independently of the scientific canvas background.

To make the current reusable visual setup the OS user's starting style for new
structures and tabs:

```javascript
await ai.apply({operation: "set-personal-visual-default"});
```

`set-personal-visual-default` stores appearance, bonds, lighting, viewport,
display replication, visual translation, render quality, and image-export
defaults. It excludes coordinates, trajectory data, cell contents, absolute
camera placement, and per-atom appearance overrides. Verify
`describe().preferences.personalVisualDefaults === true` afterward.

Deleting that preference is a low-freedom operation. Obtain explicit human
approval, then send the mandatory confirmation:

```javascript
await ai.apply({operation: {
  name: "restore-app-visual-defaults",
  confirm: true
}});
```

`restore-app-visual-defaults` deletes the saved personal default and applies
the built-in visual settings to the active tab without changing coordinates,
trajectory frames, or cell contents. Without `confirm: true`, v_ase rejects
the command. Portable `settings` export is separate and does not become the
OS user's automatic default merely by being exported.

## Rendering

`render()` uses the exact image-export camera and aspect ratio:

```bash
v_ase api "$COMMAND_URL" render --save figure.webp --params '{
  "format":"webp",
  "width":3840,
  "height":2160,
  "options":{
    "transparentBackground":false,
    "backgroundColor":"#ffffff",
    "includeGrid":false,
    "includeAxes":false,
    "includeCell":true,
    "scaleMode":"viewport",
    "sphereQuality":"ultra",
    "sphereQualityScale":1.25,
    "renderMode":"studio-shadow",
    "sunIntensity":2.4,
    "sunPosition":[8,-10,14],
    "sunTarget":[0,0,0]
  }
}'
```

PNG is the default. Use WebP for compact lossless output, JPEG for compact
opaque output, or PDF for a single raster page. Every format preserves
requested pixel dimensions; JPEG and PDF flatten transparency onto white.
`scaleMode: "physical"` requires `pixelsPerAngstrom`; `"viewport"` preserves
live framing.

The result includes data URL, MIME type, dimensions, byte count, camera, and
effective options. Decode and inspect it; do not crop a page screenshot.

## Export

```bash
v_ase api "$COMMAND_URL" export --params '{"format":"poscar"}' \
  --save POSCAR
```

Supported formats:

| Format | Output |
| --- | --- |
| `image` | PNG/JPEG/PDF/WebP, using render fields plus `imageFormat` |
| `video` | MOV/H.264, AVI/MPEG-4 or animated GIF |
| `poscar` | current structure |
| `pickle` | ASE state and valid SinglePointCalculator |
| `blender` | optimized Blender Python scene |
| `3dm` | Rhino scene, optional dependency |
| `obj` | OBJ/MTL/camera metadata ZIP |
| `html` | offline view-only 3D document; `.vase` recovery is optional |
| `project` | self-contained `.vase` project |
| `settings` | reusable visual settings without coordinates |
| `rdf-csv` | total RDF and requested partial curves as CSV |
| `commensurate-csv` | angle/area candidates, both strain definitions, atom counts, integer matrices, notation, and citations |
| `registry-csv` | complete `(hkl)` plane-lattice grid, integer and Cartesian bases, translation vectors, and metric metadata |

Standalone HTML:

```bash
v_ase api "$COMMAND_URL" export --save shared-view.html --params '{
  "format":"html",
  "width":1920,
  "height":1080,
  "embedProject":false,
  "options":{
    "includeGrid":false,
    "includeAxes":true,
    "includeCell":true
  }
}'
```

The returned data URL is one offline document with no CDN dependency. It
allows camera navigation and trajectory playback but exposes no editing or
settings controls. HTML uses the same export-camera composition as image and
video. Guide defaults follow current Objects visibility. `embedProject`
defaults to `false` for a smaller view-only file. Set it to `true` only when
lossless `.vase` recovery is required. In the human **Save Project** dialog,
the default compact output is `.vase`; enabling **Include interactive rendered
view** changes the output to `.html` and always uses embedded-project mode.
Decode the data URL, open it from `file://`, wait for
`document.documentElement.dataset.vAseReady === 'true'`, verify
`document.documentElement.dataset.vAseMode === 'view-only'`, and reject any
HTTP/HTTPS request before reporting success. For
embedded mode, also verify `window.v_aseStandalone.hasEmbeddedProject` and
reopen the written file with `v_ase gui FILE.html`.
When `includeGraph` captures a floating Distribution, reopening the editable
HTML in v_ase restores its curves, legend visibility and displayed bounds for
the analyzed frame. The offline Plotly chart switches curves with the active
frame. **Reset saved view** restores the camera, plot bounds and legend while
keeping that frame. The embedded viewer and per-frame curves are compressed
by Save and HTML export when gzip makes them smaller. The file contains its
own fallback decoder for browsers without native gzip support.
The document also carries the exact rendered frame as a static poster, so
macOS Finder and Quick Look can display it without executing JavaScript. On macOS,
verify the background thumbnail with `qlmanage -t -x`. The poster
contains only the Render Area frame: no v_ase logo, header, page margin, or
decorative border. Its optimized high-resolution raster and the adaptive
device-pixel-ratio WebGL canvas share one integer-sized viewport. In a browser
the first completed live frame automatically cross-fades over the poster
before camera input begins, without moving or resizing the structure.

Blender export keeps the Render Area camera when it is visible and otherwise
uses the viewport camera. The scene carries camera roll, effective zoom, Sun
source and target, materials, repetitions and the current trajectory frame.
Geometry Nodes instances and individual atom meshes use face smoothing.
Blender omits Energy and Distribution graph overlays.

Video:

```bash
v_ase api "$COMMAND_URL" export --save trajectory.mov --timeout 1800 --params '{
  "format":"video",
  "container":"mov",
  "width":1920,
  "height":1080,
  "fps":30,
  "interpolationMultiplier":2,
  "interpolationMic":true,
  "options":{
    "includeGrid":false,
    "includeAxes":false,
    "includeCell":true,
    "renderMode":"studio-shadow",
    "sphereQuality":"high"
  }
}'
```

For `N` source frames and multiplier `m`, output contains
`(N - 1) * m + 1` frames. Interpolation requires stable atom count, ordering,
elements, and labels.

## Multi-Document Control

On the workspace page:

```bash
v_ase api "$COMMAND_URL" documents
v_ase api "$COMMAND_URL" activate --params '{"sessionId":"SESSION_ID"}'
v_ase api "$COMMAND_URL" newDocument
```

Each document has independent structure, trajectory, display, camera, history,
and `.vase` output. Call `documents()` before switching.

## Scientific interpretation (0.3.1)

Trajectory `describe` with the structure/full profile reads stored properties
for the displayed source frame independently of whether force arrows are on.
`includeProperties:true` returns exact stored arrays; the compact structure
profile returns counts only. This never evaluates a calculator. If playback
changes the frame during the read, pause playback and retry. Saved visible
volumetric planes are sampled during document initialization before `ready`
completes, so the first project render includes their rasters.

- **Initial distributions:** random is volume-uniform; homogeneous uses greedy
  maximin on scrambled Sobol candidates through 1,024 entities and a bounded
  low-discrepancy sequence above that. It is correlated and supplies neither
  an ideal-gas ensemble nor a hard separation guarantee. Cartesian and
  fractional spacing are different metrics. Multiple entry species receive a
  seeded site permutation without changing label/entry order.
- **Repulsion:** default forces are the negative gradient of the harmonic
  overlap energy. Periodic interactions include all images inside the onset,
  including self images; the legacy `mic` option enables this periodic sum.
  Rigid molecules exclude reference intramolecular pairs, but interact with
  periodic copies. Python `max_force_norm` defaults to `None`; an explicit
  limiter breaks energy/force consistency. Exact overlaps use deterministic
  symmetry breaking. Inspect pair distances as well as `fmax`, because forces
  can cancel and a self-image overlap cannot relax at fixed cell. Repulsion is
  a geometry initializer, not a physical interatomic potential.
- **Commensurate cells:** host and guest periodic normals must align with
  global Z within `1 - abs(dot(normal,Z)) <= 1e-10`. Maximum principal stretch
  controls acceptance; Strain × atom count is a basis-dependent
  small-strain display descriptor. The bounded HNF/reduced-basis search is a
  published-method adaptation with a finite orientation set and 0.01° bucket
  ranking, not an exhaustive energetic interface search.
- **RDF:** bins must be integers from 8 to 5000. The final cutoff edge is
  inclusive within floating-point tolerance. All periodic images are counted;
  bulk partials reconstruct the total by concentration weighting. With the N²/V
  convention, an independent finite-N random cell has expected (N-1)/N below
  the unique-image cutoff. A finite no-PBC curve integrates to one only at a
  full pair cutoff. Partial PBC divides the directed image counts by the
  number of atoms and bin width. Its integral gives the mean neighbor count.
- **Fields:** combinations accumulate bounded FP64 slabs then cast once to
  output precision. Import FP64 before subtracting weak differences. For
  endpoint-inclusive integration, periodic closing planes are excluded once
  and finite boundaries have trapezoidal half weights. Gaussian sigma is in
  voxels, not isotropic physical Å; mesh smoothing is a display approximation.
  Disable both refinements to inspect the raw-grid surface. Neither changes
  source arrays, source integrals, or the inputs to a field combination.

## 0.3.2 deterministic video contract

`video` exports use indexed PNG frames and a raw frame encoder, not timed browser
recording. Every loaded/interpolated frame is encoded once; N source frames and
factor k produce (N−1)k+1 frames. Native width/height must be even integers in
64..8192; fps is 1..60 and interpolationMultiplier is 1..64. Output is opaque.
The result reports width, height, fps, frameCount, sourceFrameCount and
captureMode="indexed-png". Decode the file to check these values and both
trajectory endpoints. Do not accept an HTTP success response as frame-count
proof. A missing, duplicate, wrong-sized or out-of-order raster fails the
sequence. The original displayed frame is restored when export ends.

## Fixed colorscale targets and ranged animation exports

`set-atom-colorscale` with `scope:"selected"` always freezes base-atom indices.
Explicit `indices` select those targets; omission snapshots the current GUI
selection once. An empty target list maps no atoms. Reissue the operation to
retarget it. Delete/duplicate/repeat provenance updates targets; later clicks
and trajectory frames do not change them. Older saved selected scopes with an
empty list require explicit reapplication rather than live selection binding.

`video` accepts `container:"gif"`, inclusive zero-based `startFrame`/`endFrame`
(default whole trajectory), and boolean `loop` (true forever, false once).
Returned metadata includes the range, `sourceFrameCount`, `frameCount` and loop.
Continuous colorscale and radius scalars interpolate before mapping; categorical
scalars use nearest endpoints. GIF timing rounds to centiseconds. MOV/AVI retain
constant requested FPS. Output pixels are independent of display DPI and resize.

### Shared object visibility and GUI feedback

`display.showConstraints:false` hides FixAtoms/FixedLine/FixedPlane/Hookean
visuals in the viewport and output without altering stored ASE constraints or
`applyConstraints`. Grid/axes/cell defaults for rendering follow current Objects
visibility. A visible object can still be explicitly omitted by an export option.
Saved GUI image/video guide choices synchronize with Objects. Native export
options remain scoped to that export. Enabling force vectors through a scene
patch loads the requested frame's stored forces and settles readiness before
returning; it does not run a calculator.
The GUI marks pending scalar/catalog, radius, analysis and field work with
nonblocking section activity. Continue to use semantic readiness for exact
renders; a GUI activity indicator is not a revision barrier.

GUI selected appearance immediately creates or merges labels and folds selected
radius scaling into the label's Å radius. Existing `atomColors`, `atomMaterials`,
`atomOpacities` and `atomRadiusScales` API maps remain valid and separate. Changing
View/Edit mode propagates only actual identity edits and preserves unedited
per-frame elements, including trajectories with changing chemistry.

Rigid translation state snapshots are atomic with optimizer updates: poll the
mode status and `is_relaxing` together; a completed run must not report a mixed
`relaxing` status and `is_relaxing: false`.
