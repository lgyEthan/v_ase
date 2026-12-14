# Work function of Cu(111)

The work function is the energy it takes to move an electron from the
Fermi level of a metal into vacuum just outside its surface. For a slab,
read the vacuum level on the side you want to study and subtract the
Fermi energy from the same calculation.

**Φ = E<sub>vac</sub> − E<sub>F</sub>** (eV)

{download}`Download Cu(111) LOCPOT and input files (ZIP, 3.5 MB) <../examples/cu111_locpot/Cu111-LOCPOT.zip>`
· [Open LOCPOT](#open-locpot) · [한국어](work-function-ko.md)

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

## 4. Choose the side facing the surface of interest

Expand **Vacuum level** in the graph settings. Set **Min. width** to **1 Å**
and **ΔE** to **0.002 eV** per grid step. Select **Region → Lower**.

```{figure} assets/surface-analysis/cu-lower.png
:alt: Lower vacuum interval highlighted on the left

The amber band covers 0.000–8.814 Å below the slab. The pinned line stays at its original height.
```

Switch to **Region → Upper** to analyze the top face. The amber band with
dotted edges spans the samples used for the mean. Choose **Select region…**
to hide the band without removing your reference plane.

```{figure} assets/surface-analysis/cu-band.png
:alt: Upper vacuum interval highlighted on the right

Above the slab, the interval spans 25.622–34.367 Å. The black line marks one sample height.
```

Rotate the structure to check that the plane lies in vacuum above the desired
surface. Moving the probe leaves the selected interval in place.

```{figure} assets/surface-analysis/cu-vacuum.png
:alt: Oblique view of the surface, plane and vacuum region

For inequivalent surfaces, keep the lower and upper results separate.
```

Inspect the slope and vary the window to check stability. A five-point moving
average helps locate this interval. The reported mean uses the original
samples. If the graph keeps sloping, check the slab, vacuum and dipole
correction before accepting a value.

![Cu(111) planar potential from the packaged LOCPOT. The enlarged upper vacuum region shows the mean and the small slope near its inner edge.](assets/surface-analysis/cu111-potential.png)

| Side | Sampled heights (Å) | Mean potential (eV) | Peak-to-peak variation (eV) |
| --- | ---: | ---: | ---: |
| Lower | 0.000–8.814 | 4.526314 | 0.01151 |
| Upper | 25.622–34.367 | 4.526339 | 0.01147 |

These numbers reproduce the default search on the supplied grid. The
two mean values agree to about 0.03 meV. This agreement checks symmetry.
The spread within each interval is larger, so avoid reporting all of the
displayed digits as physical accuracy. Download the
{download}`504-point profile (CSV) <assets/surface-analysis/cu111-potential.csv>`
or choose **CSV** in the right panel to inspect the samples.

## 5. Subtract and compare

The upper plateau gives **4.526339 eV**. To practice the subtraction,
enter **−0.40 eV** for the Fermi energy. You should get
**4.526339 − (−0.40) ≈ 4.93 eV**. The assumed Fermi energy makes this a
worked example. Use the Fermi energy from your own slab run to report Φ.

```{raw} html

<div class="vase-practice" lang="en"></div>
```

An experimental reference for clean Cu(111) is **4.94 ± 0.03 eV**
[Gartland, Berge and Slagsvold, Physical Review Letters 28, 738 (1972)](https://doi.org/10.1103/PhysRevLett.28.738).
Compare your converged calculation with the experimental surface preparation
and crystal face in mind. Adsorbates can change the work function.

For a complementary real-space view of adsorption, see
[Charge density difference](charge-density-difference.md).

```{toctree}
:hidden:

work-function-ko
```
