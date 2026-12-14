# Displacement and force vectors

A displacement compares two configurations. A force comes from the
calculation stored with a single frame. Open **Style → Vector layers**
to see which data the current frame contains.

## Displacement analysis

Open the [C₆₀ lesson](tutorials/displacement.md) or download the
{download}`eight-frame trajectory <../v_ase/data/tutorial/C60_contraction.traj>`.
The cage shrinks a little in each frame. To compare the last step with the
whole contraction, keep frame 8 in view and change the reference.

1. Open **Analyze → Displacements** and turn on **Show vectors**.
   **Previous frame** compares frame 8 with frame 7. Check that all 60
   carbons match.
2. Choose **Specific frame**, enter **1**, then set **Arrow origin** to
   **Reference position**. Look at two carbons on opposite sides of the
   cage. Each moved toward the center.

![Displacements of the 60 carbon atoms from frame 1 to frame 8](assets/surface-analysis/c60-inward.png)

### Which atom is which?

v_ase pairs atoms by a shared array of unique particle IDs and checks that
the elements agree. If neither frame has IDs, it compares rows in order.
The two frames must then have the same length and element sequence. Swapping
two atoms of the same element can go unnoticed, so check the row order
before you interpret a large displacement.

### Motion across a periodic boundary

The displacement is the current position minus the reference position.
**Minimum image** uses the current cell to find the closest periodic copy
of the reference site. This works for a short hop across a cell boundary.
To follow diffusion over several box lengths, use unwrapped coordinates
or image counters from the simulation. Check that both frames use the same
units, especially with LAMMPS files in reduced Lennard-Jones units.

![Displacements in a periodic trajectory](assets/readme_displacement.png)

## Stored force vectors

Open **Style → Vector layers** and turn on **Show layer** under **Stored
forces**. Choose 3D/2D style, length scale, thickness, and color.

Force arrows use only values already stored on the active frame in an ASE
array or calculator result. The layer does not recalculate forces when
you edit coordinates. After a physical edit, use the original calculated
frame or supply freshly calculated forces for the edited geometry.

For stored Cartesian vector `F`, the displayed direction is exactly the
direction of `F` and the arrow length is:

```text
forceVectorScale × |F|
```

Displayed supercells repeat arrows with their atoms. During playback, force
vectors and scalar colors are reloaded from the same active frame.

## Open vector styling

Choose **Style → Vector layers**, or click **Displacements** or **Force
vectors** in the Scene sidebar. Open **Analyze → Displacements** to change the
reference or inspect statistics.

## Inspect one atom's stored properties

One selected atom exposes properties lazily for the active frame. The detail
can include:

- index, symbol, label, position, mass, tag, charge, and magnetic moment;
- arbitrary scalar, string, vector, or tensor entries from `Atoms.arrays`;
- stored calculator results; and
- stored Cartesian forces.

The property request never evaluates a calculator. A selected replica uses the
base atom's property payload while retaining its displayed replica position
for measurement.


## Example: follow a probe above a Cu surface

Download {download}`stored-forces.extxyz <assets/examples/stored-forces.extxyz>`. Open it with **File > Open**, or run this in the folder containing the download:

```bash
v_ase gui stored-forces.extxyz
```

1. Open **Style → Vector layers** and turn on **Show layer** under **Stored forces**.
2. To match the GIF, use 3D arrows, scale **3.4**, thickness **0.04**, and
   color `#db4b32`. The global atom-radius multiplier is **0.46**, bonds are hidden.
3. Play the 14 frames. The O probe moves; Cu atoms stay at fixed coordinates
   while their supplied force vectors change.
4. Switch to displacement relative to frame 0. Stationary Cu should have zero
   displacement even though it has nonzero stored forces.
5. Use a [scalar colorscale](scalar-colors.md) to compare force magnitude by color.

```{vase-animation} assets/readme_atom_colorscale.gif
:alt: Analytic stored probe-response forces on Cu, not a DFT or MD trajectory.
:fallback: assets/readme_atom_colorscale.png

Analytic stored probe-response forces on Cu, not a DFT or MD trajectory.
```
