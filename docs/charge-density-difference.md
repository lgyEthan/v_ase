# Charge density difference

Compare the electron density of a combined structure with the sum of its
frozen fragments. v_ase uses Δn = n(total) − n(fragment A) − n(fragment B).
Positive Δn is electron accumulation and negative Δn is depletion.

## Open the CO on Cu example

Download [CO on Cu](https://github.com/lgyEthan/v_ase/raw/v0.6.3/v_ase/data/CO-on-Cu.vase)
and open the project with **File → Open**. It contains four 80 × 80 × 384 grids,
signed isosurfaces and a (100) section through C and O. Select a dataset in
**Scene → Volumetric data** to inspect its values or change its appearance.

```{vase-animation} assets/readme_charge_density_difference.gif
:fallback: assets/charge_density_difference.png
:alt: Signed charge density difference isosurfaces on a copper slab with a section extending across periodic cells
```

## Calculate from your own CHGCAR files

1. Run single-point calculations for the combined system and each fragment.
   Keep the fragment positions and unit cell as in the combined structure,
   and use compatible electronic-structure settings and the same fine FFT
   grid. Check electronic convergence and the fragment electron counts.
2. Open the combined structure, then choose **Style → Volumetric data →
   Import volumetric data…** for each grid. Pick **CHGCAR** and **FP64**.
   Name the three grids `Total`, `Slab` and `CO` so you can distinguish them
   even when every file is named CHGCAR. Use the eye beside each input to
   hide its surface while viewing the result.
3. In **Combine**, choose **Charge density difference** and assign **Total
   system**, **Fragment A** and **Fragment B**. Click **Calculate Δn**. The
   fields must share the same grid dimensions, cell, origin, boundary
   conditions, endpoint convention and density units. The input grids stay
   available in the document.
4. In **Isosurface**, set the threshold and positive and negative colors.
   **Negative magnitude** can be set independently or left empty to use the
   positive magnitude. Use equal magnitudes when comparing the extent of the
   two lobes. The units are e/Å³.

## Read the units for your calculation

For VASP CHGCAR and CHG, a stored sample is the electron number density
multiplied by the whole cell volume. Dividing the sample by the cell volume
in Å³ gives e/Å³. Integrating over the cell multiplies by the voxel volume
V/N, so the integral is the mean of the stored samples. Check it against
`NELECT`. No Bohr factor is needed to read VASP density into e/Å³.
Conversely, 1 e/bohr³ is about 6.7483 e/Å³. LOCPOT is in eV and ELF is
dimensionless. [VASP CHGCAR format](https://vasp.at/wiki/index.php/CHGCAR) ·
[VASP LOCPOT format](https://vasp.at/wiki/LOCPOT)

Cube and XSF describe the grid geometry and can hold different scalar
quantities. Under **Style → Volumetric data → Source & units**, identify the DFT output
and choose its quantity before adding the calibrated field. For Quantum
ESPRESSO `pp.x`, select the `plot_num` you used. For example, total electron
density (`plot_num=0`, `spin_component=0`) uses e/bohr³ and
total potential (`plot_num=1`) uses Ry. For CP2K choose the electron density
from `E_DENSITY_CUBE` and distinguish GPW valence from all-electron GAPW
hard + soft. For GPAW all-electron densities, distinguish a direct array
export (e/Å³) from the Bader recipe that multiplies by `Bohr**3` (e/bohr³).
Select **Other · specify units** for an exporter or
quantity outside these presets. Use matching electronic-structure settings
and matching density definitions for all three frozen-fragment calculations.
[Quantum ESPRESSO pp.x output units](https://www.quantum-espresso.org/Doc/INPUT_PP.html) ·
[CP2K E_DENSITY_CUBE](https://manual.cp2k.org/trunk/CP2K_INPUT/FORCE_EVAL/DFT/PRINT/E_DENSITY_CUBE.html) ·
[GPAW density export](https://gpaw.readthedocs.io/tutorialsexercises/wavefunctions/charge/charge.html)

**Isovalue unit** changes how the thresholds are entered and displayed.
The graph's **Units** controls independently choose the distance and field
units for the plot and CSV. Switching units preserves the physical threshold.

## Explore and export a section

Open **Analyze → Volumetric data**. Choose **Add Plane** to specify (h k l)
and a signed distance from the grid origin along the normal. Alternatively,
select three noncollinear atoms and choose **Slice through selected atoms**.
With more atoms, the plane passes through their centroid and minimizes the
sum of squared perpendicular distances. Select the plane in the view and
press `G` to move or `R` to rotate it.

Under **2D slice plots**, choose **Open 2D slice plot**. Each plane has its
own graph. Add another plane to compare cuts, or open **Planar average**
alongside them. Use the header icons to move a plot into the viewport,
dock it beside the structure or open its settings on the right.

**Section extent → Unit cell** shows one cell.
**Viewport repeats** clips the graph to the same repeated cell shown in 3D.
**Periodic fill** continues the same plane through neighboring unit cells
and fills the plotted window in periodic directions. Set **Window scale**
for the initial extent or pan the graph to see other images. Nonperiodic
boundaries clip both modes.

![Periodic fill extends the CO on Cu section beyond the visible cell](assets/charge_density_periodic.png)

**Color range** in the plane controls sets the plotted field range.
Under **Contours & annotations**, choose the contour interval, line style,
width, colors and background. Toggle **Unit cell** for dashed cell boundaries,
including in periodic fill. **Atom positions** and **Element labels** work
independently. The *u* and *v* windows set the initial crop as percentages
of the section extent. The initial view uses equal physical scales. Drag a
box to zoom independently along the two axes. In **Periodic fill**, drag
to pan or hold **Shift** while dragging to zoom into a rectangle.
**Reset graph view** restores the configured view and keeps the colors,
units and annotations.
The graph axes can use Å or bohr. The contour colors initially follow the signed isosurface colors. **PNG** saves the graph and **CSV** saves the section's
in-cell samples. The display windows and zoom affect the image. CSV contains
the full section.

For an electron density, the graph also offers **Planar average** (e/Å³),
**Cross-section integral** (e/Å), and **Cumulative charge** (e). Choose the
normal corresponding to (100), (010) or (001). The distance follows the
reciprocal-cell direction even for a skew cell. The cross-section integral
multiplies the average by the area of one cell section. Its units are e/Å or e/bohr
according to the distance unit. Cumulative charge integrates it outward
from the grid origin and is reported as a change in electron count. Finite
endpoint-exclusive grids such as molecular Cube files use their actual
grid nodes and left-voxel integration. Periodic and endpoint-inclusive
profiles use trapezoidal integration. The final value is the net charge
difference in the cell, so neutral reference fragments can give a value near
zero despite substantial redistribution. The profile CSV includes all three
quantities.

## Locate the vacuum level in a slab calculation

Download the [Cu(111) LOCPOT example](https://github.com/lgyEthan/v_ase/raw/v0.6.3/examples/cu111_locpot/Cu111-LOCPOT.zip),
unzip it, and open `LOCPOT`. The example has six Cu layers in a 1×1
surface cell with 12 Å of vacuum on each side. The static PBE calculation
uses VASP 6.4.3, a 15×15×1 Γ-centered mesh, a 500 eV cutoff, and an
electronic convergence threshold of 10⁻⁷ eV. The ZIP includes the structure
and calculation settings.

Import **LOCPOT** and select the potential written by your calculation.
`LVHAR` includes ionic and Hartree contributions. `LVTOT` also includes
exchange and correlation. Both use eV. Select the appropriate spin channel
when the calculation writes two potentials. [VASP LOCPOT](https://vasp.at/wiki/LOCPOT)

Choose **Analyze → Volumetric data → Planar average → Open planar average**.
Choose **c* · (001)** for this slab. Hover over a sample to show a plane
at its position in the 3D view. Change **Normal** in the graph settings
to average along another lattice direction. Drag a box to zoom or use
**Reset graph view** to return to the initial extent.

```{vase-animation} assets/readme_cu111_locpot.gif
:fallback: assets/readme_cu111_locpot.png
:alt: Cu(111) planar potential in eV with a vacuum plateau and a moving probe plane
```

For N VASP layers at perpendicular cell height H, sample i lies at
iH/N for i = 0, …, N − 1.

Expand **Vacuum level** and inspect the candidates above and below the atoms.
The default search requires at least 1 Å of consecutive steps with changes
below 0.002 eV per step after a circular five-point moving average. The
reported mean and energy span use the original samples. Check the shaded
interval against the structure and the slope of the potential. For a slab
that crosses the cell boundary, center it before looking for both plateaus.
