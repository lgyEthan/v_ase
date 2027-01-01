# Unit cells, PBC and supercells

Open **Style → Cell**. To see the neighbors across a boundary, display periodic
copies. To edit one copy independently or include it in an ASE export, build a
supercell. You can also set which cell directions are periodic.

## Cell and periodic boundary conditions

With the API option `scale_atoms=true`, an affine map
$D=H_{old}^{-1}H_{new}$ preserves fractional coordinates relative to the
stored box origin. It maps row-vector momenta and line directions by $D$
and plane normals by $D^{-T}$. This is a geometric change of the trajectory.
Do not interpret the result as a newly equilibrated state. Unsupported
restraints prevent this operation.

For an orthogonal cell map $Q$, initial vector magnetic moments transform
as axial row vectors $\mathbf m'=\det(Q)\mathbf m Q$. A scalar moment is
unchanged. Scaling with vector moments stops for a nonorthogonal map
because the spin response to strain requires a physical model. When
alignment wraps an atom by a lattice vector, its point restraint receives
the same shift after rotation.

Under **Style → Cell**, inspect the six lattice parameters, set the drawn
cell’s color, thickness in Å and material, and set replication. In Edit, enter all three cell vectors and PBC flags. Setting a cell does not scale Cartesian atom coordinates. Wrap
maps atoms into periodic directions of their own current frame.

Wrap, repetition and fractional translation use each affected frame’s own cell.
**Set Unit Cell** assigns the entered cell and PBC to every editable frame.
Use a single-frame document if other frames should retain different cells.

## Align the cell with Cartesian axes

In Edit, choose **Align a with +X and ab with XY** in **Style → Cell** or
**Build → Cell matrix**. Open **Axes** in the left sidebar to find the same action
under **Display & guides**. You can also right-click a cell edge or lattice
axis, select the viewport’s angle between *a* and +X, or search Find tools for
`to_new_cell`. The compass at the lower left shows the lattice axes and the
angle between *a* and +X. **Auto** displays the compass when *a* differs
from +X or the *ab* plane is tilted from XY. Show and Hide override Auto.

![Lattice compass at the lower left, with the angle between a and +X and the alignment button in the Cell panel](assets/lattice-compass.png)

The operation places **a** along +X and **b** in the XY plane, with a positive
Y component. A left-handed cell is reflected so **c** has a positive Z
component. A slab with a zero, nonperiodic **c** retains that zero vector.
The atoms follow the transformed cell and wrap along periodic directions.
**Decimal places** rounds the cell entries to 13 places by default. Clear the
field to keep full precision.

Each editable frame uses its own cell, and one Undo restores the trajectory.
An invalid cell, incompatible constraint, loaded volumetric grid or active
relaxation can prevent alignment. {ref}`Python API <to-new-cell>`

## Displayed and physical supercells

### Display replication

The displayed supercell repeats visual instances for inspection, measurement,
styling, and composition. It is saved as a display setting. In View, replicas
can be selected and hidden independently. In Edit, replica selection resolves
to the unique base atom.

Display replication does **not** change `len(atoms)`, coordinates, constraints,
or the exported physical structure.

### Physical supercell

Use the physical replication/commit action when the ASE object must contain the
repeated atoms. Diagonal repetitions and general integer 3×3 supercell matrices
require a positive determinant and are checked against cell rank, atom-count limits, arrays, labels, and
supported constraints. This is a topology-changing Edit operation and is added
to history. Check directional and cross-boundary restraints after materializing
the new cell. [Constraint behavior](constraints.md#constraint-safe-topology-operations).

## Visual and physical translation

- Visual translation changes only where the rendered scene appears. It can be
  Cartesian or fractional and is stored with display settings.
- **Build → Rigid translation** changes selected or all ASE coordinates in the
  current frame or all frames. Semantic `translate-all` defaults to all frames
  without changing the cell. Fractional vectors use the full non-orthogonal
  cell matrix.

Use visual translation for composition/alignment and physical translation when
the saved coordinates themselves must move.

## Cell operations: choose the correct one

| Goal | GUI/API state | Changes ASE data? |
| --- | --- | --- |
| Show repeated images | **Replicate cell** / `display.supercell` | No |
| Visually offset atoms and overlays | translation controls / `display.translation` | No |
| Put selected COM at scene origin | **Selection COM to Origin** | No |
| Move selected or all atoms but keep cell | **Build → Rigid translation** / `translate-all` | Yes |
| Wrap into the cell | **Wrap Atoms Into Cell** / `wrap` | Yes for the affected frame(s) |
| Make diagonal repeats the real cell | **Set Supercell as Cell** / `set-supercell` | Yes |
| Apply a general integer cell transform | **Build → Cell matrix** / `make-supercell` | Yes |
| Align a with +X and ab with XY | **Build → Cell matrix** / `to-new-cell` | Yes across editable frames |
| Replace the cell without moving atoms | **Set Unit Cell** / `set-unit-cell` | Cell/PBC only |

In View, wrap affects the active displayed frame. In Edit, trajectory-wide
physical cell and translation operations operate on editable frames and are
recorded as one user action. General non-diagonal cell transforms are rejected
while volumetric grids are loaded because preserving those samples would
require an explicit interpolation choice.


## Example: compare displayed and physical repeats

Download {download}`graphene_hbn_commensurate.traj <assets/examples/graphene_hbn_commensurate.traj>`. Open it with **File → Open**, or run this in the folder containing the download:

```bash
v_ase gui graphene_hbn_commensurate.traj
```

1. In View, set displayed replication to `2 × 2 × 1` and inspect the cell edges.
2. The physical atom count is unchanged: these are visible periodic copies.
3. Return display replication to `1 × 1 × 1`, switch to Edit and apply a physical
   diagonal supercell matrix with entries `2, 2, 1`.
4. The physical atom count is now four times the input count, and both in-plane
   cell vectors double. Export the structure to retain that physical repetition.

```{figure} assets/readme_commensurate.png
:alt: A periodic bilayer provides a clear input for cell and replication exercises.

A periodic bilayer provides a clear input for cell and replication exercises.
```
