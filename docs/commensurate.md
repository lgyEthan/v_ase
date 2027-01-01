# Commensurate cells and layer matching

Find a common periodic cell for a selected layer or a separate host/guest
structure. Open **Build → Match cells**.
This is a bounded geometric search. Supply layer indices or select the intended
layer; v_ase does not decide which atoms belong to a physical interface.

When you add a [structure overlay](data-input.md#compare-structures-in-one-frame),
**Build → Match cells** uses the current structure as the host. With several
overlays, choose a **Guest** by name before enabling **Commensurate atoms**.

The search starts from **Displayed supercells**. Choose **Original unit cells**
to ignore display repeats without changing either structure. The matching
workspace places the in-plane origins together. Your scene offsets stay in
the comparison view.

**Rank by** puts minimum strain, atom count or physical area first. Pick an
entry in **Matches** to compare two cells at the same angle. A star marks a
Pareto optimum for atom count and the strain measure you chose. A lower
strain can cost more atoms. **Maximum strain / %** always limits the largest
absolute principal strain on either side.

**Original lattices** shows the mismatch before strain. **Matched structure**
shows what you will apply. Open **Strains and transformations** to see the
signed strains, deformation matrices and integer matrices relative to the
original cells. For **Both · midpoint**, the two aligned boundaries meet
halfway. Use **Guest** to keep the host lattice fixed.

**Interlayer gap** is the difference between the lowest guest z and the
highest host z after the in-plane transformations. **Final cell** lets you
keep the host height, set a height or add a total vacuum thickness to the
stack. The z coordinates stay in place. The host PBC flags carry over.
The nearest host–guest pair includes periodic images. A contact below 1 Å
raises a warning. Coincident atoms within 0.00001 Å block Apply, as does a
stack thicker than its periodic height. Check vacuum convergence separately
for your calculation.

Applying the common cell combines only the chosen guest and the host. Other
overlays stay in the scene. Undo restores the two separate structures.

For a reproducible rotation use `angle_deg` from the JSON or CSV together
with the integer matrices, original lattice and signed axis. The displayed
angle is rounded. Candidate grouping and ranking use tolerances to keep
equivalent matches stable. Neither the number of digits nor a small
reconstruction residual establishes physical accuracy.

## Choose the matching problem

| Input | Use |
| --- | --- |
| A selected layer in the current structure | Same-lattice rotation about global Z |
| A separate guest file | Load or Replace Guest Structure |

## Graphene on two tungsten dichalcogenides

In both examples, graphene sits above a six-atom 2H slab. The orange lines
follow graphene. Compare them with the dark host grid. The first pair runs
parallel. In the second, the lines meet at 30°.

Download {download}`graphene-guest.extxyz <assets/examples/graphene-guest.extxyz>`
once. Each host has two X–W–X layers. The examples use the lattice constants
and fractional sites in [Xian-Lei Sheng’s slides, pages 8–13](https://wiki.physics.udel.edu/wiki_qttg/images/f/f8/Cellmatch.pdf).
The input cells have 15 Å added along z and periodicity in the plane only.
The 3 Å gap is a starting geometry for inspection.

### WSe₂ with a 4 × 4 graphene sheet

1. Open {download}`WSe2-host.extxyz <assets/examples/WSe2-host.extxyz>` and
   choose **Edit structure → Build → Match cells**. Enable **Commensurate atoms**.
2. Choose **Load or Replace Guest Structure** and open the graphene file.
   Keep **Guest** as the strain target. Set **Maximum area ratio** to 16
   and **Maximum strain / %** to 1.5.
3. Choose **0° · 86 atoms**. Select **Matched structure**, then **Fit Preview in View**.
   The edges of three WSe₂ repeats span 9.858 Å. Four repeats of graphene
   span 9.840 Å before matching. The sheet stretches by 0.182927%.

![Parallel graphene and WSe₂ grids at zero degrees, with the 86-atom match selected](assets/WSe2-match.png)

4. Choose **Set Suggested Cell as Structure**. Orbit to a side view.
   The 32 carbon atoms form a flat sheet above 54 slab atoms.
   The nearest pair is 3.037 Å apart because the closest atoms have a small
   lateral offset. Compare with the {download}`86-atom result <assets/examples/WSe2-graphene.extxyz>`.

![Side view of graphene above two Se–W–Se layers](assets/WSe2-side.png)

WSe₂ input (a = 3.286 Å, c = 12.983 Å) from Wong-Ng et al., [*Powder Diffr.* **2**, 257 (1987)](https://doi.org/10.1017/S0885715600012926).
The CellMatch score is 0.00086311 as a fraction, consistent with slide 9.

### WS₂ with graphene rotated through 30°

1. Open {download}`WS2-host.extxyz <assets/examples/WS2-host.extxyz>` in
   a new tab. Load the same graphene file in **Match cells**.
2. Set **Maximum area ratio** to 27. Keep the 1.5% limit and **Guest**.
   Select **30° · 150 atoms** in **Matches**. A smaller strain at another
   angle may put that row higher in the list.
3. Switch between **Original lattices** and **Matched structure**. The
   4 × 4 WS₂ cell has 12.620 Å edges. The 3√3 × 3√3 graphene cell has
   12.783 Å edges before matching. Its signed strain is −1.271539%.

![The graphene grid crosses the WS₂ grid at 30 degrees in the 150-atom match](assets/WS2-match.png)

4. Apply the matched cell. Check for 96 atoms in the slab and 54 in
   graphene. The lowest carbon atom sits 3 Å above the top sulfur plane.
   Compare with the {download}`150-atom result <assets/examples/WS2-graphene.extxyz>`.

![The 54 carbon atoms above two S–W–S layers after applying the common cell](assets/WS2-side.png)

Slide 13 proposes this cell and explicitly says it was absent from that
CellMatch run. The v_ase search finds it independently. The input uses
a = 3.155 Å and c = 12.350 Å from Golubnichaya and Kalikhman,
*Inorg. Mater.* **10**, 1018 (1974), [tabulated on slide 11](https://wiki.physics.udel.edu/wiki_qttg/images/f/f8/Cellmatch.pdf#page=11).
With the alternative a = 3.161 Å and c = 12.358 Å from Mentzen and Sienko,
[*Inorg. Chem.* **15**, 2198 (1976)](https://doi.org/10.1021/ic50163a040), the same construction gives −1.083783%. The lattice constant
matters even when the atom count and angle stay the same.

## Example: graphene host and MoS2 guest

Download {download}`graphene_host.extxyz <assets/examples/graphene_host.extxyz>` and {download}`mos2_guest.extxyz <assets/examples/mos2_guest.extxyz>`.

1. Open the graphene host. Turn on **Commensurate atoms**.
2. Use **Load or Replace Guest Structure** to load MoS2. Set the interlayer gap
   to 3 Å; this is guest minimum z minus host maximum z.
3. Set maximum strain to 2.5%, maximum area ratio to 16 and strain target to **Guest**.
   Choose the 19.106605° match in **Matches**.
4. Look for the common cell with host/guest area ratios **7/2**, edges
   **6.50855 Å**, and an internal angle of **60°**.
5. Inspect the strain and preview, then use **Set Suggested Cell as Structure** if you want a physical common cell. Check the resulting atom count,
   PBC and cell before export.

```{figure} assets/readme_commensurate_host_guest_match.png
:alt: Graphene/MoS2 common cell with host/guest area ratios 7/2.

Graphene/MoS2 common cell with host/guest area ratios 7/2.
```

```{vase-animation} assets/readme_commensurate_host_guest.gif
:alt: Host and guest cell-search animation
:fallback: assets/readme_commensurate_host_guest.png


```

Use the measured strain to compare geometric matches. Interface energy and
stability require a separate physical calculation.
See [Matching methods and reference values](commensurate_validation.md) for the search limits and strain definitions.


## Commensurate same-lattice rotation

The commensurate workspace searches bounded integer cell-boundary matches. It
can guide a rotation, preview a common cell, and materialize the selected
candidate. Search limits include integer index/area bounds and strain tolerance;
results are deterministic for the same inputs.

The guide is disabled by default. When enabled, it searches and displays
candidate angles, matrices, area ratios, cell geometry, and residual strain.
Magnetic snapping is a separate opt-in behavior.

This is a lattice matching operation, not an electronic-energy or adsorption
site search. Candidate strain values describe the selected cell mapping and
target convention.

## Separate host and guest lattices

Host/guest mode loads a second structure and searches a common two-dimensional
cell. Both periodic planes must align with global XY to numerical tolerance;
tilted cells are rejected rather than flattened by projection. A candidate
contains separate host and guest integer matrices, relative rotation, area
ratio, residual strain, and preview geometry.

Before applying:

1. Confirm the periodic plane and global axis convention.
2. Inspect both cell matrices and atom counts.
3. Choose the intended strain target rather than assuming one component is
   rigid.
4. Inspect boundary atoms/constraints in the preview.
5. Materialize only after the common-cell result is acceptable.

### Run a bounded match

Open the host in Edit, then **Build → Match cells**. Enable the
commensurate workspace and load the guest. Start with area ratio 16 and maximum
strain 1%. Choose which side receives strain and inspect the preview.
If no candidate passes, increase the area ceiling or reconsider the physically
acceptable strain. The maximum interactive area ratio is 128.

Choose a candidate angle, inspect atom count and integer matrices, then check the atoms
in **Matched structure**. Interlayer gap is `guest min(z) − host
max(z)` in Å; it is a placement parameter, not a relaxed separation. Applying
the common cell creates actual ASE atoms and can be undone.

The camera stays where you put it when a preview appears. Use **Fit Preview in
View** to frame the displayed grid and atoms. The
semantic equivalent is `camera: {fit: "commensurate"}`. The surrounding halo
adapts to the preview window and is not always one primitive cell. For a
same-lattice twist, select only the guest layer and leave host atoms unselected.

**Save graph data as CSV** above the plot writes the full plotted reference series, which can exceed the
current area ceiling. The `within_area_limit` column is 1 for candidates inside
that ceiling and 0 for larger reference cells. A plotted reference is not
automatically an admissible materialization candidate.

### Compare strain measures

**Max principal** limits the largest absolute change in principal stretch.
**Mean absolute** describes the in-plane xx, yy and xy strain components.
**CellMatch** reproduces the strain scale of the published sample cells.
See [the definitions and the Ir(332) benchmark](commensurate_validation.md)
to compare all three at a fixed angle. The editor keeps several cells at
one angle when size and strain compete. The CSV includes both original-cell
matrices, physical area, signed strains and Pareto status.

The detailed mathematics, notation, and reference series are in
[Cell-aware rotation and commensurate angle guide](unit_cell_aware_rotate.md).
Numerical fixtures and search bounds are documented in
[Matching methods and reference values](commensurate_validation.md).

![Host and guest commensurate-cell workflow](assets/readme_commensurate_host_guest.png)

[Equations and parameter choices](methods.md)
