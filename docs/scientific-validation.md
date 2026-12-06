# Scientific methods and limits

Use this page when deciding which v_ase results to report. A figure can
combine data read from a calculation, values computed by v_ase, and purely
visual objects. Identify each one in the caption or methods.

For results produced with v_ase 0.5.1, see the {ref}`version-specific limitations <limits-0-5-1>`.

## What the plotted quantities mean

| If you report… | State how it was obtained |
| --- | --- |
| Pair distributions | Give frame or ensemble, pair labels, periodic axes, cutoff and bin width. Fully periodic cells use dimensionless bulk *g(r)*. A slab or wire with partial PBC gives radial neighbors per atom per Å. A finite structure gives a pair-distance probability density. [Definitions and normalization](rdf.md) |
| An energy profile | Identify the calculator, frame order and energy reference. Distinguish stored image energies from the force-based fit. A fit uses an existing band and cannot establish that the band has converged. [NEB fits and tangents](data-input.md#neb-fits-and-force-tangents) |
| Interface matching | Report host and guest bases, integer transforms, search limits and maximum principal strain. A registry map scores contact geometry using the chosen distance rules. A ranking by interface energy needs a specified physical calculator. [Matching](commensurate.md) · [Registry](registry.md) |
| Built or relaxed models | Record the starting structure, seed, placement domain, constraints and calculator. Built-in short-range repulsion removes overlaps. Equilibrium structures and relative stability need a material-specific model. [Placement](atomic-distributions.md) · [Relaxation](relaxation.md) |
| Scalar fields | Give the source quantity and units, cell and origin, boundary convention, input precision, isovalue and any smoothing. Evaluate integrals on the source grid. A rendered mesh or plane depends on sampling and display precision. [Field processing](field-processing.md) |
| Coordination or solvent surfaces | Give the ligand groups and distance criterion for polyhedra, or the water assignment and smoothing settings for a solvent envelope. These choices affect the drawing. [Polyhedra](polyhedra.md) · [Water](water-surface.md) |

## Reproduce the trajectory and field checks

From the source checkout, install the package in a clean Python environment
and run the independent numerical example:

```bash
python -m pip install .
python examples/scientific_validation/check.py
```

The example uses constructed inputs, including a shuffled two-copper band
with known particle IDs. After ID matching the path is 1 Å and the fitted
curve is the cubic with zero slopes at both stored endpoints. It also checks
a 24 Å³ grid whose uniform magnetization difference integrates to 48 in the
stored units, and checks that changing the component prevents subtraction.

The automated [scientific tests](https://github.com/lgyEthan/v_ase/actions/workflows/science.yml)
also compare shortest periodic images, force and registry calculations,
pair-distribution normalizations, rotated cells and imported field integrals.
For an existing study, rerun any affected result from before 0.5.4 if a band
changed particle order, a displacement paired different species by row, or
a difference combined unspecified magnetization axes. Retain the particle-ID
arrays and the source simulation's spin axes with the reproduced result.

(limits-0-5-1)=
## Known limitations in 0.5.1

- **Results after coordinate edits.** A saved project can reopen with energy
  and forces from an earlier geometry. Keep the original calculated frames
  and recompute the edited ones before using their values in a force analysis
  or a fitted barrier. Raw stored forces can also differ from ASE forces
  projected by constraints. [Project files](save-projects.md) · [Vectors](vectors.md)
- **Periodic coordinates.** The measurement overlay can choose a longer image
  in a skew cell. Verify shortest distances with explicit images or
  `ase.geometry.find_mic`. For a band crossing a boundary, match atoms and
  unwrap their coordinates consistently before fitting. Check force tangents
  against the resulting path and distinguish stored from restraint-adjusted
  energies. [Measurements](selection.md) · [Trajectory data](data-input.md)
- **Structure import.** In a skew extended XYZ cell, custom names in the
  species column can transpose the lattice. Keep element symbols in that
  column and store display labels separately. Check the element/type mapping
  and unit style of LAMMPS dumps before analyzing bonds or forces.
  [Input formats](formats.md)
- **Constraints and convergence.** In rigid-registry relaxation, an active
  Hookean restraint can contribute energy while its force is absent from the
  optimization gradient. A supercell transformation can change or drop
  constraints. Inspect the new constraints and check forces against energy
  differences before quoting a constrained minimum.
  [Registry relaxation](registry.md) · [Cell tools](cell-tools.md)
- **Reported units and precision.** Per-atom ASE momenta retain their native
  numerical values even when the interface labels them u·Å/fs. Use
  `ase.units.fs` to convert. A plane raster can also lose small variations on
  a large field offset. [Scalar properties](scalar-colors.md) · [Field planes](field-planes.md)
- **Exported scenes.** In a standard Blender trajectory, moving atoms can
  retain the bonds drawn for the initial geometry. Inspect at least one later
  frame when connectivity matters. A figure exported immediately after changing
  frames can include the previous RDF while the new calculation runs. Check
  the graph's frame and values before saving the figure. In standalone HTML, the poster can include
  a volumetric feature absent from the live view. [Geometry exports](export-structures.md) · [Project exports](projects-export.md)

For reproducibility, cite the exact version and retain the input files and
analysis settings with your results. [v0.5.1 source](https://github.com/lgyEthan/v_ase/tree/v0.5.1)
· [Software citation](https://github.com/lgyEthan/v_ase/blob/v0.5.1/CITATION.cff)

## Earlier validation

[0.3.1 numerical audit and 0.3.2 interface checks](numerical-audit-031.md) ·
[0.3.4 numerical audit](scientific-source-audit.md)
