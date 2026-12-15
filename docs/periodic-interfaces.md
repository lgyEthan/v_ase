---
orphan: true
---

# Periodic cells and interfaces

:::{note}
For illustrated, step-by-step instructions, choose a feature:

[Cell tools](cell-tools.md) · [Commensurate cells](commensurate.md) · [Registry](registry.md)

This earlier combined reference remains available for existing links.
:::

v_ase distinguishes display replication, physical supercell construction,
bounded commensurate-cell matching, and rigid registry analysis. They solve
different problems and should not be substituted for one another.

## Cell and periodic boundary conditions

Under **Style > Cell**, edit the complete 3×3 cell and the
three PBC flags. Setting a cell does not scale Cartesian atom coordinates. Wrap
maps atoms into periodic directions of their own current frame.

Wrap, repetition and fractional translation use each affected frame’s own cell.
**Set Unit Cell** assigns the entered cell and PBC to every editable frame.
Use a single-frame document if other frames should retain different cells.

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
are validated against cell rank, atom-count limits, arrays, labels, and
supported constraints. This is a topology-changing Edit operation and is added
to history.

## Visual and physical translation

- Visual translation changes only where the rendered scene appears. It can be
  Cartesian or fractional and is stored with display settings.
- Physical `translate-all` changes ASE coordinates on every applicable frame
  without changing the cell. Fractional vectors use the full non-orthogonal
  cell matrix.

Use visual translation for composition/alignment and physical translation when
the saved coordinates themselves must move.

## Commensurate same-lattice rotation

The commensurate workspace searches bounded integer cell-boundary matches. It
can guide a rotation, preview a common cell, and materialize the selected
candidate. Search limits include integer index/area bounds and strain tolerance;
results are deterministic for the same inputs.

The guide is disabled by default. When enabled, it searches and displays
candidate angles, matrices, area ratios, cell geometry, and residual strain.
Magnetic snapping is a separate opt-in behavior.

This is a lattice matching operation, not an electronic-energy or adsorption
site search. Candidate strain values describe the selected cell mapping and
target convention.

## Separate host and guest lattices

Host/guest mode loads a second structure and searches a common two-dimensional
cell. Both periodic planes must align with global XY to numerical tolerance;
tilted cells are rejected rather than flattened by projection. A candidate
contains separate host and guest integer matrices, relative rotation, area
ratio, residual strain, and preview geometry.

Before applying:

1. Confirm the periodic plane and global axis convention.
2. Inspect both cell matrices and atom counts.
3. Choose the intended strain target rather than assuming one component is
   rigid.
4. Inspect boundary atoms/constraints in the preview.
5. Materialize only after the common-cell result is acceptable.

### Run a bounded match

The search starts from **Displayed supercells**. Choose **Original unit cells**
to ignore display repeats without changing either structure. The matching
workspace places the in-plane origins together. Your scene offsets stay in
the comparison view.

**Rank by** puts minimum strain, atom count or physical area first. Pick an
entry in **Matches** to compare two cells at the same angle. A star marks a
Pareto optimum for atom count and the strain measure you chose. A lower
strain can cost more atoms. **Maximum strain / %** always limits the largest
absolute principal strain on either side.

**Original lattices** shows the mismatch before strain. **Matched structure**
shows what you will apply. Open **Strains and transformations** to see the
signed strains, deformation matrices and integer matrices relative to the
original cells. For **Both · midpoint**, the two aligned boundaries meet
halfway. Use **Guest** to keep the host lattice fixed.

**Interlayer gap** is the difference between the lowest guest z and the
highest host z after the in-plane transformations. **Final cell** lets you
keep the host height, set a height or add a total vacuum thickness to the
stack. The z coordinates stay in place. The host PBC flags carry over.
The nearest host–guest pair includes periodic images. A contact below 1 Å
raises a warning. Coincident atoms within 0.00001 Å block Apply, as does a
stack thicker than its periodic height. Check vacuum convergence separately
for your calculation.

Open the host in Edit, then **Build → Match cells**. Enable the
commensurate workspace and load the guest. Start with area ratio 16 and maximum
strain 1%. Choose which side receives strain and inspect the preview.
If no candidate passes, increase the area ceiling or reconsider the physically
acceptable strain. The maximum interactive area ratio is 128.

Choose a candidate angle, inspect atom count and integer matrices, then check the atoms
in **Matched structure**. Interlayer gap is `guest min(z) − host
max(z)` in Å; it is a placement parameter, not a relaxed separation. Applying
the common cell creates actual ASE atoms and can be undone.

The camera stays where you put it when a preview appears. Use **Fit Preview in
View** to frame the displayed grid and atoms. The
semantic equivalent is `camera: {fit: "commensurate"}`. The surrounding halo
adapts to the preview window and is not always one primitive cell. For a
same-lattice twist, select only the guest layer and leave host atoms unselected.

CSV exports include the full plotted reference series, which can exceed the
current area ceiling. The `within_area_limit` column is 1 for candidates inside
that ceiling and 0 for larger reference cells. A plotted reference is not
automatically an admissible materialization candidate.

### Compare strain measures

**Max principal** limits the largest absolute change in principal stretch.
**Mean absolute** describes the in-plane xx, yy and xy strain components.
**CellMatch** reproduces the strain scale of the published sample cells.
See [the definitions and the Ir(332) benchmark](commensurate_validation.md)
to compare all three at a fixed angle. The editor keeps several cells at
one angle when size and strain compete. The CSV includes both original-cell
matrices, physical area, signed strains and Pareto status.

The detailed mathematics, notation, and reference series are in
[Cell-aware rotation and commensurate angle guide](unit_cell_aware_rotate.md).
Numerical fixtures and search bounds are documented in
[Matching methods and reference values](commensurate_validation.md).

![Host and guest commensurate-cell workflow](assets/readme_commensurate_host_guest.png)

## Registry maps

Registry analysis translates one rigid selected component over a periodic
`(hkl)` plane and evaluates a geometric metric on a bounded 2D grid. Available
metrics include current short-contact and bond-strain screens. The result keeps
the exact plane basis and Cartesian translations so a point can be reproduced
or exported to CSV.

At each grid point, the short-contact score sums `exp(−(d/r₀)⁶)` over
selected–host index pairs and divides by the selected atom count. Here `d`
is the minimum-image distance and `r₀` is the ASE covalent-radius sum
with a 0.2 Å floor. Bond strain uses only pairs within their enabled cutoffs
at the starting registry. It reports `sqrt(mean((d/r₀ − 1)²))` for those
same indices at each translation. Its value at zero translation can already
be nonzero. Both scores are dimensionless.

## Rigid registry relaxation

After choosing the moving component, v_ase can optimize one shared rigid
translation in either:

- a compatible periodic `(hkl)` plane; or
- bounded Cartesian x/y/z translation.

All selected atoms preserve internal geometry. The optimization timeline can
be scrubbed before Finish or Cancel. The optimizer limits each plane coefficient to ±0.5, or each Cartesian
component to the chosen displacement bound. It reports the norm of the selected
group’s net force in its allowed translation space.

Use a moving group whose positional constraints allow the requested rigid
translation. The optimizer checks compatibility and includes supported
Hookean energy and forces. When a positional constraint conflicts with the
requested motion, change the translation direction or use ordinary constrained
relaxation.

Use **Finish** to commit the selected result. **Cancel** restores the exact
pre-workflow structure. Stopping leaves the workspace and current result open
for inspection.

![Registry map and rigid translation](assets/readme_registry_map.png)

## Measurement across replicas

For two displayed atoms, v_ase reports the direct displayed distance and the
minimum-image distance when defined. If a replica is involved, it can also show
the distance after both atoms are mapped into the original unit cell. Angles
and torsions use the displayed Cartesian coordinates only.

This keeps the meaning of a clicked periodic image explicit instead of silently
replacing it with the nearest base atom.

## Export and verification

- `commensurate-csv` exports candidates, integer matrices, area ratios,
  strains, and search references.
- `registry-csv` exports the complete grid, lattice basis, Cartesian vectors,
  and metric values.
- Project/HTML output preserves the current preview and visual state as
  supported.

After materializing a cell, verify atom count, cell vectors, PBC, constraints,
and boundary continuity in the exact saved structure—not only in the preview.
