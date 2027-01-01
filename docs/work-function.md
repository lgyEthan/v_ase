# Work function of Cu(111)

The work function is the energy it takes to move an electron from the
Fermi level of a metal into vacuum just outside its surface. For a slab,
read the vacuum level on the side you want to study and subtract the
Fermi energy from the same calculation.

**Φ = E<sub>vac</sub> − E<sub>F</sub>** (eV)

{download}`Download Cu(111) LOCPOT and input files (ZIP, 3.5 MB) <../examples/cu111_locpot/Cu111-LOCPOT.zip>`
· [Open LOCPOT](#open-locpot)

```{vase-profile}
```

Use the same static slab calculation for both quantities. An independent bulk
run generally has a different potential zero. Subtracting its raw Fermi
energy from a slab vacuum level mixes two references. A bulk-reference
method requires a separate bulk-to-slab potential alignment.
[VASP work-function guide](https://vasp.at/wiki/Computing_the_work_function)

## 1. Prepare a slab and write LOCPOT

If you have the example ZIP, [open LOCPOT](#open-locpot) to start plotting.
The archive includes POSCAR, KPOINTS, INCAR and OSZICAR. It has enough data
to locate the vacuum level. For a work function, you also need `vasprun.xml`
or `OUTCAR` from the run that wrote LOCPOT.

For your calculation, start with a converged Cu(111) slab. The example has
six Cu layers in a 1 × 1 surface cell, with approximately 12 Å of vacuum
on each side. The a and b vectors span the surface. Its normal is parallel
to z. Check that increasing the vacuum, layer count and k-point density
leaves Φ stable to your desired precision.

Use the final coordinates in a static self-consistent calculation. The
example uses PBE and a Γ-centred 15 × 15 × 1 mesh. Relevant INCAR entries
are shown below.

```text
PREC   = Accurate
GGA    = PE
ENCUT  = 500
EDIFF  = 1E-7
ISMEAR = 1
SIGMA  = 0.1
IBRION = -1
NSW    = 0
LVHAR  = .TRUE.
```

[LVHAR](https://vasp.at/wiki/LVHAR) writes the ionic and Hartree contributions
to LOCPOT in eV. Leave `LVTOT` unset for this recipe. Using
[LVTOT](https://vasp.at/wiki/LVTOT) alone includes the exchange-correlation
contribution, which can decay slowly in vacuum. Tell v_ase which potential
you actually wrote. For an asymmetric slab, check for a residual electric
field and converge the [dipole correction](https://vasp.at/wiki/LDIPOL)
along the slab normal before interpreting either plateau.

## 2. Read the slab Fermi energy

In the directory of the converged static calculation, inspect the last
Fermi-energy entry. Use either file from that run.

```bash
grep 'name="efermi"' vasprun.xml | tail -1
grep 'E-fermi' OUTCAR | tail -1
```

Record the signed value in eV. An empty result, truncated file or
unconverged electronic step requires investigation. OSZICAR's total energy
cannot substitute for the Fermi energy.

(open-locpot)=
## 3. Take the planar average in v_ase

### Open LOCPOT

Open `LOCPOT` as a structure and grid. If the slab is already open, choose
**Style → Volumetric data → Import volumetric data…**. Select
**VASP · LOCPOT**, the **LVHAR** potential and **FP64**. Confirm the unit is eV.

```{figure} assets/surface-analysis/cu-open.png
:alt: Cu(111) slab with LOCPOT selected under Analyze

Select LOCPOT in the scene and open Analyze → Volumetric data. The six atoms span six layers.
```

### Choose the surface normal

Click **Planar average → Open planar average**. Choose **c* · (001)** under
**Normal**. At each height, the graph averages the potential over the ab plane.
Here the normal is parallel to z. In a skew cell c* can differ from c.

```{figure} assets/surface-analysis/cu-plain.png
:alt: Six wells in the unshaded potential profile

Count the six Cu layers in the deep wells. The flat ends correspond to vacuum. No region is selected yet.
```

### Pin one height

Click the curve near **30 Å** and choose **Front**. The black line on the
graph and the turquoise plane in the cell mark the same height above the
slab. To release the marker, hover over the line and click the red minus.

```{figure} assets/surface-analysis/cu-edge.png
:alt: A pinned plane above the Cu slab and its black reference line

The probe marks a single plane. The vacuum average still has no selected interval.
```

## 4. Follow the vacuum through the periodic boundary

Expand **Vacuum level**. Use **Min. width** 1 Å and **Max |ΔV/Δz|**
0.002 eV/Å. Choose the **Shared** region in this Cu(111) example.

```{figure} assets/surface-analysis/cu-lower.png
:alt: Vacuum settings and the mean over 229 samples

Check the width and sample count alongside the mean.
```

```{figure} assets/surface-analysis/cu-band.png
:alt: The same plateau highlighted at both ends of the periodic plot

The amber bands meet across the cell boundary. The black line marks one height.
```

```{figure} assets/surface-analysis/cu-vacuum.png
:alt: A probe plane in the vacuum above Cu

Rotate the slab to check the position of the probe plane.
```

Follow the signed normal through the unique largest gap in the projected
atomic positions. Adjacent raw samples must pass the slope test, including
the step across the boundary. A jump there breaks the interval. For a polar
slab check the dipole correction and keep separate plateaus distinct.

The flat region starts at 26.647 Å, crosses the periodic origin and ends at
7.789 Å. Its width is 15.578 Å. In the
{download}`504-point profile (CSV) <assets/surface-analysis/cu111-potential.csv>`,
take rows 390–503 and 0–114 (zero-based, inclusive) exactly once.
The 229 samples have a mean of 4.526833 eV and a range of 0.000872 eV.
Vary the window and check convergence before deciding how many digits to report.

## 5. Subtract and compare

The shared plateau gives **4.526833 eV**. To practice the subtraction,
enter **−0.40 eV** for the Fermi energy. You should get
**4.526833 − (−0.40) ≈ 4.93 eV**. The assumed Fermi energy makes this a
worked example. Use the Fermi energy from your own slab run to report Φ.

```{raw} html

<div class="vase-practice" lang="en"></div>
```

Compare with experiment only after independently establishing the surface preparation, convergence and the Fermi energy of the same calculation.

For a complementary real-space view of adsorption, see
[Charge density difference](charge-density-difference.md).
