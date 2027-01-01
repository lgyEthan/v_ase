# Calculation conventions and units

This page defines what v_ase 0.6.9 computes: units, signs, weights, tolerances and the cases it rejects. For derivations and advice on choosing parameters, see [Equations and parameter choices](methods.md).

Positions are in Å, energies in eV and forces in eV/Å unless a quantity is explicitly reduced. Vectors are rows. The rows of $A$ are the three cell vectors, $\mathbf o$ is the box origin and $\mathbf s$ a fractional position.

## Coordinates and input checks

$$
\mathbf r=\mathbf o+\mathbf sA,\qquad
\mathbf s=(\mathbf r-\mathbf o)A^{-1},\qquad
\mathbf c=\mathbf o+\tfrac12(1,1,1)A .
$$

The inverse applies to a nonsingular three-dimensional cell. $\mathbf c$ is the cell center. Wrapping replaces $s_i$ by $s_i-\lfloor s_i\rfloor$ on periodic axes only. The minimum image is the shortest $\|\mathbf r_j-\mathbf r_i+\mathbf nA\|$ over all allowed integer translations, also in a skew cell. If several images tie, the displacement direction is not unique. A minimum-image distance between two atoms does not establish the connectivity of a long molecule. See [Coordinates, distances and pivots](methods.md#coordinates-distances-and-pivots).

- Positions, cell and origin must be finite in every selected frame. A nonperiodic molecule may have a zero cell.
- XYZ input is checked frame by frame for the atom count, the comment line and every atom row. The comment directly after the count may be empty. Content after a blank line between records stops the reader.
- CIF input with partial or mixed occupancy is rejected, as are sites closer than 0.01 Å. Supply an explicit ordered model or corrected coordinates. The 0.01 Å limit detects faulty input and has no chemical meaning.
- An indexed trajectory records the device, inode, size, modification time and status-change time of its source file. If any of these changes, reopen the file. This check does not replace a file hash for archiving.

These checks cannot confirm that a row is the same particle in every frame or that the declared units are correct.

### LAMMPS units

Per-atom values are joined by atom ID. A type number alone never assigns an element. Atoms without an element column, mapping or unambiguous mass stay `X`. See the LAMMPS definitions of [units](https://docs.lammps.org/units.html) and [dump columns](https://docs.lammps.org/dump.html), and [LAMMPS input](lammps.md) for tilted boxes and mass provenance.

The table shows how a velocity of 1 in the file is displayed.

| Unit style | File velocity read as | Value in Å/fs |
|---|---|---:|
| `real` | Å/fs | 1 |
| `metal` | Å/ps | 0.001 |
| `electron` | Bohr/fs | 0.529177 |
| `si` | m/s | 10⁻⁵ |
| `cgs` | cm/s | 10⁻⁷ |
| `micro` | µm/µs | 10⁻⁵ |
| `nano` | nm/ns | 10⁻⁵ |
| `lj` or unknown | original number | no physical unit |

With conversion factors $c_E$ for energy and $c_L$ for length, $\mathbf F_{\mathrm{eV/Å}}=(c_E/c_L)\,\mathbf F_{\mathrm{file}}$. In `real` units $c_E/c_L=0.0433641$. ASE velocities are set to $\mathbf v_{\mathrm{Å/fs}}/\mathtt{ase.units.fs}$, and only when both the unit style and the masses are known. Otherwise no momenta are stored. The columns `energy`, `ke` and `pe` are converted to eV. Other custom columns keep their file values.

## Trajectories and diffusion

### Time between frames

Recorded values of `time_fs`, `time_ps`, `time_ns`, `time`, `Time`, `step` and `timestep` are checked separately. If a field occurs in any frame, every frame needs a numeric value. Let $d_i$ be the difference between consecutive frames.

- All fields: $d_i$ must be finite and positive, with $|d_i-\bar d|\le10^{-6}\,\bar d$.
- Integer `step` and `timestep`: differences are taken as integers and must all be equal. Intervals of 2, 3 and 1 starting at $2^{53}$ are therefore rejected.
- Only `time_fs`, `time_ps` and `time_ns` carry a physical unit. They must agree with one another and with a **Saved interval** you enter, to a relative tolerance of $10^{-6}$. The other fields test uniformity only.
- LAMMPS `TIME` is read for each frame, converted to `time_fs` when the unit style is known, and never carried over from the previous frame.

Without a physical interval the lag is in frames and no $D$ is reported. The interval between saved frames is the integration step times the save stride.

### Particle identity

The tracked set $I$ is fixed in the selection frame. A verified particle ID maps rows between frames. Without one, row order is used, and a swap of two atoms of the same element cannot be detected. Frames produced by geometric matching or interpolation in v_ase are rejected. A NEB band is not a time series. Keep the original IDs and times.

### Unwrapping

The first available source is used.

1. LAMMPS `xu yu zu`, or `xsu ysu zsu` converted with the origin and cell.
2. LAMMPS wrapped coordinates with all three image counts $\mathbf i_t$: $\mathbf R_t=\mathbf r_t+\mathbf i_tA_t$.
3. Otherwise, with **Unwrap steps (MIC)** on, minimum-image steps accumulated from frame to frame. With it off, differences of the input coordinates.

MIC is never applied on top of sources 1 and 2. MIC needs periodic cell vectors that stay constant within $10^{-8}$ Å. For a changing cell, supply unwrapped coordinates. A step that lies on the boundary between two images is rejected as ambiguous. A step beyond 90% of the way to that boundary gives a warning.

Neither test can detect a missed crossing. In a 10 Å box, five steps of +6 Å give a squared displacement of $30^2=900$ Å². From wrapped positions alone MIC selects −4 Å each time and gives $20^2=400$ Å². Save more often or keep the image counts.

### Mean squared displacement

Let $P$ project onto the $d$ selected Cartesian axes and $T$ be the number of frames.

$$
M_k=\frac{1}{|I|\,|O_k|}\sum_{i\in I}\sum_{t\in O_k}
\|P(\mathbf R_{i,t+k}-\mathbf R_{i,t})\|^2 .
$$

**All available** uses $O_k=\{0,\dots,T-k-1\}$. **First frame only** uses $O_k=\{0\}$. Displacements are in the laboratory frame, so drift of the whole sample and cell deformation contribute. v_ase removes neither. If you remove drift beforehand, record the reference group, its weighting and when it was applied.

### Fit

Frame 1 of the fit is lag zero. Both ends are included and at least three points are needed. With $\tau_k=k\,\Delta t_{\mathrm{save}}$, the fit is an equally weighted least-squares line with a free intercept.

$$
m=\frac{\sum_k(\tau_k-\bar\tau)(M_k-\bar M)}{\sum_k(\tau_k-\bar\tau)^2},\qquad
b=\bar M-m\bar\tau,\qquad
D_{\mathrm{fit}}=\frac{m}{2d}.
$$

1 Å²/ps equals $10^{-4}$ cm²/s. No $D$ is given when $m\le0$ or the time unit is missing. The log–log slope $\alpha$ comes from the same regression on $\ln\tau_k$ and $\ln M_k$ for positive values and needs three points.

| Warning | Condition |
|---|---|
| Lag zero included | The fit starts at frame 1 |
| Few time origins | All origins are used and the last lag is at least 70% of the longest lag |
| Slope not linear | $\lvert\alpha-1\rvert>0.25$ |
| MSD reversal | A later MSD falls below half of the largest fitted value |

A fit without warnings is still a finite-window estimate and does not prove long-time diffusion. Residuals at neighboring lags are correlated, so neither $R^2$ nor the number of displayed digits is an error bar. v_ase does not calculate a confidence interval. If $B\ge2$ independent runs, or blocks long enough to be independent, give $D_j$ over the same fit window, their standard error is

$$
\bar D=\frac1B\sum_{j=1}^B D_j,\qquad
\mathrm{SE}(\bar D)=\sqrt{\frac{\sum_j(D_j-\bar D)^2}{B(B-1)}} .
$$

[Chloride diffusion in molten NaCl](diffusion.md) works through a fit and its sensitivity to the window.

## Neighbors and local order

### RDF and coordination number

Distances fall into shells $[a,b)$. The last shell includes its outer edge. Let $C$ count ordered pairs, each direction once, over all periodic images in the shell. Only the zero vector from an atom to itself is excluded. With three periodic axes and $V_s=4\pi(b^3-a^3)/3$,

$$
g=\frac{|\det A|\,C}{N(N-\delta)V_s},\qquad
g_{aa}=\frac{|\det A|\,C_{aa}}{N_a(N_a-\delta)V_s},\qquad
g_{ab}=\frac{|\det A|\,C_{ab}}{2N_aN_bV_s}\quad(a\ne b).
$$

**Number density** uses $\delta=0$ and **LAMMPS · finite N** uses $\delta=1$. $C_{ab}$ contains both directions. Finite-N normalization requires at least two atoms in every frame.

The coordination number is the sum up to the outer shell edge. The number of $b$ neighbors per $a$ atom is $\sum C_{ab}/(2N_a)$. For one group it is $\sum C_{aa}/N_a$.

| Periodic axes | Curve |
|---|---|
| Three | $g(r)$ as above, dimensionless |
| One or two | $C/(N\,\Delta r)$, neighbors per atom per Å. Partials use the same denominator. |
| None | Unordered pairs divided by $\binom N2\Delta r$, per Å |

In a slab cell with three periodic axes the vacuum is part of $|\det A|$ and raises $g$. v_ase warns when the largest empty gap along a cell normal exceeds both 30% of the height and 5 Å. It does not estimate the volume of the material.

For a trajectory average, each observable $X$ is averaged over the set $S_X$ of frames in which its groups exist and its denominator is positive.

$$
\langle X(r)\rangle=\frac{1}{|S_X|}\sum_{f\in S_X}X_f(r),\qquad |S_X|>0 .
$$

- Empty shells in a valid frame count as zero.
- If $S_X$ is empty, the curve is omitted. A requested pair that never coexists gives a warning and a sample count of 0.
- A frame with $N_a=1$ and $\delta=1$ is excluded from $g_{aa}$ but included in the coordination number.
- With one or two periodic axes the partial contributions of a frame sum to the total. The averages do so only if all of them use the same frames.
- When sample counts differ, the CSV adds columns that start with `frames`.

See [Radial and pair distributions](rdf.md#pair-counts) for the choice of groups and cutoff.

### Polyhedral faces and distortion

Let $R$ be the largest distance of a ligand from the arithmetic mean of the ligand positions. Adjacent triangles of the convex hull are merged into one face when their normals lie within 0.5° of the seed triangle's normal and their vertices within $0.005R$ of its plane. The seed plane stays fixed, which prevents a chain of small bends from joining a curved surface. Shared edges cancel, and the remaining boundary defines the face. If a face has no single closed boundary, or $V-E+F\ne2$ for the vertices, edges and faces, the original triangulation is used.

A ligand left inside a merged face counts toward coordination but not toward face sharing. The quadratic elongation (dimensionless) and bond-angle variance (degrees²) are defined in [Neighbors and polyhedral shape](methods.md#neighbors-and-polyhedral-shape). They use the volume of the original hull and the angles at the center for true edges only. They are blank unless the center is inside, every neighbor is a boundary vertex, no ligands coincide, and the face sizes and vertex degrees match a regular tetrahedron, octahedron, cube, icosahedron or dodecahedron.

These tolerances classify geometry. They are not criteria for a phase. See [Coordination polyhedra](polyhedra.md).

### Averaged bond order

[Local crystallinity](crystallinity.md) requires three periodic axes. Each neighbor direction has a weight $a_{ij}$ with sum $W_i=\sum_ja_{ij}$. For the $k$ nearest neighbors, distances within $10^{-7}$ Å $+\,2\times10^{-6}r_k$ of the $k$th distance $r_k$ are tied. The $b$ neighbors inside the tie have weight 1 and each of the $h$ tied neighbors has weight $(k-b)/h$. With a distance cutoff every neighbor closer than the cutoff has weight 1. In both cases

$$
q_{\ell m}(i)=\frac1{W_i}\sum_ja_{ij}Y_{\ell m}(\hat{\mathbf r}_{ij}),\qquad
\bar q_{\ell m}(i)=\frac{q_{\ell m}(i)+\sum_ja_{ij}q_{\ell m}(j)}{1+W_i},\qquad
\bar q_\ell(i)=\sqrt{\frac{4\pi}{2\ell+1}\sum_{m=-\ell}^{\ell}|\bar q_{\ell m}(i)|^2}.
$$

The defaults are $\ell=6$ and $k=12$. Ideal FCC gives $\bar q_6=\sqrt{169/512}=0.574524$. A $k$ that cuts through a shell, such as $k=7$ in a close-packed crystal, makes the score sensitive to small displacements. For other structures check the gap in neighbor distances and a distance cutoff independently.

The Voronoi variants give the central atom half of the total weight. [Local crystallinity](crystallinity.md#averaged-bond-order) defines them together with coherence and PTM. PTM needs at least 19 atoms, and a smaller RMSD means a closer fit. The interquartile range shows the spread between atoms. It is not a confidence interval of the mean.

## Constraints and relaxation

### Overlapping linear constraints

Each fixed atom, direction, line or plane adds rows to a matrix $K$ with $K\,\delta\mathbf r^{\mathsf T}=0$. The allowed displacements are the null space of all rows for that atom. Fixing $z$ and also requiring motion along $(1,0,1)$ leaves only the zero displacement.

When at least one atom has more than one linear constraint, v_ase converts Direct-axis normals to Cartesian unit normals, stacks the rows per atom and keeps singular values above $10^{-10}$ of the largest. If the columns of $U$ are an orthonormal basis of the row space,

$$
P=I-UU^{\mathsf T},\qquad
\mathbf r'=\mathbf r+(\mathbf r_{\mathrm{trial}}-\mathbf r)P,\qquad
\mathbf F_{\mathrm{allowed}}=\mathbf FP .
$$

The position rule applies to edits and restarts with **Respect constraints** on, the force rule to relaxation. If no atom has overlapping constraints, ASE applies each constraint itself. A single `FixScaled` constraint in a skew cell then restores the fixed Direct components instead of projecting orthogonally. Its final position can differ from the formula above although the same Direct components stay fixed.

A zero projected force can leave a force along the constrained direction. Hookean restraints are not part of this projection. Projects keep your individual constraints and their order. See [Constraints](constraints.md).

### Selective dynamics in POSCAR

[VASP selective dynamics](https://vasp.at/wiki/index.php/POSCAR) fixes Direct components. With $B=KA^{\mathsf T}$ the condition is $B\,\delta\mathbf s^{\mathsf T}=0$. Constraints already given in Direct components enter $B$ unchanged. After each row is normalized, the constraint is a selective-dynamics mask only if the rank of $B$ equals its number of nonzero columns, both at a tolerance of $10^{-10}$. Otherwise the export stops. Restraints such as Hookean springs also stop it. POSCAR does not store the original constraint objects or the calculation history, so keep a project file as well.

### Changing and aligning the cell

Changing the cell at fixed fractional coordinates uses $D=A_{\mathrm{old}}^{-1}A_{\mathrm{new}}$ and $\mathbf r'=\mathbf o+(\mathbf r-\mathbf o)D$. Momenta and line directions are multiplied on the right by $D$, plane normals by $D^{-\mathsf T}$. Lines and normals are normalized again. Stored energies and forces are discarded. The resulting momenta are not a sample of thermal equilibrium. The operation stops for constraints it cannot transform, such as Hookean springs and bond-length constraints.

Noncollinear initial magnetic moments are axial vectors. An orthogonal change $Q$ gives $\mathbf m'=\det(Q)\,\mathbf mQ$. $Q$ counts as orthogonal when every component of $Q^{\mathsf T}Q-I$ is within $10^{-10}$ of zero. For any other change of a cell with noncollinear moments v_ase stops. Collinear moments and other scalars are unchanged.

[Aligning the cell](cell-tools.md) also wraps atoms. If atom $i$ moves by the lattice translation $\mathbf t_i$, the anchor of its point restraint becomes $\mathbf a'=\mathbf aQ+\mathbf t_i$.

### Repulsion and inserted molecules

The built-in calculator counts each contact once, including contacts between an atom and its own images. For $d<d_c$ the energy is $\tfrac12k(d_c-d)^2$ and the force magnitude $k(d_c-d)$. See [Placement and relaxation](methods.md#placement-and-relaxation). It removes overlaps and contains no intramolecular force field.

For a flexible molecule the optimizer keeps continuous coordinates $\mathbf u_i=\mathbf r_i+\mathbf n_iA$, where $\mathbf r_i$ is the wrapped position on screen and $\mathbf n_i$ an integer vector on the periodic axes. A restart recovers the same $\mathbf u_i$. Moving an atom back into the allowed region changes $\mathbf u_i$. Wrapping for display does not.

Within one molecule, only the contact whose vector equals $\mathbf u_j-\mathbf u_i$ to $10^{-10}$ Å per component is excluded. A contact with another image of the same molecule is kept, even when it is shorter. For example, an H–H pair 1.526478 Å apart along a 2 Å repeat is 0.473522 Å from its neighboring copy. With $d_c=0.62$ Å and $k=5$ eV/Å² this contributes 0.0536395 eV and 0.732390 eV/Å.

If you call `AdditionRepulsionCalculator` from Python, pass whole molecules and `molecules_unwrapped=True`. Without this, v_ase warns and places each atom at the image nearest to the first atom of its group.

### Rigid molecules

With **Preserve molecular geometry during placement** on, each molecule moves as a rigid body. Subtract the arithmetic center from the reference and proposed coordinates to obtain $X$ and $Y$. From $X^{\mathsf T}Y=U\Sigma V^{\mathsf T}$,

$$
Q=U\,\mathrm{diag}(1,1,\det(UV^{\mathsf T}))\,V^{\mathsf T}.
$$

The reference is rotated by $Q$ and placed at the proposed center. Atom correspondence is fixed and mirror images are excluded. With centered positions $\mathbf x_i$ and the mean force per atom $\bar{\mathbf f}$, forces are projected by

$$
J=\sum_i(\|\mathbf x_i\|^2I-\mathbf x_i^{\mathsf T}\mathbf x_i),\qquad
\boldsymbol\omega^{\mathsf T}=J^+\Bigl[\sum_i\mathbf x_i\times(\mathbf f_i-\bar{\mathbf f})\Bigr]^{\mathsf T},\qquad
\mathbf f'_i=\bar{\mathbf f}+\boldsymbol\omega\times\mathbf x_i .
$$

This is a Euclidean projection with equal weight for every atom. The pseudoinverse and the count of rotational degrees of freedom both discard singular values below $10^{-12}$ of the largest. A rigid molecule cannot also carry atomwise constraints.

The reported insertion density is the mass of all inserted atoms divided by the volume of the insertion region, without the host. One u/Å³ is 1.66054 g/cm³. Reaching the step limit is reported separately from force convergence. Report the final maximum force and the calculator together.

## Planar averages, vacuum and density differences

### Density files

For frame $f$ and component $c$ of a VASP charge file, $n_{fc}=b_{fc}/|\det A_f|$, where $b_{fc}$ is the raw grid value. The result is in electrons/Å³. Magnetization components are divided by the same volume. A file with several structures must have the same number of grids, 1, 2 or 4, in each. If a CHG file has been renamed, choose the format `chg` or `vasp-chg`. In a file with cell volumes of 100 and 125 Å³, a raw value of 8 in the second structure means $8/125=0.064$. CHGCAR and PARCHG are divided in the same way. LOCPOT and ELFCAR are not.

### Planar average and vacuum level

For cell axis $j$, $\mathbf g_j=A^{-1}\mathbf e_j$. The unit normal is $\hat{\mathbf n}=\mathbf g_j/\|\mathbf g_j\|$, the height $L=1/\|\mathbf g_j\|$ and the section area $S=|\det A|/L$. In a skew cell $L$ is smaller than the length of the cell vector.

$$
\bar V(z)=\frac1S\int_{S(z)}V(\mathbf r)\,dS,\qquad
\left|\frac{\bar V_{j+1}-\bar V_j}{z_{j+1}-z_j}\right|<0.002\ \mathrm{eV/Å},\qquad
\Phi=\langle\bar V\rangle_{\mathrm{vac}}-E_F .
$$

The slope limit and the minimum width of 1 Å are defaults that you can edit. Vacuum intervals are found for a LOCPOT along a periodic axis as follows.

1. Atomic heights $(\mathbf r-\mathbf o)\cdot\hat{\mathbf n}\bmod L$ are sorted. The single largest gap is the vacuum. If the largest gap is tied or the file has no atoms, no interval is reported.
2. The gap is followed along $+\hat{\mathbf n}$ from the upper face to the periodic copy of the lower face. Across the cell boundary the step is $z_0+L-z_{N-1}$. A duplicated closing point is dropped.
3. Each run of samples that passes the slope test and is wide enough becomes an interval. Across the boundary its width is $L-z_{\mathrm{start}}+z_{\mathrm{end}}$.
4. An interval belongs to the face nearer its midpoint. If it crosses the center of the gap and its midpoint is within one grid step of that center, it is labeled **Shared**.
5. The mean and range use the unsmoothed samples, each once. An interval drawn as two bands is one interval.

For several slabs, a polar surface or a dipole step, compare the graph with the atomic positions yourself. Take $E_F$ from the calculation that wrote the LOCPOT, on the same energy reference. If your data are an electrostatic potential $\phi$, the potential energy of an electron is $-e\phi$. The [Cu(111) example](work-function.md) and the [VASP guide](https://vasp.at/wiki/index.php/Computing_the_work_function) show the whole calculation.

### Charge density difference

$$
\Delta n=n_{ab}-n_a-n_b,\qquad
\Delta N(z)=S\int_0^z\overline{\Delta n}(u)\,du .
$$

A positive value is an accumulation of electrons. All three fields must be total electron densities in electrons/Å³ on the same grid with the same periodic axes. Cells agree to $10^{-6}$ relative plus $10^{-6}$ Å, origins to $10^{-6}$ Å. Known differences in the DFT code or density definition are rejected. Electronic-structure settings are not read, so you must match them yourself.

If all three files contain atoms, the two fragments together must reproduce the combined structure one to one, element by element, within $10^{-5}$ Å across periodic boundaries. Without atoms the geometry is reported as unverified. Similar integrated charges do not validate local differences.

The cumulative integral depends on the grid.

| Axis and grid | Rule |
|---|---|
| Periodic | Trapezoidal, closed with the first value |
| Finite, last point included | Trapezoidal |
| Finite, last point not included | Value at the left of each voxel |

The Gaussian width of a smoothed 2D section is in voxels and is written to the CSV. Planar averages and integrals always use the original data. See [Charge density difference](charge-density-difference.md).

## Lattice matching and interfaces

### Rotation and strain

$G$ and $H$ are guest and host boundaries, each an integer combination of its two in-plane basis vectors. For a correspondence with positive determinant,

$$
F=G^{-1}H=U\Sigma V^{\mathsf T},\qquad Q=UV^{\mathsf T},\qquad
\theta=\operatorname{atan2}(Q_{12},Q_{11}).
$$

$Q$ is the rotation in the polar decomposition. $F$ does not change when both boundaries are written in another common basis, $G,H\mapsto WG,WH$. The angle is signed, in degrees. [Cells, alignments and interfaces](methods.md#cells-alignments-and-interfaces) gives the deformation $D$ of each layer when the strain goes to **Guest**, **Host** or **Both · midpoint**. For each $D$,

$$
\epsilon=\tfrac12(D+D^{\mathsf T})-I,\qquad
s_{\max}=\max_i|\sigma_i(D)-1|,\qquad
s_{\mathrm{mean}}=\tfrac13(|\epsilon_{11}|+|\epsilon_{22}|+|\epsilon_{12}|),\qquad
s_{\mathrm{CM}}=\tfrac16\|DD^{\mathsf T}-I\|_F .
$$

$s_{\mathrm{mean}}$ depends on the axes. Its first axis is the Cartesian axis least parallel to the normal, projected onto the plane. Values from a source that first aligns an edge of the cell use another reference. A candidate is accepted on $s_{\max}$ in both layers, whichever measure is used for ranking. **Maximum strain / %** takes percent. The Python argument `strain_tolerance` takes a fraction, so 1% is 1 and 0.01. See [How Match cells chooses a common lattice](commensurate_validation.md).

### Search limits

**Match cells** compares two different lattices up to a maximum area ratio for each layer, 16 by default and at most 128. Within each 0.01° of rotation it drops a candidate only if another is at least as good in strain, atom count and area. The same-lattice rotation guide is limited by the maximum index $n_{\max}$, from 2 to 64, and excludes rotations below 0.025°.

- **Hexagonal.** All coprime $1\le m<n\le n_{\max}$. With $p=m^2+mn+n^2$, $\cos\theta=(m^2+4mn+n^2)/(2p)$. The area ratio of the primitive common cell is $p/3$ if 3 divides $n-m$, otherwise $p$. Both $\theta$ and $60^\circ-\theta$ are kept, because a 60° rotation can give a different atomic arrangement. Area ratio 7 therefore has 21.786789° and 38.213211°, each with both signs.
- **Square.** All coprime $1\le n\le m\le\min(n_{\max},48)$. The area ratio is $m^2+n^2$, or half of it if both are odd.
- **Other lattices.** All integer cells up to an area ratio of $\min(72,\max(8,2n_{\max}))$.

Hexagonal candidates are distinguished to eight decimal places of the angle. The others are grouped in bins of 0.005°, and the smallest cell within the strain limit is kept in each. Nothing is implied about better cells beyond these limits or about chemical equivalence.

To rebuild a cell, use the original basis, the integer matrices and `angle_deg` from the JSON or CSV. This angle is written at full precision, unlike the displayed value.

### Registry score

The contact score of a [registry map](registry.md) sums $\exp[-(r/r_0)^6]$ over every periodic image with $r<2r_0$ and divides by the number of selected atoms. $r_0$ is the sum of the covalent radii, at least 0.2 Å. Each omitted term is at most $\exp(-64)$. The score is dimensionless. Ranking by energy requires a separate energy calculation. The equation and the bond-based score are in [Cells, alignments and interfaces](methods.md#cells-alignments-and-interfaces).

## What to record

[Attribution and reporting](methods.md#attribution-and-reporting) lists the basic items. To make a number on this page reproducible, also keep

- the original structure, trajectory or grid files with their hashes, and the v_ase and ASE versions,
- the ID and element mapping, coordinate type, cell, origin, periodic axes, units and constraints,
- the fit window, number of time origins, valid sample counts, number of independent runs and the results of your sensitivity tests.

Colors and default thresholds are aids for reading a figure. They do not decide a physical question, and one example does not establish how widely a setting applies.
