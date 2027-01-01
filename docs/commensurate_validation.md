# How Match cells chooses a common lattice

Two cells can fit at the same angle and still make very different calculations.
A larger cell may need less strain but add hundreds of atoms. Try the
[graphene examples](commensurate.md#graphene-on-two-tungsten-dichalcogenides)
to compare those choices in the editor.

## Integer cells and rotation

The two periodic lattice vectors must lie in the global XY plane. Each row
of an integer matrix gives the coefficients of one new lattice vector. For
the host and guest bases A and B, form H = M A and G = N B. The absolute
determinants of M and N are the area multipliers. **Maximum area ratio**
limits each multiplier independently.

The search enumerates Hermite normal forms, Gauss-reduces the bases and tests a
finite set of oriented bases. For the row map $F=G^{-1}H=U\Sigma V^T$ the proper
polar rotation is $Q=UV^T$. The signed angle is
$\operatorname{atan2}(Q_{12},Q_{11})$ in degrees. Changing both boundary
bases by the same unimodular matrix leaves F unchanged. The algorithm retains distinct rotations even when the lattice lines
coincide. For example, rotating a primitive h-BN layer by 60° changes where B
and N sit relative to the layer below it.

The common boundary C is H for **Guest**, G Q for **Host**, or (H + G Q)/2
for **Both · midpoint**. For row vectors, solve $H D_h = C$ and $(G Q) D_g = C$.
Midpoint sharing gives equal weight to corresponding boundary vectors. The
two materials can still have different strains. A mechanical equilibrium
calculation would also need their elastic properties.

For the integer-cell construction and comparison of coincidence lattices see
Lazić, [*Comput. Phys. Commun.* **197**, 324 (2015)](https://doi.org/10.1016/j.cpc.2015.08.038), and Koda et al., [*J. Phys. Chem. C* **120**, 10895 (2016)](https://doi.org/10.1021/acs.jpcc.6b01496). The bounded search in v_ase uses
its own enumeration, rotation and ranking code.

## Three strain measures

Use the in-plane deformation D for each layer. The panel shows percentages.
The CSV stores dimensionless fractions. A positive signed strain means extension.

| Measure | Definition and interpretation |
| --- | --- |
| Max principal | Largest absolute value of the two signed strains σᵢ(D) − 1, where σᵢ are singular values. This is the acceptance test. |
| Mean absolute | Average absolute xx, yy and xy components of (D + Dᵀ)/2 − I. This small-strain measure depends on the axes. |
| CellMatch | Frobenius norm of (D Dᵀ − I)/2 divided by three. This reproduces the sample values below using the row-vector convention. |

The component mean uses a fixed Cartesian plane and omits the extra first-edge alignment. When comparing numbers, recompute them in the frame of the paper. For background see Stradi et al.,
[*J. Phys. Condens. Matter* **29**, 185901 (2017)](https://doi.org/10.1088/1361-648X/aa66f3). The CellMatch expression is a reconstruction checked against the
published examples. Each score uses the larger of the two layer values.
None of these quantities predicts adhesion energy.

## Why more than one result can have the same angle

Within each 0.01° interval, a candidate survives if no other choice improves
one of the selected strain score, maximum strain, atom count and area without
worsening another. Equivalent costs within the interval share a representative.
A star marks the global Pareto frontier for atom count versus the selected
strain score. Tied orientations remain available. Raising the area limit
expands the search but cannot establish a global optimum over unbounded cells.

## Graphene on Ir(332)

The regression uses the 32-atom Ir slab and two-carbon basis in Appendix B
of Lazić, [*Comput. Phys. Commun.* **197**, 324 (2015)](https://doi.org/10.1016/j.cpc.2015.08.038). Set the area limit to 60, strain limit to 1.5% and choose
**Guest** for graphene. At 0° both results remain available.

| Ir multiplier | Graphene multiplier | Atoms | Area (Å²) | Max principal | Mean absolute | CellMatch |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | 60 | 408 | 317.051852 | 0.235690% | 0.098866% | 0.081232% |
| 8 | 54 | 364 | 281.823869 | 1.294724% | 0.510138% | 0.435935% |

The first cell contains 288 Ir and 120 C atoms. Its two basis vectors map
onto the published cell through an integer matrix of determinant one. This
checks the lattice even when the drawn edges point in different directions.

## Equal hexagonal layers

For coprime integers 1 ≤ m < n, write p = m² + mn + n². The primitive
area multiplier is p/3 when 3 divides n − m and p otherwise. The angle obeys
cos θ = (m² + 4mn + n²) / (2(m² + mn + n²)). With m = 1 and n = 2 the
area ratio is 7, the twist is 21.786789° and the boundary strain is zero.
The 60° companion at 38.213211° has the same area. Keep both when the
atomic basis can distinguish them. Distinct integer boundaries can also
represent symmetry-related structures. Candidate count alone cannot
determine the number of physically distinct interfaces.
See Lopes dos Santos et al., [*Phys. Rev. B* **86**, 155449 (2012)](https://doi.org/10.1103/PhysRevB.86.155449), and Bistritzer and MacDonald, [*Proc. Natl. Acad. Sci. U.S.A.* **108**, 12233 (2011)](https://doi.org/10.1073/pnas.1108174108).

For [graphene and Cu(111)](commensurate.md#run-a-bounded-match), use a 1% limit,
maximum area ratio 16 and deform the guest. With graphene as host
($a_g=2.46$ Å) and Cu as guest ($a_c=3.615/\sqrt{2}$ Å), the 13/12 pair
requires $s=\sqrt{13}a_g/(\sqrt{12}a_c)-1=0.166582\%$ extension.
Reversing the roles gives $1/(1+s)-1=-0.166305\%$, using $s$ as a
fraction. The absolute twist in either direction is
$30^\circ-\arctan(\sqrt{3}/7)=16.102114^\circ$ with the arctangent in degrees.
