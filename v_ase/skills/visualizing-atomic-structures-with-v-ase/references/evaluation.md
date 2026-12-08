# Evaluation

## Contents

1. Trigger Evaluation
2. Capability Audit
3. End-To-End Scenarios
4. Visual Assertions
5. Release Gate

## Trigger Evaluation

The description should trigger for these requests even when v_ase is not named:

1. `[trigger]` Render a publication-quality image of this POSCAR.
2. `[trigger]` Measure bond lengths and angles in an ASE structure.
3. `[trigger]` Edit selected atomic coordinates with FixedPlane enforced.
4. `[trigger]` Play an extxyz trajectory and export a MOV.
5. `[trigger]` Show a 2x2x1 periodic supercell and MIC bonds.
6. `[trigger]` Create a Blender scene from an atomistic model.
7. `[trigger]` Save this visual setup as a reusable atomistic project.
8. `[trigger]` Analyze trajectory displacement vectors.
9. `[trigger]` Find a clear camera angle for graphene on hBN.
10. `[trigger]` Let an AI inspect an atomic structure without screenshot OCR.
11. `[trigger]` Plot a signed charge-density-difference isosurface from three CHGCAR files.
12. `[trigger]` Calculate total and Cu-O partial RDF curves and export CSV.
13. `[trigger]` Twist this 2D layer to the nearest commensurate cell below 16x area.
14. `[trigger]` Match this hBN guest cell to a graphene host below one percent strain.
15. `[trigger]` Translate this selected layer rigidly in the periodic (1 0 0) plane and map its geometric score.
16. `[trigger]` Randomly add 20 Li and 10 H atoms to this triclinic cell and repel only the new atoms from short contacts.
17. `[trigger]` Build a cubic Cu crystal from ASE defaults, or rocksalt CuO with a specified lattice parameter.
18. `[trigger]` Reproduce this paper's periodic atomistic figure from the matching structure without editing its coordinates.

It should not trigger for these nearby but unrelated requests:

1. `[no-trigger]` Render a Blender character animation.
2. `[no-trigger]` Plot a generic CSV time series.
3. `[no-trigger]` Explain Hooke's law without an atomic structure.
4. `[no-trigger]` Edit a PNG logo in an image editor.
5. `[no-trigger]` Run a molecular dynamics simulation from scratch.
6. `[no-trigger]` Design a general-purpose website.
7. `[no-trigger]` Convert a CAD building model to OBJ.
8. `[no-trigger]` Install an unrelated Python visualization package.
9. `[no-trigger]` Summarize a materials-science paper.
10. `[no-trigger]` Configure a generic FastAPI server.

Review both lists whenever the skill description changes.

## Capability Audit

Before every release:

Verify the backend's exact runtime version and imported package path before
recording a release pass. A generic `v_ase` on PATH can target an older installed
package despite a newer working tree. Use the intended environment's absolute
executable and reject an audit whose reported version differs from the release.

For desktop work, `desktop-source.yml` verifies current source on main/candidate
pushes. Explicitly dispatch `desktop.yml` only after the matching scientific wheel
is published; that packaging workflow installs the published wheel.
The release verifier compares all bundled v_ase files with that wheel. After
Mac signing and stapling, run `desktop-signed-release.yml` against checksum-bound
candidate assets on dedicated Mac runners. Do not take focus or send OS input
on a researcher's personal computer to collect release GUI evidence.

1. start `v_ase gui EXAMPLE --cli`;
2. parse the first-line handshake and verify later stdout remains valid NDJSON;
3. open `human_url`, then call `capabilities` through
   `v_ase api "$COMMAND_URL"`;
4. compare every reported state field, apply key, operation, and export with
   the canonical Skill, its relevant focused references, the generated typed
   tool reference, and the live operation schemas; `semantic-api.md` describes
   the legacy HTTP surface and is not the complete native-tool index;
5. compare the JSON Schema at `schema_url`;
6. verify `events_url`, collaboration protocol, and `expectedRevision`;
7. fail if code has an undocumented capability or the skill documents a
   nonexistent capability.

Also validate the token-efficient path independently from the full audit:

- bare CLI `schema` returns the compact index and one
  `--operation-schema NAME` response contains no unrelated operation;
- bare CLI `describe` returns `summary`; every focused profile contains its
  documented fields and omits inactive all-zero pair tables or full per-index
  maps unless explicitly requested;
- CLI `apply` returns summary plus exact `mutation.changedPaths` by default;
- index-only `configure-bonds` changes manual edges without changing any
  label-pair cutoff, range, or style path;
- render state and result identify the same effective camera and its source;
- Base64 data never appears in ordinary CLI output written with `--save`.

Current operation coverage:

- load-structure, append-structure, load-settings, configure-calculator,
  set-playback, apply-scene, duplicate-selection, configure-polyhedra,
  style-polyhedra, select-volumetric-planes;
- wrap, translate-all, center-selection-at-origin, compose-view, set-unit-cell, build-bulk,
  set-supercell, make-supercell, to-new-cell;
- add-atom, scatter-atoms, scatter-molecules, update-add-atoms-region,
  scale-add-atoms-regions, relax-added-atoms, stop-added-atoms,
  finish-add-atoms, cancel-add-atoms, delete-selection, set-visual-label,
  style-atoms, configure-bonds, set-identity,
  set-constraints;
- move-selection, rotate-selection, scale-selection, rotate-to-commensurate,
  load-commensurate-guest, remove-commensurate-guest,
  calculate-commensurate, apply-commensurate-cell,
  dismiss-commensurate-cell, calculate-registry-map,
  start-registry-relaxation, set-registry-translation, run-registry-relaxation,
  stop-registry-relaxation, finish-registry-relaxation,
  cancel-registry-relaxation, undo, redo,
  reset-coordinates;
- start-relaxation, stop-relaxation, clear-relaxation-trajectory,
  exit-relaxation-mode,
  refresh-displacements;
- load-volumetric, show-volumetric, add-volumetric-plane,
  update-volumetric-planes, remove-volumetric-planes, combine-volumetric,
  remove-volumetric;
- calculate-rdf, set-atom-colorscale, set-atom-radius-mapping;
- set-interface-theme, set-personal-visual-default,
  restore-app-visual-defaults.

Current export coverage:

- image, video, poscar, pickle, blender, 3dm, obj, html, project, settings,
  rdf-csv, commensurate-csv, registry-csv.

## End-To-End Scenarios

Run all scenarios, not only static document checks:

1. **Launch and discovery**
   - install the built wheel in a clean environment;
   - verify `v_ase --version` and `from v_ase.visualize import view`;
   - launch `v_ase gui STRUCTURE --interactive --cli`, parse the handshake,
     and fetch skill/schema/state;
   - verify `command_transport` is `http-json-bridge`;
   - use a separate `v_ase api` process for ready/describe/apply/render/export
     without evaluating page-main-world JavaScript.
   - open a remote 15-frame XDATCAR in View mode and require one byte-offset index pass
     plus on-demand frame reads rather than a complete trajectory
     transfer; repeat with native ASE `.traj`, then verify an unsupported or
     unusual XDATCAR header falls back to the standard ASE reader;
   - submit an unknown extension and require a concise reader message such as
     `Could not guess file type` in the GUI, never an unexplained
     `Internal Server Error` or a Python traceback.
2. **Structure and camera**
   - describe a periodic structure;
   - align `+X`, `-Y`, and `+Z`;
   - orbit left/right/up/down and roll both directions;
   - verify camera changes do not enter undo history;
   - switch the complete scene to 2D and require flat unlit atoms, adaptive
     outlines, flat bonds/vectors/cell/regions, and an X on FixAtoms while
     preserving atom color and radius; switch back and require the prior 3D
     materials and lighting to return without reloading structure data;
   - capture a persistent Render Area, leave Lock camera to viewport off, orbit the work
     camera, and require the stored export camera to remain unchanged; select
     in the editing canvas and require picking to keep its viewport projection;
     the screen guide must give way to the oriented wire camera and output plane
     while unaligned; select that camera, use `G`, `R`, and uniform `S` in either
     mode, cancel a preview, and verify
     `describe().renderArea` and image/video/HTML exports share that camera;
   - play a trajectory while moving the Sun and Render Area and changing atom
     appearance; require uninterrupted playback and immediate visual updates.
3. **Selection and measurement**
   - enable stored force vectors through a scene patch, both alone and with a
     trajectory-frame change; require ready state and the requested frame's
     vectors before the transaction returns, without calculator evaluation;
   - select one through four ordered atoms;
   - with one atom, verify the bottom status strip shows its current label,
     displayed Cartesian XYZ, custom scalar/vector/string arrays, and stored
     calculator results such as forces; require no floating one-atom note or
     intrinsic element/mass/fractional-coordinate boilerplate;
   - verify the atom-properties API still returns complete ASE attributes and
     stored arrays/results, then verify direct/MIC distance, angle, and torsion;
   - change trajectory frame while keeping one atom selected and verify every
     property comes from the displayed frame without duplicate requests or a
     calculator evaluation;
   - select a View replica and verify its `cellOffset`, then apply appearance
     to that exact replica without disabling the controls;
   - hide one View replica with Delete and require only that reference and its
     bonds to become invisible/non-interactive; opening structural analysis
     must show a Continue or Switch to Edit & Delete decision before plotting;
   - enter Edit, select repeated images by click and box, and require one
     deduplicated base index per physical atom, including periodic boundaries.
4. **Edit and constraints**
   - launch with no input file, require Edit mode, define a triclinic 3 x 3
     cell, add atoms, and verify the empty-workspace prompt disappears after
     either a region, cell, or atom is created;
   - query the installed ASE bulk catalog; build automatic cubic Cu and verify
     four atoms, then require `crystalStructure` and `a` for CuO, preview cubic
     rocksalt CuO, require approval before replacement, build eight atoms, and
     Undo back to the complete original trajectory and visual settings;
   - enter Edit, move and rotate atoms, then undo/redo;
   - copy and paste constrained atoms at exactly identical coordinates; require
     labels, custom arrays, tags, momenta, charges, supported constraints,
     per-atom stored calculator values, and per-atom material overrides to
     survive while invalidated global total energy is omitted;
   - apply FixAtoms, FixedLine, and FixedPlane;
   - verify FixedPlane keeps one oriented ring per atom during `G`, with
     dashed normals/X ends only for selected or hovered atoms;
   - verify every rotation shows axis/start/current references and that the
     current reference follows the actual rotation sign;
   - verify returned backend coordinates;
   - add, relabel, change element, and delete a test atom.
   - run the generated 72-atom graphene workflow: delete the center-nearest C,
     remap its three neighbor indices after deletion, change them to ASE N with
     label `N_pyridinic`, and verify 71 atoms, three N elements, and three
     matching labels before rendering.
	   - on a complex single periodic structure, start Add Atoms with two
	     element/label populations and a fixed seed; verify the highlighted cell
	     or Cartesian region, requested counts, label order, and new selection;
	   - start placement through common `start-relaxation` with the exact
	     Structure > Relaxation calculator/cutoff/device/fmax/steps payload; after
	     completion, edit a region, append a molecule batch without Finish, and
	     verify `placement_count`, `last_batch_new_count`, total staged count, one
	     action-level history, one immutable pre-session host, and a newly reset Add
	     timeline before the next relaxation;
	   - verify the staged host appears in the semantic constraint summary while
     the ASE constraints remain unchanged, then verify the temporary summary
     disappears after finish and cancel;
   - verify 100,000 fractional samples in a skewed triclinic cell have the
     expected mean, variance, and 4 x 4 x 4 voxel occupancy, and verify a
     Cartesian AABB never returns two periodic representations of one voxel;
   - compare random Cartesian and fractional requests and prove both remain
     physical-volume uniform; compare homogeneous Cartesian and fractional
     placement, verify the selected metric, deterministic seed, and exact
     triclinic MIC when `pbcAware:true`;
   - compare homogeneous odd-count point sets against nearest-neighbor and
     covering-radius diagnostics; compare automatic and explicit Regular grid
     placement in orthogonal/triclinic cells, require global Cartesian spacing,
     half-open PBC uniqueness, and a clear insufficient-site failure without
     silently shrinking explicit spacing;
   - test overlapping multiple Allow and Reject Cartesian regions against an
     independent convex-polyhedron volume reference, including reject-only
     fallback to a finite cell and the required error without a finite cell;
     verify stable IDs, exact union-minus-union volume, default
     `constrainToDomain:false`, confined `constrainToDomain:true`, Shift multi-selection,
     group `G` translation and global-Cartesian `S` scaling of all selected
     bounds, edge-only nested-box selection, and rejected `R` without moving
     staged atoms;
   - translate a region through each face of a skew triclinic cell with region
     MIC enabled; require clipped lattice-equivalent pieces on the opposite
     face, one intact source cuboid at the original Cartesian bounds, no
     zero-shift wrapped fragment, no duplicate wrapped edge, translation-
     invariant volume, and sampled membership identical to the backend domain;
   - run pairwise repulsive placement with MIC and the host temporarily fixed;
     require finite progress events, then finish and prove every host
     coordinate, constraint, tag, charge, custom array, label, and calculator
     survives exactly while only staged atoms remain added;
   - hide an H_water-H_water visual bond while keeping its absolute repulsion
     pair enabled, and enable a visible bond whose repulsion pair is zero;
     verify the calculator follows only its independent table. Repeat with
     covalent and van der Waals defaults, then scaled reference distances;
   - require an `add-atoms` movie timeline with at least two accepted frames
     during placement and require it to disappear after finish or cancel;
   - discover the molecule catalog from `capabilities`, place several H2O
     molecules with homogeneous Cartesian centers and random 3D orientation,
     verify native ASE-origin anchoring and element-prefixed labels, then run
     rigid repulsive placement and prove every molecular pair-distance matrix
     is invariant; repeat with density mode over multiple Allow/Reject regions
     and require exact accessible volume, primitive-ratio reduction, nearest
     complete composition batch, target and actual density, and unchanged
     staged topology after a region update;
   - change `regionMic` while the workspace is active and require the backend
     domain, clipped triclinic preview images, and confinement policy to update
     together without moving staged atoms;
   - place an out-of-domain point beside a skew periodic face and require the
     shortest triclinic MIC confinement vector rather than a direct Cartesian
     jump;
   - reject fractional, string, and Boolean atom/molecule counts without
     mutating the structure;
   - translate and rotate complete staged rigid molecules, then attempt one
     partial molecular edit and require rejection without coordinate mutation;
     repeat with rigid mode disabled and verify atomwise motion is permitted;
   - repeat and cancel; require exact structure/history/redo restoration and a
     hidden insertion region; verify a trajectory is rejected before mutation;
   - perform the same scatter, asynchronous placement, polling, and finish from
     a fresh external CLI agent that knows only this Skill, and inspect the
     resulting live GUI rather than accepting an HTTP success alone.
   - on a cell-free scratch cluster, start fallback repulsion from exactly
     coincident atoms, stop, restart, and verify separation; exit once with
     Keep Current and once with Restore Before Relaxation while a worker is
     active, requiring correct button state and exact baseline restoration;
   - clear an ordinary and Add-mode relaxation movie once with the displayed
     frame and once with the final frame; require the selected coordinates,
     active mode, restart controls, and semantic state to remain valid;
   - place two batches in one Add session, Undo/Redo each batch independently,
     and Cancel from any point to the exact pre-session structure/history;
   - select atoms and apply GUI/semantic isotropic plus X/Y/Z scaling. Require
     coordinates to follow the selected pivot in global Cartesian axes while
     atom radii, bond diameter, and cell remain bitwise unchanged.
5. **Periodic structure**
   - wrap atoms;
   - display a monoclinic supercell;
   - apply Cartesian and fractional visual offsets after repetition;
   - verify View replicas remain independently selectable while Edit replicas
     select and deduplicate their corresponding base atoms;
   - materialize repetitions and an integer cell transform;
   - verify every trajectory frame gets its own transformed cell.
   - rotate a selected graphene layer near `21.2` degrees with
     `rotate-to-commensurate`; verify exact `21.786789` degrees, area ratio 7,
     zero boundary strain, positive-determinant source/target matrices,
     `(√7 × √7)` notation, opaque core, and adaptive parent-lattice shell;
   - project the complete proposal bounds through the live camera and verify
     they remain inside the viewport, then dismiss and verify camera restore;
   - set `maxAreaRatio` to 6 and verify the area-7 proposal is rejected;
   - enable the commensurate workspace before rotating and verify cells-only
     preview, monotonic progress, the preserved direct angle, no green common
     cell or materialization control at an unmatched initial angle, and a live
     current-angle plane on the 3D overview; require host and guest primitive
     grids to expose their integer grid dimensions, remain readable as separate
     black/orange lattices, and retain identical shapes and host origins across
     unmatched and matched angles; at an exact candidate angle require one
     green common-cell boundary without resizing either parent grid;
   - verify the 3D overview has a horizontal angle axis, an orthogonal depth
     axis for area ratio, a vertical strain axis, a gridded candidate surface,
     candidate markers, a live current-angle plane, perspective depth, and
     readable axis titles rather than a flat collection of disconnected lines;
     require dotted symmetry periods only for an exact detected lattice
     symmetry and never infer them for a generic oblique host/guest pair;
   - switch to Paper strain projection and verify mean absolute strain, actual
     common-cell atom count, angle color, and an unchanged accepted candidate;
   - reconstruct the six published Stradi Table 3 mean-strain values from its
     printed tensor components within one final-table rounding unit;
   - compare the accelerated search against complete enumeration through area
     ratio 5, and verify the full analytic `(m,m+1)` TBG series through
     `(31,32)` plus an equivalent oblique integer basis;
   - load the graphene/MoS2 visual fixture from
     `examples/commensurate_host_guest`, verify visibly different `2.46 Å` and
     `3.18 Å` parent grids, fixed grid extents and origins, cells-only default,
     independent atom visibility, and the graphene `√7 R±19.11°`
     area-7 / MoS2 area-2 result (equal 6.50855 Å edges, 60° angle) at
     `|19.10660535|` degrees with `2.3357%` maximum principal strain;
   - load the graphene/Cu(111) strict numerical fixture from the same directory,
     verify the `√13` / `√12` result at `|16.10211375|` degrees, both documented
     strain values, and 38 atoms; verify absolute
     and parent-traversal paths are rejected, and compare guest-strain and
     host-strain matches without conflating their integer matrices;
   - enable atom preview and verify opaque host/guest cores, adaptive parent-lattice shells,
     and boundary bonds while host, guest, and common cells remain visually
     distinct;
   - verify non-Z commensurate rotation is rejected, global-Z rotation updates
     only the current marker until a new bounded search is required, and CSV
     contains angle, matrices, area, both strain definitions, atom counts, and
     references;
   - materialize only after explicit approval and verify atom count, cell
     determinant, PBC, constraints, and cleared proposal state.
   - reject materialization for trajectories and volumetric documents instead
     of applying one frame or dropping grids;
   - activate rigid planar translation with and without a precomputed map;
     compare its two-coordinate energy gradient to central finite differences,
     verify `projected_force` units and convergence, require host/cell/selected
     internal invariants, inspect the mode-only timeline, cancel to exact
     baseline, then finish another run and undo it in one step;
   - activate Cartesian rigid translation without a cell, compare its
     three-coordinate analytic gradient to central finite differences, require
     convergence to a known x/y/z well, enforce each per-axis bound, and verify
     exact host/cell/selected-internal invariants plus one-step finish/undo;
   - select atoms with unequal masses, apply `center-selection-at-origin`, and
     verify scene translation equals the negative mass-weighted displayed COM
     while ASE positions and the cell remain unchanged;
   - for skew cells, test `(0,0,1)`, `(1,0,0)`, and `(2,1,1)` against exact
     integer lattice vectors satisfying `h*u+k*v+l*w=0`; reject a plane whose
     primitive basis uses a disabled PBC vector;
6. **Appearance**
   - change radius, color, opacity, visibility, and material; verify opacity
     `0..1` in ordinary, instanced, repeated-supercell, and flat-2D rendering;
   - type label opacity character by character and commit with Tab/Enter;
     verify the typed value is retained rather than requiring spinner arrows;
   - select atoms sharing one label and apply index-scoped color, relative
     radius scale, opacity, and material; then change opacity alone and verify
     every untouched field remains byte-for-byte unchanged across trajectory
     frames, `.vase`, project HTML, standalone HTML, Blender, OBJ, and 3DM;
   - with connected-bond matching enabled, verify only changed material/opacity
     fields update each selected endpoint half; disable it and verify a later
     atom material edit leaves the prior bond override unchanged;
   - discover and render coordinate, stored force-norm, scalar-array,
     vector-component, vector-norm, charge, magnetic-moment, and MLIP-specific
     per-atom colorscales; test all-atoms and selected-only scope;
   - open the visual colormap menu and verify every preset has a complete 0-1
     preview without a per-option network/LUT request; search and select one;
   - build custom continuous and discrete maps with at least three positioned
     colors, add/remove a stop, verify the live preview and rendered atoms,
     reverse the map, then save/reopen settings, `.vase`, project HTML, and a
     standalone HTML export without changing any stop;
   - apply the same custom map through `set-atom-colorscale`, reject malformed,
     duplicate, out-of-range, and over-limit stops, and verify the live schema
     and capability metadata describe the custom contract;
   - fit the current frame, advance to a frame with a disjoint value range,
     and verify the resolved `vmin`/`vmax` remain locked;
   - scan the complete trajectory and compare its global extrema with an
     independent finite-value reference; verify a bounded scalar cache is
     fetched once, reused across frames, and does not race a single-frame
     prefetch, while oversized inputs use backend range scanning;
   - verify manual `vmin`/`vmax`, gamma contrast, standalone HTML and media
     export all preserve the same trajectory-wide range and that each frame's
     colors change only from its values, not from per-frame normalization;
   - verify disabling the feature performs no scalar/LUT request and restores
     the prior label/per-atom colors immediately;
   - enable force vectors on a trajectory with stored forces, require exact
     normalized Cartesian arrow direction and `scale * |F|` length on every
     frame, verify 2D/3D styling and supercell repetition, and ensure a missing
     force frame does not evaluate its calculator;
   - verify standard, metal, rubber, 2D, and 3D;
   - undo and redo a label color, radius, opacity, and material change; verify both
     semantic display state and rendered pixels, with one history step per
     completed field edit;
   - verify bonds, pairwise cutoffs, MIC toggle, cell styling, and lighting;
     set global bond material/opacity, then override one label pair with flat
     2D geometry, thickness, custom color, material, and opacity while every
     other pair remains on the global 3D style; repeat with Apply All and
     restore global;
   - at narrow desktop and mobile widths, verify Appearance rows never wrap,
     detail columns scroll horizontally, TYPE remains fixed, and no input is
     clipped; verify Help and every long modal scroll while actions remain
     visible;
   - select a molecule, Shift-box the full structure, and require the molecule
     to become the only deselected subset; verify `⌘A` (macOS) or `Ctrl+A` selects all and
     `Shift+A` inverts all, including the all-selected to none case.
     `⌘Shift+A` (macOS) or `Ctrl+Shift+A` opens Render → Renderer instead of changing selection.
7. **Constraints rendering**
   - inspect FixAtoms, FixScaled, FixedLine, FixedPlane, and Hookean;
   - verify FixedPlane faces fill from the atom to the rim. Selection must
     expand both inner/outer boundaries by 0.18 atom radii while preserving
     the face width and thickness. Deselecting restores the 1.00–1.48 radial span. Rotate
     above/below the plane and verify correct front/back occlusion with atoms
     and selection. The face blends at 30% opacity while its narrow rims stay
     opaque. A front face must blend over yellow selection; a rear face must
     stay occluded by it. Check live position/radius updates, property-radius video
     interpolation, zero/tiny radii, and many-atom instanced rendering. Repeat
     in flat 2D, edge-on/oblique views, and image/HTML exports. Publication
     export must fill to the atom when the editor selection is suppressed.
     No scene-sized sheet may appear during motion.
   - derive `rt` and `k` from the actual ASE Hookean constraint; verify zero
     constraint force and no active spring at `r <= rt`, force magnitude
     `k(r-rt)` plus an annotation-free 3D helix at `r > rt`, nonzero depth, and
     visible coil pitch on every trajectory frame.
8. **Trajectory**
   - open `examples/readme_scene_assets/crowded_c60_relaxation.traj` with
     `--index :` and assert `frameCount == 42` before testing frame controls;
   - step frames, retain selection, play, change FPS/skip;
   - compute displacement with and without MIC;
   - verify current-position vector anchors, supercell repetition, and equal
     endpoint translation without changing vector values;
   - render interpolation with known frame count.
9. **Volumetric and RDF analysis**
   - open a multi-frame trajectory with two explicitly frame-associated scalar
     fields, keep RDF, per-atom colors, force/displacement vectors, and the
     isosurface visible, then step frames and require every result to report the
     active frame; step to a frame without a field and require the previous
     surface and its semantic summary to disappear;
   - load VASP CHGCAR/LOCPOT/PARCHG/ELFCAR plus Cube and XSF fixtures, including
     VASP basenames with `.`, `_`, and `-` calculation suffixes;
   - compare parsed shape, cell, origin, PBC, scalar range, quantity, and units
     with the source fixture;
   - create single and signed isosurfaces, verify nonblank triangles, colors,
     opacity, and step-size behavior;
   - move the README isovalue slider through several values, require the
     histogram/slider marker and mesh to update at every level, and prove the
     source distribution is computed once rather than regenerated per mesh;
   - compare zero and nonzero field smearing, verify FP32/FP64 source arrays
     remain unchanged, periodic axes wrap, and nonperiodic axes do not bleed
     across their boundary;
   - compare zero and nonzero mesh smoothing, verify interior vertices move
     while cell-boundary vertices and periodic seams remain closed;
   - verify semantic state reports rendered levels, post-smearing range,
     surface/triangle counts, and partial signed status while the source
     dataset descriptor stays unchanged;
   - reject an invalid sign mode, step size, sigma, fractional smoothing pass,
     opacity, color, and zero signed level rather than clamping;
   - verify a volumetric import emits an `analysis` collaboration event and
     never a false `trajectory.frames` change;
   - verify the first loaded grid is visible at a valid default level and
     changing opacity restyles the existing mesh without regenerating it;
   - display-repeat and visually translate atoms and meshes together;
   - physically materialize a supercell, verify atom and grid dimensions in
     every affected state, then undo both;
   - form `[1,-1,-1]` from three compatible grids and reject each incompatible
     shape/cell/origin/PBC/endpoint/units case;
   - load the same precision-sensitive fixture as FP32 and FP64, verify dtype,
     retained scalar difference, and the expected twofold grid-memory change;
   - save and reopen `.vase`, then require exactly the same bounded FP32/FP64
     volume and visualization settings;
   - benchmark representative 15-million-point PARCHG and LOCPOT grids in
     FP32 and FP64; require complete parsing below the documented readiness
     threshold, nonblank browser meshes, and a cache hit for an identical mesh
     request;
   - calculate total RDF at several cutoffs for a homogeneous periodic system,
     including a radius that needs images beyond a fixed `2 x 2 x 2`
     repetition, and verify its non-edge plateau approaches one and aligns
     with the plotted `g(r) = 1` reference;
   - calculate a trajectory RDF once, play through cached frames without the
     Plotly drawer disappearing, and force the bounded rolling-cache path with
     a large frame/bin/curve product;
   - calculate a distribution, preview and commit a selected-atom `G` move,
     and require the same open drawer to replace its curve with one calculated
     from the displayed preview/committed coordinates;
   - run structure relaxation, switch between its operation-specific movie
     frames, and require the distribution source/frame metadata and curve to
     follow that relaxation timeline rather than the loaded source frame;
   - calculate active, selected-active-bond, all, and no-partial modes; change
     the selection to a different active label pair and verify a debounced
     refresh, then select another bond of the same label pair and verify no
     duplicate RDF request; verify the
     concentration-weighted partial RDF relation reconstructs the total;
   - on a finite no-PBC cluster, require `analysisKind="pair-distribution"`,
     title `Pair-distribution function`, full-range probability integral one,
     shorter-cutoff integral equal to the included unordered-pair fraction,
     and matching label-pair CSV columns;
   - generate the README amorphous pairwise example and require total, Cu-Cu,
     Cu-Zr, and Zr-Zr curves even when first-seen label order is nonlexical;
   - compare the neighbor-density result for a partial-periodic slab or wire
     to Cartesian distances with PBC off. Verify cutoff, mean coordination,
     image span, labels, and matching CSV columns. Move the distribution, registry
     map, and commensurate plots into the viewport and dock them again;
   - compare the common pair adapter with ASE for scalar, per-atom-radius, and
     label-pair cutoffs across cell-free, finite, wire, slab, full-rank
     partial-PBC, orthogonal, and strongly skewed triclinic cells; include
     unwrapped coordinates, require `D = r_j - r_i + S @ cell`, and require
     every nonperiodic component of `S` to remain zero;
   - verify strict cutoff-edge exclusion, repulsion energy/force equality with
     an ASE-neighbor oracle, central finite-difference gradients, zero net
     internal force and torque, periodic lattice-translation invariance, and
     exact ASE-MIC exported bond endpoints in a strongly skewed cell;
   - require a selected movable component for the planar translation map, scan
     both short-contact and bond-strain metrics, and verify the live marker
     follows unwrapped plane-lattice coordinates while `G` remains constrained
     to the requested `(hkl)` plane;
   - verify both registry metrics are reported as geometry scores rather than
     energies and that the registry CSV matches every plotted grid point;
   - delay a structure-read response until after physical rotation preview,
     confirmation, cancellation and registry completion; verify it cannot roll
     back coordinates or restore an obsolete running state;
   - rebuild atom appearance during rotation (2D mode and opacity), then
     confirm or cancel; compare both viewport and backend coordinates;
   - repeat registry optimization in a completed mode and refresh the previous
     run while the new start request is pending. The new run must become active.
     Delay its HTTP start response until after the completion event and verify
     that completion stays terminal;
   - close a server while its broadcaster is idle, then run a second viewer's
     optimization; completion must arrive. With concurrent server event loops,
     require ordered updates and correct document/workspace routing on both;
   - buffer actual step/completion events until after clearing a general,
     Add Atoms or registry trajectory; release them and require an empty movie
     and unchanged retained coordinates, then verify a fresh run completes;
   - verify RDF, commensurate, and registry graphs each expose one adjacent
     icon-only CSV action with an accessible label; use real pointer clicks to
     download CSV and close the drawer, confirming the viewport canvas does not
     intercept either action.
10. **Exports**
   - render exact PNG/WebP dimensions and compare decoded pixels;
   - verify JPEG and PDF preserve dimensions and use opaque output;
   - export 72 source frames at 30 FPS, decode exactly 72 frames, and verify
     2.40 seconds of playback;
   - enable displacement vectors and verify they are present in captured video
     frames;
   - reopen POSCAR, pickle, `.vase`, settings, OBJ metadata, and 3DM;
   - open lightweight standalone HTML from `file://`, verify saved camera and
     trajectory, orbit the canvas, confirm view-only controls, require no
     embedded-project download, and fail on any HTTP/HTTPS request;
   - separately export with `embedProject: true`, extract its nonempty
     embedded `.vase`, and reopen the HTML through `v_ase gui FILE.html`;
   - reopen standalone HTML with JavaScript disabled and require the poster to
     fill the exact export rectangle with no logo, header, border, or page
     margin; compare it to the first WebGL frame and reject any frame-bound
     movement during the cross-fade;
   - on macOS, generate a real Quick Look thumbnail for project-embedded HTML,
     require a nonblank structure poster, then open the same file from
     `file://`, rotate it, and recover the embedded project through v_ase.
     Include a floating Distribution with a zoomed axis and a hidden legend
     series, then confirm that the editable viewer restores both settings.
     On macOS, also generate a background thumbnail with `qlmanage -t -x`
     and inspect the poster pixels. In the offline viewer, seek to a different frame, verify its actual RDF
     values, zoom or pan, and use the header reset to recover the saved bounds
     and legend while retaining the active frame;
   - execute a real notebook using `%v_ase inline`, `%v_ase browser`, and
     `%v_ase auto`; confirm inline produces one iframe while browser mode
     creates the ordinary external workspace session;
   - run the Blender script and inspect the actual render, camera framing and
     roll, bonds, cell, Sun direction and shadow mode. Verify smooth faces in
     both atom object modes and confirm that graph overlays are absent;
   - probe MOV/AVI dimensions, FPS, and frame count.
   - verify image progress is monotonic, reports an ETA, emits 100 exactly
     once, and reaches it only after the destination write.
11. **Live collaboration and documents**
    - create and switch independent documents;
    - verify state isolation and distinct `.vase` output;
    - open `human_url` and confirm it shows the AI-modified state;
    - change camera, selection, and appearance in the GUI and verify compact
      `source: human` NDJSON events reach the CLI;
    - verify a child-tab event includes its `session_id` and
      `document_revision`;
    - send an agent command with the prior `expectedRevision` and require a
      conflict, then re-describe and retry with the current revision;
    - verify agent-originated mutations are reported as `source: agent`.
    - run a fresh zero-context agent with only canonical `SKILL.md`; require it
      to launch the CLI, open `human_url`, use `command_url`, exercise every
      advertised operation/export or report an intentional optional-dependency
      failure, and verify semantic plus rendered results.
    - require exact equality among live schema operation/export keys,
      `capabilities()` names, browser operation/export dispatchers, and the
      canonical Skill; an extra or missing name is a release blocker;
    - measure serialized byte counts for compact schema, each focused state,
      default mutation output, and their full compatibility equivalents;
      regressions that restore repeated full-state output are release blockers;
    - run selection, Edit-mode atom motion, camera, axes/cell/grid, render, and
      export through separate `v_ase api` subprocesses, then inspect the same
      GUI controls and semantic revision rather than relying on page-injected
      API calls;
    - regenerate `readme_ai_edit.gif` with external CLI subprocesses and verify
      the final GUI structure against its ASE reference coordinates/elements;
    - add and sweep the README volumetric plane through external CLI
      operations and verify every offset in
      `describe().analysis.volumetricPlanes` before capturing a frame.
12. **Settings and resets**
    - save and reload display supercell and visual translation;
    - verify Reset Coordinates preserves both;
    - verify full Reset returns translation to zero;
    - verify pairwise rows expose enabled/max only and retain a resized label
      column.
13. **Interface theme and personal defaults**
    - launch the disposable evaluation server with `V_ASE_CONFIG_DIR` pointing
      to a new temporary directory before testing defaults; this supported
      override isolates `preferences.json` from the real user profile. Keep
      the browser context disposable as well. Never reset a user’s defaults
      merely to complete a release check;
    - verify System follows `prefers-color-scheme` and explicit Light/Dark
      choices update the workspace shell and every document frame;
    - save a current 2D/flat-bond/radius setup as the personal default, open a
      new document, and verify it inherits the reusable values without the
      previous camera or per-atom overrides;
    - verify canceling the GUI warning preserves the preference;
    - verify the agent restore operation fails without `confirm:true`, then
      succeeds after explicit approval and returns the built-in visual values;
    - verify another open tab receives the configured/unconfigured status.
14. **README scientific examples**
    - verify the phosphorene media starts from a flat sheet and records the
      production left-drag marquee selecting ridge 2 through the tail;
    - verify the Transform panel visibly contains Selection centroid, X,
      `1.538889`, and **Rotate Selection**, then repeats with the box boundary
      advanced to ridge 3;
    - verify every actual browser selection matches the intended atom indices,
      reduces the active tail by one 12-atom puckered ridge, keeps the first
      ridge fixed, and accumulates exactly 13.85 degrees after 9 backend
      commits;
    - verify the final phosphorene frames orbit the camera from above the
      edited ribbon to below it without changing atom coordinates;
    - verify the phosphorene upper/lower ridge labels remain ASE phosphorus and
      render in the documented green/purple sublayer colors;
    - verify the ferrocene media Shift-selects Fe last, uses the Active atom
      pivot for both Z and X rotations, keeps Fe fixed, and places the active
      axis through Fe;
    - inspect graphene/hBN from top view with world axes hidden and confirm the
      neutral start, amber current, and cyan commensurate candidates remain
      distinguishable;
    - inspect the commensurate cells-only image and require complete host and
      guest primitive grids surrounding the proposal plus readable square-root
      notation; inspect its 3D candidate plot from an oblique camera;
    - inspect the planar translation images and require one full physical
      periodic cell, current and optimum markers, a readable metric, a visible
      unit cell, and a separate no-colorscale optimizer-trial path;
    - select the ethane H-C-C-H order and verify the media visibly transitions
      through distance, angle, and torsion;
    - inspect the separate displacement image for nonzero vectors and readable
      frame/reference statistics;
    - play the semantic graphene edit and verify one center vacancy, three
      `N_pyridinic` neighbors, one `Li_site` 2.15 A above the vacancy, the
      documented source/intermediate/final CIF files, and a nonblank oblique
      render;
    - inspect the collaboration figure and animation with no accompanying text;
      require a first-time reviewer to identify You, the external AI Agent, and
      one live v_ase structure; the bidirectional Natural language, CLI, and GUI
      channels; the N3/Li request; structured Agent operations; live GUI edits;
      human GUI refinement; revision re-synchronization; and the final
      natural-language completion. Reject detached endpoints, unreadable
      microcopy, or a channel whose payload cannot be inferred;
    - compare three identical Cu13 clusters and verify Standard, Metal, and
      Rubber remain visibly distinct without changing ASE element, radius, or
      color;
    - play the 96-Cu plus moving-O colorscale trajectory with one locked global
      range and verify all 97 atoms are mapped, every visible force arrow
      changes with and exactly follows the active frame's stored Cartesian
      vector, the arrow and colorscale use that same array, and the stored net
      force is zero in every frame;
    - play the isovalue GIF and require continuous mesh changes at fixed camera
      and background; play the plane GIF and require continuous slice changes
      with fixed `vmin`/`vmax`, atoms, cell, camera, and background;
    - inspect the pairwise RDF image and require all three Cu/Zr partial curves
      plus total RDF and the `g(r)=1` reference;
    - inspect the Cu2O(111)/Cu(111) bonding scene from strict +Z and verify the
      complete 6 x 6 primitive oxide / 7 x 7 Cu coincidence cell remains in
      frame, one interfacial O is top-registered, only the documented
      oxide/interface Cu-O label pairs are enabled, and the thick custom bond
      color remains distinguishable over the touching-sphere substrate;
    - play the compressed-C60 FIRE trajectory and verify energy and fmax
      decrease before publishing its relaxation example.
15. **Blind reference-figure reproduction**
    - give a fresh agent only the canonical Skill, a matching structure, the
      reference image, and natural-language intent; do not provide a solved
      command sequence or structure-specific implementation hint;
    - require an explicit preflight composition covering periodic motif count,
      display repetitions, periodic anchor references, view normal,
      screen-vertical feature, role/layer index groups, final radii, and the
      complete bond allow-list;
    - require `set-visual-label`, `style-atoms`, `configure-bonds`, and
      `compose-view` rather than physical edits, materialized supercells, or
      trial-and-error camera orbit;
    - require flat paper diagrams to use the complete 2D scene mode rather than
      shaded or merely unlit 3D spheres;
    - after a human accepts orientation, require crop-only refinements to
      preserve the exact camera direction and roll;
    - for a missing bond, compare periodic edge sets and prove that the chosen
      pair/cutoff adds at least one intended edge; reject a numerical cutoff
      change that leaves the edge set unchanged;
    - verify negative and positive display replicas are both included by fit,
      boundary-spanning motif references use `cellOffset`, and the chosen
      motif rather than the raw cell origin is centered;
    - after project round-trip, require identical atom count, elements,
      coordinates, cell, PBC, constraints, visual labels, bond policy,
      display supercell, translation, and explicit camera basis;
    - return reference/output comparison sheets to the human for final visual
      judgment. Automated scores may diagnose regressions but never replace
      the human acceptance decision.

## Visual Assertions

Interface checks must inspect clipped content and hit targets inside their
scrolling parents, not only the outer inspector/window bounds. At 320/390 px
and short-window sizes in both themes, start the tool strip at its scroll
origin, then reveal every tool and probe its inset corners and center. Verify
44 px touch targets, query-to-result command navigation and Escape focus return,
distinct primary press/hover feedback, and a real Add atoms start/cancel cycle
with status/exit controls visible. Keep atom coordinates unchanged during
presentation-only checks. Use `tests/test_browser_reference_interactions.py`
and retain fresh screenshots plus an actual motion recording.

On an active researcher workstation, these checks must run in a new headless
browser with input scoped to that browser. Do not focus native windows, attach
to an existing browser or consume the researcher's inputs. Native OS-input
checks require an idle/dedicated executor. Do not automatically open evidence
files on the researcher's desktop.

Every browser render test must check:

- canvas/export is nonblank;
- output dimensions exactly match the request;
- structure occupies the expected frame without clipping;
- axis-view direction and projection are correct;
- atom colors and materials are distinguishable;
- visible constraints have nonzero pixel coverage;
- FixedPlane has one local planetary ring with a pale translucent face and distinct
  narrow, darker inner/outer rims, no scene-sized sheet, and per-atom
  dashed normals with X ends only on selection/hover, including during motion;
- FixedLine and line-like FixScaled guides contain one center axis and no ring
  geometry; during `G`, they add one longer original-position direction guide.
  FixedPlane and plane-like FixScaled guides retain one local ring;
- selected atoms use a yellow sphere outline with no billboard RingGeometry;
- rotation axis, fixed start, moving current, and commensurate candidate guides
  remain visually distinguishable;
- a resolved commensurate common-cell preview shows complete host and guest primitive
  lattices extending at least one primitive cell beyond the highlighted common
  cell, readable grid dimensions and paper-style notation, plus opaque atoms,
  an adaptive parent-lattice halo, and boundary-crossing bonds when atom preview is enabled;
- an unmatched direct commensurate angle shows no green common cell and keeps
  the black host and orange guest parent lattices visually dominant;
- the commensurate candidate graph reads as a 3D coordinate system with angle
  horizontal, area ratio in depth, strain vertical, a gridded floor projection,
  discrete candidate points, and a moving current-angle plane rather than
  stems or disconnected 2D linework;
- live View checkboxes hide and restore world axes and the unit cell without
  affecting the orientation gizmo;
- Hookean spring has X and Z span around its axis and wire radius smaller than
  its coil radius, adds no numeric annotation, and appears only beyond the ASE
  `rt` cutoff;
- signed volumetric surfaces have distinct positive/negative coverage, repeat
  with the displayed supercell, move by the same visual translation as atoms,
  appear automatically for a newly loaded grid, and update opacity live;
- raw and absolute volumetric histograms each have 256 bins, preserve the
  source voxel count, and drive single/signed slider ranges without mesh work;
- multiple hkl planes remain individually selectable, expose mixed values
  without inventing a common value, accept atomic multi-plane edits, clip to
  skew unit cells and supercells, use periodic interpolation, and replace the
  low-resolution `G/R` preview with the configured settled resolution;
- View mode can create and edit plane hkl and signed grid-origin distance
  without changing ASE coordinates; Edit-mode numeric and pointer `G/R`
  transforms update the corresponding distance slider and hkl fields live;
- editing one selected plane requests and replaces only that plane raster,
  and a high-resolution section through a representative skew structure stays
  within the documented timing and temporary-memory budget;
- semantic add/update/remove plane commands round-trip through `describe()`,
  reject stale IDs and invalid hkl/ranges atomically, and survive `.vase`
  project save/load;
- FP64 volumetric import remains FP64 through combination and `.vase`
  round-trip while the browser receives only compact mesh geometry;
- the RDF drawer is nonblank, labeled in Angstrom and `g(r)`, and exposes the
  retained cutoff, `g(r) = 1` bulk reference, and required periodic-image span
  without clipping; the amorphous regression reaches a flat long-range
  plateau;
- stored-force arrows preserve exact Cartesian direction and configured scale
  in both 2D and 3D, follow displayed replicas, and remain absent without
  stored force data;
- a narrow viewport stacks the Style/Build/Analyze/Render workbench below the
  useful viewport, while the optional Objects drawer overlays only the scene;
  File/Edit/View/Help, Save, Render and canvas-local tools remain keyboard-
  accessible without overlapping scientific controls;
- an explicitly opened server `.vase` and project HTML save to the same bound
  source, detect external changes, and never authorize a raw upload or other
  nearby file for write-back; Save As adopts a distinct file only on success;
- hold HTML poster encoding in both framing modes and verify that the live
  viewport keeps its camera, buffer dimensions, rendered scale and crop;
- hide the Scene Bonds drawing, then change frames and cutoffs. The count
  tracks topology while no bond meshes are drawn;
- the native file picker confirms one file with Enter and does not immediately
  reopen from a trailing key event;
- the output guide projects the exported crop without redrawing the scene;
  normal viewport picking remains active and export lighting stays independent;
- README assets are inspected after regeneration, not merely written.

## Release Gate

Required commands:

```bash
conda run -n python311 python -m pytest -q
conda run -n python311 python -m pytest tests/test_agent_skill.py -q
conda run -n python311 python -m build
conda run -n python311 python -m twine check dist/*
```

Also run the optional Rhino tests in an environment containing `rhino3dm`.

Do not release when:

- a skill reference is stale or missing;
- an AI operation lacks semantic and rendered verification;
- generated README media is outdated;
- clean-wheel installation or `v_ase` entry point fails;
- GitHub, PyPI, README, skill, and renderer assets would describe different
  versions.

## 0.3.1 scientific regression gate

Run `tests/test_scientific_audit.py` and the CLI field-combination regression.
Require analytic energy gradients with default settings, periodic replication
extensivity including self images, intermolecular periodic contacts, seeded
species assignment, exact RDF cutoff edges and integer validation, finite-axis
trapezoidal integration, cancellation-aware slab arithmetic, and rejection of
tilted host/guest planes. Execute the documented `combine-volumetric` request
with `resultName` through the HTTP bridge and verify its output name, integral,
and unchanged source fields. Parse documentation JSON with duplicate-key
rejection so an operation selector cannot be overwritten by a dataset name.

## 0.3.3 scene-workflow regression gate

Run `tests/test_ai_scene_tools.py` with the MCP extra and a working browser,
alongside the complete typed-tool and agent-Skill suites. Check bounded guide
and schema reads, stable default tool registration, exact image-content
inspection, minimal display toggles, map-preserving patches, atomic rollback,
effective camera/style reporting, readiness, retry conflicts and publication
selection appearance. Inspect a final image and verify that scientific data and
the live selection survive a visual-only workflow.

Keep model evaluation distinct from implementation regression checks. Report
success criteria, time horizon, complete provider token accounting and excluded
diagnostics. A matching image and exact project-state preservation are different
endpoints; do not turn timeout lower bounds into tokens-to-success. The public
documentation includes aggregate results for the three-material GUI/Skill+MCP
study; private study logs are not release artifacts.

## 0.3.2 typed-tool regression gate

Run `tests/test_ai_tools.py` with the MCP extra installed. Verify modern and
legacy protocol negotiation, stdio and Streamable HTTP, progressive discovery,
exact parameter coverage, strict function schemas, null versus omission,
unique dynamic-map keys, same-document rendering, artifact bytes/resources,
quoted input filenames, scientific mass-weighted pivots, typed catalogs,
concurrent edits, stale revisions, and tab-identity rejection. Run the legacy
HTTP/CLI matrix as well. Record provider-reported tokens only when available;
serialized byte counts do not stand in for tokens. A fresh agent should use
native tools as its primary path and test CLI parity separately.

### Property/animation regression gate

Run `tests/test_browser_property_frames.py`: freeze and explicitly replace a
color target; inspect single-row horizontally scrollable label settings; delay
scalar requests while rapidly scrubbing and require synchronized visible radius,
color and frame; encode an exact-size Retina GIF for a bounded source range,
check interpolated properties, actual decoded frame count, timing and loop mode;
require only one scene render per editor frame while the output guide is shown.
Run the desktop file-association tests and generator `--check`; inspect platform
metadata and verify non-vase defaults are not overwritten by the installer.

For trajectory edits, warm the binary position cache, move an unconstrained atom
on a nonzero source frame, switch away and back, then export an animation and a
project. Decode the project's ASE trajectory and assert that the edit remains on
that frame. Repeat with a pre-edit cache request completing after the edit. The
GUI and saved trajectory must agree; a successful immediate move is insufficient.

## Live appearance and camera-lock regression (0.4.7 and later)

- GUI change color/material/opacity/radius with no Apply action. Verify automatic
  unused element-suffix labels, simultaneous table/canvas state, first-gesture
  Undo/Redo, mixed-element separation and cancel/confirm of existing-label merges.
- Switch View/Edit on variable-topology/element trajectories without transmuting
  untouched frames. Save/reopen and compare labels, radii and render pixels.
- Use the real Supercell shortcut then `2 Tab 2`; both inputs must read 2.
- Camera icons in the viewport and Renderer panel must mirror Objects visibility.
  Turning either off clears viewport lock and camera selection while preserving
  output pose/scale; turning it on fits the view beside the right panel. World
  is the default; the viewport-lock toggle retains the guide through X/Y/Z.
  Selected-camera G/R/S keeps its rectangle fixed in Viewport lock; Escape and
  Undo restore both cameras. Panel changes must not move a saved camera.
  Repeat camera scale Undo/Redo after resizing the viewport. Detach into a
  smaller window and require identical physical pixels per angstrom, camera
  pose, saved render camera and every Undo entry; raw orthographic span may
  adapt to the destination height. Repeat through native `vase_apply_scene`
  followed by Undo/Redo; reported atomic scale must match actual viewport pixels
  per angstrom, and exact render output must retain its camera.
- Hide Constraints through Objects: no marks in canvas/PNG/GIF, same ASE
  constraints. Toggle 2D/3D, inspect sharp fixed-atom crosses and disabled material
  and lighting fields. Compare GIF frames to PNG at the same render area.
- Check footer label/XYZ/existence/forces for one selected atom, with no floating
  note. Slow catalog and analysis requests show nonblocking activity and clear
  it after both success and failure, including nested requests.


### Experimental surface finish and Style classification

1. Open Style → Volumetric data with a real scalar dataset; require the original
   dataset/isovalue controls, not duplicate state. Style → Vector layers must show the
   stored-data vectors without invoking a calculator. Analyze retains field
   combinations and displacement comparisons.
2. Compare `capabilities().rendererQuality` against the full display schema:
   subdivisions 0–8, smoothing passes 0–100, visible-surface enablement. With no
   volume or only a section plane, Renderer isosurface finish must be disabled.
3. Refine a closed water mesh, cancel during 100-pass fairing, revert, and remove
   a failing over-budget mesh. Require responsive input, an unchanged source
   mesh/coordinates/isovalue, pinned cut boundaries and no stale replacement.
4. Export exact PNG, GIF and offline HTML; require matching finish settings and
   final geometry. Round-trip all four surface fields through `.vase`. Inspect
   close-ups and both themes at narrow/wide panels. More subdivision must actually
   add triangles; smoothing must reduce ripples without increasing triangle count.

## 0.4.9 desktop and Blender regressions

- With scientific overlays off, select by box and per-label checkbox; require
  yellow outline pixels in 2D and 3D. Independently toggle Objects → Constraints
  and require visible pixel changes without altering physical constraints.
- Native and packaged desktop checks repeat those actions and verify one vertical
  scroll ancestor plus a hit-testable Place Molecules button at 100/125/150% zoom.
- Clear a completed optimization with `retain:"initial"`; require exact pre-run
  coordinates, active mode, unchanged atom count/constraints and cleared movie.
- Enable water and export Blender. Execute in real Blender, inspect its render,
  and scrub across changed topology/no-water frames. Compare its base/refined
  physical mesh to JavaScript, including periodic and hidden source scope.

- After placement relaxation, clear to initial, edit and scale its region, finish,
  and load a new project. No insertion guides may survive; exporting while guides
  are active must omit them and restore the interactive preview afterward.
- Hide a loaded volumetric surface, then enable it through the semantic command.
  Require visible geometry, ready capture, and an exact-size nonblank PNG.
- Refine water, then switch to an empty source. Require zero rendered triangles,
  no stale replacement mesh, and restored atom visibility.


### Grouped opens and cell view keys (0.4.12)

Run `tests/test_batch_and_cell.py`, `tests/test_flat_bond_pixels.py` and native
`desktop/multi-open-smoke.cjs`. Check Finder-style open-file bursts, Explorer
second-instance arguments, one-window routing, natural/reordered frame order,
separate project handles, malformed-input rollback and cancellation.
A/B/C must align normalized actual skew-cell rows, reverse on the next press,
preserve atom selection and be inert for missing vectors, input focus and G/R/S.
Command/Ctrl+A, Shift+A, Alt+A and existing X/Y/Z workflows remain independent.
Inspect rendered flat bond interiors and borders at normal and high DPI: no
midpoint cap, no multi-pixel blend, no lighting response. Recheck movie and
standalone HTML output because those share the renderer.

Force-layer edit regression: enable stored vectors at frame 2, physically move an
atom, wait for scene readiness, switch to frame 0, and undo. Every step must settle
and show the current stored vectors without running a calculator.

### Document navigation and scoped physical edits (0.4.12)

Run `tests/test_browser_trajectory_edits.py`, `tests/test_trajectory_edit_scope.py`,
`tests/test_batch_and_cell.py` and the native desktop multi-open smoke.
Use real mouse input on tab buttons (programmatic activation cannot catch
pointer-capture regressions), then actual native primary+Alt arrows and digits.
Check unloaded tabs, wrapping, positional order, editable-field focus, modal and
transform guards. A/B/C direction must remain the exact cell row with global
screen-up projection, including the zero-roll case a parallel to global X.
Apply current/all Cartesian and fractional physical translation; compare each
frame against its own cell, verify no optimizer and complete Undo/Redo.
Delete indices across unequal counts and elements; cancel/Escape must do nothing,
current must preserve other frames, all must remap each frame's arrays and
constraints. Verify snapshot/skill/schema expose `frameScope` consistently and
stale requests cannot mutate the structure. Keep text-field native Undo distinct
from structure Undo after clicking a button.

### Canvas axis clipping in oblique orthographic views (0.4.13)

Load a structure whose c vector is `[0, -2.2341196708, 10.1159250533]` and
align the camera along +c with Cartesian screen-up. With axes enabled, inspect
both 3D and flat 2D: the positive Z shaft must continue beyond the nominal eye,
not stop at the canvas center. Render an exact-size PNG with `include_axes`
enabled and disabled; only the enabled image contains the shaft. Compare the
camera state before and after rendering, and verify that atoms still obscure
axis lines behind them. An exactly end-on Cartesian Z view remains a point;
the orientation widget is unchanged. Automated coverage:
`tests/test_browser_canvas_axes.py` and the packaged desktop visual smoke checks.

### Project replacement after a commensurate preview (0.4.13)

Save a flat 2D project with per-index appearance and a manual bond. Open a
commensurate primitive-cell preview in the same document, then replace it with
the saved project. Require its atoms and bonds to be visible, its old preview
and visibility snapshot to be cleared, and pending preview searches to be
invalidated. Compare exact-size rendered pixels before save and after reopen;
positions, appearance and camera must all match. Repeat with standalone and
embedded HTML projects through native `load-structure`. Automated coverage:
`tests/test_browser_camera_project_reopen.py`.

## Model-output publication regression

Rebuild accepted structures as traceable display scenes, retain source cell volumes
and periodic distances, and match the paper's atom mode and bond visibility. Save
the exact camera and image export profile, reopen the project and render with
omitted arguments. Require equal dimensions and pixels in the same renderer,
zero visible bonds for no-bond references, an unchanged scientific fingerprint,
reversible style refinement and stale-revision rejection.

## Trajectory scope and graph regression

In a saved project, select an index and check scope with one frame of a
different size, one with a different composition, and one with a different
effective label. Delete the first two incompatible frames and then the
last. Check that **All frames** activates after the final deletion and
deactivates on Undo. Compare stored energy, forces and custom atom arrays
before and after reopening the edited project.

Rename a per-label row in frames that contain the old name at different
indices. Verify the new name, its rules, and the destination style after
merging. Test cancellation of a current-frame assignment with a label-based
distribution already computed. Confirm the assignment and verify that the
distribution is invalidated and the other frames retain their appearance.

Click Energy and Distribution graphs to open their shared settings. Verify
that styling one data series updates its legend and leaves the other curves
alone. Check graph-wide typography, tick labels and four live bounds. For
distributions and registry maps check axis limits in both drawer and viewport
placement. Type an RDF X minimum with an automatic maximum and check the
actual plotted range before leaving the field and after recalculation. Clear
the field to restore Auto. Rename a label to a new name and verify the
unchanged curve data, placement and updated legend. Float the Distribution,
include graphs in HTML, and inspect the offline plot and poster. Resize the
lower of two floating graphs toward the upper graph's right edge and verify
alignment and release after dragging farther.
