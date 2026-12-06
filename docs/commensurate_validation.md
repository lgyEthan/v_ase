# Commensurate matching methods and reference values

The search matches two periodic lattice vectors in the global XY plane.
Select atoms for a same-lattice twist, or load a separate guest structure.
The guest rotates about global Z. Tilted periodic planes are rejected.
[Open the matching workspace](commensurate.md).

## Candidate cells

For host and guest row-vector bases `A_h` and `A_g`, integer matrices
`M_h` and `M_g` define candidate cell boundaries:

```text
H = M_h A_h
G = M_g A_g
```

The search enumerates Hermite-normal-form cells within the area limit,
reduces their bases, and uses a proper in-plane Procrustes rotation to
compare the sides. For a fixed host and a guest rotated by `Q`, the
guest deformation is `D = (G Q)^-1 H`. The search compares a finite set
of orientations and displays a ranked representative per 0.01° bucket.
Increase the area limit to look for more matches. The bounds describe
which cells the search considers.

## Strain values

**Maximum strain** applies to the largest mismatch in principal
stretches, `max_i |sigma_i(D) - 1|`. It is independent of a rigid rotation.
**Paper strain projection** instead shows the mean of the absolute
in-plane components `xx`, `yy` and `xy` of `(D + Dᵀ)/2 − I`.
That small-strain descriptor depends on the chosen basis.
Neither strain value measures interface energy.

## Independent reference values

For an equal-lattice hexagonal cell, a commensurate family has area
ratio `m² + mn + n²` and angle given by:

```text
cos(theta) = (m² + 4mn + n²) / (2(m² + mn + n²)).
```

For example, `(m, n) = (1, 2)` gives 21.786789° and an area ratio of 7
with zero boundary strain. The [graphene and Cu(111) example](periodic-interfaces.md)
gives a graphene area ratio of 13 and a copper area ratio of 12 under
a one-percent guest-strain cutoff and area limit of 16. The relative angle
is 16.102114° and the maximum principal guest strain is 0.166582%.

[Cell-matching method by Stradi et al.](https://doi.org/10.1021/acs.jpcc.6b01496) ·
[Hexagonal twist reference](https://doi.org/10.1073/pnas.1108174108)
