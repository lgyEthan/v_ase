# Trajectories

For the NaCl validation, each velocity seed supplies one trajectory
estimate. Overlapping lag windows and multiple time origins remain correlated.

## Contents

- Frames and properties
- Match indices and inspect energy
- Scalar coloring and vectors
- Movies and scientific fidelity
- Coordinate fidelity

## Frames and properties

Pause playback before an exact frame read, edit or render. Frames are zero-based;
the GUI may label them from one. `set-playback` controls movie playback; it
stops on the last frame unless `loop: true` (GUI **Repeat**);
`vase_pause_playback` is the typed pause shortcut. Use `vase_frame_properties` and
`vase_atom_scalar_catalog(frame=...)` to discover stored arrays and field IDs.
Never guess array syntax: the catalog may return an ID such as
`array::synthetic_response::scalar`. The native/CLI query returns data directly;
no separate HTTP fetch is needed on the current interface.
For human keyboard navigation, plain arrow keys orbit/tilt the camera;
Option+Left/Right on macOS or Alt+Left/Right on Windows/Linux steps only the
selected timeline. Space toggles its playback. Editable fields retain their
native arrow behavior. Agent tools should set the frame explicitly.

Read a scalar's values/range only when needed. Stored forces and charges are
stored data, not a request to evaluate a calculator. Missing values are missing,
not zero. `all_frames` can be large; prefer a range query or the relevant frame.

## Match indices and inspect energy

To add a frame in the desktop editor, right-click the viewport or timeline
and choose **Duplicate to next frame**. Copy before making the next geometry
edit. **Duplicate frame to end** appends instead. The copy becomes active.
The desktop shortcuts are Command/Ctrl+T and Command/Ctrl+Shift+T. These are
editor controls for changing the loaded trajectory.

In Edit structure, **Delete frames** removes a closed range of source frames.
Keep at least one frame. **Interpolate frames** inserts linear ASE images per
adjacent pair. The count includes both endpoints. For source frames 1–5 and
five images per pair, 12 new structures are inserted in four gaps. Original
frames are large dots on the slider. Inserted images have teal rings on a
teal interval. With repeat off, stepping stops at both ends. An orange branch
links the relaxation to its source. During review, source playback previews
the trial’s final positions there. The advanced tutorial uses two EMT-relaxed
endpoints to prepare a path for an external NEB calculation. Check
atom correspondence first. MIC defaults off and applies to periodic axes
only. New images have no measured forces or energies. This timeline edit is
separate from video interpolation and from a relaxed NEB path.
One Undo restores the prior trajectory and stored results.
For `interpolate-frames`, call `vase_interpolate_frames` with the current
`expected_document_id` and `expected_revision`, zero-based inclusive
`start_frame` and `end_frame`, and `images` including both ends.
Leave `apply_constraints` unset to check conflicts, and specify `mic` explicitly.
Stop playback, verify frame count and re-describe before another edit.

The **Selected atoms → Apply to** control defaults to **All frames** when
frame counts and element compositions match and the selected indices have
matching elements, effective labels and any available atom IDs. Differences
outside the selected labels are allowed. The eligibility check follows edits,
frame deletion and Undo/Redo. **Current frame only** requires confirmation
and invalidates label-dependent RDF and Polyhedra results on success.
Saved energies, forces and frame-specific assignments remain associated
with their structures. Explicit scope preference is saved in the project.

In **Per-label appearance**, rename the row to replace its label by name
across all frames, including trajectories with inconsistent index layouts.
Rules and display settings move with a rename. A confirmed merge uses
the destination's settings. Expand a row to delete it. A label with usage
in any frame requires a destination for its atoms. A globally empty label
remains reusable until explicitly deleted.

In **Edit structure**, click **Match atoms…** on the timeline, choose
**Edit → Match trajectory atom indices…** in the document menu, or search
for `permutation` or `atom order` in **Find tools**. Choose a method and confirm
with **Match indices** to assign atoms
by element against the first source frame. Every frame must have the same
element multiplicities and coordinate units. When frames declare an ID array,
the common ID set and element per ID must agree, and IDs determine the assignment.
The two periodic modes use matching periodic axes and cell vectors. SOAP
requires positions in Å. **Minimum image** uses the reference cell and its
PBC mask. **Cartesian distance** uses direct distances. **SOAP + translation**
uses DScribe environments to propose translation candidates and ranks their
minimum-image assignments by species-balanced RMS, then applies the chosen
shift and permutation. Minimum image and Cartesian distance preserve stored
coordinates and results under permutation. The SOAP method clears
geometry-dependent results for translated frames. One Undo restores the original
geometry, atom order and results. DScribe is bundled on desktop and available as the
`soap` extra in Python.

**Overlays → Energy graph** uses stored energy in eV, with the saved NEB path
length when available. Missing values are gaps. The graph marker follows loaded
frames. Click or drag the graph to seek, drag its header to move it, or resize
at its lower-right corner. Resizing can snap the right or bottom edge to the
corresponding edge of another floating graph. Click the graph, its header or
its Scene row to open the shared **Graph settings** inspector. Select samples,
ASE fit or tangents in **Data series** to change the legend name, lines or
markers. Background, grid, cursor, font and tick labels are graph-wide. **Axis
limits** controls each bound and applies valid limits as you type. A blank
bound stays automatic. The viewport and HTML graph show the requested range.
Graph appearance can be saved as a named preset.
The inspector can also save the background as a per-user default for new
documents. **Export image** saves the styled graph as PNG and **Export CSV**
saves the numerical values, including any enabled fitted or tangent series.

The optional **NEB** inspector section fits the loaded band or its last
selected number of images with ASE's `fit_raw`. It uses stored energies
and per-atom forces with common atom order. Declared particle IDs must match
row by row. Use the trajectory matching tool before fitting a shuffled band.
Without IDs, verify correspondence manually. The fit applies no additional restraint
energy or forces. **Minimum image (PBC)** is enabled by default, requires
compatible periodic cells, and uses one continuous path for distances and
tangents. Set `energy_overlay.neb.mic` to `false` to use the stored Cartesian
image sequence. Choose this option separately from atom-index matching. Enable
the fitted line and force tangents independently. Tangent length scales about
the image and preserves the slope. The fit uses its own path in Å and keeps
the source frame indices for scrubbing.

The typed `vase_apply_scene` display patch accepts `energy_overlay` with
`style`, `layout`, `axes` and `neb` fields. Use the full display schema for their
bounds. Set `vase_export_html(options={"include_graph": true})` to include
the graph explicitly. The preview, poster and interactive view use the same
placement relative to the exported frame. Opening the export dialog pauses
the trajectory. The Energy marker and timeline stay synchronized offline.
An already calculated Distribution joins the export when it is floated.

## Scalar coloring and vectors

**Home** and **End** jump to the ends of the selected timeline. The Scene
navigator opens Overlays by default and offers Energy graph for saved energy on a trajectory, Displacements
for trajectories, Force vectors when available, and Water surface for detected
H₂O. The entries follow changes in the loaded data.

Use the discovered `set-atom-colorscale` tool. Set field, map, range mode, scope
and bounds explicitly when comparing panels. Fixed bounds support cross-frame
comparison; per-frame automatic bounds can hide magnitude changes. Keep user
labels separate from array IDs and chemical elements. Preview custom maps only
when requested; named maps are discovered through the colormap catalog.
For comparable atom sizes, use `set-atom-radius-mapping` with
`rangeMode:"trajectory"` and `fit:true`, then inspect the locked limits.
Interpolated video samples interpolate continuous raw scalar values before
mapping; tags/flags/masks use the nearest endpoint and missing properties use
factor 1 with an explicit unavailable status.
Optimization frames derive coordinate factors from displayed optimizer
positions. A stored property absent from that optimizer frame uses neutral
factor 1; it must not borrow a same-index value from the loaded trajectory.

Displacements depend on reference frame, coordinate convention and MIC choice.
Set those controls explicitly and refresh displacements for the intended frame.
A displacement arrow is not a force or an MD-derived trajectory unless the source
actually supports that interpretation. Force-vector tools use stored force data.
Use scene readiness to confirm that frame, scalar colors and vectors are current.

## Movies and scientific fidelity

Loaded source trajectories and temporary optimization trajectories are distinct.
Exported interpolation adds display frames; it does not create simulated dynamics.
Use explicit interpolation/MIC/FPS settings. Movie dimensions must be even; use
the export schema for bounds. Scientific array identity, frame count and cell/PBC
must survive visualization-only work. Use a project or appropriate ASE format
when scientific data must remain editable.
MIC interpolation chooses a nearest lattice image in the midpoint cell metric
for the whole frame interval, then interpolates each endpoint's fractional
coordinates and cell. It searches periodic rows only; componentwise rounding is
insufficient for skew cells. Singular endpoint cells retain Cartesian fallback
with `micApplied=false`. Search limits (10,000 candidates/atom; 2,000,000/frame)
raise an error; use a reduced cell or explicitly disable MIC when appropriate.

Fast LAMMPS display streams use FP32. Loading an ASE frame for edits or scientific
export rereads numeric values in FP64, with exact int64 atom/molecule identities.
Large IDs must not be recovered from scalar display colors or FP32 positions.
Global calculator tensors/vectors are not per-atom scalar fields just because
their leading dimension happens to equal the atom count.
LAMMPS orthogonal, restricted and general triclinic boxes preserve their
Cartesian origin. Inspect `cellOrigin` in semantic structure state (raw JSON:
`cell_origin`); it also positions cell guides and interpolates between frames.
The general `abc origin` header can omit boundary flags; such files use finite
boundaries unless the user explicitly sets PBC. Fast View requires stable types;
for changing species reopen in Edit with the safe reader. Rejected frame loads
preserve the previous frame and return an actionable error.

## Coordinate fidelity

Browser frame transport requests float64 coordinates for both cached and streamed
trajectories. For direct binary coordinate requests set `precision=float64`.
The default float32 preview can round small changes at large offsets.
Scientific edits and project/structure exports preserve the original
double-precision values. Scalar/vector visualization buffers may use float32;
this does not replace original per-atom arrays in scientific exports.

Colorscale selected scope is fixed at application time, like radius scope. GUI
First/Last source frames use 1-based inclusive values; semantic animation export
uses inclusive 0-based `startFrame`/`endFrame`. GIF `loop:false` plays once;
`loop:true` loops forever. Coordinates, colors and radii commit together during
playback; the previous canvas stays visible while scalar data loads.

Committed physical edits invalidate cached trajectory positions, including
requests started before the edit. Frame switching and animation export must
retain those edits in the original source frame; read structure positions after
a roundtrip when validating a scientific workflow. A selected scalar field is
retained if one frame omits it: missing values use the base appearance, while the
field and locked range remain available for subsequent frames.

Stored-force visualization lives in **Style → Vector layers** (visibility, arrow style,
scale, thickness, color and frame-specific availability). It only reads stored
values; it never runs a calculator. **Analyze → Displacements** retains reference
comparison, MIC and statistics because those derive data from frame pairs.

A single-frame structure or frame 0 in previous-frame mode has no displacement
comparison: the GUI reports availability, clears old arrows and completes scene
readiness. This is not stale data. Actual failed requests still block readiness
and report the error. Stored force vectors refresh after physical edits.

Internal desktop tabs use Command+Option+Left/Right (Mac) or Ctrl+Alt+Left/Right
(Windows); Command/Ctrl+1–8 selects a positional tab and 9 the last. These are
distinct from Alt/Option-only frame stepping. Browser reservation can limit
internal tab chords. GUI deletion in Edit asks current/all frame scope;
semantic `delete-selection` defaults to current and must explicitly use
`frameScope:"all"` for identical-index deletion across every frame. Missing
indices in shorter frames are skipped, even when elements change. Undo restores
the whole chosen scope, including labels, arrays and constraints.

## LAMMPS and diffusivity

All shared particle ID arrays must be unique and imply the same row mapping.
For wrapped dumps, incomplete image triples are an error. Never fill missing
flags with zero. Select the physical periodic axes for minimum-image
interpolation. A finite vacuum vector cannot wrap a displacement.

For a dump, keep the unit style unknown unless the header or the operator
provides it. A type ID is an arbitrary identifier. The GUI accepts a
companion data file at open time or later via the LAMMPS button. Review
the ID checks and conflicts. Keep time-varying dump fields and distinguish
simulation masses from reference masses. Static bonds are topology records.
Do not execute user input scripts.

Use Python v_ase.trajectory_analysis.LammpsFrames for indexed read-only
analysis, or edit=True for variable layout. Use compute_msd and fit_msd
from v_ase.msd. The GUI under Displacements and the offline command
python -m v_ase.trajectory_analysis expose the workflow.
The read-only `vase_calculate_msd` query uses stored data and a zero-based
`frame` for the cohort (current by default). Choose `label`, `element` or
`indices`, `mic`, `axes` and `origins`. Supply `frame_interval_fs` only
for a verified saved interval. Partial or irregular timestamps must be fixed
at the source. Omit both fit bounds for the curve alone. For 1–10 ps in
the Cl example set `fit_start=3`, `fit_end=21` (one-based lag points).
The LAMMPS data attachment still uses the GUI or offline CLI.
Check identities, coordinate units, saved interval, PBC, axes and fit interval.
MSD keeps the original movement of the selected atoms. Do not remove a mean
translation. Open MSD plot shows the curve alone. Enable Fit diffusivity to
start with 1 through the last frame, then choose a linear interval. At lag k,
all origins averages T−k frame pairs, so the final lag uses a single pair.
For the CLI omit --fit for MSD alone. For molten-NaCl.traj, use --label Cl --fit 3 21 for 1–10 ps at 500 fs.
When the LAMMPS tutorial is active, the editor owns its settings dialog.
Close or cancel without committing and continue with Next to review again.
A drag inside a 2D slice selects an arbitrary rectangle with equal axis scales.
Supply unwrapped Cartesian coordinates for changing
cells and disable MIC. Report slope, intercept, log slope and fit sensitivity.
Do not present a high R² alone as evidence of a transport coefficient.

In the LAMMPS tutorial, edit the two Label fields in the same settings
dialog. Type 2 and Type 3 both map to oxygen from Masses comments. Keep
the example's 500 u for Type 3 and apply once to all 11 frames. The labels
are grouping names. Original type IDs stay intact.

Integer step counters require exactly uniform positive strides. A missing
TIME record cannot inherit the timestamp of another frame.
