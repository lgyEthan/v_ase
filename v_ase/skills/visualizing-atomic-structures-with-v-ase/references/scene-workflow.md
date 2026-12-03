# Scene workflow

## Contents

- [Inspect the actual figure](#inspect-the-actual-figure)
- [Patch related visual settings](#patch-related-visual-settings)
- [Completion and failure](#completion-and-failure)
- [Polyhedra](#polyhedra)
- [Human lighting controls](#human-lighting-controls)

## Inspect the actual figure

`vase_scene_snapshot` defaults to a short summary, including the camera source,
image dimensions, rendering readiness and interaction state. Geometry is opt-in:
`sections=["atoms","bonds","planes"]`. Filter by element, visual label or base
index. Coordinates include the display translation and periodic cell offsets.
The `screen`/`pixels` fields refer to the output canvas, not the GUI chrome.
`render.outputCamera` also reports the projection after physical-scale and output
aspect adjustments; `render.camera` identifies the source camera configuration.
Visibility is enabled geometry intersecting the camera frustum; transparent
compositing and occlusion still require the final image.

Pages contain `total`, `offset`, `limit` and `nextOffset`. Send the returned
`sceneFingerprint` as `expected_scene_fingerprint` for subsequent pages. A scene
change rejects continuation; restart at offset zero. A geometry request scanning
more than 200,000 references is rejected with filtering guidance. The default
summary remains available. Commensurate proposals are explicitly identified;
base indices must not be mistaken for proposal row indices.

## Patch related visual settings

Discover `vase_apply_scene`; provide the inspected document/revision and a typed
`patch`. A two-setting edit uses one patch. `display` exposes the existing typed
visual settings, so a patch can coordinate atom style, exact manual edge lists,
colorscales, displacement presentation, surfaces, planes, camera and frame.
Use existing dataset and field IDs. Stored scientific arrays are not accepted.

The initially loaded `vase_style_scene` is the short-schema entry point for common
toggles, atom mode/scale and background. It uses the same transaction internally.
Use it directly for simple edits instead of loading the full display schema.

Omitted fields survive. Label/atom/pair maps merge, preserving unmentioned entries
and unmentioned fields in existing style entries. Arrays are replacements:
provide the complete intended `manual_bond_pairs` or `volumetric_planes` list.
`map_mode="replace"` makes a supplied map an explicit replacement, including {}.
Do not change global bond style merely to override pair styles; inspect the
resolved segment appearance. To hide bonds use `show_bonds=false` only.
The Scene Bonds count remains tied to the current bond topology when its
drawing is hidden. Inspect rendered edge counts to verify visibility.

`plane_selection={"plane_ids":[]}` deselects planes explicitly. `clear_selections`
clears all selection types; do not combine it with explicit selection fields.
The raw operation is `select-volumetric-planes`. Selecting nonempty plane IDs
follows GUI rules and clears atom selection and the light handle. Do not combine
an atom selection with a nonempty plane selection in one `apply-scene` patch.
Publication export neutralizes selection appearance without changing selection,
which is preferable when selection also defines a colorscale or analysis scope.

An ordinary semantic selection has bulk intent even with two to four atoms.
For deliberately ordered measurements set `selection.intent="measure"` with
two to four explicit indices/references in order. Label-based or marquee
selection does not infer an order; the default summary is the selection count.
This transient intent is not a physical or persisted project property.

The optional `display.atomRadiusMapping` has `enabled`, scalar catalog `field`,
`valueTransform` (`identity`/`absolute`), locked `min`/`max`, `rangeMode`,
`minMultiplier`/`maxMultiplier`, `exponent`, and `scope`/frozen `indices`.
Saved radius and colorscale indices persist when trajectory frames change count
or chemical elements. Missing indices are skipped, not removed; a project saved
on a short frame retains them. Full-trajectory range scans accept indices absent
from the current frame. Structural delete/duplicate/repeat still remap by provenance.
Its factor is applied after the manual global/label/index radius settings.
GUI colorscale target changes preserve the chosen range mode and manual bounds;
the Fit buttons explicitly recompute the bounds.
Zero hides a glyph without deleting its scientific atom. Discover field IDs
through the atom-scalar catalog rather than guessing a charge or occupancy name.
Use `set-atom-radius-mapping` for an atomic field/scope/range fit; `minimum` and
`maximum` are required for a deliberately manual range. Read the focused
appearance state after applying to verify the effective mapping and ready
frame. A positive final Å radius cannot be applied to an atom whose mapped
factor is zero until the mapping is changed or disabled.

## Completion and failure

The transaction validates before editing, waits for tracked rendering work, and
records one scene undo step. Interactive input is held during the transaction.
On failure it restores the prior visual/frame state and reports `rolled_back`;
if restoration also fails it reports `unknown` and requires inspection.
The receipt provides applied requested values, changed paths, readiness and a
new revision. Receipts may explicitly truncate large values or long change lists.
Do not describe every profile after a complete small receipt.

`vase_undo`/`vase_redo` restore scene transactions as one unit. Physical mutations
remain separate dedicated tools, with their own scientific validation and history.
Use `vase_scene_readiness(wait=false)` to monitor pending work without reading
geometry. Exact capture requires paused playback and settled requested overlays.

## Polyhedra

`configure-polyhedra` controls independent coordination rules. Style's Polyhedra
properties report resolved face color/opacity and exact vertex image references;
use a small page and preserve the scene fingerprint across pages. Rendering waits
for the current geometry; style-only changes reuse it. Read the polyhedra reference
for degeneracy, explicit vertices and export behavior.

## Human lighting controls

Open **Camera**, then its sphere button for **Render Lighting**. Its panel is
anchored outside the toolbar's scrolling region, stays inside resized windows,
and scrolls internally when height is limited. Opening focuses the Renderer
selector; Escape or the close button closes it and returns focus to the trigger.
It opens below the viewport toolbar and leaves the orientation widget clear.
In a short window it can use the inspector side, and it stacks fields in a
narrow column.
Clicking elsewhere closes it without changing lighting. Opening/closing this
panel does not modify the scientific document; choosing a lighting mode does
change shared display state. Agents should continue using typed lighting fields
and inspect the current revision before refining a person's changes.


Use `display.latticeAxes` with `auto`, `on`, or `off` to control the lower-left
lattice compass. `display.atomIndexLabels` accepts `off`, `index`, or `symbol`.
For centered viewport labels, `index` defaults to `atomIndexNumbering: "ase"`
and `symbol` defaults to `"element"`. An explicit numbering setting overrides
the default. Both start at zero and use the active ASE row order. The viewport **Measure** tool records
ordered visits, including repeated atoms. The semantic selection API uses
distinct references. Render images with the saved camera to include visible
measurement guides.
