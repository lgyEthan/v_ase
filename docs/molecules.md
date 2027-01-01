# Insert molecules and set density

Fill a pore or solvent region with complete molecules. Choose **+ Add atoms >
Batch > Molecules** in Edit. Counts or target density determine how many complete
molecules are inserted; rigid placement can preserve their internal geometry.

## Controls to set before placement

1. Choose a molecule and a count, or enable density mode and enter g/cm³.
2. Define [Allow/Reject regions](insertion-regions.md) for the solvent volume.
3. Choose random or homogeneous anchor placement and enter a seed.
4. Enable **Randomize molecular orientation** for uniform 3D orientations.
5. Enable **Preserve molecular geometry during placement** to keep intramolecular distances.
6. Place, inspect realized density, relax if needed, then **Finish** or **Cancel**.

The density denominator is the geometric volume left by the cell and
Allow/Reject boxes. Host atomic volumes are included unless explicitly excluded
with regions. The program rounds the requested mass to a whole composition
batch. Small chambers can have a substantial difference between target and
realized density. An insertion
anchor uses the molecule's native origin and is not necessarily its mass center.

## Contacts across a periodic boundary

The placement optimizer follows each flexible molecule in continuous
Cartesian coordinates. With domain confinement the displayed atoms may
wrap individually. Restarting restores their recorded lattice shifts. When you clear the
placement trajectory, the starting, displayed or final frame keeps its
own image choices.
Only the internal pair in the same molecule is excluded. A closer image
in a neighboring cell still repels. For example, in a 2 Å repeat a water
H–H separation of 1.526478 Å leaves 0.473522 Å to a replica. With a
0.62 Å cutoff and a 5 eV/Å² spring, that contact contributes 0.05364 eV.
Check the resolved pair cutoffs before running. Overlap removal supplies no molecular bond or angle potential, so
external contacts can distort a flexible molecule.

## Fill two solvent chambers with rigid water

```bash
v_ase gui layered_water_channel.extxyz --interactive
```

This periodic graphene-oxide fixture has an exact accessible solvent volume of
1926.683 Å³. Two 2 Å-thick Reject regions cover the oxide planes while leaving
distinct left and right solvent chambers.

Select **Cartesian (Å)** before adding the two **Reject** regions. Set y max to the cell y length
**7.378536440243417 Å** in both rows:

| Region | x min / max | y min / max | z min / max |
| --- | --- | --- | --- |
| Lower GO | 5.15 / 22.34 | 0 / cell y length | 2 / 4 |
| Upper GO | 5.15 / 22.34 | 0 / cell y length | 8 / 10 |

The {download}`exact molecule settings <assets/examples/water-insertion.json>`
include these bounds, density and seed.

1. Open **+ Add atoms → Batch → Molecules** and choose water from the ASE G2
   catalog. Set Random placement and seed **1207**.
2. Enable density mode with a target of 1.00 g/cm³.
3. Keep **Randomize molecular orientation** and **Preserve molecular geometry during placement**
   enabled.
4. Place the nearest realizable complete composition: 64 rigid H2O molecules.
5. Inspect the reported realized density (**0.9936947024 g/cm³**) and both
   chambers before relaxation.

Random orientation is uniform over 3D rotations. Molecules rotate about their
native coordinate origin, and rigid placement preserves every internal bond
length while allowing whole-molecule translation and rotation.

Download {download}`layered_water_channel.extxyz <assets/examples/layered_water_channel.extxyz>` to run this example without a source checkout.

```{vase-animation} assets/readme_add_molecules.gif
:alt: Water fills two accessible chambers around a graphene-oxide host.
:fallback: assets/readme_add_molecules.png

Water fills two accessible chambers around a graphene-oxide host.
```
