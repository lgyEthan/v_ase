# Radial and pair distributions

How far apart are the nearest neighbors? Open **Analyze → Distributions** for a
structure or trajectory frame. Start with the first peak, then compare element pairs
to see which contribute to it.

With [structure overlays](data-input.md#compare-structures-in-one-frame),
choose the host or a guest in **Structure**, then click **Calculate & Plot**.
Each guest has a separate graph with its own CSV download. Distances use that
structure's coordinates, labels, cell and periodic boundaries. Display offsets
and distances between structures do not enter the histogram. Selected atom
pairs are available for the host.

```{contents} On this page
:local:
:depth: 1
```

## Choose the correct quantity

| Boundary conditions | Reported quantity | Meaning |
| --- | --- | --- |
| Periodic in all three axes | Bulk `g(r)`, dimensionless | Pair density divided by uniform bulk density |
| No periodic axes | Finite pair probability density, Å⁻¹ | Probability of an unordered pair distance in each radial interval |
| One or two periodic axes | Periodic pair distribution, neighbors per atom per Å | Radial neighbor density including images along the periodic axes |

The dotted line on a bulk plot marks `g(r) = 1`, the uniform-density limit.

Vacuum in a fully periodic slab still contributes to the cell volume. Enabling
all PBC flags for a slab makes its bulk `g(r)` normalization depend on that
vacuum. **Use periodic boundaries (PBC)** is on by default and honors the
structure's periodic axes. Clear it to analyze the stored Cartesian distances
as a finite structure.

## Calculate and interpret a plot

1. Select the intended frame. The plot uses the full physical structure, even
   when only some atoms are selected or a display supercell is visible.
2. Set a positive **Cutoff / Å** and an integer number of **Bins** from 8 to 5000.
3. Under **Pair curves**, choose which partial curves accompany the total:
   - **Active bond pairs**: label pairs enabled in **Style → Bonds**.
   - **Selected active bond pairs**: label pairs bonded between the atoms you
     selected. Select at least two.
   - **All label pairs** or **Total only**.

   This choice only filters the curves. Each partial still counts the full structure.
4. Click **Calculate & Plot** to use the last placement. A new plot opens in
   the results drawer. Verify the title, units, cutoff, and frame.
5. Export CSV to save the actual plotted total and partial curves.

Use **Move graph to viewport** in the results drawer and **Dock graph below the
viewport** in the floating header. Registry maps and commensurate plots use the
same controls. Drag the title to move the graph. Drag the lower-right grip to
resize it and snap the dragged right or bottom edge to another floating graph,
including across a gap. The title and grip also accept arrow keys.
Click a Distribution or Energy graph to open **Graph settings** in the right
sidebar. **Data series** selects the curve whose legend name, line and markers
you are editing. Background, grid, legend visibility, font family and size, and
tick-label visibility and number format apply to the whole graph. The four
**Axis limits** apply as you type. A blank bound uses Auto. Configured limits
also apply after recalculation. Commensurate plots remember separate limits
for their 3D and 2D views.

A one-to-one trajectory label change updates the names on curves, frame
counts and warnings. Distances, series styles and graph placement stay fixed.
In a label pair `A|B`, CN counts B neighbors per A center. The `reverse`
column counts A neighbors per B center. If you rename A to Z, the pair becomes
`B|Z` and the original A-centered values move to `reverse B|Z`. Element and
atom-type groups keep their original names. A saved style preset can be
applied to another graph of the same type.

A floating distribution appears in image renders. In HTML export, select
**Include graph** to include it in the preview, poster, and offline viewer.
The offline plot follows the exported trajectory during playback and seeking.
Zoom, pan, and legend choices persist as you move between frames. Use **Reset
saved view** to restore the saved graph limits and legend for the displayed frame.
[Exporting and reopening HTML](save-projects.md#html-view)

The histogram includes distances on its final edge within floating-point
tolerance. For periodic data, the search includes every image inside the
requested sphere, including nonzero images of the same basis atom. A large
cutoff is allowed and does not depend on displayed replication, but it samples
repeated copies of this finite configuration rather than independent data.

The automatic periodic cutoff is half the smallest height of the periodic
cell basis. In a skew basis this conservative choice can be smaller than
half the shortest lattice translation. For a finite structure it uses the diagonal of the atomic bounding box.
Increasing the bin count sharpens radial resolution
while increasing noise. This is an instantaneous frame statistic; obtain an
ensemble or time average separately if that is the desired observable.

![Periodic total and label-resolved RDF](assets/readme_rdf.png)

## Example: reproduce the Cu–Zr plot

Download {download}`cuzr-rdf.extxyz <assets/examples/cuzr-rdf.extxyz>` and open it:

```bash
v_ase gui cuzr-rdf.extxyz
```

1. Open **Analyze → Distributions**.
2. Set cutoff **11 Å**, bins **180**, and **All label pairs**.
3. Click **Calculate & Plot**. Compare the total with the three partials for
   `Cu_glass` and `Zr_glass`. The Extended XYZ file stores these labels.
4. Check the label counts and volume before interpreting the normalization.
5. Export CSV and verify its radius and partial-curve columns.

The example is a generated 900-atom configuration in a 28 Å cubic cell
(seed 20260731). It illustrates how a minimum separation affects the pair
distribution. An equilibrium glass RDF requires representative structures
from an appropriate simulation or experiment.

## Pair counts

[Set up a LAMMPS trajectory](lammps.md) · [Illustrated example](tutorials/lammps.md)

Take the bin with edges $a,b$ and width $\Delta r=b-a$. The point on the plot is at $(a+b)/2$. A distance on a bin edge goes into the bin on its right, except at the final endpoint, which is included. For periodic axes, count a neighbor once for each image inside the cutoff. Skip the central atom in its own cell. A pair $i,j$ contributes both $i\to j$ and $j\to i$ to the total count $H$. A small cell can put several images of the same atom in the sphere.

For a fully periodic frame with $N$ atoms and volume $V=|\det A|$, the expected count is a density times the exact shell volume times the number of centers. Divide the measured count by this expectation.

$$
s=\frac{4\pi}{3}(b^3-a^3),\qquad
g=\frac{VH}{N(N-\delta)s}.
$$

* **Number density** uses $\delta=0$. The reference is $N/V$. With random independent points below the first self-image distance the expected baseline is $1-1/N$.
* **LAMMPS · finite N** uses $\delta=1$. For a given center, one fewer atom is available. Use this for comparison with [LAMMPS compute rdf](https://docs.lammps.org/compute_rdf.html) on the same frames, groups and neighbor list. Check `special_bonds` exclusions and the cutoff. v_ase counts geometric pairs, including bonded neighbors.

### What a partial curve measures

**Element** pools atoms with the same symbol. **Atom type** uses the original LAMMPS identifiers. **Label** keeps user-defined groups. If chemistry is unknown, use type or label so unrelated `X` atoms do not merge. Neither the histogram nor its normalization uses mass. For distinct groups $A,B$, $H_{AB}$ includes both directions. For identical groups $H_{AA}$ already counts each center.

$$
g_{AA}=\frac{V H_{AA}}{N_A(N_A-\delta)s},
\qquad g_{AB}=\frac{V H_{AB}}{2N_A N_Bs}.
$$

For example, two A atoms each with three B neighbors give 12 directed entries and **three** B neighbors per A. The **CN** column at outer edge $b$ accumulates all bins up to this one. With $S$ denoting cumulative counts,

$$
Z=\frac{S}{N},\qquad Z_{AA}=\frac{S_{AA}}{N_A},\qquad
Z_{A\to B}=\frac{S_{AB}}{2N_A},\qquad
Z_{B\to A}=\frac{S_{AB}}{2N_B}.
$$

Read the reverse direction separately if the populations differ. To estimate first-shell coordination, use the first minimum after the first peak, then move the boundary by one or two bins and report the sensitivity. Under finite-$N$ normalization, a single A contributes to $Z_{AA}$ but has no defined $g_{AA}$. Under density normalization the same frame contributes to both.

### Trajectories, slabs and clusters

**All frames** or **Frame range** computes each curve separately, then uses $\bar g=F^{-1}\sum_{f=1}^{F}g_f$ for $F$ sampled frames. The UI counts from 1 and includes the end when reached by the stride. This is an equal-frame mean. For uneven save times it differs from a time integral. NPT and NPH use each frame's own $V_f,N_f$ and populations. For each partial and CN, restrict $F$ to frames containing both groups with a positive denominator for that observable. An empty set yields a warning and no curve. If sample sizes differ, CSV includes `frames total`, `frames <pair>` and, when requested, `frames CN <pair>`. A finite-$N$ total requires at least two atoms in every frame. A larger stride saves work but can miss a transient. Compare consecutive blocks before reporting precision.

* With one or two periodic axes, $H/(N\Delta r)$ gives neighbors per atom per unit distance. All pair contributions sum to the total within a frame. Their means sum to the mean total only when they use the same frames. An explicitly requested pair that never coexists has zero valid samples in CSV and no curve. A large vacuum gap in a **three**-periodic cell instead raises the bulk normalization through $V$.
* Without PBC, count each unordered pair once and divide by $\binom{N}{2}\Delta r$. For partials replace the pair count by $\binom{N_A}{2}$ or $N_AN_B$. The total integrates to one if every distance fits inside the cutoff. A singleton supplies no same-group unordered pair, so its partial is undefined and is excluded from that average.
* For reduced **lj** coordinates choose the three-periodic reduced RDF. Its distance is $r/\sigma$. For unknown units, open **LAMMPS…** on the timeline and check the unit style against your simulation input.

Start with a cutoff beyond the first minimum and a bin width that gives several points across the peak. Halve the width to check resolution. If the peak breaks into isolated spikes, average more frames before interpreting the split. Correlated periodic images limit how much independent information a larger cutoff can add.

## Compute and export in Python

This example creates an ideal random periodic reference and writes an RDF CSV.
The returned `radius`, `total`, and `partial` arrays contain the plotted data.

```python
from pathlib import Path
import numpy as np
from ase import Atoms
from v_ase.analysis import calculate_rdf, rdf_csv

rng = np.random.default_rng(7)
atoms = Atoms("Ar1000", scaled_positions=rng.random((1000, 3)), cell=[25]*3, pbc=True)
result = calculate_rdf(atoms, cutoff=8.0, bins=100, pair_mode="all")
Path("argon-rdf.csv").write_bytes(rdf_csv(result))
print(result.title, result.y_label, result.cutoff)
```

For a finite pair distribution on any input, call `calculate_rdf` with
`use_pbc=False`. The CSV header identifies the reported quantity.

## Common interpretation mistakes

A visual bond cutoff is not an RDF distance cutoff. Displayed replicas do not
add independent samples. A smooth homogeneous placement is correlated and
should not be used as an ideal-gas normalization reference. A low repulsive
energy does not establish chemical order or physical stability.

See [trajectories](trajectories.md) for frame synchronization and
[scientific methods](scientific-validation.md) for reporting distributions.

The horizontal axis shows distance in Å and the vertical axis names the current
quantity. Axis titles remain visible in short windows and both interface
appearances.
