# Scale atom spacing

In **Edit** mode, select a fragment and press `S`. Move the pointer away from the
pivot to spread the atoms apart, or toward it to bring them closer together.

## Controls

1. Select the atoms and choose **Pivot** under **Transform selection**.
   The same pivot menu is used for scaling; see [pivot definitions](rotate.md).
2. Press `S` and move the pointer away from the pivot to expand or toward it to contract.
3. Optionally press `X`, `Y` or `Z` to scale only that Cartesian component.
4. Click to commit or press `Esc` to cancel. Check the final coordinates when
   **Respect constraints** is on.

For a fragment split by a periodic boundary, turn on **Minimum image (MIC) for
R and S** below the pivot. [How it works](rotate.md#choose-the-pivot).

`S` changes atom spacing. **Style → Atoms → Atom size** changes how large the spheres look.
[Cell tools](cell-tools.md) change the unit cell. These controls are independent.

## Example: expand the upper ferrocene ring

Download {download}`ferrocene.traj <assets/examples/ferrocene.traj>`. Open in Edit, select atoms **1–10**,
and choose **Selection centroid**. Press `S`, move outward and click.
The center stays fixed as the ring expands. Fe and the lower ring stay in place.
Undo to restore the original geometry.

:::{tip}
`S → 1.1 → Enter` increases unconstrained distances from the pivot by exactly 10%.
A typed factor must be greater than zero.
:::

```{figure} assets/steps/rotate-start.png
:alt: Use the upper ring from this input. For this scaling exercise, exclude Fe atom 0 from the selection.

Use the upper ring from this input. For this scaling exercise, exclude Fe #0 from the selection.
```

This image identifies the fragment; it is a rotation-GIF frame, not a scaling
result. Scaling bond distances prepares a geometry and does not optimize it.
