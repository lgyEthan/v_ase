# Equations and parameter choices

[Units and conventions](calculation-conventions.md) · [Validation and reproducibility](scientific-validation.md)

A distance of 2.8 can mean 2.8 Å or 2.8 reduced lengths. Before fitting a curve, identify the file units, the periodic directions and the atoms that persist between frames. The sections below use row vectors. Positions are in Å, energies in eV and forces in eV/Å unless a quantity is explicitly reduced.

| Question | Calculation and worked example |
|---|---|
| Which atoms enter the average? | [LAMMPS units, ID joins and mass provenance](lammps.md) |
| How many neighbors surround each site? | [RDF, partials and coordination](rdf.md#pair-counts) |
| Is there enough motion to measure diffusion? | [MSD, time origins and the Einstein slope](diffusion.md) |
| Are neighboring environments aligned? | [Local crystallinity, weighted harmonics and template fits](crystallinity.md) |
| Which lattice strains were accepted? | [Two interface benchmarks and three strain measures](commensurate_validation.md) |

## Coordinates, distances and pivots

Let $A$ contain the three cell vectors, $\mathbf o$ be the cell origin and $\mathbf s$ the fractional coordinates. Then $\mathbf r=\mathbf o+\mathbf s A$. In a full-rank cell the fractional position is $(\mathbf r-\mathbf o)A^{-1}$. A displacement has no origin term when both positions share the same origin. For an image displacement,

$$
\mathbf d_{\mathbf n}=\mathbf r_j-\mathbf r_i+\mathbf n A,\qquad
d_{\mathrm{MIC}}=\min_{\mathbf n}\|\mathbf d_{\mathbf n}\|_2 .
$$

Only periodic components of the integer shift $\mathbf n$ may be nonzero. **Minimum image** chooses a shortest image. Independent rounding of three fractional components can fail in a skew cell. Keep an explicit image when measuring across several repeats. The [ASE geometry routines](https://docs.ase-lib.org/ase/geometry.html) describe periodic vectors. A [distribution](rdf.md) may count several images within a cutoff.

For three ordered atoms, take the two vectors from the middle site, $\mathbf u$ and $\mathbf v$. The angle is $\cos^{-1}[(\mathbf u\cdot\mathbf v)/(|\mathbf u||\mathbf v|)]$. For a torsion, project the two outer bonds onto the plane normal to the central bond. The signed angle follows from the dot and oriented cross products of the projections. Keep the same atom order and angular range across a series. A zero length or a zero projection leaves the corresponding angle undefined.

The default **Selection centroid** assigns equal weights. A mass-weighted center gives a heavy atom more influence. For pivot $\mathbf p$, weights $w_i$, rotation $Q$ and scale $s$,

$$
\mathbf p=\frac{\sum_i w_i\mathbf r_i}{\sum_i w_i},\qquad
\mathbf r_i'=\mathbf p+s(\mathbf r_i-\mathbf p)Q .
$$

Use $w_i=1$ for geometry and simulation masses $w_i=m_i$ for the center of mass. Reassemble a split molecule before averaging. With $s=1$ a rigid rotation preserves distances. With $Q=I$ doubling $s$ doubles distances within the selection. A visual translation changes where the structure is drawn. [Move](move.md), [Rotate](rotate.md) and [Scale](scale.md) edit coordinates.

For a mass audit, the density of a full periodic box is $\rho=\sum_i m_i/V$ and the inertia tensor about the center is $\sum_i m_i[(\mathbf x_i\cdot\mathbf x_i)I-\mathbf x_i^\mathsf T\mathbf x_i]$ with $\mathbf x_i=\mathbf r_i-\mathbf p$. These are cross-checks for exported ASE arrays. With u and Å³ multiply $\rho$ by 1.66054 for g/cm³. Vacuum lowers this box average. An unknown simulation mass cannot be reconstructed from a type number. Check `atoms.arrays["masses"]` before using a mass-weighted observable.

## Cells, alignments and interfaces

For a nonsingular integer supercell transform $M$, $A'=MA$ and $N'=|\det M|N$. A display repeat duplicates the view. Promote it to a cell only when you need the corresponding atoms in the structure. A guest's offset translates its origin and atoms together, leaving its lattice vectors unchanged.

For **Match cells**, let $H$ and $G$ be candidate host and guest boundaries in a common two-dimensional basis. Once the guest is rotated to $GQ$, the target boundary $C$ fixes both deformations.

$$
D_h=H^{-1}C,\qquad D_g=(GQ)^{-1}C,\qquad
\epsilon_{\max}=\max_{D\in\{D_h,D_g\},i}|\sigma_i(D)-1|.
$$

The singular values $\sigma_i$ are stretches. A stretch of 0.99 gives a signed strain of −1%. **Guest** holds $C=H$, **Host** holds $C=GQ$, and **Both · midpoint** takes their arithmetic midpoint. Sharing boundaries ignores differences in stiffness. The strain limit checks both layers. Increase the area budget before relaxing a physically important strain limit. Compare the final atom count and inspect all low-strain orientations. A bounded search can miss a larger coincidence cell.

Two useful diagnostics are the component mean $(|e_{xx}|+|e_{yy}|+|e_{xy}|)/3$, with $e=(D+D^\mathsf T)/2-I$, and the CellMatch comparison $\|(DD^\mathsf T-I)/2\|_F/3$. The first depends on the axes. The second is a reconstruction checked against reported cases. See [the matrices and original validation papers](commensurate_validation.md), [*Comput. Phys. Commun.* **197**, 324 (2015)](https://doi.org/10.1016/j.cpc.2015.08.038) and [*J. Phys. Condens. Matter* **29**, 185901 (2017)](https://doi.org/10.1088/1361-648X/aa66f3).

A [registry map](registry.md) moves a selected group rigidly. Let $d_{ij\mathbf n}$ be the pair distance for periodic translation $\mathbf n$, $d_{ij}$ its minimum over translations and $r_0$ be the sum of covalent radii with a 0.2 Å floor. The two geometric scores use different sets of pairs.

$$
S_{\rm contact}=\frac{1}{N_{\rm sel}}\sum_{i\in{\rm sel},j\in{\rm host}}
\sum_{\mathbf n:\,d_{ij\mathbf n}<2r_{0,ij}}
e^{-(d_{ij\mathbf n}/r_{0,ij})^6},\qquad
S_{\rm bond}=\sqrt{\left\langle(d_{ij}/r_{0,ij}-1)^2\right\rangle_{\rm initial\ bonds}} .
$$

A small contact score favors fewer close approaches. A large bond score flags departures from the radii sums for pairs initially inside their enabled cutoffs. Double the lateral sampling near a candidate minimum and check whether the preferred position moves. Neither score has energy units.

## Neighbors and polyhedral shape

Distance rules compare each observed separation with a cutoff. A larger cutoff can admit a second shell. Inspect the first minimum in the relevant partial RDF, test a nearby cutoff, and retain the periodic image indices. In mixed environments, count all intended ligand species before building a convex hull. A selected atom inside the hull contributes to coordination but does not add a vertex. Check the warning when the center lies outside.

For $n$ observed distances $l_i$ with mean $\bar l$, the dimensionless distortion index is $n^{-1}\sum_i |l_i-\bar l|/\bar l$. It vanishes for equal lengths even when the angles are distorted. See [*Acta Crystallogr. B* **30**, 1195 (1974)](https://doi.org/10.1107/S0567740874004560).

When the hull has an applicable regular reference, use its equal-volume circumradius $l_0$, ideal adjacent angle $\theta_0$ and $m$ true edges.

$$
\lambda=\frac{1}{n}\sum_i(l_i/l_0)^2,\qquad
\sigma_\theta^2=\frac{\sum_{e=1}^m(\theta_e-\theta_0)^2}{m-1}.
$$

A centered regular octahedron has $\lambda=1$ and zero variance in degrees squared. Only its twelve edges enter the angle sum. Extra triangles used to draw a planar face do not define new edges. A missing reference leaves the entry blank. See [Polyhedra](polyhedra.md) and [*Science* **172**, 567 (1971)](https://doi.org/10.1126/science.172.3983.567).

## Atom matching and paths

Prefer stable, unique particle IDs. For indistinguishable atoms **Match atoms…** can otherwise minimize $\sum_i d_{i,\pi(i)}$ over permutations $\pi$ within each element. Choose Cartesian distances for an isolated cluster and MIC for a shared periodic cell. A short geometric match can swap two mobile ions. Keep the physical identity when calculating tracer diffusion.

**SOAP + translation** starts from Gaussian neighborhoods. Schematically $\rho_i^Z(\mathbf r)=\sum_{j\in Z}\exp[-|\mathbf r-\mathbf r_{ij}|^2/(2\sigma^2)]$. DScribe expands these densities in radial functions and spherical harmonics and forms rotationally invariant power spectra. The fixed inputs are $r_{\rm cut}=5$ Å, $\sigma=0.5$ Å, $n_{\max}=4$, $\ell_{\max}=4$. A wider Gaussian reduces sensitivity to small displacements. A larger radius includes more shells. Higher orders resolve finer features at higher cost.

The descriptor vector is divided by $\max(\|\mathbf p\|,10^{-15})$. Squared descriptor distances seed trial shifts. Spatial assignments then use squared distances. Trials are compared by the mean of the per-species mean squared residuals. Rare species consequently have a voice even in a large host. This search is heuristic. Verify equivalent sites visually. [DScribe SOAP](https://singroup.github.io/dscribe/latest/tutorials/descriptors/soap.html) · [*Phys. Rev. B* **87**, 184115 (2013)](https://doi.org/10.1103/PhysRevB.87.184115) · [*Comput. Phys. Commun.* **247**, 106949 (2020)](https://doi.org/10.1016/j.cpc.2019.106949).

For $m$ inserted images, the unconstrained linear guess at index $k$ is $\mathbf R_k=\mathbf R_0+k\Delta\mathbf R/(m+1)$. Apply MIC when the intended path crosses the boundary by the shorter route. More images sample the same straight line. Check close contacts and relax the band separately.

For a band with saved forces, the path coordinate accumulates $s_{k+1}-s_k=\|\mathbf R_{k+1}-\mathbf R_k\|_2$ in $3N$ dimensions. [Energy graph](data-input.md#neb-fits-and-force-tangents) calls ASE `fit_raw`. Its local slope is $-\mathbf F_k\cdot\hat{\mathbf t}_k$ with a unit tangent along the path. Interior tangents use the normalized secant between the adjacent images. Endpoints use a one-sided secant. The fit samples 20 points per segment and the final endpoint. Each cubic segment matches endpoint energies and slopes. Check the highest sampled image as well as the fitted maximum. A sparse band can overshoot. [ASE NEB](https://docs.ase-lib.org/ase/neb.html).

## Placement and relaxation

For fractional insertion regions use the union of allowed boxes minus the union of rejected boxes. If fraction $f$ remains, its volume is $f|\det A|$. Overlap counts once. The nominal number density is $N_{\rm inserted}/V_{\rm allowed}$. A restrictive mask or large separation can leave too few valid sites. Record the [region limits and seed](insertion-regions.md). Test multiple seeds for any structural conclusion.

The built-in [repulsion](relaxation.md) uses a contact distance $r_c$ and stiffness $k$. Write $x=\max(0,r_c-r)$.

$$
E_{\rm pair}=\tfrac12 kx^2,\qquad |F_{\rm pair}|=kx\quad(r>0).
$$

A larger $r_c$ activates more contacts. Increasing $k$ amplifies forces at a given overlap. Start with moderate values and inspect the closest pairs. The placement workflow uses FIRE. Ordinary fixed-cell relaxation uses ASE QuasiNewton. Lowering the force tolerance requires a smaller maximum constrained force and usually more steps. Reaching the step limit alone does not demonstrate convergence. For physical energy differences use a validated calculator. [ASE optimization](https://docs.ase-lib.org/ase/optimize.html) · [*Phys. Rev. Lett.* **97**, 170201 (2006)](https://doi.org/10.1103/PhysRevLett.97.170201).

## Volumetric fields and visual scales

For Miller indices $\mathbf h=(h,k,l)$ the normal is parallel to $\mathbf g=A^{-1}\mathbf h^\mathsf T$, with no $2\pi$ factor. Adjacent phase planes are $1/|\mathbf g|$ apart. Moving the [slice](field-planes.md) changes the offset along the unit normal. A finer sampling grid interpolates between source voxels and cannot reveal information absent in the original grid. Use the same physical distance scale in both directions when reading a contour.

For aligned fields $f_i$ on the same grid, $f=\sum_i c_i f_i$. For [charge-density difference](charge-density-difference.md) choose $(+1,-1,-1)$ for the combined system and the two frozen fragments. A positive electron-number difference denotes accumulation. The integral is approximated by $V\sum_j f_j/N_{\rm grid}$. Verify the cell, origin, units, electron counts and spin channel before interpreting a residual.

A uniform plane average at fixed height is $\bar V(z)=\sum_{xy} V(x,y,z)/(N_xN_y)$. [Work function](work-function.md) uses $\Phi=V_{\rm vac}-E_F$. Select a flat plateau free of slab oscillations or a dipole discontinuity. Move the window and check both sides. A slope across the whole vacuum prevents a unique plateau estimate.

For the [water surface](water-surface.md), an H atom joins its nearest O within the O–H cutoff. O sites assigned exactly two H atoms define centers $\mathbf c_i$. The displayed field samples $\sum_i\exp[-|\mathbf r-\mathbf c_i|^2/(2\sigma^2)]$ in local boxes extending about $3\sigma$. Larger smoothing joins nearby lobes. A higher level shrinks them. Reduce grid spacing to check the boundary. This unnormalized envelope has no mass-density calibration.

A [property radius](property-radius.md) uses $t=\mathrm{clip}[(x-x_{\min})/(x_{\max}-x_{\min}),0,1]$ and factor $f_{\min}+(f_{\max}-f_{\min})t^p$. With increasing limits, $p>1$ suppresses midrange values and $0<p<1$ highlights them. Start at 1 and keep the same limits across frames. Color, radius and arrow multipliers affect the display only.

## Attribution and reporting

Record the v_ase version, input provenance, units, boundary flags, IDs, group definitions, frame range, numerical settings and convergence checks. Credit the data and the method actually used. ASE provides atomic structures, reference data, geometry operations and optimizers, [*J. Phys. Condens. Matter* **29**, 273002 (2017)](https://doi.org/10.1088/1361-648X/aa680e). See the [molten NaCl input and force field](diffusion.md#reproduce-the-simulation) and the [Cu simulation and reference structures](crystallinity.md) for the sources of the example data. The example fit and classifier scores describe the supplied inputs.
