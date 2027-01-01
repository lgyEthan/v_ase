# Volumetric data

The CO/Cu slab project is a reconstruction check. The separate Cu₂–CO
validation uses isolated valence densities, manual electrons per bohr³
and nonperiodic Cube grids. Keep arithmetic error separate from quadrature
error and avoid inferring charge transfer from the absolute integral.

Section plots keep equal physical scales on both axes after cropping, zooming or resizing.

## Contents

- [Scientific meaning and coordinates](#scientific-meaning-and-coordinates)
- [Isosurfaces and sections](#isosurfaces-and-sections)
- [Combining fields](#combining-fields)
- [Charge density difference and section graphs](#charge-density-difference-and-section-graphs)
- [Display-only surface finish](#display-only-surface-finish)

## Scientific meaning and coordinates

Inspect dataset ID, source quantity/units, shape, origin, cell, PBC, precision and
frame association. A synthetic signed field is not DFT charge or a wavefunction.
Voxel data stays in the backend; do not request or print complete grids to style
an isosurface. Signed fields may need positive and negative surfaces; density is
not automatically a signed wavefunction. Preserve units and provenance.

## Isosurfaces and sections

Triangle winding points toward increasing values before mesh smoothing.
For a density peak this points inward, even in a left-handed cell. Use a
closed mesh and state the orientation when reporting a signed volume.

Use x-fastest grid ordering when comparing with VTK. For quantitative checks
set step 1, smoothing 0 and smearing 0. Check triangle connectivity and grid
convergence. Never infer enclosed volume from an open mesh.

Style → Volumetric data provides import, units, individual signed surfaces
and combinations. Analyze → Volumetric data provides slices and averages.

Use discovered show-volumetric tools with explicit level, signed/single mode,
step size, smearing, smoothing, colors and opacity. Smearing is in voxel units;
level must cross the displayed field range. A frame can lack one signed crossing.
Inspect readiness/errors rather than pretending both surfaces were generated.
A backend-extracted isosurface is limited to 2,000,000 triangles. If it exceeds the limit, use a
coarser step size or a justified isovalue; do not silently change scientific data.
Coarse meshes retain domain endpoints but may miss unsampled features. Mesh
smoothing fixes finite outer boundaries and changes display geometry only.
FP64 fields are centered on the requested level before FP32 marching cubes;
this preserves resolvable variations above a large baseline.

A section plane is defined by nonzero reciprocal-space hkl and signed Cartesian
offset in Angstrom along the normalized Cartesian normal. These coordinates must
use the actual cell; hkl is not generally the Cartesian normal. Use stable dataset
and plane IDs. Plane resolution and scalar colormap/range are presentation choices.
The typed operations validate plane IDs and compatible edits.
Endpoint-exclusive periodic slices interpolate the final voxel back to the first;
finite axes stop at their last stored sample. Preserve the dataset's convention.

Plane selection is separate from atom selection. Deselect with
`vase_select_volumetric_planes(plane_ids=[])` if deselection is intended.
Publication export uses a neutral perimeter independently of selection;
`include_plane_borders=false` removes it. Never add/delete a dummy plane to change
the border. A scene patch can replace the explicit plane specification list.

## Combining fields

GUI: **Style → Volumetric data → Combine**.
Use **+ Add**, **− Subtract**, and **Exclude** per dataset. The **Scale**
multiplier retains weighted terms such as `A + B − 0.5 × C`. Verify the
expression and confirm equivalent quantities and units when unspecified.
The new dataset is selected with a signed surface if its range crosses zero.

`combine-volumetric` requires matching grid dimensions, cell, origin, PBC,
quantity, component, units and endpoint conventions. Known spin bases must
match. If a magnetization basis is missing, check the originating spin axes
(for example, VASP SAXIS) before setting `assumeCompatible` or accepting the
existing confirmation. The result distinguishes basis metadata from user
confirmation. Coefficients form a linear combination.
`result_name` names the result. Accumulation uses float64 slabs; choose retained
precision deliberately. A difference field is meaningful only with justified
alignment and compatible physical definitions. Combine frame-bound terms only
when they belong to one trajectory frame. The result inherits that frame
association and only displays on that frame. Frame-independent terms may
participate. Opening a multi-configuration VASP CHG creates a trajectory.
Appending it to an open trajectory attaches its configurations starting at
the current frame, in order. Each target frame must exist and match cell and
PBC. To compare fields from different configurations, first establish a
common reference grid and open one reference structure in a separate tab.
Import each single-configuration field individually into that single-frame
document so its frame binding remains global. Removing a dataset changes the
document; it is not necessary for a visual-only change.
Origins must agree within an absolute 1e-6 Å tolerance, independent of a common
translation; source precision and this alignment check are separate concerns.

## Charge density difference and section graphs

Use three co-registered total electron densities in e/Å³. Compute the total
minus the two frozen fragments with coefficients `[1, -1, -1]` and
`precision:"float64"`. Choose FP64 on import if the difference is small
relative to the source fields. Positive Δn is electron accumulation. In the GUI
use **Style → Volumetric data → Combine**. Select **+ Add** for the full system
and **− Subtract** for each fragment at scale 1. Exclude unrelated grids.
Click inside a planar average to pin its vertical line and 3D plane. The plot
stores references by lattice axis and distance in Å. Use the red minus at the
top of a line to remove it. Include graphs when exporting the viewport.
Open `v_ase/data/CO-on-Cu.vase` as a project for the original grids.

A plane's `plot` state in the scene description records whether its graph is
open and the selected view. Pass the plane object in the typed display settings to
restore its graph appearance. The plot's `extent` uses `cell`, `viewport` or
`periodic`. The periodic view extends only periodic lattice directions.
`lengthUnit` and `valueUnit` convert the plot and CSV; the saved
`volumetricLevel` uses the dataset's canonical units. In **Analyze → Volumetric data**, select a plane,
choose **Open 2D slice plot** and use G or R in the viewport. Each plane
can keep its plot open alongside `display.volumetricProfile`. Use `plot.cell`,
`plot.atoms` and `plot.labels` independently. Repeated image indices start
at −floor((n − 1)/2) on each axis. Keep offsets relative to the original grid.
A successful combination hides only its inputs. Exclude unrelated datasets
from the term list before validating dimensions and units. The graph samples the same
unmodified scalar grid, clips samples to the cell section and offers CSV
and PNG export. The density graph shows the planar mean in e/Å³, the cell
cross-section integral in e/Å, and cumulative charge in e. Profile distance
is measured along the reciprocal-cell normal.

The Planar average tutorial opens the bundled Cu(111) LOCPOT directly in a new tutorial document (40 × 40 × 504, float64).
For VASP LOCPOT, select **Planar average** to inspect the potential in eV.
Hover a point to locate its plane in the viewport. For slabs, select a
region under **Vacuum level** to show the corresponding shaded interval
and the mean and span from the original samples.

## Display-only surface finish

Renderer → Quality accepts `display.isosurfaceInterpolation` (integer 0–8) and
`display.isosurfaceMeshSmoothing` (integer 0–100). These change a display copy of
the extracted mesh, not the isovalue or scalar dataset. Fairing runs before
subdivision; the renderer allows at most 8,000,000 resulting triangles per surface
and 12,000,000 combined. GUI controls are disabled without a visible isosurface.
Use Style → Volumetric data to create/show one. See [water-surface.md](water-surface.md)
for progress, cancellation, recovery and scientific limitations.

For a CHG trajectory use the standard name or `vasp-chg`. Check the
zero-based frame and all 1, 2 or 4 components per structure. Do not
infer the spin basis from the channel names. For slab potentials a
single interval can cross the origin. When `wraps` is true combine
the high and low ends once. Report width, sample count and mean.
Keep distinct plateaus separate across a slope discontinuity.
