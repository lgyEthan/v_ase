# Worked examples

Choose an [example file](example-inputs.md) and open it with **File → Open**. The
commands below use paths from the source tree. If you downloaded just one file,
substitute the path where you saved it.

:::{note}
The fixtures demonstrate editing, visualization, and geometric analysis. The
built-in repulsion examples remove short contacts; they are not predictive
energy calculations.
:::

```{contents} On this page
:local:
:depth: 1
```

## Surface calculations

- [Where does the density change when CO adsorbs on Cu?](charge-density-difference.md#calculate-from-your-own-chgcar-files) Freeze the fragments, subtract three CHGCAR grids, and inspect the Cu–C–O section.
- [What is the work function of Cu(111)?](work-function.md) Find a vacuum plateau in LOCPOT and combine it with the slab Fermi level.

## Rotate a ligand around an active atom

Open the idealized ferrocene structure in **Edit structure**:

```bash
v_ase gui examples/readme_scene_assets/ferrocene.traj --interactive
```

To keep Fe fixed while rotating a cyclopentadienyl ring:

1. Select the five ring atoms and any other atoms that should move.
2. Shift-select Fe last, making it the active atom.
3. Choose **Build → Transform selection → Active atom (last selected)**.
4. Press `R`, optionally lock `X`, `Y`, or `Z`, type an exact angle, and press
   `Enter`.
5. Inspect the Fe coordinate after commit; it must be unchanged.

In a periodic cell where the ligand crosses the cell boundary, also turn on
**Minimum image (MIC) for R and S** so every atom turns by its
minimum-image offset from Fe.

The active atom is a pivot, not an automatically fixed ASE constraint. Add an
explicit constraint when it must also remain fixed during later relaxation.

## Build a cumulative phosphorene twist

Open the 5 × 6 armchair black-phosphorene sheet:

```bash
v_ase gui docs/assets/examples/phosphorene_nanosheet.extxyz --interactive
```

The model has 10 puckered ridges with 12 atoms per ridge. In **Style → Atoms**, use green `#6faf68` for `P_upper` and purple
`#8064a2` for `P_lower`. Both labels retain phosphorus as the chemical element.

The 13.85° nanoribbon is created as a sequence of committed edits:

1. Box-select from the **second ridge through the end**.
2. Press `R`, then `X`. Type `1.538889` and press `Enter`. The README
   recording uses `Z` because the ribbon runs along Z in that view.
   The downloaded sheet runs along X.
3. Advance the box boundary so the **third ridge through the end** is selected.
4. Apply the same exact rotation to the already edited coordinates.
5. Continue one ridge at a time for nine rotations.

Because every rotation starts from the previous commit, the final ridge is
rotated by exactly 13.85 degrees. Orbit from above to below and confirm that
both puckered sublayers form one continuous twist. Compare the result with:

```bash
v_ase gui docs/assets/examples/phosphorene_twist_13p85deg.extxyz
v_ase gui examples/readme_scene_assets/phosphorene_twisted_nanoribbon_13p85deg.cif
```

For the starting coordinates and twist angle, see Villegas et al., [*Phys. Chem. Chem. Phys.* **18**, 27829 (2016)](https://doi.org/10.1039/C6CP05566D),
and Jang et al., [*Nanoscale* **8**, 14778 (2016)](https://doi.org/10.1039/C6NR04354B). Relax the twisted ribbon separately before comparing energies.

## Insert oxygen into a Cu(111) slab

```bash
v_ase gui docs/assets/examples/cu111_oxygen_add_atoms.extxyz --interactive
```

The fixture is a five-layer Cu(111) slab. A reproducible staging workflow is:

1. Open **Add atoms → Batch → Atoms**.
2. Add 18 atoms with TYPE `O`, LABEL `O_subsurface`, and seed `2021`.
3. Create an Allow region spanning the three bulk-like interior layers.
4. Leave **Temporarily fix existing atoms** on so all pre-existing Cu coordinates, arrays,
   labels, constraints, and calculator state remain unchanged.
5. Place, inspect contacts, open the shared Relaxation controls, and run the
   staged repulsive optimizer.
6. Add another batch and relax again without pressing **Finish** when an
   accumulated staging session is intended.
7. Finish only after verifying atom count and host invariance; Cancel must
   restore the exact baseline.

The region is intersected with the half-open primary periodic cell, and
periodic images use the full triclinic lattice. Region bounds define initial
sampling unless confinement is explicitly enabled.

![Batch atom insertion in a bounded region](assets/readme_add_atoms.png)

## Fill two solvent chambers with rigid water

```bash
v_ase gui docs/assets/examples/layered_water_channel.extxyz --interactive
```

This periodic graphene-oxide fixture has an exact accessible solvent volume of
1926.683 Å³. Two 2 Å-thick Reject regions cover the oxide planes while leaving
distinct left and right solvent chambers.

1. Open **Add atoms → Batch → Molecules** and choose water from the ASE G2
   catalog.
2. Enable density mode with a target of 1.00 g/cm³.
3. Keep **Randomize molecular orientation** and **Preserve molecular geometry during placement**
   enabled.
4. Place the nearest realizable complete composition: 64 rigid H2O molecules.
5. Inspect the reported realized density and both chambers before relaxation.

Random orientation is uniform over 3D rotations. Molecules rotate about their
native coordinate origin, and rigid placement preserves every internal bond
length while allowing whole-molecule translation and rotation.

## Style a Cu2O(111)/Cu(111) interface by pair

```bash
v_ase gui docs/assets/examples/cu2o111_on_cu111_pairwise_bonds.extxyz
```

The fixture places a `6 x 6 Cu2O(111)` film on `7 x 7 Cu(111)`, with one
interfacial oxygen registered above a substrate Cu top site. Labels separate
`Cu_substrate`, `Cu_oxide`, and `O_oxide` without changing chemical elements.

Use label-pair bonding to enable the scientifically intended connections and
disable the rest. Each pair can have its own cutoff, thickness, cylinder/flat
style, material, opacity, and color. For example, style
`Cu_oxide-O_oxide` independently from substrate/interface bonds while keeping
`Cu_substrate-Cu_substrate` disabled when the figure should emphasize the
oxide network.

Standard, Metal, and Rubber atom materials affect rendering only. Verify that
elements, coordinates, cell, PBC, and bond topology remain unchanged after
appearance edits.

## Match separate host and guest lattices

The host/guest fixture directory contains graphene, MoS2, and Cu(111) inputs:

```bash
v_ase gui examples/commensurate_host_guest/graphene_host.extxyz --interactive
```

Look for a graphene `√7 R±19.11°` host (area ratio 7) and a MoS2 guest
spanning two rectangular conventional cells (area ratio 2). The common cell
has two 6.50855 Å edges and a 60° angle.
For the graphene/Cu(111) check, load the one-site triangular guest cell in
`cu111_guest.extxyz`. With a 1% strain limit and an area ceiling of 16,
the common cell contains 26 C and 12 Cu sites at a rotation of 16.1021°.

1. Open **Build → Transform selection**.
2. Load the guest without replacing the host.
3. Choose the global Z projection and explicit strain target.
4. Search within bounded area/index limits.
5. Inspect both integer matrices, atom counts, residual strain, and boundary
   shell before materialization.
6. Apply only the accepted candidate, then verify the physical cell and PBC.

![Separate host and guest common-cell workflow](assets/readme_commensurate_host_guest.png)

The search matches periodic cell boundaries. It does not calculate adsorption
energy or electronic stability.

## Measure geometry and inspect stored data

```bash
v_ase gui examples/readme_scene_assets/ethane_measurement.cif
```

Select indices `3, 0, 1, 6` in that order. The retained `a1`–`a4` selection
shows direct distance, angle, and signed torsion. For a trajectory, move between
frames without reselecting and confirm the measurement follows current
coordinates.

![Ordered geometry measurement](assets/readme_measurement.png)

Stored forces and ASE arrays can be drawn or mapped with a trajectory-consistent
colorscale. These views never evaluate a calculator as an inspection side
effect.

## Inspect constraints and relaxation

Use the focused fixtures:

```bash
v_ase gui examples/readme_scene_assets/fixedline.traj --interactive
v_ase gui examples/readme_scene_assets/fixedplane.traj --interactive
v_ase gui examples/readme_scene_assets/hookean.traj --interactive
v_ase gui examples/readme_scene_assets/crowded_c60_initial.cif --interactive
```

- FixedLine shows a persistent local axis and a longer original-position guide
  during `G`.
- FixedPlane shows a local permitted surface and normal.
- Hookean becomes active only when the exact threshold condition is crossed.
- The crowded C60 fixture demonstrates FIRE clash removal with the fallback
  repulsion calculator; every accepted optimizer step appears in its timeline.

See [Constraints](constraints.md#constraint-enforcement) for enforcement and
[Relax structures](relaxation.md#built-in-repulsion-calculator) for the calculator.

## Reproduce an AI-assisted defect edit

The complete revision-safe workflow is in
[AI-agent integration](ai-cli.md#worked-physical-edit-scenario). It starts
from pristine 6 × 6 graphene, creates a pyridinic N3 vacancy, labels the three
nitrogens `N_pyridinic`, adds `Li_site` 2.15 Å above the vacancy, and renders a
4K +Z view with +Y up.

The same document stays open in one live GUI. The external AI agent uses the
Skill and structured CLI/API; a manual GUI edit becomes the next document
revision before another agent mutation.
