# Bond display

Open **Style → Bonds** to draw contacts within a cutoff. For example, show the Cu–O
network in an oxide and hide Cu–Cu contacts. The lines tell you which pairs meet
your distance rule. A calculator uses its own interaction model.


## Example: show an oxide network above a Cu support

Download {download}`cu2o111_on_cu111_pairwise_bonds.extxyz <assets/examples/cu2o111_on_cu111_pairwise_bonds.extxyz>`. Open it with **File → Open**, or run this in the folder containing the download:

```bash
v_ase gui cu2o111_on_cu111_pairwise_bonds.extxyz
```

1. Open **Style → Bonds**; Pair specifications is selected by default.
2. Enable `Cu_oxide–O_oxide` and `Cu_substrate–O_oxide`, both at **2.08 Å**.
   Disable Cu–Cu and O–O pairs to expose the oxide network.
3. Set bond thickness **0.30** and split endpoint colors. Use substrate Cu
   `#744637` / Metal, oxide Cu `#efb34f` / Standard, and O `#df2935` / Rubber.
   Enable periodic bonds if contacts cross the cell edge.
4. Orbit and inspect boundary connections. A thickness change should not add
   new bonds; only a topology/cutoff change should do that.

```{figure} assets/readme_bonds.png
:alt: Cu2O(111) on Cu(111), with label-pair bond controls.

Cu2O(111) on Cu(111), with label-pair bond controls.
```


Bond visibility and bond appearance are separate from physical constraints or
calculator connectivity.
The **Bonds** eye in Scene hides the drawing. Its count tracks the current
frame's bond topology, including changes to cutoffs and manual pairs while the
drawing is hidden.

With **Split atom colors**, the color boundary is halfway between the two
visible atom surfaces along the bond. Changing either atom’s displayed radius
moves the boundary. For overlapping spheres, the radius-adjusted boundary is
clamped to the bond segment.

## Topology modes

- **Pair specifications** is the default. Each label pair has an enabled
  checkbox and an explicit cutoff in Å. **Reset to suggested cutoffs** fills
  radius-derived suggestions; there is no separate Automatic radii option.
- **Manual index pairs** preserves explicitly selected atom-index pairs.

Use Ctrl+A to select an entire cutoff value, including on Mac. Use Tab or
Shift+Tab to move between cutoffs. A hyphen can be part of a label name.

**Periodic image bonds** can connect atoms across cell boundaries. The
distance search includes multiple periodic images within a cutoff,
including a site's own translated images. Reversing both endpoints and
the translation describes the same bond. The rendered
bond graph also depends on your label rules, manual pairs and visibility
settings. For quantitative neighbor counts, use the distance search in
[Polyhedra](polyhedra.md) or the [pair distribution](rdf.md).

## Appearance

Global or label-pair settings can control:

- cylinder or flat shape;
- thickness;
- material;
- opacity; and
- split-by-atom or custom color.

Each label-pair row has an independent thickness. Pair records
are preserved by `.vase`, project/view HTML, Blender, OBJ, and 3DM output.
Enabled pair overrides update as you edit. The inspector indicates when a
pair or atom endpoint uses an override. **Use global appearance for all bonds**
clears those appearance overrides and leaves the bond definitions in place.
In flat rendering, **Thickness** sets the total ribbon width and Renderer
**Outline width** sets the stroke shared with atom rims.
Visual bond cutoffs and repulsive-calculator contact distances are configured
separately; a drawn bond is not an energy model.
