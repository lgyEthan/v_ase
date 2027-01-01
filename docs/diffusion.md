# Chloride diffusion in molten NaCl

[Follow the tutorial](tutorials/msd.md) · [Download the trajectory](assets/examples/molten-NaCl.traj)

How far does a chloride ion move in 20 ps? In this simulation the root mean square displacement is 9.85 Å. To estimate the self-diffusion coefficient, measure how the **mean squared displacement (MSD)** grows with time.

The supplied input sets the velocity seed to 20271215. The two fits below use the same trajectory. See [example provenance](example-inputs.md) for the sampling limits.

## 1. Track the same ions

Open **molten-NaCl.traj**. In **Analyze → Displacements → MSD & diffusivity**, choose **By label → Cl**. This selects all 256 chloride ions. The other 256 ions are sodium. **All atoms** would average the motion of both species. If you use a selection or a list of atom indices, v_ase follows the group you chose when you opened the plot.

Use particle IDs whenever available. With no IDs, row order must be stable, including within each element. Check for insertion, deletion, swaps and interpolated frames before fitting. Rows and atom indices in the Python API start at zero.

For wrapped positions turn on **Unwrap steps (MIC)**. With cell vectors in the rows of $H$, the closest periodic step is

$$
\Delta\mathbf r_i(t)=\mathbf r_i(t+1)-\mathbf r_i(t)+\mathbf n_*H,
\qquad \mathbf n_*=\arg\min_{\mathbf n}\|\mathbf r_i(t+1)-\mathbf r_i(t)+\mathbf nH\|.
$$

Only periodic axes admit nonzero integer shifts. Accumulate these signed steps before squaring. Saving too infrequently can make the nearest image the wrong particle path. A boundary warning cannot detect all missed jumps. Disable MIC for already unwrapped Cartesian positions. A changing periodic box requires a deliberate convention for deformation and unwrapping. Supply externally unwrapped positions and disable MIC. Affine strain may still contribute.

## 2. Check the time between saved frames

The continuous path is $\mathbf R_i(t+1)=\mathbf R_i(t)+\Delta\mathbf r_i(t)$. A translation of the whole sample contributes to the measured displacement.

Leave **Saved interval** blank. The file contains 41 frames at 500 fs intervals, including both ends of a 20 ps run. The integration step was 1 fs. For a file without timestamps, multiply the integration step by the number of steps **between saved frames**. Here that gives $1\times500=500$ fs. Doubling the entered interval halves the inferred diffusivity. If the interval is unknown, read the plot in frames and leave the fit off.

A recorded `step`, `timestep`, `time` or `Time` series must be complete,
numeric, increasing and uniformly spaced even when you supply a duration.
Those keys alone establish no physical unit. The same checks apply to
`time_fs`, `time_ps` and `time_ns`, which must also agree in physical units.
Integer step and timestep differences must agree exactly. Physical
intervals use a relative tolerance of $10^{-6}$. Each dump frame needs
its own TIME record if any frame has one. Split restarts and
recover missing times from the simulation log before analysis.

## 3. Average by lag

Keep **xyz** and **All available**. Press **Open MSD plot**. Let $N$ be the tracked count, $T$ the number of saved frames, $A$ the set of selected axes, and $k$ the lag in frames. The physical lag is $\tau=k\Delta t_{\rm saved}$.

$$
M_A(k)=\frac{\sum_{i=1}^{N}\sum_{t=0}^{T-k-1}
\sum_{q\in A}[R_{iq}(t+k)-R_{iq}(t)]^2}{N(T-k)}.
$$

Each pair of frames separated by the same lag gets a vote. **First frame only** fixes $t=0$ and divides by $N$. For one ion at 0, 1, 3 and 6 Å along x, the first-origin values are 0, 1, 9 and 36 Å². The all-origin values are 0, 14/3, 17 and 36 Å². The long-lag tail has fewer origins, and overlapping intervals are correlated. The timeline cursor marks a lag. It represents one particular displacement only in first-origin mode.

In the CSV, `coordinate_source` reports positions, LAMMPS images or unwrapped coordinates. `mic_applied` records whether the analysis used the minimum-image step. The CSV also gives $\mathrm{TMSD}=N M_A$ and $\mathrm{RMSD}=\sqrt{M_A}$. This RMSD is a displacement length without structural alignment. For long trajectories a zero-padded autocorrelation evaluates the cross term in $(x-y)^2=x^2+y^2-2xy$. Short paths and numerically sensitive components use direct differences. Plan for storage of the tracked paths even in indexed View mode.

### Read the curve

The Cl⁻ MSD rises from 0 to 97.05 Å² across all 40 intervals. At 1 ps there are 39 starting frames. At 20 ps only the first and last frames contribute, so the two origin settings agree there. Check **origins** under the plot when interpreting the last few points. In other trajectories, an ion can return toward its starting position and the MSD can fall.

## 4. Try two fit windows

Enable **Fit diffusivity**. The fields **From frame** and **Through frame** initially cover points 1–41. Point 1 is zero lag. Enter **3** and **21** for 1–10 ps, then try **11** and **31** for 5–15 ps. Save the CSV to keep the fit interval, MSD and origin counts together.

For at least three points, the fit gives each lag equal weight and allows a free intercept $b$. If $d$ is the number of selected axes, the Einstein relation gives

$$
M_A(\tau)\simeq b+m\tau,\qquad
m=\frac{\sum_j(\tau_j-\bar\tau)(M_j-\bar M)}
{\sum_j(\tau_j-\bar\tau)^2},\qquad
D_A=\frac{m}{2d}.
$$

Divide the slope by 2 for x, 4 for xy and 6 for xyz. The 3D result averages the three diagonal components. This tracer estimate does not give conductivity, a collective diffusion coefficient or an off-diagonal tensor. One Å²/ps is $10^{-8}$ m²/s or $10^{-4}$ cm²/s. A nonpositive slope has no reported positive $D$.

The extra digits below support numerical comparisons between programs. The panel shows $D$ to three significant figures. Display precision does not measure statistical uncertainty. For publication, estimate the standard error across independent runs or sufficiently long independent blocks and check sensitivity to system size and pressure. The 20 ps example alone cannot establish an ambient-pressure bulk value.

| Cl⁻ fit window | Slope (Å²/ps) | Linear $R^2$ | $D$ (cm²/s) |
| --- | ---: | ---: | ---: |
| 0–20 ps | 4.70578 | 0.99944 | 7.84296 × 10⁻⁵ |
| 1–10 ps | 4.62592 | 0.99943 | 7.70986 × 10⁻⁵ |
| 5–15 ps | 4.58636 | 0.99979 | 7.64394 × 10⁻⁵ |

Over 1–10 ps the intercept is 1.57226 Å² and the log–log slope is 0.931. Dividing 4.62592 by 6 gives 0.77099 Å²/ps. Moving the window to 5–15 ps lowers the estimate by 0.86%. Both fits draw on the same run. A high $R^2$ alone cannot establish convergence.

A diffusive interval should have $\alpha$ near 1 in $M\propto\tau^\alpha$ and a stable slope when you move the endpoints. The log fit uses positive lags and MSD values. A plateau can mean localization. Very early ballistic motion can give a slope near 2 on log axes. **Local slope** uses a centered difference over $\max(1,\lfloor(T-1)/200\rfloor)$ frames on each side, shortened at the boundaries. Its noise grows as origins become scarce.

### A check on the number of ions in the average

As a separate numerical test, take seven frames of two Li ions spaced 20 fs apart in time. Hold one ion still and move the other along $x_k=\sqrt{k}$ Å. With **First frame only** and **xyz**, the moving ion gains 1 Å² of squared displacement per frame. Select just that ion and the slope is $1/0.020=50$ Å²/ps, giving $D=50/6=8.3333$ Å²/ps. Include the stationary ion and the mean squared displacement halves, giving $D=4.1667$ Å²/ps.

v_ase divides by the number of selected ions and recovers both values. The [ASE DiffusionCoefficient implementation](https://docs.ase-lib.org/_modules/ase/md/analysis.html) counts atoms of each species in the entire first frame. With ASE 3.28.0 and 3.29.0 this example returned 4.1667 Å²/ps for both selections. Check the denominator when comparing subsets of the same element. This constructed path tests normalization and units only.

## Reproduce the simulation

Download the [LAMMPS input](assets/examples/molten-NaCl.in) and [ASE conversion script](assets/examples/molten-NaCl.py) into an empty directory. Run these commands with LAMMPS, NumPy and ASE installed.

```bash
lmp -in molten-NaCl.in
python molten-NaCl.py
```

We used LAMMPS 22 Jul 2025 Update 4 on one MPI rank. The 512 ions start on a rock-salt lattice at 1.50 g/cm³ in a periodic cube of side 25.490 Å. At fixed volume, the system melts for 15 ps at 1800 K, cools over 10 ps to 1200 K and equilibrates there for 25 ps. The next 20 ps use constant energy (NVE) with a 1 fs step. The sampled mean temperature and pressure were 1205 K and 2308 atm. The estimates above describe this particular simulation at fixed density. A bulk value at ambient pressure would require an appropriate density, longer runs and a cell-size study.

The rigid-ion pair energy at separation $r$ uses charges $q_i=\pm e$, an exponential repulsion and two attractive dispersion terms.

$$
U_{ij}(r)=\frac{q_iq_j}{4\pi\epsilon_0 r}
+A_{ij}\exp[B(\sigma_{ij}-r)]-\frac{C_{ij}}{r^6}-\frac{D_{ij}}{r^8}.
$$

$A$ sets the repulsion strength, $B$ its inverse decay length and $\sigma$ its distance scale. The pair coefficients $C$ and $D$ control dispersion. The [LAMMPS Born potential](https://docs.lammps.org/pair_born.html) uses $\rho=1/B$ and a **positive** sign before its eighth-power term, so the input passes $-D_{ij}$. We divided the energy coefficients in kJ/mol by 4.184 for kcal/mol, kept lengths in Å and used a 10 Å real-space cutoff with PPPM accuracy $10^{-5}$.

### Check the positions and the MSD

LAMMPS sorts the output by atom ID via the input's `dump_modify` setting. The converter takes every 25th sample from the 20 fs output, retaining both endpoints. The largest absolute step in any Cartesian component was 5.79 Å, safely below half the box length. The reconstructed steps agree with LAMMPS unwrapped coordinates. The converter also saves those reference coordinates in `molten-NaCl-reference.npz`.

The all-origin Cl⁻ MSD increased over all 1,000 intervals in the 20 fs output, without smoothing. At each tutorial lag, direct averaging of the squared differences of unwrapped positions agreed with v_ase to within $1.5\times10^{-13}$ Å². **First frame only** agreed to the same tolerance with [LAMMPS compute msd](https://docs.lammps.org/compute_msd.html) using `com no`. Changing the platform or parallel decomposition can change individual paths.

### References

- Einstein relation for self-diffusion — Einstein, [*Ann. Phys.* **322**, 549 (1905)](https://doi.org/10.1002/andp.19053220806).
- Rigid-ion model — Tosi and Fumi, [*J. Phys. Chem. Solids* **25**, 45 (1964)](https://doi.org/10.1016/0022-3697%2864%2990160-X).
- NaCl coefficients — [Table 1](https://arxiv.org/pdf/0906.5274#page=4) of Valeriani et al., [*J. Chem. Phys.* **122**, 194501 (2005)](https://doi.org/10.1063/1.1896348). We generated the trajectory for this tutorial.
- Molecular dynamics engine — Thompson et al., [*Comput. Phys. Commun.* **271**, 108171 (2022)](https://doi.org/10.1016/j.cpc.2021.108171).

## Coordinate provenance

For wrapped dumps, supply either all three image flags or none. The supported
range is ±(2⁵³ − 1) with zeros on finite axes. The calculation subtracts
each particle's initial image translation before accumulating motion.
With row-vector cells H and image counts n, the retained image contribution
is `(n_t − n_0) H_t + n_0 (H_t − H_0)`. This preserves cell deformation
and resolves small steps after many crossings. Reject conflicting IDs and
inspect ambiguous nearest-image steps before fitting.

For LAMMPS the order is explicit unwrapped Cartesian or scaled coordinates, then complete integer image flags with wrapped positions for MSD, then optional nearest-image accumulation. Explicit paths take precedence even with MIC enabled. Spatial atom matching cannot establish particle identity. Retain the source files and record any reordering. A plain XDATCAR cannot retain the interpolation history. Never use an interpolated path as time data.
