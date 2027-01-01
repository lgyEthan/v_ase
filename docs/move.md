# Move atoms

To shift a molecule across a surface, select the entire molecule and press `G`. You
can move it by eye or specify a distance in Å along an axis.

**Where:** switch to **Edit**, select atoms, then return focus to the viewport.
If you last used the panel, press `Esc` once to do this. Another `Esc` hides the panel.
Press `G` and move the pointer to preview the translation. Click to keep it.
Press `Esc` to cancel and show **Build → Transform** if the panel was hidden.

## Choose a direction and distance

| Input | Result |
| --- | --- |
| `G`, move pointer | Translation in the current screen plane |
| `G → X` / `Y` / `Z`, move pointer | Translation along that global Cartesian axis |
| `G → X → 1.5 → Enter` | Exactly +1.5 Å along x, subject to active constraints |
| `G → Z → -2 → Enter` | Exactly −2 Å along z, subject to active constraints |
| `Enter` or left-click | Commit the preview |
| `Esc` or right-click | Cancel and restore the starting coordinates |

Type a number **after choosing an axis** for an unambiguous distance. The axes
are Cartesian x/y/z, not the a/b/c vectors of a skewed cell. Outside a transform,
`X`, `Y`, and `Z` align the **camera** instead.

For pointer movement in fixed steps, set **Build → Transform selection →
Move increment / Å**. `0` means continuous movement; `0.1` snaps pointer movement
to 0.1 Å steps. Typed distances bypass this increment.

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

## Example: Li moving through a carbon nanotube

Download {download}`fixedline.traj <assets/examples/fixedline.traj>`. This input contains 128 C atoms and
Li **#128**, with an existing `FixedLine([0, 0, 1])` constraint on Li. Indices are
zero-based. The geometry is an illustrative channel, not a diffusion calculation.

```bash
v_ase gui fixedline.traj --interactive
```

### 1. Select the mobile ion

Click Li in the center of the tube. Check **Li #128** in the selection readout.
Leave **Respect constraints** on. Orbit with the middle mouse button until the
channel is visible from the side. The example camera makes global z run
horizontally on screen; screen-horizontal does not imply global x.

```{figure} assets/steps/move-start.png
:alt: 1. Initial Li position. A short cyan segment indicates its allowed line.

**Step 1.** Initial Li position. A short cyan segment indicates its allowed line.
```

### 2. Move in the allowed direction

Press `G → Z → 2.2`. The long cyan guide passes through the original Li position.
Inspect the preview, then press `Enter`. Its z coordinate increases by 2.2 Å;
x and y remain unchanged. The carbon coordinates are unchanged.

```{figure} assets/steps/move-positive.png
:alt: 2. Positive z displacement in the GIF. The line remains anchored at the starting position.

**Step 2.** Positive z displacement in the GIF. The line remains anchored at the starting position.
```

### 3. Compare the opposite displacement

Undo with `Ctrl+Z` to restore the initial position. Use `G → Z → -2.2 → Enter`.
The ion now moves to the other side. Undo again when finished.

```{figure} assets/steps/move-negative.png
:alt: 3. Negative z displacement. The same allowed line is used in both directions.

**Step 3.** Negative z displacement. The same allowed line is used in both directions.
```

The stills are extracted from the existing animation, which sweeps continuously
between approximately ±2.2 Å. The typed values above reproduce its endpoints;
the selected GIF frames lie near those endpoints.

```{vase-animation} assets/readme_fixedline.gif
:alt: Continuous Li motion along a FixedLine constraint
:fallback: assets/readme_constraints.png


```

## How constraints change a move

| Constraint | What you see | What is committed |
| --- | --- | --- |
| `FixAtoms` | Distinct fixed surface; an X marker in flat 2D | The atom stays fixed |
| `FixedLine` | Short cyan axis; a longer line during `G` | Only displacement along the allowed line |
| `FixedPlane` | Ring on each atom; dashed normal when hovered or selected | Only displacement within the allowed plane |
| `FixScaled` | Cell-aware line or plane for allowed fractional directions | Motion consistent with the original cell-based mask |

For the nanotube example, `G → X → 1 → Enter` has no allowed component and Li
stays put. For an oblique FixedLine, ASE can project a requested x displacement
onto that oblique line: the final motion need not remain parallel to x.
Check the **committed** coordinates, not only the mouse preview. See
[Constraints](constraints.md) for creation, removal and combined constraints.

## Move the picture or move the structure?

Use camera pan to move the view, or **Style → Cell → Translate atoms** to offset displayed
atoms without changing ASE positions. `G` in Edit changes coordinates. Physical
trajectory-wide translations are a separate [cell operation](cell-tools.md).
If a light, plane or insertion region is selected, `G` controls that object;
select the atoms first. Save a [project](save-projects.md) to keep edits and style.
