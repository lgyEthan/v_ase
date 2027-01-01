# v_ase user guide

Open a structure, measure a bond or follow an atom through a trajectory.
This manual describes **v_ase 0.6.9**.

```{raw} html
<form class="feature-search" action="features.html" role="search">
  <input type="search" name="q" aria-label="What do you want to do?" placeholder="What do you want to do? Try “supercell”, “RDF” or “CHGCAR”">
  <button>Find</button>
</form>
```

::::{container} start-paths

:::{container}

```{rubric} New to v_ase
```

1. [Install the app](desktop.md#choose-a-download) or the [Python package](installation.md#python-installation)
2. [Measure a bond in ethane](quickstart.md)
3. [Follow the illustrated lessons](tutorial.md)

:::

:::{container}

```{rubric} Know what you need
```

- [All features, with menus and shortcuts](features.md)
- [Supported file formats](formats.md)
- [Keyboard shortcuts](shortcuts.md)

:::

:::{container}

```{rubric} Publishing or scripting
```

- [Equations and parameters](methods.md)
- [Units and conventions](calculation-conventions.md)
- [Python](python-api.md) · [CLI](cli-reference.md) · [AI agents](ai-agents.md)

:::

::::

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
| Open a structure or trajectory | [Open files](data-input.md) · [LAMMPS](lammps.md) · [Play a trajectory](trajectories.md) |
| Select atoms and measure | [Selection and measurement](selection.md) |
| Change colors, sizes or bonds | [Atom appearance](appearance.md) · [Property colors](scalar-colors.md) · [Bonds](bonds.md) · [Polyhedra](polyhedra.md) |
| Build or edit a structure | [Build](build-atoms.md) · [Move](move.md) · [Rotate](rotate.md) · [Fill a cell](atomic-distributions.md) |
| Hold atoms fixed and relax | [Constraints](constraints.md) · [Relaxation](relaxation.md) |
| Work with cells and interfaces | [Cells and supercells](cell-tools.md) · [Match two lattices](commensurate.md) |
| Analyze a simulation | [RDF](rdf.md) · [MSD and diffusivity](diffusion.md) · [Local crystallinity](crystallinity.md) · [NEB](data-input.md#neb-fits-and-force-tangents) |
| Explore VASP or Cube grids | [Charge density difference](charge-density-difference.md) · [Work function](work-function.md) · [Isosurfaces](isosurfaces.md) · [2D slices](field-planes.md) |
| Make a figure or movie | [Images](render-images.md) · [Movies and GIFs](export-video.md) · [Blender](export-structures.md#blender) |
| Save or share | [Projects and HTML](save-projects.md) |

Something not working? See [Troubleshooting](troubleshooting.md).

```{toctree}
:caption: Get started
:maxdepth: 1
:hidden:

installation
desktop
quickstart
workspace
tutorial
worked-examples
example-inputs
```

```{toctree}
:caption: Find a feature
:maxdepth: 1
:hidden:

All features <features>
Keyboard and mouse <shortcuts>
troubleshooting
```

```{toctree}
:caption: Open and inspect
:maxdepth: 1
:hidden:

data-input
formats
LAMMPS files <lammps>
Select and measure <selection>
trajectories
```

```{toctree}
:caption: Appearance
:maxdepth: 1
:hidden:

Atom appearance <appearance>
Color by property <scalar-colors>
Size by property <property-radius>
bonds
polyhedra
water-surface
vectors
camera
```

```{toctree}
:caption: Build and edit
:maxdepth: 1
:hidden:

Add, copy and delete atoms <build-atoms>
Fill a cell with atoms <atomic-distributions>
insertion-regions
Insert molecules <molecules>
move
rotate
scale
Constraints <constraints>
relaxation
```

```{toctree}
:caption: Cells and interfaces
:maxdepth: 1
:hidden:

Cells and supercells <cell-tools>
Match two lattices <commensurate>
registry
Twist angles and common cells <unit_cell_aware_rotate>
How lattice matching works <commensurate_validation>
```

```{toctree}
:caption: Analysis
:maxdepth: 1
:hidden:

RDF and coordination <rdf>
MSD and diffusivity <diffusion>
crystallinity
```

```{toctree}
:caption: Volumetric data
:maxdepth: 1
:hidden:

Import and combine grids <field-processing>
Isosurfaces <isosurfaces>
2D slices <field-planes>
charge-density-difference
Work function <work-function>
```

```{toctree}
:caption: Save and export
:maxdepth: 1
:hidden:

save-projects
render-images
Movies and GIFs <export-video>
Structures and 3D scenes <export-structures>
server-rendering
Figures of model output <model-output-figures>
```

```{toctree}
:caption: AI and scripting
:maxdepth: 1
:hidden:

Connect an AI agent <agent-setup>
Work with an AI agent <ai-agents>
AI scene tools <ai-scene>
ChatGPT <chatgpt-local>
Python <python-api>
Command line <cli-reference>
Jupyter and remote files <notebooks-remote>
API reference <api>
```

```{toctree}
:caption: Methods and limits
:maxdepth: 1
:hidden:

methods
calculation-conventions
What to report <scientific-validation>
Large structures and grids <performance>
```
