# Illustrated tutorials

Open **Tutorial** in the desktop app and pick a number along the bottom.
Each lesson loads its own examples, so you can go straight to the structure
or calculation you need. Click a screenshot to read the settings at full size.
The screenshots show the macOS shortcuts.

If you lose track of the pointer, choose **Show me** to replay the action.
**Next** skips ahead. To see more of the structure, click **×** to tuck the
instructions away until the next step. **Exit tutorial** closes the session.

:::{rubric} Basics
:::

1. [View Cu₂O on Cu(111) from the side](tutorials/view.md) and along a lattice vector.
2. [Give the substrate its own label](tutorials/appearance.md) to distinguish its Cu atoms from those in the oxide.
3. [Rotate a ferrocene ring](tutorials/edit.md) about its center, then about the iron atom.
4. [Open eight XYZ files as one trajectory](tutorials/open.md) and copy a C₆₀ frame to a new tab.
5. [Light and frame a surface](tutorials/export.md) for a figure. Check the camera position from outside the frame.

:::{rubric} Advanced
:::

6. [Show the Cu–O bonds](tutorials/bonds.md) and hide contacts between Cu atoms.
7. [Repeat a cell](tutorials/supercell.md) and see which copies respond when you select an atom.
8. [Overlay CO on Cu(111)](tutorials/overlay.md) to check the adsorption site.
9. [Plot the radial distribution function](tutorials/rdf.md) of a Cu–Zr glass and locate the first peak.
10. [Attach a LAMMPS data file](tutorials/lammps.md) and compare the pair curves for two oxygen types.
11. [Read a planar average](tutorials/planar.md) and find the corresponding height in the cell.
12. [Map the charge density difference](tutorials/cdd.md) in a slice through CO and the surface.
13. [Place water in a cell](tutorials/create.md), then use **Allow** and **Reject** to place oxygen over part of a slab.
14. [Compare two reference frames](tutorials/displacement.md) for the motion of carbon atoms as C₆₀ contracts.
15. [Trace chloride diffusion in molten NaCl](tutorials/msd.md) and test how much the fit depends on the time interval.
16. [Measure a bond angle and a dihedral](tutorials/measure.md) along one ring of ferrocene.
17. [Build an initial NEB path](tutorials/path.md) from two relaxed structures in a blank tab. Follow the Cu atom between adsorption sites.
18. [Watch the Cu interface move](tutorials/crystallinity.md) · 40 ps of Cu under EMT

:::{rubric} Surface calculations with VASP files
:::

- [CO on Cu](charge-density-difference.md) — Which three CHGCAR files do you need, and what do the two signs of Δn mean?
- [Cu(111) work function](work-function.md) — Find the vacuum level on each side of the slab and subtract the Fermi energy.

```{toctree}
:maxdepth: 1
:hidden:

tutorials/view
tutorials/appearance
tutorials/edit
tutorials/open
tutorials/export
tutorials/bonds
tutorials/supercell
tutorials/overlay
tutorials/rdf
tutorials/lammps
tutorials/planar
tutorials/cdd
tutorials/create
tutorials/displacement
tutorials/msd
tutorials/measure
tutorials/path
tutorials/crystallinity
```
