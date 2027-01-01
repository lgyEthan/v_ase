# Scientific methods and limits

Record the input structures, units and analysis settings needed to reproduce
your results. In figures, identify values read from a simulation, quantities
calculated in v_ase and objects drawn for visualization.

| Result | What to check and report |
| --- | --- |
| Pair distributions | Give the frame or ensemble, valid frame counts for each pair, pair labels, periodic axes, cutoff and bin width. Fully periodic cells use bulk *g(r)*. Slabs and wires give neighbors per atom per Å. Finite structures give a pair-distance probability density. [Definitions and normalization](rdf.md) |
| NEB and energy profiles | Identify the calculator, image order, energy reference and periodic path convention. Confirm atom correspondence and distinguish sampled energies from the force-based fit. A fitted maximum does not establish band convergence. [NEB fits and tangents](data-input.md#neb-fits-and-force-tangents) |
| Displacements and forces | Specify the reference frame and image convention. Preserve particle IDs where available. Record whether you report stored forces or forces projected onto allowed motion. [Vectors](vectors.md) |
| Interface matching | Give both lattice bases, integer transforms, strain target and cutoff. State the contact rule used by a registry map. Ranking interfaces by energy requires a physical calculator. [Commensurate cells](commensurate.md) · [Registry](registry.md) |
| Built or relaxed models | Record the initial structure, seed, placement domain, molecule images, pair cutoffs, constraints and calculator. Use a material-specific model to infer equilibrium or relative stability. [Placement](atomic-distributions.md) · [Relaxation](relaxation.md) |
| Scalar fields | State the physical quantity, units, component, spin axes where applicable, grid origin, cell, boundary convention and precision. Integrate the source grid. Report the isovalue and any smoothing separately. [Field processing](field-processing.md) |
| Coordination and solvent surfaces | Give the ligand and cutoff rules for polyhedra, or the water assignment and smoothing settings for a solvent envelope. [Polyhedra](polyhedra.md) · [Water](water-surface.md) |

For your own results, keep the source inputs and cite the software version
used to generate the reported values. [Software citation](https://github.com/lgyEthan/v_ase/blob/main/CITATION.cff)

## Numerical checks

The [equation guide](methods.md) and the [calculation conventions](calculation-conventions.md) separate measurement, reference choices and display controls. Use the [offline commands](cli-reference.md#offline-trajectory-calculations) with the accompanying inputs.

| Check | Reference and result | What the check establishes |
|---|---|---|
| [Partial RDF](lammps.md) | LAMMPS `rerun` on 11 saved 128-atom frames with a changing box. The largest absolute difference for the 58 bins of the total and six type partials, including CN, was below $5.1\times10^{-14}$ per frame. | Count convention, normalization and ID handling for the supplied example. The prescribed box deformation is a controlled test. |
| [Diffusion](diffusion.md) | For 256 chloride ions in molten NaCl, compare every lag against unwrapped Cartesian differences and first-origin MSD against LAMMPS. The 41-point XYZ curve increases over all 40 intervals, reaching 97.05 Å². | This is a finite simulation at a fixed density. A rising curve alone does not establish convergence. |
| [Cu orientational order](crystallinity.md) | With the full shell of 12 nearest neighbors, ideal FCC gives $q_6=0.57452426$. The Cu exercise defaults to 12 nearest neighbors with distance ties included. Seven is a sensitivity check that can split the first shell. | Compare the same neighborhood and tie convention. A reference value for one crystal does not set a universal melting threshold. |
