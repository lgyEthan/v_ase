<p align="center">
  <img src="docs/assets/github/v_ase-castle.gif" width="360" alt="v_ase castle with a waving flag">
</p>

# v_ase

v_ase is a desktop viewer and editor for atomistic simulations built on the
Atomic Simulation Environment (ASE). Measure a bond in a crystal, follow
atoms through a trajectory, or plot a charge-density difference. Save your
work as an editable project, a figure, or an interactive HTML file.

[![PyPI version](https://img.shields.io/pypi/v/v_ase-gui.svg)](https://pypi.org/project/v-ase-gui/)
[![Documentation](https://readthedocs.org/projects/v-ase/badge/?version=latest)](https://v-ase.readthedocs.io/en/latest/)
[![License: AGPL v3+](https://img.shields.io/badge/license-AGPL--3.0--or--later-2f855a.svg)](LICENSE)

## Learn with the tutorial

Choose **Tutorial → Basics** to start with the mouse controls, or open **Advanced tools** to work with your own calculations. The [illustrated guide](https://v-ase.readthedocs.io/en/latest/tutorial.html) follows all 65 steps in English and Korean. Compare the starting view with the result of each step. Two hands-on examples cover [charge redistribution on Cu](https://v-ase.readthedocs.io/en/latest/charge-density-difference.html) and the [Cu(111) work function](https://v-ase.readthedocs.io/en/latest/work-function.html).

## Download and install

**[v0.6.4 installation guide](https://v-ase.readthedocs.io/en/latest/desktop.html#choose-a-download)**

| Computer | Installer | ZIP |
| --- | --- | --- |
| Apple silicon Mac (M-series), macOS 15+ | [DMG](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-arm64.dmg) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-arm64.zip) |
| Intel Mac, macOS 15+ | [DMG](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-x64.dmg) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-x64.zip) |
| Windows 10/11, Intel or AMD 64-bit | [EXE](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-win-x64.exe) | [ZIP](https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-win-x64.zip) |

In the viewport, select part of a phosphorene ribbon and rotate it. Repeat
along the ribbon to turn a flat sheet into a twist.

![Successive atom selections and rotations turn a flat phosphorene ribbon into a twist](docs/assets/github/readme_phosphorene_twist.gif)

The desktop app includes Python and ASE. Choose the build for your Mac
processor or the x64 installer for Windows 10/11. Use the Python package on
Linux or a remote workstation. To try the editor with a small structure,
download the ethane CIF from [Example inputs](https://v-ase.readthedocs.io/en/latest/example-inputs.html).
On Windows, choose a dedicated app folder and save projects elsewhere. You can
cancel while the installer unpacks files. The
uninstaller keeps your settings unless you tick
[the box to delete them](https://v-ase.readthedocs.io/en/latest/desktop.html#update-or-uninstall).

On first launch, v_ase offers a [guided tutorial](https://v-ase.readthedocs.io/en/latest/desktop.html#learn-with-the-guided-tutorial)
in its own window. Follow the highlighted controls or select **Show me**.
Select **Next** at any time to skip the rest of a step.
Start by moving around a structure, styling atoms and
editing a ring in ferrocene. Choose a step from the numbered progress bar
or click **Show me** to watch the pointer perform it. Use **×** to fold the guide above
the lower-left category bar. It reopens at the next step. Use **Exit tutorial** to leave.
In **Files, tabs & playback**, drop the eight C₆₀ snapshots together and choose
**One trajectory**. Switch between documents, then press **Play** in the C₆₀
tab. Right-click a frame marker to copy that structure into a new tab.
To extend an existing trajectory, choose **Append to current tab**.
In **Planar average**, the turquoise plane follows the black graph cursor.
Selecting a vacuum region shades the averaging interval in amber.
In **Advanced tools**, check off the three CHGCAR files as you import them,
subtract the two fragments and inspect the difference in a 2D slice.
Zoom into a bond or resize the plot. One ångström stays the same length on both axes.
Place 20 water molecules across a cell, then use Allow and Reject regions to
position oxygen above four clean Cu(111) layers. In **Prepare an initial path
for NEB**, load two optimized endpoints together and interpolate the path. Follow a contracting
C₆₀ cage with **Arrow origin → Reference position** at 1× to see each
displacement from its start to its end. Trace distances and angles with
the ruler, or copy a frame to its own tab to change its composition.
After editing a field in the right panel, press **Esc** once to use viewport
shortcuts while keeping the panel open. Replay any lesson from the **Tutorial** menu
(in a browser, **⋯ ▸ Tutorial**). The interface is available in English (the
default) and Korean: choose it in **Settings** (Ctrl+, / ⌘,), along with the
theme, the tutorial language and the viewport defaults for new documents.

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
a `.vase` project or an editable v_ase HTML file. Expand the filename to show
or hide its atoms, bonds and unit cell. Accept the side-by-side placement or
enter X, Y and Z offsets in Å. Add more projects to compare several independent
unit cells in the same view. Click a filename to move the group or
plot its pair distribution. [Working with structure overlays](docs/data-input.md#compare-structures-in-one-frame)

![Five copper Wulff shapes in independent unit cells viewed from a rotating camera](docs/assets/github/readme_overlays.gif)

## Build and edit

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
fragment about its center, the active atom, or a chosen pivot. In a periodic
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
Give each dataset a name and choose its format, units and precision. Expand
**Volumetric data** in the scene to show individual surfaces or hide the
whole group. **Combine** adds or subtracts matching grids and groups the
input surfaces under the result. Use the eye icons to compare them.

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

Open the [Cu(111) LOCPOT example](examples/cu111_locpot/Cu111-LOCPOT.zip).
In **Analyze → Volumetric data → Planar average**, choose **c* · (001)**.
Hover along the curve to see the corresponding plane in the structure, or
select a plateau in **Vacuum level** to read its mean potential in eV.

![Hovering over the planar potential moves the highlighted plane through the Cu slab and vacuum](docs/assets/github/readme_cu111_locpot.gif)

[Vacuum level workflow](https://v-ase.readthedocs.io/en/latest/charge-density-difference.html#locate-the-vacuum-level-in-a-slab-calculation)

### Slice through selected atoms

Select three atoms to define a plane, or more to fit a plane through their
positions. Set the contour spacing and compare one cell with a periodic slice.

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

Load a second material, search possible common cells and compare the required
strain. Here, graphene and MoS₂ are matched as separate host and guest structures.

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

Open a CIF and enable **Style → Polyhedra → Show polyhedra**. Inspect the
suggested center–ligand pairs, distance cutoffs and coordination counts before
assigning a motif. Choose **Use bonded neighbors only** to restrict the ligand
set to the configured bonds. Set face and edge styles for each center group.

![Two groups of IrO2 coordination polyhedra receive independent colors and face opacity](docs/assets/github/readme_polyhedra.gif)

[Coordination polyhedra](https://v-ase.readthedocs.io/en/latest/polyhedra.html)

## Trajectories and analysis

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

![A crowded atomic cluster separates during repulsive relaxation](docs/assets/github/readme_relaxation.gif)

[Relaxation and calculators](https://v-ase.readthedocs.io/en/latest/relaxation.html)

## Work with an AI agent

Connect an MCP-capable agent to the open v_ase document to edit a structure or
prepare a figure. You can inspect the changes and continue by hand. Install the
Skill matching your v_ase version, then connect the MCP server.
[Skill and MCP setup](https://v-ase.readthedocs.io/en/latest/agent-setup.html)

![A user and an AI agent exchange requests and refine one shared live v_ase document](docs/assets/github/readme_ai_collaboration.gif)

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
to preview the saved composition. The icon button fills while the view is active.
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
On Apple silicon, quit v_ase and open **Install v_ase.pkg** in the disk image.
The installer updates `/Applications/v_ase.app` in place and keeps your settings.
Check **Cycles renderer** during installation or run the same installer later to add it offline.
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
Use **OBJ/MTL** or **Rhino 3DM** for additional geometry formats. Export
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
[Contributing](https://v-ase.readthedocs.io/en/latest/development.html) ·
[Cite v_ase](CITATION.cff) · [AGPL-3.0-or-later](LICENSE) ·
[Third-party license](v_ase/static/vendor/THREE_LICENSE)
