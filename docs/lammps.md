# From a dump to an interpretable trajectory

[Eight illustrated steps](tutorials/lammps.md) · [RDF equations](rdf.md#pair-counts)

A file with numeric types and no units is enough for playback. For a quantitative comparison you also need the simulation's length scale. For element-resolved curves, you need to know which types represent which elements.

## Find the settings after opening a dump

This is the regular workspace at 1,100 pixels wide. The notice names the missing information. **Dismiss** hides it for this document. The **LAMMPS…** button stays beside the frame counter. Change a setting there, then choose **Cancel** to leave the document untouched.

![The settings and dismissal controls above the timeline in a narrow window](assets/examples/lammpstrj/notice.png)

## Try it on 11 frames

Download the [dump](assets/examples/lammpstrj/sample.lammpstrj), [data file](assets/examples/lammpstrj/system.data) and [simulation input](assets/examples/lammpstrj/example.in). They describe a synthetic two-sublattice test with zero pair forces. The box expands from 12 to 12.9 Å. There are 64 Si sites, 48 ordinary O sites and 16 O sites assigned a mass of 500 u. The extra mass tests import behavior. The example has no predictive force field.

1. Drop `sample.lammpstrj` into an empty viewport. Leave **Frames** at `:` and select **View**. Without a unit header, **Read from file** leaves distances in file units. Play or scrub the timeline. The numbers 1–3 are labels copied from type IDs.
2. Read `units metal` in the input. Open **Analyze → Distributions**, choose **metal** and apply it. You can now calculate a total RDF. Distances in `real` would look identical. Forces and times would differ.
3. Drop `system.data` onto the same tab. Select **Attach LAMMPS data** and continue. You can also browse for a companion in the initial dialog or drop both files together. **Separate tabs** keeps the structures independent.
4. Check the atom count, ID match, atom style and source of each element. In this file the comments in **Masses** identify types 2 and 3 as O. Give them the labels `O_light` and `O_heavy`. You can change either name without changing the type.
   - Compare **Mass** with the **ASE** reference. Keep 500 u for type 3. **Reset to ASE mass** deliberately replaces it. A large difference may reflect mass scaling or an isotope. It cannot identify the species.
   - Apply to all 11 frames. Verify a late frame's box before returning to the graph. The **LAMMPS…** button reopens settings even after you dismiss the hint. **Change** replaces a companion, **Detach** removes imported properties and **Restore settings** discards pending changes. Apply creates one undo entry. Save a `.vase` for portable settings.
5. In **Distributions**, choose **Atom type**, **All frames**, **LAMMPS · finite N**, **All pairs**, 58 bins, 5.79 Å, and coordination numbers. Compare `1|2` and `1|3`. **Element** combines them. **Label** uses your names.
6. Choose the graph's download button. CSV columns contain bin centers and pair curves. With coordination enabled, read `CN` at `r_outer`. To compare numbers, use the [rerun input](assets/examples/lammpstrj/rerun.in) on the same saved coordinates and the [LAMMPS table](assets/examples/lammpstrj/rdf.dat).

## Which information wins?

| Quantity | Decision |
| --- | --- |
| Geometry and clock | Keep each dump frame's coordinates, box vectors, origin, boundary flags, step and elapsed time. |
| Atom identity | Match the integer ID, including IDs above 2⁵³. Row order can change. A matching count alone proves nothing. |
| Type and label | Keep the dump type when present. A label is the editable grouping key. Equal labels combine groups. |
| Element | A manual assignment takes precedence. Next come a valid dump symbol, a literal element in Atom Type Labels, a clear Masses comment, an explicit supported potential mapping, a conservative physical-mass estimate and finally X. Confirm conflicts. |
| Mass, charge and molecule | Keep time-dependent dump columns. Import missing fields selectively. A deliberate mass edit is a type-wide override. No physical unit is implied for an unknown style. |
| Bonds | An optional ID-based snapshot from the data file. These records are separate from display bonds based on distance. Check for reactions before using a static topology. |

A name like `CA`, `OW` or `C_sp2` is a force-field label. Read the force-field definition before assigning it. The same applies to sites with a custom mass. X is available for a dummy or coarse-grained site. Its appearance can be set by label.

The reader supports atomic, charge, molecular, bond, angle and full layouts for attachment. Choose the style explicitly when numeric fields admit two interpretations. Without compatible IDs, only confirmed type-level mapping is safe. Duplicate IDs are invalid. For insertion, deletion, or changing types, open **Edit** to retain each frame's identities. **View** indexes a compatible text dump and decodes frames on demand. Attachment may scan every frame to validate IDs. Saving an independent project and switching to Edit can require memory for the entire trajectory.

**Read input** treats the file as text. It accepts a limited subset of literal declarations, including `units`, `atom_style` and unambiguous `pair_coeff * * potential.file Si O O` with a supported pair style. It never runs LAMMPS or follows `read_data`. For variables, includes, shell commands and hybrid styles, enter the mapping yourself.

## Positions, time and units

For row vectors let $H$ contain the instantaneous box vectors and let $\mathbf o$ be its lower corner. A scaled position $\mathbf s$ maps to $\mathbf r=\mathbf o+\mathbf sH$. For scaled unwrapped coordinates, $\mathbf s$ can lie outside the unit interval. An image shift $\mathbf n$ contributes $\mathbf nH$ only along periodic axes. Restricted triclinic **bounds** enclose a tilted box. For example, recover its lower x coordinate by subtracting $\min(0,xy,xz,xy+xz)$ from the lower x bound. For a general triclinic box the vectors and origin are explicit. See the [dump format](https://docs.lammps.org/dump.html) and [dump_modify units and time](https://docs.lammps.org/dump_modify.html).

| Style | Length | Time | Mass | Energy | Charge |
| --- | --- | --- | --- | --- | --- |
| metal | Å | ps | g/mol | eV | e |
| real | Å | fs | g/mol | kcal/mol | e |
| si | m | s | kg | J | C |
| cgs | cm | s | g | erg | statC |
| electron | Bohr | fs | u | Hartree | e |
| micro | µm | µs | pg | pg µm²/µs² | pC |
| nano | nm | ns | ag | ag nm²/ns² | e |
| lj | σ | τ | m₀ | ε | reduced |

For each quantity $Q$, v_ase uses $Q_{\rm display}=c_Q Q_{\rm native}$. Changing the setting reinterprets the native values. Length factors also apply to the cell and its origin. Force uses $c_E/c_L$. For `electron`, the velocity is in **Bohr/fs**. v_ase uses the ratio of length and time factors. We checked a free particle in LAMMPS 22 Jul 2025 Update 4. At a velocity of 1 it moved from 2 to 3 Bohr in 1 fs (0.529177 Å/fs). In `metal` a velocity of 1 Å/ps becomes 0.001 Å/fs. One `real` energy unit is about 0.0433641 eV per particle. Arbitrary compute columns retain their native values. A step number is a counter. Use the elapsed time header or supply the saved-frame interval for [MSD](diffusion.md).

For **lj**, compare $r/\sigma$. A physical mapping would require scales such as $\sigma,\epsilon,m_0$ and $\tau=\sigma\sqrt{m_0/\epsilon}$. The reduced RDF is available for three periodic axes. Physical MSD requires converted coordinates. See [LAMMPS units](https://docs.lammps.org/units.html), [atom_style](https://docs.lammps.org/atom_style.html), [read_data](https://docs.lammps.org/read_data.html), and ASE's [data](https://docs.ase-lib.org/_modules/ase/io/lammpsdata.html) and [dump](https://docs.ase-lib.org/_modules/ase/io/lammpsrun.html) readers. The application adds provenance and conservative handling of unknown styles.

## Reproduce the comparison

Work in a directory containing the downloadable example files. The source input regenerates the geometry. To retain the clear element comments, use the supplied data file for attachment. The LAMMPS calculation uses the 3D shell convention in [compute rdf](https://docs.lammps.org/compute_rdf.html). There are no bonded exclusions. Compare like snapshots. An in-run compute and a dump taken on opposite sides of a deformation update can describe different boxes.

```console
lmp -in rerun.in
python -m v_ase.trajectory_analysis rdf sample.lammpstrj --data system.data --units metal --group-by type --norm lammps --bins 58 --cutoff 5.79 --cn -o pairs.csv
```

The 11-frame check in `tests/test_lammps_metadata.py` compares each of 58 bins for the total and all six distinct type pairs, including the running coordination numbers. The largest absolute difference was $4.98\times10^{-14}$ or less. This tests counting, normalization and changing volume on this fixture. LAMMPS neighbor-list exclusions and a different set of dump frames can change the comparison.

## Coordinate provenance

For LAMMPS the order is explicit unwrapped Cartesian or scaled coordinates, then complete integer image flags with wrapped positions for MSD, then optional nearest-image accumulation. Explicit paths take precedence even with MIC enabled. Spatial atom matching cannot establish particle identity. Retain the source files and record any reordering. A plain XDATCAR cannot retain the interpolation history. Never use an interpolated path as time data.
