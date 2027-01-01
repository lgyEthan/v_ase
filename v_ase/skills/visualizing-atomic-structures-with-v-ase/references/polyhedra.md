# Coordination polyhedra

## Contents

- [Automatic coordination](#automatic-coordination)
- [Custom rules](#custom-rules)
- [Appearance](#appearance)
- [Verify geometry and rendering](#verify-geometry-and-rendering)

## Automatic coordination

Inspect the rule breakdown for the distances and observed ligand count when
automatic coordination finds no hull. A Cu site with two O neighbors falls
below the four-neighbor automatic minimum.

The **Overlays → Polyhedra** row is available whenever the editor contains
atoms. Its eye controls visibility, and its label opens the rules inspector.

Use `configure-polyhedra` / `vase_configure_polyhedra` in View or Edit. This is
presentation and geometric analysis: do not enable a calculator or edit atoms.
Supply center and ligand selectors by elements, visual labels or known atom
indices. Fields within a selector intersect; values in one list are alternatives.
An empty selector object means all atoms; an empty values list selects none.
Do not infer a step, oxidation state, coordination shell or active site for the
user. Ask for or use supplied labels/indices and a scientifically intended cutoff.

For user-requested automatic initial coordination, `automatic=true` replaces
rules with one editable mixed-ligand rule per center element. Ligands are present O/N/F/S/Cl/Se/Br/I;
centers are other elements except H, noble gases and X. Each cutoff is 1.25
times the sum of ASE covalent radii, includes allowed periodic images, and
initially accepts 4–32 nonplanar neighbors. No ideal shape is fitted. This is
a starting estimate, not a chemical assignment; custom rules handle other
ligands and specific shells. The GUI's circled ! explains this; each rule shows
its cutoff, hull count and coordination numbers. First enabling with no rules
runs discovery. Saved nonempty rules are not automatically replaced.

`bonded_only=false` is the default. True adds a filter from current automatic,
pairwise or manual bond definitions, independently of `show_bonds`. Each image
is tested separately. Automatic/pairwise rules retain every qualifying image;
manual pairs use their direct/minimum-image connections. `show_center_bonds`
only draws connectors. Bond-definition changes invalidate filtered geometry;
projects, images, offline HTML and meshes use the same filter. Diagnostics report
measured counts and `bonded-neighbors-outside-range` after filtering omissions.

The regression vermiculite CIF expands to Mg12Si16O48 from four supplied
operations. Si→O 2.0 Å and Mg→O 2.5 Å produce 16 tetrahedra and 12 octahedra;
automatic rules also give 28 hulls and 136 incidences. Hydroxyl oxygen labels
do not supply hydrogen coordinates; never invent them.

## Custom rules

`rules` replaces the full rule list. Omit it when only toggling the feature.
Each rule has a unique `id` and `centers`. The default `method="distance"` needs
`max_distance` in Å. `method="covalent"` uses `radius_scale` (default 1.25)
and pair-specific radii. Pool O and N before counting a TiO4N2 site.
`method="crystalnn"` uses neutral atoms, never inferred ionic charges.
`method="voronoi"` takes `voronoi_tolerance` between 0 and 1 relative to
the largest solid angle. Both methods partition all sites before filtering.
Treat an open or unresolved cell as missing data. Use `method="exact"`
with `explicit` groups to fix vertex identities. For an existing rule,
replace its method when changing how neighbors are determined.
Read the polyhedra scene section for warnings, actual CN, hull vertices,
area, volume, distortion, sharing counts and the applicable reference shape.
A null quadratic elongation or bond-angle variance is undefined. The GUI's
**Site analysis** CSV contains a row for each center and rule, including omissions.
 Optional ligands,
minimum distance, periodicity and minimum/maximum coordination select its sites.
The hull uses all qualifying images, including several images of one basis atom;
never reduce the vertices to unique base atom indices. `explicit` groups instead
specify a center and exact vertex index/cell_offset records; those override the
distance search, but must obey the ligand selector and allowed PBC directions.

Example: `centers={"elements":["Ti"]}`, `ligands={"elements":["O"]}`,
`max_distance=2.2` produces TiO6 hulls for the provided cubic SrTiO3 fixture.
This cutoff is an example, not an automatic universal Ti–O bond rule.

## Appearance

For a color-only request, use `style-polyhedra` / `vase_style_polyhedra` with
`rule_ids`, `color` and/or `opacity`. It preserves all selectors and other rules;
do not retrieve and resend the complete rule list. Omitted style fields survive.

Face `color` is a hexadecimal string or null to inherit the resolved center
color. `opacity` is 0–1. `show_faces`, `show_edges`, `edge_color`, `edge_radius`
(Å) are independent. Color/opacity edits preserve scientific geometry and use
cached results. `atom_mode` is `all`, `coordination` (centers + ligands), `centers`, `ligands`,
or `none`. Original atom visibility settings remain stored. Use `coordination`
for a complete octahedron without unrelated atoms. `complete_ligands=true`
(default) adds the required image spheres outside displayed cells; these are
unique base-index/cell-offset sites, not new physical atoms. Keep it enabled for
complete periodic cages. `show_center_bonds=true` adds optional center–ligand
connectors independently of ordinary bonds, using bond color/width styles.
They remain visible with `atom_mode=none` if explicitly enabled. In 2D connectors
are unlit; 3D material settings remain stored. `respect_visibility` follows hidden-center labels/references.

## Verify geometry and rendering

Read `vase_scene_snapshot(sections=["polyhedra"], limit=4)` after the update.
It reports resolved appearance, base/image identities, world and screen positions,
faces, true edges, areas and volumes. Page using `polyhedron_offset` and the same
scene fingerprint. Each page returns at most 512 vertices, keeping whole hulls
together; do not request every vertex for a color-only change.
Include `atoms` and `bonds` only when checking displayed sites/connectors. Their
`source` values `polyhedra-ligand-image` and `polyhedra-coordination-connector`
distinguish them from regular displayed atoms/bonds. Summary includes supplemental
site/connector counts, readiness and transparency ordering. Physical atom count
never includes the supplemental images. Click, rectangle and native selection retain image offsets in View mode;
Edit maps image selections to editable base atoms. Native `vase_set_selection`
accepts the returned `index` and `cell_offset` directly; no internal `kind` is
required. A zero offset selects the base atom.

Verify a complete cage's ligand count and styles semantically, then inspect the
final image in the requested 2D/3D style. Flat 2D is a shading style, not a planar
hull or a request to modify coordinates. Transparent polyhedron faces are split
and depth ordered across rules for the active projection/camera. Faces that
are flat only within the hull tolerance count as flat. Beyond 120,000 pieces whole faces
are ordered by distance instead; the picture never refuses an edit. Independent
translucent objects such as an annotation plane intersecting these faces still
use object ordering; do not promise universal order-independent transparency.
For exact face/atom depth, keep atom and connector opacity at 1. Render only after pending geometry
settles; image/video capture waits for each source or interpolated frame's hulls.
For a movie, inspect decoded source and midpoint frames, not only export success.

Planar neighbors may form a polygon with zero volume. Collinear/degenerate
neighborhoods and coordination filters are reported, not turned into artificial
solids. Coplanar triangulation diagonals are not visible edges. Duplicate vertex
positions are collapsed for geometry and reported; this is not an occupancy model.
Inspect both neighbor count and hull vertex count when inner sites are present.
The center need not lie inside a hull; read `center_inside`/`centerInside`.

No atom or cell is changed, and no energy/bond inference follows from the hull.
A convex hull cannot represent a concave cavity. The numeric rank tolerance and
bounded resource limits are part of the response/error contract. Reduce centers,
cutoff or display repetitions after a resource error; never silently omit sites.

Check near-planar faces against the 0.5 degree normal and 0.005 relative
plane residual tolerances. The reference scale is the maximum distance from
the ligand centroid. Retain warnings and undefined reference metrics.

Sharing uses closed polygon boundaries. Interior sites of merged faces
contribute to coordination only. Check the ratio of noise to cell size.
