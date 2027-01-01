# Volumetric planes

To inspect the density along a bond, choose a plane through the bonded atoms and a third site off the bond axis.
Use **Analyze → Volumetric data → 2D slice plots → Add Plane** for a crystallographic cut.
Choose **Slice through selected atoms** to fit a plane through three or more
noncollinear atoms. Choose **Open 2D slice plot** to see the map and contours.
An amber outline marks the selected plane. Open another slice or a planar
average to compare them side by side. Choose **Graph settings** on a plot
to edit it in the right panel. **Reset graph view** restores its initial framing.
A section keeps equal distance scales on both axes, even when you zoom into
a narrow strip or resize the plot.

A linked section graph can use the viewport's repetitions or extend the
plane periodically to fill the plot. With three repeats along *a*, the
viewport shows images −1, 0 and +1. Four repeats show −1, 0, +1 and +2.
The offset remains relative to the original grid origin. Nonperiodic directions retain their
physical boundaries. For the heat map, contours, and density profiles, open [a section graph](charge-density-difference.md#explore-and-export-a-section).

## Example: move a section through the graphene field

Download {download}`graphene-pi.cube <assets/examples/graphene-pi.cube>`. Open it and select the dataset.

1. Hide isosurfaces to expose the plane. Add an **hkl = (1, 0, 0)** section.
2. Choose `coolwarm`, opacity **0.84**, and resolution **1024**. Set a fixed
   symmetric color range at ±30% of the field's maximum absolute value.
3. Drag the offset slider through the cell. The plane is clipped to the cell;
   its color changes because it samples a different part of the same field.
4. In View or Edit, select the plane and press `G` to move along its own normal.
   Press `R` to change its orientation. Confirm or cancel as for atom transforms.
5. Compare the live offset/hkl readout with the plane list before saving.

```{vase-animation} assets/readme_volumetric_plane.gif
:alt: A moving crystallographic section through the analytic graphene field.
:fallback: assets/readme_volumetric_plane.png

A moving crystallographic section through the analytic graphene field.
```


## Add planar sections

Open **Analyze → Volumetric data** and choose **Add Plane**. Each
plane contains:

- stable ID and editable name;
- dataset ID and visibility;
- a nonzero reciprocal-space `(h k l)` normal;
- signed distance from the stored grid origin in angstrom;
- settled resolution of 128, 256, 512, or 1024;
- a registered Matplotlib colormap and reverse state;
- automatic or manual `vmin`/`vmax`; and
- opacity.

`(h k l)` defines a Cartesian normal using the reciprocal cell. `[0,0,0]` is
invalid. The distance is measured from the dataset's stored grid origin along
that unit normal, not from an atom, selection, or inferred cell center. If no
offset is supplied, v_ase centers the plane in the displayed cell/supercell.

The backend clips the section to the exact orthogonal or triclinic displayed
cell and uses trilinear interpolation. Sampling wraps along periodic axes and
clamps finite axes at the last available sample. The browser receives the
sampled raster in the dataset's selected FP32 or FP64 precision, along with
the clipping polygon. Use FP64 at import to retain small variations around
a large baseline when the source stores sufficient precision.

![Cell-clipped hkl scalar-field plane](assets/readme_volumetric_plane.png)

### Edit one or several planes

Select plane rows with click or Shift-click. Shared values remain visible;
mixed values are blank until a common replacement is entered. One edit is
applied atomically to every selected ID. An unknown ID, zero normal,
unsupported resolution/colormap, opacity outside its range, or manual
`vmin >= vmax` rejects the complete edit.

The highlighted rows are the selected planes. **Remove selected** removes those
rows. The eye beside a row only shows or hides its plane, as in the Scene list.

### Fit the offset to atoms

Choose the plane and set its `(h k l)`. Then select one or more atoms in the
viewport and choose **Fit offset to selected atoms**. The direction stays fixed and the plane
moves to the mean height of the atoms along its normal, which minimizes the sum
of their squared distances to the plane. The message reports the RMS distance.
Selecting atoms keeps the plane highlighted in the panel. With several planes
selected, each one is fitted along its own normal. To fit the direction as well,
use **Slice through selected atoms** with three or more atoms.

Use **Fit Selected** to resolve the range from the selected plane data. Use a
fixed manual range when several planes must remain directly comparable.

### View and Edit mode behavior

Planes can be created and configured in View. This changes only analysis and
display state, never ASE atom coordinates.

In either View or Edit, click the plane in the viewport, then use these keys.

- `G` moves each selected plane along its own normal; and
- `R`, optionally locked with `X`, `Y`, or `Z`, changes the normal and `(hkl)`.

The distance, slider, `(hkl)` fields, and list label follow the live transform.
Interactive motion uses a lower-resolution preview, then restores the
configured settled resolution. A newly typed `(hkl)` becomes authoritative
immediately even if an older high-resolution request is still pending.


When the same field's isosurface is visible, its positive and negative levels appear as colored lines where they cross the plotted section. Drag the isovalue slider to move these lines and the 3D surfaces together. With Gaussian smearing enabled for that field, the section samples the same smoothed field as the isosurface. Planar averages and integrated charge still use the source data.

[Equations and parameter choices](methods.md)
