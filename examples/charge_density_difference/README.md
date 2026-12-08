# CO on Cu charge density difference

The bundled [CO on Cu project](../../v_ase/data/CO-on-Cu.vase) contains the
total electron density, the frozen Cu slab and CO fragment densities, and the
difference on the original 80 × 80 × 384 grid. Open it in v_ase to view the
3D isosurfaces and the matching (100) section.

The source files are three VASP CHGCAR grids. With the original directories
`1_total`, `2_A` and `3_B` available, each containing one `CHGCAR`, run
the following from the repository root to rebuild the portable example.

```bash
python -m examples.charge_density_difference.build /path/to/reference CO-on-Cu.vase
```

Each source grid's SHA-256 is included in the project metadata.
