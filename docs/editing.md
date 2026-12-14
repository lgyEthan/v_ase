---
orphan: true
---

# Editing structures

:::{note}
For illustrated, step-by-step instructions, choose a feature:

[Select](selection.md) · [Move](move.md) · [Rotate](rotate.md) · [Scale](scale.md) · [Build](build-atoms.md) · [Insertion regions](insertion-regions.md)

This earlier combined reference remains available for existing links.
:::

v_ase separates inspection from physical editing. A file opens in lightweight
**View** mode by default; an empty `v_ase gui` document opens in **Edit** so a
cell and atoms can be created immediately. Switch with the top-bar **View /
Edit** control, or start a file in Edit from the terminal:

```bash
v_ase gui structure.extxyz --interactive
```

:::{admonition} Physical and visual state are different
:class: important
An Edit operation changes the working ASE structure. Camera motion, displayed
cell replication, visual translation, atom appearance, bond styling, and the
Render Area do not. Check which kind of state a control owns before using an
exported structure as scientific input.
:::

```{contents} On this page
:local:
:depth: 1
```

## Select atoms deliberately

The retained selection controls transforms, measurements, constraint edits,
appearance overrides, and several analysis tools.

| Input | Selection behavior |
| --- | --- |
| Left-click | Replace the selection with one atom |
| Shift + left-click | Add or remove the clicked atom |
| Left-drag | Replace the selection with atoms inside the box |
| Shift + left-drag | Invert membership for atoms inside the box |
| `Ctrl+A` | Select all visible atoms |
| `Shift+Ctrl+A` | Invert all visible atoms; clear when all were selected |

Selection order is meaningful. Two selected atoms define a distance, three
define the angle `a1-a2-a3`, and four define the signed torsion
`a1-a2-a3-a4`. Do not sort the selection when reproducing a measurement or a
pivot workflow.

### Base atoms and periodic replicas

In View, a displayed supercell replica is a distinct visual reference. Its
identity contains both the base index and a cell offset such as `12@[1,0,0]`,
so direct measurements use the position actually displayed. Hiding that
reference in View does not delete an ASE atom.

In Edit, a clicked replica resolves to its unique base atom. All displayed
equivalents receive a small selection ring, while the editable primary atom
keeps the full halo. This prevents a display-only periodic image from becoming
an accidental duplicate topology edit.

:::{warning}
**Delete Selected** has mode-dependent meaning. In View it hides the exact
selected visual references and their bonds. In Edit it physically deletes the
deduplicated base atoms and remaps supported constraints.
:::

For a multi-frame source trajectory in Edit, choose **Current frame only** or
**All frames · same indices** in the deletion dialog. All frames removes those
zero-based indices regardless of element names; shorter frames skip indices
they do not contain. Remaining arrays, labels and supported constraints are
remapped per frame. Playback pauses before the choice. **Cancel** or Escape
leaves every frame unchanged; Undo restores the full operation, not just the
displayed frame. View-mode hiding remains a visual action.


## Move, rotate, and scale coordinates

Select atoms, then start a viewport transform. After using the control panel,
press `Esc` once to hand the keyboard back to the viewport (`Esc` again in the
viewport hides or shows the panel):

| Key | Physical operation | Numeric input |
| --- | --- | --- |
| `G` | Translate selected coordinates | distance in Å |
| `R` | Rotate selected coordinates | angle in degrees |
| `S` | Scale selected coordinate spacing about a pivot | positive factor |

During any transform, press `X`, `Y`, or `Z` to lock the global Cartesian
axis. Type a value for an exact operation, then confirm with `Enter` or
left-click. `Esc` or right-click restores the pre-transform coordinates.
Nonzero **Move increment / Å** and **Rotate increment / deg** values under
**Build > Transform selection** snap pointer-driven transforms; a zero
value keeps them continuous.

`S` scales coordinates only. It never changes atom radii, bond diameter, or
the unit cell. Use **Style > Atoms** for atom size and **Style → Cell** for
display repetition; use **Build → Cell matrix** for physical cell operations.

### Rotation and scaling pivots

Choose the pivot under **Build > Transform selection**:

- **Selection centroid** uses the arithmetic mean of selected editable coordinates;
- **Center of mass** weights the selected coordinates by their ASE masses;
- **Active atom (last selected)** keeps the last-selected atom fixed;
- **Global origin** uses `[0, 0, 0]`;
- **Unit-cell center** uses the current cell center.

**Minimum image (MIC) for R and S**, below the pivot and off by default, rotates
and scales each selected atom by its minimum-image offset from the pivot in a
periodic cell. A fragment split by the cell boundary then turns as one piece,
and each atom stays in its own periodic image.

For an atom-centered rotation, select the moving atoms first, Shift-select the
pivot atom last, choose **Active atom (last selected)**, and verify that the
pivot coordinate is unchanged after commit.

During `R`, the viewport shows the pivot axis, a neutral fixed start reference,
and an amber moving reference. Cyan commensurate candidates, when enabled, are
separate guides and do not alter the requested free rotation.

### Constraint-aware commits

The viewport provides a responsive preview, but committed positions come back
from the ASE backend. With **Build > Constraints > Apply constraints**
enabled, FixAtoms, FixedLine, FixedPlane, FixScaled, and compatible Cartesian
constraints can modify the final displacement. Disabling the switch allows a
free commit for that operation; it does not delete the saved constraints. See
[Constraints and relaxation](constraints-relaxation.md).

## Copy, paste, duplicate, and delete

`Ctrl+C` and `Ctrl+V` copy selected atoms and paste an exact-coordinate
duplicate near the selected center. A duplicate preserves:

- ASE element and complete visual label;
- position, tag, charge, magnetic moment, and portable per-atom arrays;
- compatible per-atom constraints;
- applicable atom-index appearance.

Duplication changes the atomic environment and clears the source calculator
results. Recalculate energy, forces and stress before using the new structure
in an analysis. Re-read atom indices after duplicating or deleting atoms.

## Labels, chemical types, and identity

Every atom has two related identities:

- **TYPE** is the ASE chemical element and controls atomic number, mass,
  element defaults, builders, and scientific calculations.
- **LABEL** is the complete user-facing group name used by appearance,
  selection, bond pairs, RDF pairs, and repulsion pairs.

Repeated VASP species blocks can therefore remain `O_1` and `O_2` while both
retain chemical element `O`. Custom names such as `Cu_surface` and
`O_adsorbate` must not be truncated or reinterpreted as element symbols.

View mode can split or rename visual identities without changing ASE element
types or coordinates. In Edit, changing TYPE is a physical identity edit. For
a stable-topology trajectory, a visual label can follow the same atom index
through every frame; if topology or element order differs, v_ase asks whether
to limit the change to the active frame.

## Build from an empty document

Run:

```bash
v_ase gui
```

The empty document starts in Edit. A typical periodic workflow is:

1. Open **Style > Cell**.
2. Enter the Cartesian `3 x 3` cell matrix and choose the three PBC axes.
3. Select **Set Unit Cell**. This defines the ASE cell without scaling or
   moving any atom.
4. Open **+ Add atoms** and use **Single**, **Batch**, or **Build with ASE**.
5. Inspect labels, positions, cell, and PBC before saving.

A finite nonperiodic model can be built without a cell. Batch placement then
requires at least one finite **Allow** region because a Reject-only or unbounded
domain has no finite sampling volume.

## Add one atom

Open **+ Add atoms > Single** in Edit:

1. Choose the chemical **Type**.
2. Enter a visual **Label**.
3. Enter Cartesian **Position / Å**, or initialize it from **View Center** or
   **Selection**.
4. Select **Add** and verify the new index and element.

Typing a valid element symbol as the label also selects that type in the GUI,
but a later explicit Type choice is authoritative. Automation should always
send the element and label separately rather than infer a chemical element
from an arbitrary label.

## Build a periodic bulk crystal with ASE

Use **+ Add atoms > Build with ASE**. The panel executes the installed
`ase.build.bulk` rather than a copied structure table.

1. Enter a formula.
2. Choose **Automatic from ASE** or an explicit prototype.
3. Choose a compatible **Native / primitive**, **Orthorhombic**, or **Cubic**
   cell form.
4. Supply the enabled lattice parameters, angle, `c/a`, internal `u`, or
   fractional `N x 3` basis as requested.
5. Select **Validate**. Review the exact atom count, lengths, angles, and any
   structured missing-field message.
6. Select **Build Structure**.

Automatic reference data is available only where the installed ASE version
provides it. A custom compound such as CuO needs an explicit compatible
prototype and lattice parameter. `c` and `c/a` are mutually exclusive.

Building creates one fully periodic frame and clears the previous trajectory.
A nonempty document is replaced only after confirmation, and the whole change
is one Undo entry.

## Batch insertion workspace

For a complete feature walkthrough, including distribution choice, mixing,
repulsion equations, and a runnable Python example, see
[Atomic and molecular distributions](atomic-distributions.md).

Open **+ Add atoms > Batch**. Choose **Atoms** or **Molecules**, add one or more
composition rows, then define placement and domain settings before selecting
**Place atoms** or **Place molecules**.

The first placement starts one reversible staging session. Later placement
calls append to the same session after any active placement relaxation has
stopped. The structure that existed before the first placement remains the
immutable host; every inserted batch remains staged and mobile until
**Finish**. **Cancel** restores the exact pre-session structure and history.

:::{warning}
For a trajectory, right-click the source frame’s dot on the timeline and
choose **Copy frame … to new tab**. Add atoms to the copy to preserve atom count
and order in the source. If both Source frames and Relaxation appear, first
choose **Exit Relaxation Mode** and decide whether to keep or restore the
structure. Changing the playback menu alone leaves the calculation open.
:::

### Placement distributions

| Mode | Meaning |
| --- | --- |
| **Random** | Volume-uniform sampling in an orthogonal or triclinic cell; a seed makes it reproducible |
| **Homogeneous** | Low-discrepancy candidates with maximin spacing; Cartesian Å distance is the default, fractional spacing is optional |
| **Regular grid** | One global Cartesian lattice clipped to the exact allowed domain |

**Account for periodic boundaries** uses the complete triclinic minimum image
for spacing. Random sampling remains volume-uniform under either coordinate
basis. Homogeneous refinement is bounded for large batches. An explicitly
entered regular-grid spacing is never silently reduced: if too few accessible
sites exist, placement fails and reports the available count.

### Allow and Reject regions

Choose **Bounds** before creating the first region. With a finite 3D cell,
**Cell fractions** follows the three lattice vectors, including the tilt of
each face. A range of 0 to 1 covers one edge. For example, use 0 to 1 for
both a and b and 0.7 to 0.9 for c to select a layer parallel to the ab plane.
Choose **Cartesian (Å)** for a box aligned with the lab axes. Use the same
basis for all regions. Remove the regions to switch basis.

**+ Allow** defines where insertion can occur. With no Allow region the
entire cell is available. **+ Reject** cuts a hole through any overlapping
Allow regions. Overlapping volumes count once. For fraction bounds, physical
volume is the allowed fraction multiplied by the absolute cell determinant.

With **Wrap regions and use periodic repulsion** on, a fractional interval
from 0.85 to 1.15 appears as 0.85–1 and 0–0.15 on a periodic axis. An interval
at least a full period wide covers that axis once. Nonperiodic faces clip
the region. With wrapping off, every face clips it. The viewport shows the
parts inside the primary cell.

Click a row or edge to select a region. Shift-click to select several.
After typing, press **Esc** to return focus to the viewport. **G** moves the
selection in Cartesian space. **S** scales about its shared center. For
fractional regions, **S** followed by **X**, **Y** or **Z** scales the a, b or c
interval respectively. Use **Enter** to apply or **Esc** to cancel.

Regions control initial sampling. **Enforce Allow and Reject regions during
relaxation** is off by default. Enable it only when staged atoms must remain in
the Boolean domain during repulsive placement; rigid molecules are tested by
their native ASE template origin.

### Molecules and density

**Batch > Molecules** reads the installed ASE G2 molecule catalog. It supports:

- several molecule species in one placement;
- integer **Count** mode;
- target **Density** in `g/cm³`;
- Haar-uniform random orientation; and
- **Preserve molecular geometry during placement**, enabled by default.

Molecules are placed and rotated around the native ASE template origin; v_ase
does not silently recenter them. In density mode, each row count is an integer
composition ratio. v_ase reduces the ratio, uses the exact accessible volume
and ASE molar masses, then chooses the nearest complete composition
multiplier. It reports target and realized density rather than creating
fractional molecules or rounding species independently.

With rigid geometry enabled, internal pair repulsion is excluded and forces
are projected onto rigid translation and rotation. Move or rotate complete
molecules; a partial transform that changes an internal distance is rejected.

### Relax, append, finish, or cancel

Place the atoms once. Expand **Calculator & contact distances** in the same
panel. **Apply** sets the chosen distance for all label pairs. Adjust individual
pairs as needed. The contact distances determine the onset of repulsion and
are independent of visible bonds. Set a step limit and start relaxation.
Inspect the frames for close contacts even if the run reaches that limit.

The placement slider previews earlier positions. **Finish** uses the latest
placement. To keep an earlier frame instead, first clear the relaxation
trajectory and retain the displayed frame. **Cancel** discards all batches.

**Temporarily fix existing atoms** is enabled by default. It freezes the
immutable host only inside the staging optimizer and adds a temporary visual
overlay; it does not modify committed ASE constraints or saved atom
appearance.

When placement relaxation stops, you can do any of the following.

- edit regions and append another batch;
- select **Select added** to restore selection of all accumulated content;
- choose **Finish** to commit all inserted atoms while restoring every host
  coordinate, constraint, array, and calculator state; or
- choose **Cancel** to restore the complete pre-session baseline.

See [Constraints and relaxation](constraints-relaxation.md) for the calculator
and optimizer contract.

![Batch insertion and relaxation](assets/readme_add_atoms.png)

## Cell operations: choose the correct one

| Goal | GUI/API state | Changes ASE data? |
| --- | --- | --- |
| Show repeated images | **Replicate cell** / `display.supercell` | No |
| Visually offset atoms and overlays | translation controls / `display.translation` | No |
| Put selected COM at scene origin | **Selection COM to Origin** | No |
| Move every atom but keep cell | **Apply Translation** / `translate-all` | Yes |
| Wrap into the cell | **Wrap Atoms Into Cell** / `wrap` | Yes for the affected frame(s) |
| Make diagonal repeats the real cell | **Set Supercell as Cell** / `set-supercell` | Yes |
| Apply a general integer cell transform | **Cell Transform** / `make-supercell` | Yes |
| Replace the cell without moving atoms | **Set Unit Cell** / `set-unit-cell` | Cell/PBC only |

In View, wrap affects the active displayed frame. In Edit, trajectory-wide
physical cell and translation operations operate on editable frames and are
recorded as one user action. General non-diagonal cell transforms are rejected
while volumetric grids are loaded because preserving those samples would
require an explicit interpolation choice.

## Undo, redo, and reset

`Ctrl+Z` and `Ctrl+Shift+Z` traverse committed structure and visual-setting
actions. Camera navigation is excluded. One confirmed transform, panel Apply,
placement batch, or relaxation start is one history entry; intermediate
pointer or optimizer frames are not separate Undo steps.

During Add Atoms, Undo/Redo can traverse individual placement batches while
**Cancel** still restores the baseline from before the first batch.

- **RESET COORDS** restores original physical coordinates and cell-related
  source state while preserving visual translation and display replication.
- **RESET** restores structure and visual settings together after confirmation.

## Semantic equivalents

An external agent should first call `describe`, select exact zero-based base
indices, and include the current collaboration revision:

```bash
v_ase api "$COMMAND_URL" apply --params '{
  "expectedRevision": 7,
  "mode": "edit",
  "selection": {"clear": true, "indices": [3, 4, 5]},
  "operation": {
    "name": "rotate-selection",
    "axis": [0, 0, 1],
    "angleDeg": 30,
    "pivot": "selection",
    "applyConstraints": true
  }
}'
```

For atom creation, provide independent physical and visual identities:

```json
{
  "mode": "edit",
  "operation": {
    "name": "add-atom",
    "element": "O",
    "label": "O_bridge",
    "position": [2.1, 3.4, 7.8]
  }
}
```

The live schema is authoritative for the complete operation parameter map.
After every topology edit, call `describe` again before reusing indices.

Save a `.vase` project to retain the complete scene. Finish or cancel any
staged insertion before exporting a structure for simulation.
