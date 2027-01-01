# Example inputs

Pick an example below and open the file in v_ase. Each link takes you to the steps
for that structure. Atom indices start at **0** and follow the order in the
downloaded file.

| Example | Input | Illustrated guide |
| --- | --- | --- |
| Rutile IrO2 | {download}`IrO2_polyhedra.extxyz <assets/examples/IrO2_polyhedra.extxyz>` | [Polyhedra](polyhedra.md) |
| Cubic SrTiO3 | {download}`SrTiO3_polyhedra.traj <assets/examples/SrTiO3_polyhedra.traj>` | [Polyhedra](polyhedra.md) |
| Chloride diffusion in molten NaCl | [molten-NaCl.traj](assets/examples/molten-NaCl.traj) | [MSD tutorial](tutorials/msd.md), [Fit and simulation input](diffusion.md) |
| Ferrocene | {download}`ferrocene.traj <assets/examples/ferrocene.traj>` | [Rotate](rotate.md), [Scale](scale.md) |
| Li in a carbon nanotube | {download}`fixedline.traj <assets/examples/fixedline.traj>` | [Move](move.md) |
| Li above Cu(111) | {download}`fixedplane.traj <assets/examples/fixedplane.traj>` | [Constraints](constraints.md) |
| Surface C–O restraint | {download}`hookean.traj <assets/examples/hookean.traj>` | [Hookean example](constraints.md#example-stretch-a-hookean-restraint) |
| Phosphorene sheet | {download}`phosphorene_nanosheet.extxyz <assets/examples/phosphorene_nanosheet.extxyz>` | [Cumulative twist](rotate.md#example-cumulative-phosphorene-twist) |
| Cu5O4 surface | {download}`cu5o4-labeled.extxyz <assets/examples/cu5o4-labeled.extxyz>` · {download}`group indices <assets/examples/cu5o4-groups.json>` | [Appearance](appearance.md) |
| Oxide/support interface | {download}`cu2o111_on_cu111_pairwise_bonds.extxyz <assets/examples/cu2o111_on_cu111_pairwise_bonds.extxyz>` | [Bonds](bonds.md) |
| Graphene/hBN | {download}`graphene_hbn_commensurate.traj <assets/examples/graphene_hbn_commensurate.traj>` | [Cell tools](cell-tools.md), [Registry](registry.md) |
| Graphene/MoS2 | {download}`host <assets/examples/graphene_host.extxyz>` · {download}`guest <assets/examples/mos2_guest.extxyz>` | [Commensurate cells](commensurate.md) |
| Ethane | {download}`ethane_measurement.cif <assets/examples/ethane_measurement.cif>` | [Selection and measurements](selection.md) |
| Stored Cu surface forces | {download}`stored-forces.extxyz <assets/examples/stored-forces.extxyz>` | [Vectors](vectors.md), [Scalar colors](scalar-colors.md) |
| Cu–Zr pair statistics | {download}`cuzr-rdf.extxyz <assets/examples/cuzr-rdf.extxyz>` | [RDF](rdf.md) |
| Analytic graphene field | {download}`graphene-pi.cube <assets/examples/graphene-pi.cube>` | [Isosurfaces](isosurfaces.md), [Planes](field-planes.md) |
| Crowded C60 | {download}`crowded_c60_relaxation.traj <assets/examples/crowded_c60_relaxation.traj>` | [Trajectories](trajectories.md), [Relaxation](relaxation.md) |
| Cu(111) insertion host | {download}`cu111_oxygen_add_atoms.extxyz <assets/examples/cu111_oxygen_add_atoms.extxyz>` | [Insertion regions](insertion-regions.md) |
| Graphene-oxide solvent host | {download}`layered_water_channel.extxyz <assets/examples/layered_water_channel.extxyz>` | [Molecules](molecules.md) |

## Provenance and limits

* [Molten NaCl](diffusion.md) is one periodic 512-ion run. The input specifies
  LAMMPS 22 Jul 2025 Update 4, one rank, a velocity seed of 20271215,
  1.50 g/cm³ and a 1 fs step. The 20 ps NVE record averaged about 1205 K
  and 2308 atm. For chloride, changing the fit window from 1–10 to 5–15 ps
  changes $D$ from 7.70986 to 7.64394 in units of $10^{-5}$ cm²/s.
  These are correlated estimates. They cannot establish a confidence
  interval or agreement with an ambient-pressure experiment.
* [Cu–EMT controls](crystallinity.md) use three paired preparations.
  The 41-frame tutorial interface trajectory is a separate example.
  Across seeds 109, 127 and 143 the averaged
  12-neighbor score has a solid mean of 0.45666–0.45764 and a liquid
  mean of 0.15531–0.15610. These ranges are the extrema of the three
  seed means in the [control table](crystallinity.md). Each mean pools
  91 frames of 1,024 atoms. The 93,184 atom-frame scores are correlated.
  Only three paired preparations inform the between-run spread.
* The [CO/Cu teaching grids](charge-density-difference.md) were reconstructed
  from the frozen geometry and three stored grids in `CO-on-Cu.vase`.
  The accompanying ZIP has no PAW augmentation records or POTCAR.
  Use it to check subtraction and units. A DFT restart or independent
  replication needs the original electronic-structure inputs and logs.
  The v_ase license covers the software. Ask the authors before you
  redistribute the calculation inputs.
* The [Cu(111) slab](work-function.md) supplies LOCPOT, POSCAR, INCAR,
  KPOINTS and OSZICAR. Its potential profile permits a numerical check
  of planar averaging. Obtain the Fermi energy from the same run before
  reporting a work function.

## Open a downloaded file

From the folder containing the download:

```bash
v_ase gui ferrocene.traj
```

For physical edits, switch to Edit in the GUI, or open directly in Edit:

```bash
v_ase gui ferrocene.traj --interactive
```

ASE `.traj` preserves supported constraints and stored calculation results.
Extended XYZ keeps the custom label arrays used in the illustrated examples.
Save `.vase` after styling to preserve the complete scene.

## What these examples establish

The figures demonstrate visualization and geometry controls. The graphene
field and probe-force trajectory are analytic fixtures, not DFT data. The Cu–Zr
input is a seeded hard-core distribution, not an equilibrium glass. Repulsion
relaxations condition geometry; they do not establish material stability.
Literature-derived example sources are recorded in [Worked examples](worked-examples.md).

To try an example of a finished figure, see [Save an interactive surface figure](save-projects.md#example-send-an-interactive-surface-figure).
