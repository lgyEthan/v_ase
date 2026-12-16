# Insertion regions

To keep new atoms above a slab or out of a pore, open **+ Add atoms → Batch** in
**Edit** mode. An atom can land in any **Allow** box, unless a **Reject** box covers
the same point. The example below uses Cu(111).

Download {download}`Cu(111) host <assets/examples/cu111_oxygen_add_atoms.extxyz>` for the example below.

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

A new **+ Allow** region starts with blank limits shown as **None**.
Leave both limits blank to use a whole axis. A blank minimum starts at the
lower cell face and a blank maximum ends at the upper face. Set just c min
to 0.7 to keep the upper 30% of a cell while retaining the full a and b edges.
Without a finite cell, batch placement needs a bounded Cartesian Allow box.
You can still place a single atom at explicit coordinates.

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

In the tutorial, start with **Batch → Molecules**, select H₂O and set the
count to 20. Scroll down the right panel to **Place molecules**. Some may
land inside the slab because the full cell includes Cu layers. Cancel the
trial. In the four-layer Cu(111) example, place an Allow layer above the
surface and cut out a central Reject region. Start with 100 O atoms, adjust
the contact distance, and try up to 150 Repulsion steps. Choose the thread
count that suits your computer. Use the [relaxation timeline](trajectories.md#read-the-timeline)
to inspect the movement before keeping the result.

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
panel. **Apply** sets the chosen distance for all label pairs.
In the oxygen placement tutorial you can use any positive distance the control accepts.
Try **3 Å** to make the repulsion easy to see in this practice structure. Adjust individual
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

See [Constraints and relaxation](constraints.md) for the calculator
and optimizer contract.

![Batch insertion and relaxation](assets/readme_add_atoms.png)

## Insert oxygen into a Cu(111) slab

```bash
v_ase gui cu111_oxygen_add_atoms.extxyz --interactive
```

The fixture is a five-layer, 210-atom Cu(111) slab. Choose **Cartesian (Å)**
before adding the Allow region. Enter these bounds.

| x min / max | y min / max | z min / max |
| --- | --- | --- |
| 1.7893337098 / 16.1040033881 | 1.0625886504 / 12.2197694798 | 8.0435605 / 14.3049245 |

The {download}`exact settings <assets/examples/oxygen-insertion.json>` record
unrounded bounds and seed. A reproducible staging workflow is:

1. Open **+ Add atoms > Batch > Atoms**.
2. Add 18 atoms with TYPE `O`, LABEL `O_subsurface`, and seed `2021`.
3. Create an Allow region spanning the three bulk-like interior layers.
4. Leave host freezing enabled so all pre-existing Cu coordinates, arrays,
   labels, constraints, and calculator state remain unchanged.
5. Place, inspect contacts, open the shared Relaxation controls, and run the
   staged repulsive optimizer: onset **2.40 Å**, strength **3.0 eV/Å²**,
   force tolerance **0.010 eV/Å**, and **220 steps**.
6. Add another batch and relax again without pressing **Finish** when an
   accumulated staging session is intended.
7. Finish only after verifying atom count and host invariance; Cancel must
   restore the exact baseline.

The region is intersected with the half-open primary periodic cell, and
periodic images use the full triclinic lattice. Region bounds define initial
sampling unless confinement is explicitly enabled.

![Batch atom insertion in a bounded region](assets/readme_add_atoms.png)

```{vase-animation} assets/readme_add_atoms_allowed.gif
:alt: Oxygen placement in an allowed interior region, followed by staged repulsion.
:fallback: assets/readme_add_atoms.png

Oxygen placement in an allowed interior region, followed by staged repulsion.
```

[Equations and parameter choices](methods.md) · [계산식과 매개변수](methods-ko.md)
