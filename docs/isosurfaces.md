# Volumetric isosurfaces

Open **Style → Volumetric data → Isosurface**. Choose a dataset and set
its level, colors and opacity. In **Scene → Volumetric data**, the group
eye hides all the surfaces together and restores the individual visibility
choices. Expand the group to change one dataset at a time.

See [charge density difference](charge-density-difference.md) for signed isosurfaces, independent thresholds and linked contour colors.

## Example: signed lobes around graphene

Download {download}`graphene-pi.cube <assets/examples/graphene-pi.cube>`. Open the Cube file in v_ase. It contains
a deterministic analytic field built from alternating carbon-centered pz-like
Gaussians. **It is not a DFT wavefunction or charge density.**

1. Select the imported dataset and enable signed positive/negative levels.
2. Set opacity to **0.56**, field smearing to **0.45 voxel**, and mesh smoothing
   to **7 passes**. Use blue `#258fbd` and pink `#dc5976` for opposite signs.
3. Find the histogram below **Positive isovalue** in the right sidebar.
   Drag the slider to the right until you can see the carbon atoms between
   the lobes. Move it left again to see the neighbouring lobes join.
   With **Same as positive** selected, the two signs share one threshold.
4. Inspect the source range and the surface's post-smearing range separately.
5. Save a project to retain the field and display settings.

```{vase-animation} assets/readme_volumetric.gif
:alt: The slider under Positive isovalue controls the size of the blue and pink lobes.
:fallback: assets/readme_volumetric.png

The slider under Positive isovalue controls the size of the blue and pink lobes.
```


## Create an isosurface

Open **Style → Volumetric data**:

1. Select a **Dataset**.
2. Enable **Show isosurface**.
3. Choose **Single level** or **Positive + negative**.
4. Set a finite **Isovalue**.
5. Choose mesh detail, colors, opacity, smearing, and smoothing.
6. Drag the level slider to update the surface. Use **Refresh** to request a new mesh.
7. Inspect the rendered topology from more than one camera direction.

A newly loaded nonconstant dataset is selected and displayed at an in-range
default level. Replace that preview value with the scientifically requested
threshold before publishing a result.

![Signed volumetric isosurfaces](assets/readme_volumetric.png)

### Single and signed levels

**Single level** requests one finite scalar level. **Positive + negative** uses
separate positive and negative colors. Set **Negative magnitude** to choose
a second threshold. Leave it blank to use equal magnitudes for both signs.

After field smearing, one requested sign may lie outside the displayed range.
v_ase retains the valid sign, marks the result as a partial signed surface, and
does not invent the missing mesh. Verify rendered levels and surface count.

### Comparing meshes

For quantitative work start with step 1, zero smearing and zero smoothing.
Record the level, sign, scalar units, origin, lattice and endpoint convention.
The mesh uses the x-fastest voxel ordering of VTK, with axes and winding
restored in Cartesian output. A nonplanar quadrilateral can have the same
four vertices and two different triangulated areas. The Lewiner algorithm
still resolves ambiguous cases topologically, so check connectivity as well
as vertices before comparing against classic marching cubes. Triangle winding
points toward increasing field, also in a left-handed cell, so a closed mesh
around a density peak has a negative signed volume. Surfaces cut by the cell
boundary must be closed before you measure a volume. Test grid convergence
independently.

### Mesh detail

The semantic mesh step is `1`, `2`, or `4`:

- `1` / **Fine** preserves the most grid detail;
- `2` / **Balanced** reduces work; and
- `4` / **Fast** is the coarsest preview.

Use the smallest step needed to preserve the features of interest. Repeating
the same dataset, level, sign mode, detail, smearing, and smoothing request
reuses a bounded mesh cache. Changing only color or opacity restyles the
existing browser mesh without rerunning marching cubes.

### Field smearing

**Grid smearing σ (voxels)** accepts `0` through `8`. It applies a Gaussian
filter to a display copy before surface extraction. Periodic axes wrap and
nonperiodic axes reflect at their boundaries.

Sigma is measured in grid steps, so equal sigma on differently spaced or skew
axes is not an isotropic Gaussian in physical Å. Use it as a display filter.

Smearing can merge small features or move an isovalue outside the displayed
range. Start around `0.3`–`0.5` only when grid artifacts require it, compare
against `0`, and do not describe a heavily smeared topology as raw data.

### Mesh smoothing

**Mesh smoothing passes** accepts integer `0` through `30`. It fairs the
extracted mesh after marching cubes while fixing cell-boundary vertices. It
does not smooth the source field. Use `0` to disable it.

### Renderer surface finish

**Render → Renderer → Quality → Surface finish → Isosurface** separately
controls subdivision (0–8) and display smoothing (0–100 passes). These finish an
existing extracted mesh without changing its isovalue or regenerating the field.
Both are disabled when no isosurface is visible; section planes alone do not
qualify. Start with subdivision 1 and 20 smoothing passes. Excessive subdivision
is rejected with a triangle-budget message; Cancel/Esc and Revert quality restore
the prior quality. See [quality and recovery](water-surface.md#renderer-quality-and-recovery).

### Colors and opacity

Positive/negative colors are six-digit hexadecimal colors. Isosurface opacity
is `0.05`–`1`. These are presentation settings and do not affect scalar
values. Isosurfaces follow display replication and visual translation with the
atoms.

Select a dataset, including a combined result, and use **Positive (+) color**
and **Negative (−) color** in the surface properties. **Scene → Volumetric data**
opens the same controls. A one-sided field exposes the color for its sign.
Each dataset retains its color pair when you switch fields or save a project.

## Inspect the result scientifically

The active surface summary reports:

- dataset ID and source range;
- requested and rendered levels;
- post-smearing display minimum and maximum;
- smearing sigma and smoothing passes;
- surface and triangle counts; and
- whether a signed surface is partial.

If only one lobe appears, compare both thresholds with the displayed
range after smearing. A threshold outside that range has no crossing.
To inspect small features, use the finest mesh and compare with zero
smearing and zero smoothing.
