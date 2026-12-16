# v_ase user guide

Open a structure, measure a bond or follow an atom through a trajectory.
To try v_ase for the first time, [measure the C–C bond in ethane](quickstart.md).
For a surface calculation, start with [CO on Cu](charge-density-difference.md)
or the [work function of Cu(111)](work-function.md).

This manual describes **v_ase 0.6.7**. Follow the [18 illustrated lessons](tutorial.md) in English or Korean.

[Desktop downloads](desktop.md#choose-a-download) · [Install with Python](installation.md#python-installation) ·
[Equations and parameters](methods.md) · [계산식과 매개변수](methods-ko.md) · [LAMMPS](lammps.md) · [MSD](diffusion.md)

[First steps](quickstart.md) · [Illustrated tutorials](tutorial.md) · [Worked examples](worked-examples.md) ·
[Example files](example-inputs.md)

```{vase-demo} logo
:alt: Interactive v_ase castle
:fallback: assets/v_ase-castle.png
:height: 460
:caption: Drag to rotate the castle and scroll to zoom. Use Pause flag to stop the animation.
```

(find-a-feature)=

## Choose your task

| I want to… | Guide |
| --- | --- |
| Open a structure or trajectory | [Open files](data-input.md) · [Supported formats](formats.md) |
| Find a control or understand View/Edit | [Workspace](workspace.md) |
| Change atom colors, size or materials | [Atom appearance](appearance.md) · [Property colors](scalar-colors.md) · [Property radii](property-radius.md) |
| Set bonds, show polyhedra or display water | [Bonds](bonds.md) · [Polyhedra](polyhedra.md) · [Water](water-surface.md) |
| Move, rotate or add atoms | [Move](move.md) · [Rotate](rotate.md) · [Build](build-atoms.md) |
| Hold atoms fixed and relax a structure | [Constraints](constraints.md) · [Relaxation](relaxation.md) |
| Work with periodic cells and interfaces | [Cell tools](cell-tools.md) · [Commensurate cells](commensurate.md) · [Registry maps](registry.md) |
| Inspect simulation results | [Trajectories](trajectories.md) · [Energy and NEB](data-input.md#neb-fits-and-force-tangents) · [RDF](rdf.md) · [Local crystallinity](crystallinity.md) · [Force vectors](vectors.md) |
| Explore volumetric data | [Charge density difference](charge-density-difference.md) · [Work function](work-function.md) · [Combine volumetric data](field-processing.md) · [Isosurfaces](isosurfaces.md) · [Cross-sections](field-planes.md) |
| Save a project or share a figure | [Projects and HTML](save-projects.md) · [Visual presets](appearance.md#reusing-a-style) · [Images](render-images.md) · [Movies and GIFs](export-video.md) |
| Continue a scene in Blender | [3D export](export-structures.md#blender) |
| Connect an AI agent | [Install the Skill](agent-setup.md) · [MCP setup](ai-tools.md) · [ChatGPT](chatgpt-local.md) |

See [Scientific methods and limits](scientific-validation.md) for reporting units, settings and assumptions.
[Keyboard shortcuts](shortcuts.md) · [Troubleshooting](troubleshooting.md).

```{toctree}
:caption: Get started
:maxdepth: 1
:hidden:

installation
desktop
tutorial
quickstart
workspace
data-input
example-inputs
worked-examples
```

```{toctree}
:caption: Appearance
:maxdepth: 1
:hidden:

appearance
property-radius
scalar-colors
vectors
bonds
polyhedra
water-surface
isosurfaces
field-planes
camera
```

```{toctree}
:caption: Edit structures
:maxdepth: 1
:hidden:

selection
move
rotate
scale
build-atoms
atomic-distributions
insertion-regions
molecules
constraints
relaxation
```

```{toctree}
:caption: Cells and interfaces
:maxdepth: 1
:hidden:

cell-tools
commensurate
commensurate_validation
unit_cell_aware_rotate
registry
```

```{toctree}
:caption: Analysis and volumetric data
:maxdepth: 1
:hidden:

trajectories
methods
methods-ko
lammps
lammps-ko
rdf
rdf-ko
diffusion
diffusion-ko
crystallinity
crystallinity-ko
field-processing
charge-density-difference
work-function
```

```{toctree}
:caption: Save and export
:maxdepth: 1
:hidden:

render-images
server-rendering
save-projects
model-output-figures
export-video
export-structures
```

```{toctree}
:caption: AI and scripting
:maxdepth: 1
:hidden:

chatgpt-local
agent-setup
ai-agents
ai-scene
python-api
cli-reference
notebooks-remote
```

```{toctree}
:caption: Reference
:maxdepth: 1
:hidden:

shortcuts
formats
troubleshooting
scientific-validation
api
```
