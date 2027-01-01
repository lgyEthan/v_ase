<p align="center">
  <img src="docs/assets/v_ase-castle.png" width="360" alt="v_ase castle">
</p>

# v_ase

v_ase is a desktop viewer and editor for atomistic simulations built on the
Atomic Simulation Environment (ASE). Measure a bond in a crystal, follow
atoms through a trajectory, or plot a charge-density difference. Save your
work as an editable project, a figure, or an interactive HTML file.

[![PyPI version](https://img.shields.io/pypi/v/v_ase-gui.svg)](https://pypi.org/project/v-ase-gui/)
[![Documentation](https://readthedocs.org/projects/v-ase/badge/?version=latest)](https://v-ase.readthedocs.io/en/latest/)
[![License: AGPL v3+](https://img.shields.io/badge/license-AGPL--3.0--or--later-2f855a.svg)](LICENSE)

**Documentation** · [English](https://v-ase.readthedocs.io/en/latest/) · [한국어](https://v-ase.readthedocs.io/en/latest/ko/)

[Find a feature](https://v-ase.readthedocs.io/en/latest/features.html) ·
[First steps](https://v-ase.readthedocs.io/en/latest/quickstart.html) ·
[Equations and units](docs/methods.md) ·
[Large structures and grids](docs/performance.md)

## Learn with the tutorial

**v_ase 0.6.9** includes 18 lessons with 76 steps in English and Korean. Open **Tutorial**
and choose a lesson from the timeline. The examples work offline.

* [LAMMPS](docs/lammps.md) uses a changing box and two types of oxygen.
  Attach the data file. In one checklist, edit both oxygen labels, keep the
  500 u mass and apply the settings to all 11 frames. Compare the partial RDFs.
* [Diffusivity](docs/diffusion.md) tracks 256 chloride ions in molten NaCl. Follow the rising MSD over 20 ps,
  then enable **Fit diffusivity** to compare slopes over different intervals.
* [Illustrated tutorials](docs/tutorial.md) include the built-in LOCPOT and CHGCAR examples.

For a VASP example, [map the charge density difference for CO on Cu](https://v-ase.readthedocs.io/en/latest/charge-density-difference.html)
or [calculate the work function of Cu(111)](https://v-ase.readthedocs.io/en/latest/work-function.html).

## Local crystallinity

In **Analyze → Local crystallinity**, color atoms by local order and follow the
mean and quartiles across a trajectory. **Run trajectory** opens the curve
and current distribution together in the viewport. Drag across the curve
to scrub the same frames as the timeline. Move or resize the window or
choose **Dock in panel** to return both plots to the inspector. Try the [Cu–EMT lesson](docs/tutorials/crystallinity.md)
or read the [equations and method comparison](docs/crystallinity.md).
The default uses twelve nearest neighbors and degree six. Periodic Voronoi
cells use double precision through SciPy. PTM requires the optional mdapy package.

## Download and install

**[v0.6.9 installation guide](https://v-ase.readthedocs.io/en/latest/desktop.html#choose-a-download)**

| Computer | Installer | ZIP |
| --- | --- | --- |
| Apple silicon Mac (M-series), macOS 15+ | [DMG](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-mac-arm64.dmg) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-mac-arm64.zip) |
| Intel Mac, macOS 15+ | [DMG](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-mac-x64.dmg) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-mac-x64.zip) |
| Windows 10/11, Intel or AMD 64-bit | [EXE](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-win-x64.exe) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.9/v_ase-0.6.9-win-x64.zip) |

Box-select all but the first ridge of the ribbon. Press **R**, then **Z**,
type `1.538889` and press **Enter**. Leave one more ridge out of the selection
each time. After nine turns, the last ridge has rotated by 13.85°.

![Successive atom selections and rotations turn a flat phosphorene ribbon into a twist](docs/assets/github/readme_phosphorene_twist.gif)

The desktop app includes Python and ASE. Choose the build for your Mac
processor or the x64 installer for Windows 10/11. Use the Python package on
Linux or a remote workstation. To try the editor with a small structure,
download the ethane CIF from [Example inputs](https://v-ase.readthedocs.io/en/latest/example-inputs.html).
On either Mac architecture, double-click **Install v_ase** directly
in the disk image. Leave the installer there. It installs v_ase in Applications.
Choose the optional Cycles renderer before starting. The installer shows the current
stage and elapsed time. During package installation the percentage comes from macOS.
Once installation succeeds, leave **Launch v_ase** checked beside **Close** to open the app, or clear it to
finish without launching. On Windows this choice appears beside **Finish**.

On Windows, choose a dedicated app folder and save projects elsewhere. You can
cancel while the installer unpacks files. The
uninstaller keeps your settings unless you tick
[the box to delete them](https://v-ase.readthedocs.io/en/latest/desktop.html#update-or-uninstall).

On first launch, the [tutorial](https://v-ase.readthedocs.io/en/latest/desktop.html#learn-with-the-guided-tutorial)
opens in a separate window if you accept the invitation. **Show me** plays the
current step. **Next** skips it. Open **Tutorial** to return later, or use
**⋯ ▸ Tutorial** in the browser.

Set the interface and tutorial languages independently in **Settings**
(⌘, on Mac or Ctrl+, on Windows). For example, you can follow the Korean
instructions while keeping the menus in English.

### Python and Jupyter

With Python 3.10 or newer, install [v_ase from PyPI](https://pypi.org/project/v-ase-gui/).

```bash
python -m pip install v_ase-gui
v_ase gui
```

Use `v_ase gui POSCAR` to open a file from the command line. In Python or Jupyter,
pass an ASE object directly to v_ase.

```python
from ase.build import molecule
from v_ase import view

view(molecule("H2O"))
```

[Python installation](https://v-ase.readthedocs.io/en/latest/installation.html) ·
[Jupyter and remote systems](https://v-ase.readthedocs.io/en/latest/notebooks-remote.html)

## Open, edit, and save

1. Choose **File → Open** or drop a structure file into the window. v_ase reads
   extended XYZ, ASE trajectories, CIF, VASP files, and [other formats](https://v-ase.readthedocs.io/en/latest/formats.html).
2. Use **View only** to inspect a structure or play a trajectory. Switch to
   **Edit structure** to change atoms, coordinates, or the cell.
3. Save a `.vase` project to continue editing later. Use
   **Export HTML View** to share an interactive view or **Render → Image** to
   save a figure.

Closing the last desktop document leaves an empty tab. Press **Command/Ctrl+W**
again from that tab to close the window.

For a first measurement, open the ethane example and press **X** for a side
view. Click one carbon and Shift-click the other. Their separation is **1.52 Å**.
**Find tools…** (⌘F / Ctrl+F) locates commands in any panel.

[Quick start](https://v-ase.readthedocs.io/en/latest/quickstart.html) ·
[Worked examples](https://v-ase.readthedocs.io/en/latest/worked-examples.html) ·
[Keyboard shortcuts](https://v-ase.readthedocs.io/en/latest/shortcuts.html)

[Build and edit](#build-and-edit) · [Water and fields](#water-and-volumetric-fields) ·
[Periodic interfaces](#periodic-cells-and-interfaces) · [Appearance](#atoms-bonds-and-coordination) ·
[Trajectories and analysis](#trajectories-and-analysis) · [Constraints and relaxation](#constraints-and-relaxation) ·
[AI collaboration](#work-with-an-ai-agent) · [Rendering](#render-and-export) · [Save and share](#save-and-share)

### Compare structures side by side

Open the first structure, then choose **Overlays → Add as Overlay** and select
a project, editable HTML or structure file. Expand the filename to show
or hide its atoms, bonds and unit cell. Accept the side-by-side placement or
enter X, Y and Z offsets in Å. Add more projects to compare several independent
unit cells in the same view. Click a filename to move the group or
plot its pair distribution.

Right-click **Unit cell** under a guest to repeat it independently. In **Edit
structure**, **Set Supercell as Cell** makes those copies the guest’s new
unit cell. **Build → Match cells** uses the host and the guest you choose,
including their repeats. [Working with structure overlays](docs/data-input.md#compare-structures-in-one-frame)

![Five copper Wulff shapes in independent unit cells viewed from a rotating camera](docs/assets/github/readme_overlays.gif)

## Build and edit

To select a whole label, tick **Select** in **Style → Atoms → Per-label
appearance**. The selection count appears in the footer, so you can work
down the table without losing your place.

Select atoms and press `G`, `R` or `S` to move, rotate or change their spacing.
Move the pointer to preview the change and click to keep it. The default
rotation center is the average position of the selected atoms. In the
ferrocene exercise, try rotating the upper ring first, then choose **Active
atom (last selected)** and **Shift**-click Fe to see how the pivot changes.
The shortcuts switch the right panel to **Build → Transform**. If you hid
the panel, it stays hidden until **Esc** cancels the preview and reveals it.
The inspector opens the controls for the active object. Change **Pivot** during
rotation or scaling, then press **Enter** to apply or **Esc** to cancel.

### Start from an empty cell

Create a cell, choose a composition and populate it with atoms. Build a crystal
with ASE, or prepare a disordered starting structure and remove close contacts.

![An empty workspace becomes a populated cell, followed by overlap relaxation](docs/assets/github/readme_scratch_amorphous.gif)

[Atomic distributions](https://v-ase.readthedocs.io/en/latest/atomic-distributions.html) ·
[Crystal and atom builders](https://v-ase.readthedocs.io/en/latest/build-atoms.html)

### Add atoms where you need them

Use cell fractions to follow the lattice, including tilted faces. Leave an
Allow limit empty to extend it to the corresponding cell face. Combine
**Allow** regions and cut out **Reject** regions, then run a short Repulsion
relaxation to reduce close contacts before keeping or discarding the trial.
Here, oxygen is added around an existing copper structure while the host remains in place.

![Oxygen atoms placed within a chosen region around copper, then relaxed](docs/assets/github/readme_add_atoms_allowed.gif)

[Insertion regions and placement](https://v-ase.readthedocs.io/en/latest/insertion-regions.html)

### Fill pores and surround surfaces with molecules

Insert rigid molecules into a selected region, set their number or density,
and relax close contacts before keeping the result. This example places water
around hydroxylated graphene-oxide layers.

![Water molecules inserted and relaxed around a layered graphene-oxide structure](docs/assets/github/readme_add_molecules.gif)

[Molecular insertion](https://v-ase.readthedocs.io/en/latest/molecules.html)

### Move, rotate and scale selected atoms

Use `G`, `R` and `S` for direct manipulation, or enter exact values. Rotate a
fragment about its center, the active atom, or a chosen pivot. **Pivot** also
appears in the viewport while the inspector is hidden. In a periodic
cell, **Minimum image (MIC) for R and S** turns a fragment split by the cell
boundary as one piece. Press Enter to
apply the preview or Escape to restore the starting positions. Use
**Build → Rigid translation** to move selected or all atoms by Cartesian Å or
fractional cell units in the current frame or every frame.

Right-click a viewport object for its actions. When you have selected atoms,
the menu also offers actions for that selection. Right-drag pans the view.

![A selected ferrocene ring rotates about an explicit pivot and axis](docs/assets/github/readme_ferrocene_pivot.gif)

[Move](https://v-ase.readthedocs.io/en/latest/move.html) ·
[Rotate and choose a pivot](https://v-ase.readthedocs.io/en/latest/rotate.html) ·
[Scale](https://v-ase.readthedocs.io/en/latest/scale.html) ·
[Keyboard controls](https://v-ase.readthedocs.io/en/latest/shortcuts.html)

## Water and volumetric fields

### Show water as a continuous surface

Turn H₂O coordinates into a translucent water envelope while keeping ions and
solids visible. Adjust color, opacity, smoothing and lighting, and follow the
surface through a trajectory.

![An animated translucent water surface surrounds ions and an atomistic membrane](docs/assets/github/water-surface-experiment.gif)

[Water surfaces](https://v-ase.readthedocs.io/en/latest/water-surface.html)

### Explore volumetric data

Drop a grid file onto the current frame and choose **Import volumetric data**,
or start in **Style → Volumetric data**.
Choose **Positive + negative** under **Isosurface definition**.
Drag the slider below **Positive isovalue** to the right. The blue and pink
lobes shrink as you raise the threshold. Drag it back to see where they meet.

To compare two grids, use **Combine** to add or subtract them. Expand the
result in **Scene → Volumetric data** and use the eye icons to switch
between the inputs and the result. To compare areas or volumes, keep the
original sampling with smoothing and smearing off and
[check convergence](docs/isosurfaces.md#comparing-meshes).

![Positive and negative isosurfaces expand and contract as the isovalue changes](docs/assets/github/readme_volumetric.gif)

[Isosurfaces](https://v-ase.readthedocs.io/en/latest/isosurfaces.html) ·
[Import and combine fields](https://v-ase.readthedocs.io/en/latest/field-processing.html)

### Map electron accumulation and depletion

Subtract two frozen fragment densities from the combined density in
**Style → Volumetric data → Combine**. Choose **+ Add** for the full system
and **− Subtract** for each fragment. Open the [CO on Cu project](v_ase/data/CO-on-Cu.vase)
to explore the result. In **Analyze → Volumetric data**, open a plot for each
slice and compare them with a **Planar average**. Press `G` to move a selected
plane or `R` to rotate it. Move across the plot to locate the
corresponding plane in 3D. Click to pin it or use the red minus to remove it.
Use **Reset graph view** to undo a zoom without changing the colors or units.

![Charge density difference for CO on Cu with signed isosurfaces and a section that extends through periodic cells](docs/assets/github/readme_charge_density_difference.gif)

[Charge density difference workflow](https://v-ase.readthedocs.io/en/latest/charge-density-difference.html)

### Locate the vacuum plateau above Cu(111)

The **Planar average** tutorial opens the bundled Cu(111) potential directly.
For a separate document, open the [Cu(111) LOCPOT example](examples/cu111_locpot/Cu111-LOCPOT.zip).
In **Analyze → Volumetric data → Planar average**, choose **c* · (001)**.
Hover along the curve to see the corresponding plane in the structure, or
select **Shared** in **Vacuum level**. The two shaded ends form one periodic
interval with 229 samples and a mean of 4.526833 eV.

![Hovering over the planar potential moves the highlighted plane through the Cu slab and vacuum](docs/assets/github/readme_cu111_locpot.gif)

[Vacuum level workflow](docs/work-function.md)

### Slice through selected atoms

Select three atoms to define a plane, or more to fit a plane through their
positions. To keep a chosen (h k l), select the plane and then any atoms, and use
**Fit offset to selected atoms**. Set the contour spacing and compare one cell with a periodic slice.

![A colored scalar-field plane sweeps through an atomic structure](docs/assets/github/readme_volumetric_plane.gif)

[Field planes and cross-sections](https://v-ase.readthedocs.io/en/latest/field-planes.html)

## Periodic cells and interfaces

### Find a common cell for rotated layers

Explore relative rotations and compatible periodic cells within your strain
and size limits. Preview candidates before creating the matched structure.
Cell tools also provide supercells, wrapping and cell transformations.
Supercell creation preserves supported restraints across periodic boundaries
and checks whether the chosen transform can preserve the constraints.
**Style → Cell** shows the active lattice lengths and angles next to the unit-cell
controls and replication. **Align a with +X and ab with XY** places lattice vector *a*
along +X and the *ab* plane in XY. Find the same action under **Build → Cell
matrix**, **Display & guides**, or the lattice angle in the viewport.
Press `A`, `B` or `C` for an upright view along that lattice vector. Press it
again for the opposite side. `X`, `Y` and `Z` select Cartesian views.

![Rotating a graphene and hBN bilayer reveals a compatible periodic cell](docs/assets/github/readme_commensurate.gif)

[Commensurate rotation](https://v-ase.readthedocs.io/en/latest/commensurate.html#commensurate-same-lattice-rotation) ·
[Cells and supercells](https://v-ase.readthedocs.io/en/latest/cell-tools.html)

### Match different host and guest lattices

Choose a guest overlay or load a second structure. Compare atom count, area
and strain at the same rotation angle. Preview the strained cell and check
the nearest contact across periodic boundaries before applying it. Try
[graphene on WSe₂ and WS₂](https://v-ase.readthedocs.io/en/latest/commensurate.html#graphene-on-two-tungsten-dichalcogenides)
to compare parallel and 30° matches.

![Graphene and MoS2 host and guest lattices are searched for a common periodic cell](docs/assets/github/readme_commensurate_host_guest.gif)

[Host/guest matching](https://v-ase.readthedocs.io/en/latest/commensurate.html)

### Explore interfacial registry

Scan lateral alignments or relax a whole selected fragment as one rigid body.
Registry maps compare geometric contact or bond-strain scores while preserving
the fragment's internal structure. Rigid relaxation checks positional-constraint
compatibility and includes Hookean forces in the gradient. Use **Finish** to keep the result or
**Cancel** to restore the starting structure.

![A selected layer translates rigidly over its host without deforming its internal structure](docs/assets/github/readme_registry_relax.gif)

[Registry maps and rigid translation](https://v-ase.readthedocs.io/en/latest/registry.html)

## Atoms, bonds and coordination

### Give scientific groups their own appearance

Give substrate, surface and adsorbate atoms distinct labels. Set color, radius,
material and visibility for each group, and choose which label pairs form
bonds. The **Atoms** eye hides the spheres while keeping bonds and constraint
guides visible. On a trajectory, apply a selection change to one frame or to
compatible atom indices across frames. Under **Atom indices**, labels sit at atom centers. **Index**
defaults to zero-based ASE order. **Element + Index** starts at zero for each
element. Use **Numbering** to change either default. Choose **Atom index** in
**Color mapping** to color by ASE order.

![Substrate copper is separated into a label and styled independently of the surface oxide](docs/assets/github/readme_cu5o4_view_appearance.gif)

[Atom appearance](https://v-ase.readthedocs.io/en/latest/appearance.html) ·
[Pair-specific bonds](https://v-ase.readthedocs.io/en/latest/bonds.html)

### Reveal coordination polyhedra

Turn on **Style → Polyhedra → Show polyhedra**. A Ti site with four O and
two N neighbors now gives one TiO₄N₂ cage. Compare covalent radii, CrystalNN,
Voronoi, a manual cutoff or exact vertices. **Site analysis** shows where the
neighbor count differs from the hull vertex count. Export distances, distortion,
volume and sharing by site as CSV.

![Two groups of IrO2 coordination polyhedra receive independent colors and face opacity](docs/assets/github/readme_polyhedra.gif)

[Coordination polyhedra](https://v-ase.readthedocs.io/en/latest/polyhedra.html)

## Trajectories and analysis

Before you measure a path, check that atom IDs match across frames. Wrapped
LAMMPS trajectories need `ix`, `iy` and `iz` together.
[How v_ase reconstructs a path](docs/diffusion.md#coordinate-provenance)

### Follow motion and map per-atom properties

Scrub or play a trajectory, color atoms by stored scalar data, and display force
or displacement vectors. Keep a shared colorscale across frames for comparison.
Atom radii can also follow a scalar such as charge or fractional existence.

![Trajectory playback combines a force-magnitude colorscale with force vectors](docs/assets/github/readme_atom_colorscale.gif)

[Trajectories](https://v-ase.readthedocs.io/en/latest/trajectories.html) ·
[Colorscales](https://v-ase.readthedocs.io/en/latest/scalar-colors.html) ·
[Property-based radii](https://v-ase.readthedocs.io/en/latest/property-radius.html) ·
[Forces and displacement](https://v-ase.readthedocs.io/en/latest/vectors.html)

### Edit and match frames

Press **Home** or **End** to jump to the first or last frame. In **Edit
structure**, **⌘T / Ctrl+T** inserts a copy after the current frame. Add
**Shift** to put the copy at the end. **Delete frames** removes a range.
**Interpolate frames** adds editable intermediate structures between each
pair. Five images per pair gives three new structures per interval. Turn on
MIC for the shortest periodic path. Check atom order first.

On the timeline, solid dots mark original frames and teal rings mark
interpolated frames. The brighter line tracks playback. An orange line links
a relaxation to its source frame. While you review the result, source playback
previews the final relaxed geometry there. Turn repeat off to stop at either end.

In **Edit structure**, click **Match atoms…** on the timeline, choose
**Edit → Match trajectory atom indices…** from the document menu, or search
for `permutation` or `atom order` in **Find tools**. Choose **Minimum image**
(default), **Cartesian distance**,
or **SOAP + translation** to match atom indices against frame 1. The SOAP
method applies its rigid shift to the frame before storing the new order. Undo
restores the original coordinates and order.

[Trajectory tools](https://v-ase.readthedocs.io/en/latest/data-input.html#trajectory-tools) ·
[Frame and label editing](https://v-ase.readthedocs.io/en/latest/trajectories.html#frame-identity-and-selection)

### Follow energies and fit a NEB path

**Overlays → Energy graph** plots saved energies, follows playback, and seeks
to a frame when you drag the marker. Click the graph or its Scene row to
choose colors, line styles, markers, and axis limits. Export the graph as PNG
or its data as CSV.

For a saved nudged elastic band (NEB), plot stored energy samples, an ASE
force-based fit, and tangents at the images. Verify atom correspondence and
periodic wrapping before interpreting a fitted barrier. Periodic paths and
force tangents use the same continuous image sequence.

[Energy graph and NEB fits](https://v-ase.readthedocs.io/en/latest/data-input.html#neb-fits-and-force-tangents)

### Measure distances, angles and torsions

Choose **Measure** and click atoms in order. The ruler cursor marks an active
measurement path. The viewport shows each distance and interior angle, with a
torsion for exactly four points. Revisit an atom to close a loop. Open
**Analyze → Measure** to read lattice parameters or inspect a single atom.

![Ordered atom picks reveal a distance, angle and torsion](docs/assets/github/readme_measurement.gif)

[Selection and measurements](https://v-ase.readthedocs.io/en/latest/selection.html)

### Compare local structure with pair distributions

Plot bulk *g(r)* for a 3D periodic cell, neighbors per atom per ångström for a
periodic slab or wire, or a pair-distance probability density for a finite
structure. Select label pairs to compare local environments. Float a graph
over the structure or dock it below. Click it to set curve styles and axis
limits, then export the data as CSV or the plot as PNG.

![Total and label-resolved Cu-Zr radial distribution curves beside the atomic structure](docs/assets/github/readme_rdf.png)

[Radial and pair distributions](https://v-ase.readthedocs.io/en/latest/rdf.html)

## Constraints and relaxation

### Control which directions atoms can move

Keep atoms fixed, restrict motion to a line or plane, or constrain selected
Cartesian or fractional directions. Visible guides make the allowed motion clear.

**FixedLine** restricts motion to a line. In this example a lithium atom moves
along the nanotube axis.

![FixedLine keeps selected atom motion on a visible guide line](docs/assets/github/readme_fixedline.gif)

**FixedPlane** lets an adsorbate move parallel to the surface at a fixed
height. Select the guide to see the blocked normal.

![FixedPlane lets a lithium adsorbate move within a plane above copper](docs/assets/github/readme_fixedplane.gif)

[Fixed atoms, lines, planes and fractional constraints](https://v-ase.readthedocs.io/en/latest/constraints.html)

### Add spring-like restraints

Use Hookean restraints between atoms or relative to a point or plane. The
spring guide shows the relationship as the structure changes.

![A Hookean restraint stretches as the selected atom is moved](docs/assets/github/readme_hookean.gif)

[Hookean restraints](https://v-ase.readthedocs.io/en/latest/constraints.html#hookean)

### Relax and inspect the path

Remove close contacts with built-in repulsion, or optimize using a configured
ASE calculator. Play the relaxation trajectory, keep a chosen frame, or restore
the starting structure. The example shows repulsive overlap removal.

A file with stored energies and forces still needs a live calculator for a
physical optimization. Without one, v_ase warns you and only removes overlaps.
Discard the trial to return to the stored results.

![A crowded atomic cluster separates during repulsive relaxation](docs/assets/github/readme_relaxation.gif)

[Relaxation and calculators](https://v-ase.readthedocs.io/en/latest/relaxation.html)

## Work with an AI agent

Connect an MCP-capable agent to the open v_ase document to edit a structure or
prepare a figure. You can inspect the changes and continue by hand. Install the
Skill matching your v_ase version, then connect the MCP server.
[Skill and MCP setup](https://v-ase.readthedocs.io/en/latest/agent-setup.html)

In the desktop app, choose **Help → Choose AI files folder…** to pick the folder
an agent may read. **Stop sharing AI folder** takes the access back.

You can go on with other work meanwhile. The agent needs neither your keyboard and
mouse nor the front of your screen, and it works while the window is minimized.
[Keep working in another app](docs/ai-tools.md#keep-working-in-another-app)

![Graphene in the editor during successive agent and manual edits](docs/assets/github/readme_ai_collaboration.gif)

For example, turn a selected graphene site into a pyridinic N₃ vacancy and place
a Li atom above it. The resulting atoms remain editable in the GUI.

![An agent creates a pyridinic N3 vacancy in graphene and places a lithium atom above it](docs/assets/github/readme_ai_edit.gif)

[MCP setup](https://v-ase.readthedocs.io/en/latest/ai-tools.html#install-and-connect-an-mcp-client) ·
[Shared-document workflow](https://v-ase.readthedocs.io/en/latest/ai-agents.html#share-one-document) ·
[ChatGPT connection](https://v-ase.readthedocs.io/en/latest/chatgpt-local.html)

## Render and export

Compose editable figures from generated structures. The six examples below
show three AuO₂ structures from CrystaLLM and three Li₄Fe₅CoO₁₂ structures from
ALM Edit. Download the examples to inspect the structure files and how each
figure was styled. [Model-output workflow](https://v-ase.readthedocs.io/en/latest/model-output-figures.html) ·
[Portable example](examples/model_output_figures/README.md)

![Materials-model outputs rendered in v_ase](docs/assets/github/model_output_figures.png)

Choose flat 2D or shaded 3D, adjust materials and lighting, and set a camera,
output scale and resolution in **Render**. Click the camera icon in the viewport
to preview the saved composition. Drag with the middle mouse button to see
the frame from the side. Click the icon again to return to the saved shot.
In flat 2D, **Outline width**
controls the strokes on both atoms and bond ribbons. Select a frame range to
export an animation.

In 3D, use **GPU Path Tracing** or the optional **Cycles** renderer to refine the
live view and save a still image. For a CPU render, keep the viewport in
**Modeling** and choose **Cycles → CPU only** in **Export Image**. The progress
card shows how many threads are working and how many samples have finished.
Desktop Cycles renders use up to two CPU threads by default.
GPU Path Tracing follows camera motion at preview resolution. Stop moving
to refine the image and watch the sample count reach **Complete**.
On macOS, quit v_ase and open **Install v_ase** in the disk image for your processor.
The installer updates `/Applications/v_ase.app` in place and keeps your settings.
Check **Install Cycles renderer** to add it offline. On the final screen, clear **Launch v_ase** before clicking **Close** if you want to open the app later.
Open **Applications → v_ase → Uninstall v_ase** to remove the app or Cycles
independently. Saved presets and preferences are kept by default.
Cycles displays a draft during navigation. When you pause, the viewport
refines it. Wait for **Complete** before judging fine detail.
Select **Cancel** during GPU preparation or sampling to return to the previous renderer.
If GPU Path Tracing is unavailable for the viewport, the renderer selector
keeps the current mode and a message explains why.
[Render images](https://v-ase.readthedocs.io/en/latest/render-images.html)

Follow the illustrated guides to [subtract three CO/Cu charge densities](docs/charge-density-difference.md)
or [measure a Cu(111) vacuum level and calculate the work function](docs/work-function.md).
The planar-average cursor and pinned planes have a visible edge for side views.

To render a saved scene with its graphs on a cluster, pack one frame or a
trajectory with `python -m v_ase.render_job model.vase job.zip --frames all`.
[Server rendering and job scripts](docs/server-rendering.md)

![Standard, Metal and Rubber materials compared on identical copper clusters](docs/assets/github/readme_materials.png)

Continue working in **Blender** with atom and bond geometry, water-surface
meshes, camera and Sun settings. The generated script configures materials
and smooth shading for atom spheres.
Use **OBJ/MTL** or **Rhino 3DM** for additional geometry formats. The Python
exporter supports rhino3dm 8 and 9. Export
ASE structure formats to reuse the coordinates and scientific data.

[Camera and image output](https://v-ase.readthedocs.io/en/latest/render-images.html) ·
[Movies and GIFs](https://v-ase.readthedocs.io/en/latest/export-video.html) ·
[Blender and geometry export](https://v-ase.readthedocs.io/en/latest/export-structures.html)

## Save and share

| You want to… | Use |
| --- | --- |
| Continue editing later | **Save** a `.vase` project. |
| Share an interactive view that opens in a browser | [Export HTML View](https://v-ase.readthedocs.io/en/latest/save-projects.html#html-view). |
| Share a browser view that can also reopen for editing | In **Project save settings**, enable **Include interactive rendered view** and save as HTML. |
| Publish a figure or animation | Export an image, movie or GIF from **Render**. |

Use **Include graph** to add the Energy graph and floating Distributions to
the HTML preview, poster, and browser view. In the offline viewer,
Distributions follow the trajectory. **Reset saved view** restores the camera,
plot bounds, and legend visibility.

Reopen an editable HTML project in v_ase to recover its saved views and plots.
Use a project to hand off an editable scene and keep the original calculation
files for energy and force analysis.

Open **Style → Visual presets** to export or import a JSON preset. Choose
**Apply to Open Tab…** to reuse the current style in another tab in the same
window.

[Saving projects](https://v-ase.readthedocs.io/en/latest/save-projects.html)

## Help and project information

[User guide](https://v-ase.readthedocs.io/en/latest/) ·
[Troubleshooting](https://v-ase.readthedocs.io/en/latest/troubleshooting.html) ·
[Report a problem](https://github.com/lgyEthan/v_ase/issues)

[Scientific methods](https://v-ase.readthedocs.io/en/latest/scientific-validation.html) ·
[Contributing](CONTRIBUTING.md) ·
[Cite v_ase](CITATION.cff) · [AGPL-3.0-or-later](LICENSE) ·
[Third-party license](v_ase/static/vendor/THREE_LICENSE)
