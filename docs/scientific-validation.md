# Scientific methods and limits

Record the input structures, units and analysis settings needed to reproduce
your results. In figures, identify values read from a simulation, quantities
calculated in v_ase and objects drawn for visualization.

| Result | What to check and report |
| --- | --- |
| Pair distributions | Give the frame or ensemble, pair labels, periodic axes, cutoff and bin width. Fully periodic cells use bulk *g(r)*. Slabs and wires give neighbors per atom per Å. Finite structures give a pair-distance probability density. [Definitions and normalization](rdf.md) |
| NEB and energy profiles | Identify the calculator, image order, energy reference and periodic path convention. Confirm atom correspondence and distinguish sampled energies from the force-based fit. A fitted maximum does not establish band convergence. [NEB fits and tangents](data-input.md#neb-fits-and-force-tangents) |
| Displacements and forces | Specify the reference frame and image convention. Preserve particle IDs where available. Record whether you report stored forces or forces projected onto allowed motion. [Vectors](vectors.md) |
| Interface matching | Give both lattice bases, integer transforms, strain target and cutoff. State the contact rule used by a registry map. Ranking interfaces by energy requires a physical calculator. [Commensurate cells](commensurate.md) · [Registry](registry.md) |
| Built or relaxed models | Record the initial structure, seed, placement domain, constraints and calculator. Use a material-specific model to infer equilibrium or relative stability. [Placement](atomic-distributions.md) · [Relaxation](relaxation.md) |
| Scalar fields | State the physical quantity, units, component, spin axes where applicable, grid origin, cell, boundary convention and precision. Integrate the source grid. Report the isovalue and any smoothing separately. [Field processing](field-processing.md) |
| Coordination and solvent surfaces | Give the ligand and cutoff rules for polyhedra, or the water assignment and smoothing settings for a solvent envelope. [Polyhedra](polyhedra.md) · [Water](water-surface.md) |

## Check a known result

Run this example from the v_ase source directory with the package installed:

```bash
python examples/scientific_validation/check.py
```

The example uses two copper images with known particle IDs. Matching them by
ID gives a 1 Å path and a cubic energy fit with zero endpoint slopes. It also
checks that a uniform magnetization difference of 2 per Å³ integrates to 48
over a 24 Å³ cell, and that subtracting unlike components raises a diagnostic.

For your own results, keep the source inputs and cite the software version
used to generate the reported values. [Software citation](https://github.com/lgyEthan/v_ase/blob/main/CITATION.cff)
