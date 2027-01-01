# Registry maps and rigid translation

Explore lateral alignment between a known selected fragment and its host.
Open **Analyze → Registry** for mapping or **Build → Rigid translation** for movement. A map
samples translations; rigid relaxation searches translations without changing
internal fragment geometry.

## Translate coordinates without relaxation

In **Edit**, open **Build → Rigid translation → Translate coordinates**.
**Build → Cell matrix → Translate coordinates…** opens the same controls.
Choose **All atoms** or **Selected atoms**, **Cartesian / Å** or **Fractional / a,b,c**,
and **Current frame** or **All trajectory frames**, enter three offsets, then click
**Translate**. Fractional offsets are multiplied by each frame's
own full cell matrix; no unit cell is required for Cartesian offsets.

This is a physical rigid shift. It retains the cell, arrays, labels and stored
constraints, but deliberately does not project the offset through those
constraints or start an optimizer. Use constrained `G` movement or the optional
workflow below when motion must obey individual positional constraints.
Undo/Redo covers the chosen frames. For composition only, use **Style → Cell →
Translate atoms**, which leaves ASE coordinates unchanged.

## Optional constrained translation and relaxation

Under **Build → Rigid translation**, expand **Optional constrained translation &
relaxation** for the existing planar/Cartesian registry workflow. Maps live
under **Analyze → Registry**. Ordinary coordinate translation above never
activates this optimizer.

## Registry maps

Registry analysis translates one rigid selected component over a periodic
`(hkl)` plane and evaluates a geometric metric on a bounded 2D grid. Available
metrics include current short-contact and bond-strain screens. The result keeps
the exact plane basis and Cartesian translations so a point can be reproduced
or exported to CSV.

The relaxation trial tooltip includes the calculator class used for the
energy. Record its parameters and any Hookean restraints as well. An
artificial repulsive potential measures placement penalties only.

At each grid point, the short-contact score sums `exp(−(d/r₀)⁶)` over
selected–host pairs and their periodic images within 2r₀, then divides by
the selected atom count. Each omitted term is at most exp(−64).
Here r₀ is the ASE covalent-radius sum with a 0.2 Å floor.
Bond strain uses minimum-image distances for index pairs within their enabled cutoffs
at the starting registry. It reports `sqrt(mean((d/r₀ − 1)²))` for those
same indices at each translation. Its value at zero translation can already
be nonzero. Both scores are dimensionless.

With the map open, choose **Save graph data as CSV** above the plot. The file
holds the plane basis and, for each grid point, the fractional coordinates, the
Cartesian shift in Å and the score.

## Rigid registry relaxation

After choosing the moving component, v_ase can optimize one shared rigid
translation in either:

- a compatible periodic `(hkl)` plane; or
- bounded Cartesian x/y/z translation.

Choose **Activate Mode** first. Then press `G` to move the group by hand or
choose **Optimize Translation**.

All selected atoms preserve internal geometry. The optimization timeline can
be scrubbed before you apply or cancel it. Run again to start another optimization
in the same mode. The controls follow the current run as soon as it starts.
The optimizer limits each plane coefficient to ±0.5, or each Cartesian
component to the chosen displacement bound. It reports the norm of the selected
group’s net force in its allowed translation space.

Use a group and translation space compatible with every positional
constraint. The optimizer checks the allowed rigid directions before
starting. Hookean restraints contribute to both energy and the gradient.
Use ordinary constrained relaxation when the group needs individual
positional adjustments. A repulsion force limit and force masking on
selected atoms are incompatible with this optimizer.

Use **Apply & Exit** to commit the selected result as one Undo entry. **Cancel** restores the exact
pre-workflow structure. Stopping leaves the workspace and current result open
for inspection.
Completion remains visible if an older structure read or start response arrives
late. Run again to optimize from the current translation in the same mode;
completion does not apply or cancel the result for you.

![Registry map and rigid translation](assets/readme_registry_map.png)

## Example: translate a known bilayer fragment

Download {download}`graphene_hbn_commensurate.traj <assets/examples/graphene_hbn_commensurate.traj>`. Open in Edit and select
the upper hBN layer (all B and N atoms), leaving the C host unselected.

1. Choose a 2D periodic translation plane and a sampling resolution in the registry panel.
2. Choose **Short-contact score** or **Interfacial bond strain** for the optional
   map. These are geometric scores, not calculated binding energies.
3. Run the map and compare the current and lowest sampled translations.
4. Apply a chosen translation and confirm that intralayer distances are unchanged.
5. Alternatively start rigid translation relaxation, inspect its own timeline,
   and explicitly keep or restore the resulting translation.

```{vase-animation} assets/readme_registry_relax.gif
:alt: The existing rigid-translation demonstration explores registry without deforming the fragment.
:fallback: assets/readme_registry_map.png

The existing rigid-translation demonstration explores registry without deforming the fragment.
```

A discrete map minimum is only the best sampled translation for that objective.
See [relaxation](relaxation.md) for the distinction from unconstrained atom motion.

[Equations and parameter choices](methods.md)
