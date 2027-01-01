# Deterministic rendering

## Contents

1. Minimal display edits
2. Exact bonds and appearance
3. Camera and crop
4. Selection and final rendering
5. Model-output figures

## Minimal display edits

Start with the compact scene snapshot. Preserve accepted orientation, framing,
colors, radii and scientific data unless the user requests their change.
For flat atoms with hidden bonds use the initially loaded `vase_style_scene`:
`atom_display_mode="2d", show_bonds=false`.

On WebGL context loss, check that the scene has recovered before repeating
the capture. If the buffer cannot match the requested dimensions, report
the limitation. Preserve the requested output size unless a change is authorized.

`vase_style_scene(show_atoms=false)` hides atom glyphs while retaining enabled
bonds, constraints and cell guides. Set `flat_outline_width` in Å for the
shared width around flat atoms and along bond ribbons. Bond thickness sets
the full ribbon width. Atom and bond segment quality remains available in
flat mode.
Do not load coordinates, all appearance profiles or every tool schema for this.

## Exact bonds and appearance

Visual bonds are a drawing policy, independent of calculator interactions.
Hiding bonds changes visibility only. A label-pair allow-list is a different
request: use `vase_configure_bonds` with explicit pairs and
`disable_unspecified=true` only when policy replacement is intended.

For exact edges use `index_pairs`, preserving existing cutoffs/ranges/styles.
Resolve atoms through current scene/structure state; do not copy example indices.
A full manual-edge list can also be set within a scene patch with
`bond_mode="manual"`, `manual_bond_pairs=[...]`, and `show_bonds=true`.
An off-crop edge remains a configured edge. Use `visible_only=false` when checking
that all other atoms are unbonded. Pixel agreement alone cannot prove the graph.

Renderer segments resolve global, label-pair and endpoint appearance. A global
fallback need not equal a pair override when the override supplies the requested
style. Keep effective colors/materials/thicknesses correct instead of chasing an
irrelevant fallback representation. `clear_endpoint_overrides` is appropriate
only when explicitly replacing those overrides.

## Camera and crop

Orthographic canvas axes use their full visible guide depth during drawing,
including points behind the nominal eye. This does not modify saved camera
position, near/far values or framing, and atoms retain normal depth occlusion.
Regression checks must inspect canvas pixels in oblique cell-axis views, not
just camera state or the separate XYZ gizmo. Exact PNG/HTML rendering uses the
same renderer and respects axis visibility and `includeAxes`.

In world lock, a middle-button orbit shows the saved render plane immediately.
Click the camera icon to look through it again. This leaves the export pose intact.

Use the snapshot's `render.source`, camera and output dimensions. The viewport,
stored Render Area and image-export profile can have different cameras. Preserve
the actual export source for an accepted figure. `camera_source="explicit"` on
render requires `options.camera`; otherwise use auto, viewport, render-area or
image-export as the task requires.

For new composition discover `vase_compose_view`: define view normal, screen up,
anchor/target and fit extent from structure geometry. Prefer a deterministic
composition to repeated orbit/zoom guesses. For an orthographic export, output
height and `ortho_scale` determine scale; output dimensions determine aspect.
In the human viewport, select the camera and press **S** then **X/Y/Z** to
resize along a projected axis. **Fix ratio** in **Render area & scale**
couples the dimensions when enabled. A depth-axis scale changes magnification.
The snapshot accounts for display translation and periodic replicas.
Physical px/Å belongs to the output profile. In the human Renderer panel,
editing **Output scale** magnifies both the canvas and output by the same
factor, with atom radii and coordinates preserved. Viewport framing keeps
the camera span when the output height changes. Physical scale keeps the
specified px/Å. For semantic calls, set the viewport camera and output
options explicitly. Image, video and editable project HTML retain their
own profiles. Canceling a one-off export preserves the saved profile.

## Selection and final rendering

Publication rendering is the default. It suppresses atom-selection outlines and
uses neutral plane borders while retaining scientific constraint markings.
`selection_appearance="interactive"` preserves selected appearance; it is not a
screenshot of GUI panels. `include_plane_borders=false` omits plane perimeters.
Plane selection is explicit in `interaction` and the optional plane section.

Check readiness and state, render at the requested dimensions, and inspect the
returned artifact with `vase_inspect_image`. Use a draft only if composition is
uncertain. If a render differs with the same camera, inspect selection, effective
styles, readiness and source before changing unrelated settings. Never create
and remove dummy scene objects as a selection workaround.

Raw `apply.camera` accepts standalone `ortho_scale`, `fov`, `zoom`, `near` and
`far` settings. If combined with `fit`, these explicit optical settings apply
after fitting; an orthographic `ortho_scale` is the full vertical span in Å.

## Model-output figures

Preserve the generated structure, prompt, seed/candidate and checkpoint revision.
Check source hashes and task-specific structural validity before selecting a
figure. Label any finite display copy and record its periodic image offsets,
source indices and equivalent origin/basis transformation. Verify periodic
distances and volume; a render fingerprint alone compares only the loaded
display copy. Do not replace model coordinates with the paper's reference.

Follow the reference's atom mode and bond visibility. A no-bond panel needs
`style-scene(show_bonds=false)`, then a snapshot check for `showBonds=false`
and zero rendered base edges. Do not call `configure-bonds` merely to hide them.

One-off `render` dimensions/options are not a saved-project output profile.
Export settings, update the raw `settings.imageExportProfile` with dimensions
and exact render options, and use guarded `load-settings` before project export.
For fixed Studio lighting, set `options.renderModeSelection="studio"` instead
of `current`. Keep a fixed Render Area camera. Check the scientific fingerprint
again, reopen the project, and render with omitted arguments to exercise the
saved profile. Compare dimensions and pixels in the same renderer environment;
do not imply cross-driver bitwise determinism. A scene transaction returns a
top-level `revision`; a legacy describe returns `collaboration.revision`.

Original figure comparison and new-sample visualization are distinct claims.
Identify samples and cite the reference, while keeping captions clear when
the exact published coordinates or generation seed were unavailable. Preserve
formula/structure discrepancies as provenance rather than editing atoms to
fit a printed label. Curated successful examples do not establish a model's
overall success rate or physical stability.

## Batch rendering

Save a project with the intended viewport plots. Run
`python -m v_ase.render_job scene.vase job.zip --frames all` in an environment
with Playwright Chromium. Unpack it and run `python3 render.py --device CPU`
with standalone Cycles and Pillow. Each frame has a corresponding transparent
v_ase annotation layer. Check the selected device inside the GPU allocation.
Use `V_ASE_RENDER_THREADS` to cap CPU use. Desktop Cycles defaults to at
most two threads. The included `render.slurm` and `render.pbs` examples
request one GPU and run the first packed frame with one CPU thread.
The optional `--engine spheres`
uses HIP or CUDA for opaque atoms with an orthographic camera.
