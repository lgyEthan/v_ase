# Structures


During a human rotation or scaling preview, change **Pivot** in the
inspector or in the viewport controls while the inspector is collapsed.
The active axis and typed value carry over to the new pivot.

## Contents

- [Compare structures](#compare-structures)
- [Load and identify](#load-and-identify)
- [Physical editing](#physical-editing)
- [Bulk structures](#bulk-structures)
- [Human move and rotation controls](#human-move-and-rotation-controls)

## Compare structures

In the GUI, Overlays → Add as Overlay places a saved .vase or embedded HTML
project on the host's current frame, including nested structure overlays.
Host atom indices, edits, repeats and structure exports stay separate. The host
controls lighting and camera. The GUI also accepts single CIF, XYZ, TRAJ
and VASP structures. Right-click the guest Unit cell row to preview repeats.
In Edit structure, Set Supercell as Cell materializes just that guest.
Build → Match cells defaults to the overlay and uses both displayed repeat
counts. Original unit cells ignores these repeats. Rank by strain, atoms or
area and use the exact matrix pair in Matches, since several candidates can
share an angle. A star indicates the atom-count/strain Pareto frontier.
Select Matched structure to check actual coordinates. Set a height or total
vacuum to resolve a periodic collision. The host PBC is retained.
Choose one guest when several are present. Placement offsets do not
enter matching. Applying a common cell consumes that guest and changes atom
identities. Reinspect the document afterwards.

## Load and identify

Discover `files`, `load-structure` and `append-structure` with bounded tool search.
Use returned paths below the GUI launch directory. Load replaces the document;
use a new workspace tab or explicit replacement intent. Append adds frames/fields
and does not import an appended project's appearance. Project files restore the
human-editable scene and clear the previous document's commensurate preview;
prior preview visibility must not hide the restored atoms or bonds.
Labels such as O_1 remain distinct from chemical symbols.
CIF auto detection and the explicit `cif` reader preserve cell/PBC and symmetry
expansion. An unknown expanded H-M name with an explicit symmetry table uses
that table without a database-name guess; missing operations still report an
error. Original labels remain in `cif_site_label`. O-H1 is an oxygen site label,
not a hydrogen coordinate or evidence that hydrogen atoms should be added.
`load-settings` restores a visual preset without replacing coordinates. A
snapshot from the same document with the same scientific identity can restore
index-specific appearance and field layers. For an older snapshot without
origin metadata, use `sameDocument: true` only if its structure and atom order
are known to match. Otherwise the portable settings apply.

Read focused structure state for counts, identities, cell, PBC and constraints.
Include positions/properties only when the requested edit needs them. A frame or
topology change invalidates cached indices; inspect the current identities again.

To inspect lattice lengths and angles in the GUI, open **Analyze → Measure**
or click the ruler. **Lattice parameters** reads the physical cell of the
displayed frame with no selection required. Lengths use the reported structure
units. Angles α(b,c), β(c,a), γ(a,b) use degrees and are undefined when a needed
vector is missing or zero. Find tools indexes `lattice parameters` and `cell lengths`.

## Physical editing

Dedicated tools cover atom insertion/deletion, identity changes, duplication,
translation, rotation, scaling, wrapping, unit-cell edits and ASE bulk builders.
Use `duplicate-selection` to copy selected physical atoms. Topology edits
clear the previous calculator results. Recompute energy, forces or stress
for the changed geometry.
Use Edit mode for physical work. Never enter Edit merely to change a figure:
mode transitions can attach the configured calculator. Preserve constraints
unless the user asks to alter them. Surface placement and chemical equilibrium
are separate objectives.

A physical supercell materializes atoms and transforms applicable scientific
metadata. Display repetitions change only the figure; use them for a repeated
visual motif. Inspect cell/PBC and transformations before materialization.
Hookean pairs retain their primitive-cell minimum image. A matrix that mixes
fixed and free FixScaled directions, or a constraint without supported
supercell mapping, causes the operation to return an error before committing.
ASE/backend coordinates after the edit are authoritative; do not infer positions
from the rendered spheres. Use operation schemas for supported constraint and
metadata transformations rather than assuming every arbitrary tensor is handled.

`to-new-cell` aligns each editable frame's **a** along +X and **b** in XY,
with positive Y. It wraps atom coordinates along periodic directions, reflects
left-handed cells to place **c** on +Z, and retains a missing, nonperiodic **c**.
One Undo restores the pre-alignment trajectory. Omit `decimals` to round cell
entries to 13 decimal places. Use `decimals: null` for full precision. Use
**Align a with +X and ab with XY** in **Style → Cell** or **Build → Cell matrix**.
Loaded fields, active relaxation, and unsupported constraints can block the
operation. Check alignment in the returned structure state.

Rigid translation retains constraints but bypasses their per-atom projection,
including when the compatibility `applyConstraints` field is true. Use
`move-selection` when motion must obey FixAtoms, FixedLine or FixedPlane.

## Bulk structures

Use `vase_bulk_catalog` and `vase_bulk_preview`, choose a supported ASE crystal convention and
inspect the proposed cell/count before replacing an existing structure. Primitive,
orthorhombic and cubic cells can differ. Calculator/labels/constraints need an
explicit scientific decision after a topology-changing build.

## Human move and rotation controls

In Edit, `G` then `X`/`Y`/`Z` and a number requests an axis displacement in Å.
`R` uses degrees about the chosen pivot; `S` scales coordinate spacing. These
axes are global Cartesian directions, not lattice rows. ASE constraints can
project the request; verify committed positions. A FixedLine can project a
Cartesian request onto an oblique line. Pointer increments do not quantize typed
numbers; commensurate magnetic snapping can affect rotation angles separately.
FixedLine guide length and thickness follow mapped atom radii immediately,
including interpolated frames; saving or reopening must not change their size.
Near-zero mapped radii also shrink the guide, preventing orphaned line marks.
Background structure reads and appearance rebuilds preserve the active preview;
older reads cannot overwrite a newer committed edit. Escape restores the
starting coordinates even if a rebuild occurred. Enter confirms the preview asynchronously; wait for the
committed backend state before verifying coordinates or starting another edit.

The GUI's **Selection centroid** (`selection` display setting) is the arithmetic
coordinate centroid, and **Center of mass** weights by ASE masses. For either
`rotate-selection` or `scale-selection`, use the default `pivot: "centroid"` for equal weights
or `pivot: "com"` for mass weighting. `active` uses the last
selected atom, `origin` uses [0,0,0], and `cell` uses the cell center.
The ferrocene fixture uses top-ring indices 1–10 and Fe #0 selected last. Rotation
about Fe leaves Fe unchanged but does not create an ASE fixed-atom constraint.

The user manual has independent Move, Rotate and Constraints pages, with exact
input downloads and sampled GIF stills. A sampled frame is not evidence of an
exact numerical endpoint; inspect the semantic coordinates for that check.


For cell matching report both integer matrices and the polar rotation of the row
map from guest to host. Strain tolerances use fractions. The component mean
uses a fixed Cartesian plane. Registry contact sums include periodic images
within twice the covalent-radius sum and have no energy units.

Check coordinates, origin and cell for nonfinite values if opening a file
fails. Check for extra XYZ records after blank lines. Use `chg` or
`vasp-chg` for renamed multi-frame CHG input. Preserve the current
document until the input is repaired. Flexible placement retains image
shifts through confinement and restart. Check close replica contacts.
For lattice matching use the exported `angle_deg` and integer matrices.
Cell scaling rejects general strain with vector magnetic moments. For
orthogonal maps treat them as axial vectors.
