# Local crystallinity

[Follow melting in copper](tutorials/crystallinity.md)

Choose **Analyze → Local crystallinity**. Start with **Averaged bond order**, degree 6 and 12 nearest neighbors. Click **Current frame** to color the host atoms. Use **Run trajectory** to compare frames on a common scale.
The viewport window pairs the mean and middle 50% with the current frame’s histogram. Drag horizontally across the mean curve to move through the trajectory. The marker, distribution and atom colors follow the selected frame. With the curve focused, use the arrow keys to step or Home and End to jump to the first and last frames.

Drag the title to move the window or its lower-right handle to resize it. **Dock in panel** returns both graphs to the inspector. Use **Show in viewport** to bring them back. **Clear** removes the temporary layer and restores the underlying atom colors.

A blue band that retreats over time suggests a loss of orientational order. A single orange atom could sit at a vacancy, a grain boundary or a free surface inside the box. Check atomic motion over several time lags before interpreting a change as melting. No phase threshold is applied.

## Choose a measurement

| Method | Readout | Question |
| --- | --- | --- |
| Averaged bond order | Larger when the local vectors reinforce one another | Where does an ordered domain end? |
| Steinhardt bond order | Larger for a strong component of degree ℓ around a single atom | How symmetric is this neighborhood at the selected degree? |
| Orientational coherence | Near +1 for aligned environments, near 0 for weak average alignment, negative for anticorrelation | Do adjacent sites share an orientation? |
| PTM · RMSD | **Smaller** for a closer fit | How closely does this site fit an FCC, HCP or BCC template? |

The default takes twelve nearest directions and averages over adjacent environments. In a thermally distorted crystal, shifting the boundary of that list can change the answer. For FCC and HCP compare with a cutoff enclosing the full first shell. A partial shell such as k = 7 can change abruptly under small perturbations. For a crystal with an unknown first shell, open **Inspect neighbor distances** and look for a jump after a rank. Compare with **Open distributions** and the first minimum of the RDF. Hold the chosen parameters fixed across the run.

## Periodic neighbors

The input is one three-dimensional periodic host structure per frame, in Å. The calculation uses the physical cell of that frame. It ignores display replicas, guests, visual bonds and selection. All species contribute equally at equal geometry. The displacement for a periodic image with integer shift **n** uses ASE cell vectors as rows.

```{math}
\mathbf d_{ij\mathbf n}=\mathbf r_j+\mathbf nH-\mathbf r_i,\qquad
r_{ij\mathbf n}=\|\mathbf d_{ij\mathbf n}\|.
```

Exclude the central image of the central atom. A different image of the same site can be a real neighbor in a small periodic cell. Below, the index j denotes one neighbor **image**. The orthorhombic fast path uses a periodic tree only inside half the smallest box length. Other cases use reduced cells and the [ASE image-resolved neighbor list](https://docs.ase-lib.org/ase/neighborlist.html).

For each site let a be the raw weight, A its sum and w the normalized weight.

```{math}
A_i=\sum_j a_{ij},\qquad w_{ij}=a_{ij}/A_i.
```

* **Nearest neighbors** accepts integer k from 1 to 64. Use unit weight for each strictly interior direction. If b directions lie inside the boundary and h directions share the kth distance, each of those h directions receives weight (k−b)/h. The sum is k. The equality tolerance is 10⁻⁷ Å plus 2 × 10⁻⁶ times the kth distance. This tie policy is specific to v_ase. For ideal FCC at k = 7, twelve equivalent directions each receive 7/12. The CSV records 12 directions and a shell tie. Thermal fluctuations can split the shell again.
* **Distance cutoff** gives weight 1 to every image strictly closer than the cutoff. The allowed range is greater than 0 and at most 50 Å. The initial 3.5 Å is an editable example. Choose the cutoff from a reference RDF in the same state and repeat the analysis on either side of that minimum. An isolated site has an undefined score.
* **Voronoi** gives one vote to each face-sharing image. **Voronoi · face area** sets a equal to the shared area in Å². Small faces then contribute less. Large faces around cavities can dominate the weighted sum. See [*J. Chem. Phys.* **138**, 044501 (2013)](https://doi.org/10.1063/1.4774084) and [SciPy Voronoi ridge data](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.Voronoi.html).

Both Voronoi modes construct periodic cells with double-precision SciPy
Qhull. The search expands the periodic image region until each vertex and
its empty sphere fit inside it, then checks the sum of cell volumes. Each
positive-area face counts, including images of the same site. Near a change
of topology a tiny face may appear or vanish. Compare area weighting and
record neighbor counts before interpreting a jump in the unweighted score.

**Inspect neighbor distances** shows the median kth distance and the median of the within-site differences for ranks 1–16. A mixture of environments can hide a gap. Compute this diagnostic in a reference frame if one is available.

```{math}
R_k=\operatorname{median}_i r_{i,(k)},\qquad
G_k=\operatorname{median}_i\left[r_{i,(k+1)}-r_{i,(k)}\right].
```

## Steinhardt bond order

Use orthonormal spherical harmonics with polar angle θ measured from +z and azimuth φ from +x toward +y. Integer ℓ ranges from 1 to 12. Start with 6 for a metal and consider 4 as a complementary probe of cubic order. Odd degrees cancel for antipodal pairs with identical weights. Scores at different degrees measure different projections.

```{math}
q_{\ell m}(i)=\sum_j w_{ij}Y_{\ell m}(\hat{\mathbf d}_{ij}),\qquad
q_\ell(i)=\left(\frac{4\pi}{2\ell+1}\sum_{m=-\ell}^{\ell}
 |q_{\ell m}(i)|^2\right)^{1/2}.
```

The implementation stores an equivalent real vector of length 2ℓ+1. The prefactor is included in its components. Its norm lies in [0,1]. Large values can arise in small or locally ordered liquid neighborhoods. With only one direction the norm is exactly one. See [*Phys. Rev. B* **28**, 784 (1983)](https://doi.org/10.1103/PhysRevB.28.784).

## Averaged bond order

For nearest neighbors and distance cutoffs, add the central vector once. Average the components first, then take the rotational invariant. Opposing components can cancel before taking the norm. Averaging scalar magnitudes would lose this information.

```{math}
\bar q_{\ell m}(i)=
\frac{q_{\ell m}(i)+\sum_j a_{ij}q_{\ell m}(j)}{1+A_i},
\qquad
\bar q_{\ell}(i)=
\left(\frac{4\pi}{2\ell+1}\sum_{m=-\ell}^{\ell}|\bar q_{\ell m}(i)|^2\right)^{1/2}.
```

For untied equal weights this is the average introduced by [*J. Chem. Phys.* **129**, 114707 (2008)](https://doi.org/10.1063/1.2977970). A high value requires appreciable order and compatible orientations. A sharp interface can broaden because the calculation also uses the neighbors of each neighbor.

For **both Voronoi variants** v_ase assigns half the total weight to the central site and half to its normalized neighborhood. This explicit convention keeps the central contribution independent of the number and dimensions of the faces. It changes the averaging rule as well as the neighbor list.

```{math}
\bar q_{\ell m}^{\,V}(i)=
\tfrac12 q_{\ell m}(i)+\tfrac12\sum_j w_{ij}q_{\ell m}(j).
```

## Orientational coherence

Normalize the local vectors, then average their real inner products. The eligible set J includes neighbors whose scaled vector norm exceeds 10⁻¹². Omit the center if its vector is too small or the valid neighbor weight is zero.

```{math}
s_{ij}=\frac{\mathrm{Re}\sum_m q_{\ell m}(i)^*q_{\ell m}(j)}
{\sqrt{\sum_m|q_{\ell m}(i)|^2}\sqrt{\sum_m|q_{\ell m}(j)|^2}},
\qquad C_\ell(i)=\frac{\sum_{j\in J} w_{ij}s_{ij}}{\sum_{j\in J} w_{ij}}.
```

The score lies in [−1,1]. Normalization removes the magnitude, so even two weak environments can align. For the area-weighted C₆ comparison, choose **Orientational coherence → Voronoi · face area → 6**. This continuous mean is a v_ase convention based on orientational correlations used in [*Faraday Discuss.* **104**, 93 (1996)](https://doi.org/10.1039/FD9960400093) and [Lechner & Dellago, Eq. 2](https://arxiv.org/abs/0806.3345). It counts no thresholded solid bonds.

## Polyhedral template matching

PTM chooses its own neighborhoods and candidate correspondences. The bond-order controls do not enter the fit. Let x and u denote centered observed and template positions, including the central atom. Template coordinates have unit mean radius. For each tested template T and correspondence π, PTM fits a scale s and a proper rotation R. The score is the smallest normalized residual over tested candidates.

```{math}
D=\min_{T,\pi}\min_{s>0,\,R\in SO(3)}
 \left[\frac{1}{N_T}\sum_{i=1}^{N_T}
 \left\|sR\mathbf x_{\pi(i)}-\mathbf u_i^{(T)}\right\|^2\right]^{1/2}.
```

Here only R belongs to SO(3). The implementation requests FCC, HCP and BCC in mdapy 2.2.1, with `rmsd_cutoff=0` to disable rejection by magnitude. D is dimensionless. Liquid environments can still yield a best fit. An unmatched atom has an empty score in the CSV and appears gray. Compare **valid** with **n** when reading a mean. See [*Modell. Simul. Mater. Sci. Eng.* **24**, 055007 (2016)](https://doi.org/10.1088/0965-0393/24/5/055007) and the [mdapy PTM guide](https://mushroomfire.github.io/mdapy/latest/user-guide/analysis/ptm/).

## Read the graph and save the numbers

For the finite scores in frame t, the line is the unweighted mean. The shaded interval is the interquartile range of sites, using linear sample quantiles. It describes spatial variation. Statistical uncertainty needs independent realizations or time blocks.

```{math}
\mu(t)=\frac{1}{|V_t|}\sum_{i\in V_t}x_i(t),\qquad
I(t)=\left[Q_{0.25}(t),Q_{0.75}(t)\right].
```

Blue marks low RMSD for PTM and high scores for the other methods. **Low** and **High** fix the color range. Values outside it go into the end colors and end bins of the 32-bin histogram. The exported values retain full precision. Each frame uses its own atom count. Atom indices can change across frames after sorting, insertion or deletion.

* **Atoms CSV** exports this frame, host indices, raw score, number of directions, tie flag and template when applicable. Atom and frame indices in CSV start at zero. The GUI numbers frames from one.
* **Frames CSV** exports the computed series or just the current frame after **Current frame**. It includes n, valid count, tie count, mean and quartiles. If no scores are valid, the statistics are blank. Each export records the method and active parameters.
* Analysis reads the loaded trajectory. Wait for structural edits to finish first. **Cancel** stops scheduling new batches. To reproduce the map after reopening a project, rerun the analysis with the exported settings.

## Cu controls and reporting

In three pairs of 1,024-atom Cu controls at a target of 1,300 K, we prepared a crystal and a liquid separately. Seeds were 109, 127 and 143. Each run contributed 91 snapshots from 8 to 26 ps at 0.2 ps intervals. For each pair, AUC is the probability that a random observed crystal score exceeds a liquid score, with half credit for ties. The sample size for the mean AUC and sample standard deviation (SD) is three seed pairs. Each phase contributes 93,184 correlated atom observations per seed. The comparison uses preparation labels. Adjacent frames and nearby atoms are correlated.

| Score | Crystal mean | Liquid mean | Mean AUC | 109 | 127 | 143 | SD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-site q₆, k = 7 | 0.5320 | 0.4609 | 0.806687 | 0.80750379 | 0.80570224 | 0.80685568 | 0.00091 |
| Averaged q̄₆, k = 7 | 0.4727 | 0.2290 | 0.999926 | 0.99994288 | 0.99991550 | 0.99992102 | 1.4e-05 |
| Averaged q̄₆, k = 12 | 0.4572 | 0.1557 | 0.999999 | 0.99999996 | 0.99999809 | 0.99999985 | 1e-06 |
| Face-weighted C₆ | 0.8839 | 0.2318 | 0.999679 | 0.99972492 | 0.99965599 | 0.99965554 | 4e-05 |

At fixed k = 7 the largest gain came from averaging. The full FCC shell at k = 12 separated these particular controls slightly better. Report the degree, neighborhood definition, tie convention, periodicity, valid counts, output stride and the comparison with an independent measure such as atomic mobility. {download}`Per-seed results <assets/local-order/controls.csv>` · {download}`41 tutorial frames <assets/local-order/interface.csv>`.

These controls do not establish a phase boundary or a general classifier.

## Python

The default uses NumPy, SciPy and ASE. Voronoi also uses SciPy. PTM requires the optional `mdapy` backend. In a compatible Python environment install `v_ase-gui[crystallinity]`. Desktop builds without the optional packages display an availability message.

```python
from ase.io import iread
from v_ase.crystallinity import describe_frame

settings = dict(method="averaged", neighbors="nearest", degree=6, k=12)
for index, atoms in enumerate(iread("Cu_EMT_interface.traj", index=":")):
    row = describe_frame(atoms, index, settings)
    print(index, row["valid"], row["mean"], row["q25"], row["q75"])
```

Use `method="steinhardt"`, `"coherence"` or `"ptm"` for the other measurements. Neighbor keys are `nearest`, `cutoff`, `voronoi` and `area`. In Python, `local_crystallinity(atoms, **settings)["values"]` returns a NumPy array with NaN for undefined sites.
