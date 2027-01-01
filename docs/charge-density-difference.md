# Charge density difference

Look along the Cu–C bond in the first structure. Which parts of the bond gain
electron density when CO adsorbs? To see the change, subtract the densities
of the isolated slab and molecule from the density of CO on Cu. Use the same
atomic positions in all three calculations. Positive Δn marks a gain in
electron density and negative Δn marks a loss.

{download}`Download the three POSCAR and CHGCAR pairs (ZIP, 31 MB) <assets/surface-analysis/CO-Cu-inputs.zip>`
· [Start with the files](#open-combined)

The three grids are reconstructed from `CO-on-Cu.vase`. They contain no PAW augmentation records. Use them for visualization and numerical checks. See [example provenance](example-inputs.md) before reuse.

::::{container} surface-systems

```{figure} assets/surface-analysis/system-0.png
:alt: CO adsorbed on 16 Cu atoms

**A · CO on Cu**

`1_total` · 16 Cu + C + O
```

```{figure} assets/surface-analysis/system-1.png
:alt: Frozen copper slab

**B · Cu slab**

`2_slab` · 16 Cu
```

```{figure} assets/surface-analysis/system-2.png
:alt: CO at its original adsorption site

**C · CO molecule**

`3_CO` · C + O
```

::::

**Δn(r) = n<sub>A</sub>(r) − n<sub>B</sub>(r) − n<sub>C</sub>(r)**

Compare A and C. The molecule in C sits at exactly the height it had above
the Cu surface. If you center it in the empty cell, the subtraction will
compare different points in the molecule.

## Calculate from your own CHGCAR files

Extract the ZIP to find one POSCAR and one CHGCAR in each folder.
The sample grids reproduce the project densities for visualization. They
omit PAW augmentation data and the archive has no POTCAR. Use your
original calculation files for a VASP restart. With the sample, skip to
[step 3](#open-combined). For your own calculation, start below.

### 1. Freeze the three structures

Relax CO on the slab, then use the final coordinates to prepare three
static calculations. For B, delete C and O. For C, delete the Cu atoms.
Keep the cell, vacuum and remaining coordinates fixed. A second relaxation
would mix the effect of moving atoms into the density difference.

| Folder | Keep at their final positions | Label in v_ase | Sign |
| --- | --- | --- | --- |
| `1_total/` | Cu slab and CO | CO on Cu | +1 |
| `2_slab/` | Cu only | Cu slab | −1 |
| `3_CO/` | C and O only | CO molecule | −1 |

In each directory prepare a POSCAR and the corresponding POTCAR in species
order. Use the same PAW data for each element wherever it occurs. Keep the
functional, cutoff, k-point mesh and numerical settings consistent. Check
the intended electron count and spin state of each fragment. Do not copy
a fixed `NELECT` from the complete system to both fragments.

### 2. Write three comparable densities

Run a self-consistent calculation for each structure with the atoms fixed.
These INCAR settings reproduce the grid in the example. Choose the energy
cutoff, k-point mesh and convergence criteria for your system.

```text
IBRION = -1
NSW    = 0
LCHARG = .TRUE.
PREC   = Accurate
EDIFF  = 1E-7
NGXF   = 80
NGYF   = 80
NGZF   = 384
```

For a different cell, start with the converged total system. Read its fine
FFT grid from `OUTCAR` and use those dimensions for both fragments. Check
the actual grid, electron count and electronic convergence in all three runs.

```bash
for run in 1_total 2_slab 3_CO
do
  echo "$run"
  grep -E 'NELECT|NGXF|EDIFF is reached' "$run/OUTCAR" | tail -5
done
```

Keep each `CHGCAR` in its original folder when you copy the results. Bring
along `1_total/POSCAR` so you can plot all three grids on the same structure.
Use the total charge block from each file.

(open-combined)=
### 3. Open the combined system

Open `1_total/POSCAR`. Select **Style → Volumetric data**. In the
[desktop tutorial](tutorials/cdd.md), the combined structure is already open.

```{figure} assets/surface-analysis/co-start.png
:alt: CO on Cu with an empty dataset list

Look for 16 Cu atoms and one CO molecule. No grids have been imported yet.
```

Click **Import volumetric data…**. In the main editor, navigate to the folder
you extracted. The tutorial opens the sample picker shown here.

```{figure} assets/surface-analysis/co-folders.png
:alt: Sample folders for the combined system and fragments

All three files are named CHGCAR. Check the folder before each import.
```

(import-total)=
### 4. Import CO on Cu

Open **1_total**. Select **CHGCAR** and click **Open**.
Enter **CO on Cu** under **Name**. Choose **VASP · CHGCAR** and **FP64**, then click **Import**.

::::{container} surface-import

```{figure} assets/surface-analysis/co-choose.png
:alt: 1_total/CHGCAR selected

**1_total** / CHGCAR
```

```{figure} assets/surface-analysis/co-import.png
:alt: CO on Cu import settings

**CO on Cu** · VASP · CHGCAR · FP64
```

::::

Near a Cu nucleus, two large densities can differ by very little. Use FP64 for all three grids to retain precision in the subtraction. v_ase already divides the CHGCAR values by the cell volume to give e/Å³.

```{figure} assets/surface-analysis/co-ready-1.png
:alt: Scene after importing CO on Cu

**1 / 3** · CO on Cu
```

### 5. Import Cu slab

In the same tab, click **Import volumetric data…** again. Open **2_slab**, select **CHGCAR** and click **Open**.
Enter **Cu slab** under **Name**. Choose **VASP · CHGCAR** and **FP64**, then click **Import**.

::::{container} surface-import

```{figure} assets/surface-analysis/co-slab.png
:alt: 2_slab/CHGCAR selected

**2_slab** / CHGCAR
```

```{figure} assets/surface-analysis/co-import-slab.png
:alt: Cu slab import settings

**Cu slab** · VASP · CHGCAR · FP64
```

::::

Look for two datasets on the left. The viewport should still show CO above the slab. You added a grid to the combined structure.

```{figure} assets/surface-analysis/co-ready-2.png
:alt: Scene after importing Cu slab

**2 / 3** · CO on Cu · Cu slab
```

### 6. Import CO molecule

Click **Import volumetric data…** once more. Open **3_CO**, select **CHGCAR** and click **Open**.
Enter **CO molecule** under **Name**. Choose **VASP · CHGCAR** and **FP64**, then click **Import**.

::::{container} surface-import

```{figure} assets/surface-analysis/co-molecule.png
:alt: 3_CO/CHGCAR selected

**3_CO** / CHGCAR
```

```{figure} assets/surface-analysis/co-import-molecule.png
:alt: CO molecule import settings

**CO molecule** · VASP · CHGCAR · FP64
```

::::

Open **Grid details** for each dataset. All three should have **80 × 80 × 384** points. Also compare the cell, origin, boundaries, endpoint convention and units. Equal grid dimensions alone cannot establish that samples coincide.

```{figure} assets/surface-analysis/co-ready-3.png
:alt: Scene after importing CO molecule

**3 / 3** · CO on Cu · Cu slab · CO molecule
```

### 7. Subtract both fragments

Click **Combine**. Set **CO on Cu** to **+ Add**, **Cu slab** and **CO molecule**
to **− Subtract**, and each scale to **1**. Leave unrelated datasets on **Exclude**.

```{figure} assets/surface-analysis/co-combine.png
:alt: Three signed terms in Combine

Check the expression below the rows. It should read CO on Cu − Cu slab − CO molecule.
```

Click **Combine datasets** and select the new result in **Scene → Volumetric data**.

```{figure} assets/surface-analysis/co-result.png
:alt: Charge density difference and its three inputs

Select the fourth entry to plot Δn. The first three entries are the densities of A, B and C.
```

The example densities integrate to approximately **282, 272 and 10 electrons**
respectively. Their difference integrates to about **2 × 10⁻⁸ electrons**
in this file. For neutral fragments the signed integral should be close to
zero, even when the density changes considerably around a bond. For charged
fragments compare the integral with the specified electron-count difference.

### 8. Compare accumulation and depletion

Open **Isosurface → Positive + negative**. Set the positive level to
**0.006 e/Å³** and leave **Negative magnitude** empty to match the two magnitudes.

```{figure} assets/surface-analysis/co-iso.png
:alt: Signed isosurfaces at ±0.006 e/Å³

At ±0.006 e/Å³, the saved CO-on-Cu project uses orange (#d45b34) for accumulation and blue (#3269be) for depletion. Colors can differ in illustrations. Check the color settings when you open a different project.
```

Double the level to **0.012 e/Å³**. Compare the lobes at the same Cu–C bond.

```{figure} assets/surface-analysis/co-stronger.png
:alt: The same scene at ±0.012 e/Å³

The smaller lobes near the bond fall below the higher threshold. To estimate how many electrons moved, define a region and integrate Δn over it.
```

(slice-co)=
### 9. Slice through the Cu–C–O axis

Return the level to **0.006 e/Å³**. With the difference selected, choose
**Analyze → Volumetric data → 2D slice plots → Add Plane**.

```{figure} assets/surface-analysis/co-plane-add.png
:alt: Add Plane in the analysis panel

Check that the active dataset is the difference before adding the plane.
```

Choose **(100)**. The center of this cell lies at x = 2.55619 Å. Both C and
O lie at fractional x = 0.625, so the cut needs to move to
**0.625 × 5.112382 Å ≈ 3.19524 Å**. Click carbon in the structure, Shift-click
oxygen and choose **Fit offset to selected atoms**. The plane keeps its (100)
direction and **Offset / Å** changes to 3.195239.

```{figure} assets/surface-analysis/co-plane.png
:alt: Vertical section at x = 3.19524 Å

The plane intersects C, O and the Cu atom below the molecule.
```

Choose **Open 2D slice plot**. Locate zero on the color bar and compare
the Cu–C bond with the region above O. The map samples the density at each
point on the plane. A planar average would reduce the pattern to a single value.

```{figure} assets/surface-analysis/co-cross-section.png
:alt: CO and Cu along the cut with its matching 2D plot

The graph and the plane in the viewport show the same section in e/Å³.
```

Open the graph settings. Choose **Display → Map + contours**, set **Contour
interval** to **0.006** in e/Å³ and turn on **Atom positions** and
**Element labels**. Use the atoms to line up the map with the structure.

```{figure} assets/surface-analysis/co-contours.png
:alt: Map and contours through the adsorbed molecule

Positive and negative contours use separate colors. A smaller interval gives more lines.
```

Switch **Display** to **Contours** to remove the colored background.
Check the positive and negative line styles before saving the figure with **PNG**.
Use **CSV** to inspect the underlying samples.

```{figure} assets/surface-analysis/co-lines.png
:alt: Signed contour lines without the color map

With the signed line style, solid lines mark positive Δn and dotted lines mark negative Δn.
```

For more settings, see [section plots](field-planes.md).
For the vacuum potential, see [Work function of Cu(111)](work-function.md).

## Open the CO on Cu example

Download {download}`CO on Cu project <../v_ase/data/CO-on-Cu.vase>`
and open the project with **File → Open**. It contains four 80 × 80 × 384 grids,
signed isosurfaces and a (100) section through C and O. Select a dataset in
**Scene → Volumetric data** to inspect its values or change its appearance.

```{vase-animation} assets/readme_charge_density_difference.gif
:fallback: assets/charge_density_difference.png
:alt: Signed charge density difference isosurfaces on a copper slab with a section extending across periodic cells
```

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
of the section extent. Drag a box to zoom into a region.
The plot keeps the same distance per pixel along *u* and *v* when you resize
the window, zoom or change the crop. The two sides of the zoom box move independently. Select a wide strip or a tall column to see exactly that range. The plot uses the shape of your selection and leaves any extra space around it. In **Periodic fill**, drag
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

For a complete calculation, follow [Work function of Cu(111)](work-function.md).

Download the {download}`Cu(111) LOCPOT example <../examples/cu111_locpot/Cu111-LOCPOT.zip>`,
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
Choose **c* · (001)** for this slab. Move the pointer anywhere inside the
plot to see a vertical line and its plane in 3D. Click once to pin the pair.
Move near a pinned line and click the red minus at the top to remove it.
Place the graph in the viewport and include graphs in the image or HTML
export to keep those references. Change **Normal** in the graph settings
to average along another lattice direction. Drag a box to zoom or use
**Reset graph view** to return to the initial extent.

```{vase-animation} assets/readme_cu111_locpot.gif
:fallback: assets/readme_cu111_locpot.png
:alt: Cu(111) planar potential in eV with a vacuum plateau and a moving probe plane
```

For N VASP layers at perpendicular cell height H, sample i lies at
iH/N for i = 0, …, N − 1.

Expand **Vacuum level** and inspect the candidates above and below the atoms.
Choosing a **Region** adds an amber band to the graph. Its width represents
the averaging interval. The black line and turquoise plane mark one height.
The default search requires at least 1 Å of adjacent raw samples with
absolute slope below 0.002 eV/Å. Check the largest periodic gap against the
structure. A shared plateau does not independently resolve both surfaces.
Section CSV includes the applied Gaussian width in voxels. Planar averages
and charge integrals always use the original grid.
