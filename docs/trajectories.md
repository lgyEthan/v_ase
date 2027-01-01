# Play and inspect trajectories

Open a trajectory or a multi-frame structure file. Use the timeline at the bottom of
**View** to follow an atom from one frame to the next, inspect stored values or pick
a segment for export.

## Open a trajectory

```bash
v_ase gui trajectory.extxyz
v_ase gui XDATCAR --index :
v_ase gui relaxation.traj --index -1
v_ase gui dump.lammpstrj --stream-frames
```

`--index :` selects all frames, `-1` selects the last frame, and an integer
selects one zero-based frame. The app counts frames from 1, so `--index 0` is
frame 1 on the timeline. A loaded file starts in View unless `--interactive`
is supplied.

### Lazy and streamed sources

View mode can avoid materializing the whole trajectory:

- XDATCAR uses coordinate byte offsets when its layout can be proved safe;
- native ASE `.traj` uses random access;
- compatible numeric LAMMPS dumps use a byte-indexed, memory-mapped path; and
- `--stream-frames` requests frames individually for other supported local
  sources.

Remote `HOST:/path` inputs always keep frame storage and parsing on the remote
host. Switching to Edit materializes the frames required for topology-wide
physical operations. An unsupported fast layout falls back to the compatible
ASE reader instead of guessing.

## Timeline controls

Use the bottom timeline or keyboard:

| Control | Action |
| --- | --- |
| `Space` | Play or pause the active timeline |
| `Home` / `End` | Pause and jump to the first or last frame of the active timeline |
| Option+Left/Right Arrow (macOS); Alt+Left/Right Arrow (Windows/Linux) | Previous or next active-timeline frame |
| Previous/Next buttons | Step one frame |
| **FPS** | Playback rate |
| **Skip** | Advance by more than one source frame |
| **Repeat** | Off: playback stops on the last frame, and Play starts again from the first. On: playback loops |

v_ase can show several timeline kinds without merging them:

- **Source frames** loaded from a file or Python sequence;
- ordinary structure **Relaxation** frames;
- **Add Atoms** placement-relaxation frames; and
- **Rigid Translation** registry-relaxation frames.

The selected timeline alone receives playback and modified-arrow input. Plain
arrow keys orbit or tilt the structure view without changing frames. Optimizer
timelines are mode state, not silently appended source trajectories.

With repeat off, stepping stops at the first or last frame. Holding the
shortcut or clicking again stays there. Switch repeat on to wrap around.
Right-click a dot and choose **Copy frame … to new tab** to edit just that
frame. The number follows the dot you clicked. The viewport menu uses the
current frame. Finish or cancel an active relaxation before copying.

```{figure} assets/surface-analysis/copy-frame.png
:alt: Copying the frame under the pointer from the timeline

Use the frame number shown in the menu to check which snapshot will open in the new tab.
```

### Read the timeline

Large dots mark original frames. The outlined playhead and brighter track
show how far the movie has played. Ordinary intervals fill in blue. Across
an interpolated interval, teal rings mark the inserted frames. The connecting
line is pale teal ahead of the playhead and darker teal behind it.

![Frame 2 of 5 with three intermediate structures between two original frames](assets/surface-analysis/interpolation-timeline.png)

The orange branch joins **Relaxation** to the source dot where the trial
started. In this example the first of two source frames has five relaxation
snapshots. Choose **Relaxation** beside ▶ to replay those snapshots.
Choose **Source frames** to play the two-frame movie. During review, that
first frame shows the trial’s final geometry even after you scrub back to
an earlier relaxation snapshot. Other source frames keep their coordinates.
The preview is temporary. **Finish** keeps the result and **Cancel** discards it.

![The orange line connects source frame 1 to its five relaxation snapshots](assets/surface-analysis/relaxation-timeline.png)

### Prepare an initial path for NEB

1. Choose **Advanced tools → Prepare an initial path for NEB**. The lesson
   opens a blank tab. In the sample window, click `Cu_hop_01_start.traj`
   and Shift-click `Cu_hop_02_end.traj`. Both structures were relaxed with
   EMT. The Cu adatom occupies a different site in each one.
2. Drag the pair into the blank tab and choose **One trajectory**. Put
   `start` first, click **Open trajectory** and switch between frames
   1 and 2 to locate the moving atom.
3. Check that each atom has the same index at the two endpoints. If the order
   differs, right-click the timeline and use **Match trajectory atom indices…**.
   Inspect the match, especially for atoms of the same species near a boundary.
4. In **Edit structure**, choose **Interpolate frames**, frames **1** to **2**,
   **5** images per pair. Keep **MIC** off for this path. Choose **Interpolate**
   once. The timeline now contains the two endpoints and three intermediate images.
5. Play or scrub through all five. Follow the Cu adatom highlighted in teal.
   Check for overlaps or an unintended jump
   across the cell. Export the sequence as an initial path for an external
   NEB calculation. The interpolated images still need optimization. v_ase
   does not calculate an NEB barrier.

### Add or replace frames

**Open** can replace the current document, append compatible frames, or open a
new tab. Appending keeps the active frame, camera, and visual state. Appending
a `.vase` imports only its structures; replacing or opening it in a new tab
restores the complete saved project.

### Build a trajectory from one structure

1. Open a structure and choose **Edit structure**. Right-click the viewport
   and choose **Trajectory → Duplicate to next frame**. The shortcut is
   **⌘T** on Mac or **Ctrl+T** on Windows and Linux. Add **Shift** to append
   a copy at the end.
2. In frame 2, select the moving atoms. For a 1 Å translation, press
   **G → Z → 1 → Enter**. Step back to frame 1 to check that it is unchanged.
3. With **Source frames** active, choose **Interpolate frames** beside
   **Delete frames**. Enter **1** through **2**, with **5** images per pair.
   Confirm to insert three intermediate structures. Use **▶** to preview.
   Large dots on the slider mark source structures. Teal rings show
   inserted images. Relaxation has its own timeline.
4. **Delete frames** removes both limits of the selected range and everything
   between them. **2** through **4** leaves just the two endpoints. For one
   frame use the same number twice. Always keep at least one frame. One Undo
   restores the entire edit including the original arrays and stored results.

For a longer range each pair uses its own starting coordinates and
displacement. Frames 1 through 5 give four intervals. At five images per
pair the result has 5 + 4 × 3 = 17 frames, counting shared endpoints once.

Before interpolating, [match atom indices](#match-atom-indices-across-source-frames)
if necessary. Use the same element order, coordinate units, unit cell and
periodic directions. **Minimum image (MIC) on periodic axes** is off by default. Enable it to
take the shortest periodic displacement separately in each interval. A saved
endpoint can be in another periodic image. With constraints, the default checks
for conflicts. Choose **Apply** or **Ignore** explicitly if the positions differ.

The interior images inherit the left endpoint's constraints. Check both
endpoints for matching constraints and inspect the final jump when **Apply**
keeps an atom fixed. Interior images have no measured velocities, original
time stamps or calculated forces. Their coordinates alone cannot establish
a reaction barrier. Frame-bound fields stay with the original structures.

The [ASE linear interpolation](https://docs.ase-lib.org/ase/neb.html)
creates editable geometries. It does not run a force calculation or optimize
a transition path. Evaluate each new image before using its energy.

If appended frames introduce new labels, v_ase registers them without
discarding existing appearance. A variable atom count or changed element order
is allowed for inspection but limits identity propagation and some analysis.

### Match atom indices across source frames

Geometric assignment can exchange identical particles. MSD rejects frames
marked as geometrically matched or interpolated. Plain XDATCAR cannot
preserve these provenance flags. Keep the original MD file and particle
IDs for diffusion measurements.

Load at least two source frames with the same element counts and switch to
**Edit structure**. Click **Match atoms…** beside the frame counter, right-click
the timeline, or open the document menu and choose **Edit → Match trajectory
atom indices…**. In **Find tools**, search for `permutation`, `atom order`,
`atom correspondence`, or `index matching`.

Choose **Minimum image**, **Cartesian distance**, or **SOAP + translation**,
then click **Match indices**. The command automatically matches atoms within
each element against frame 1 and reorders the working source frames. When
particle IDs are available, they take precedence, with matching elements and
unique IDs required. **Minimum image** and **Cartesian distance** change the order. **SOAP +
translation** also applies the best rigid shift and clears geometry-dependent
stored results in moved frames. Undo restores the coordinates, order and
stored results. Verify particle
IDs or known correspondences if equivalent atoms can exchange places. [Matching
methods](data-input.md#trajectory-tools)

## Read a displacement arrow

Choose **Analyze → Displacements** on a later frame. Turn on **Show vectors**
and check how many atoms matched. **Previous frame** measures one step.
**Specific frame** lets you compare the current configuration with a fixed
reference. For the C₆₀ contraction exercise, compare frame 8 with frame 1.

Choose **Arrow origin → Reference position** to see where each atom started.
With **Minimum image** on, v_ase uses the nearest periodic copy of the
reference site. Choose **Current position** to put the tail on the atom you
see now. [How v_ase matches atoms between frames](vectors.md#displacement-analysis).

## Frame identity and selection

In **Selected atoms**, **Apply to → All frames** follows the selected indices.
It is the default when each frame has the same atom count and element
composition, and each selected index has the same element and effective
label. The scope check compares `lammps_id`, `atom_id`, `atom_ids`,
`particle_id`, `ids` and `id` where present. Shared ID arrays can use
different numbering but must imply the same particle correspondence for
displacements, matching and interpolation. Inserted frames retain these
identifiers. Equal labels alone cannot prove identity. Before applying to all frames,
verify that the same particle occupies each selected row. Label differences
at unselected indices are allowed. v_ase shows the first incompatible frame and updates eligibility
after frame deletion, Undo, Redo and selection changes. A deliberately
chosen **Current frame only** remains selected.

**Current frame only** asks for confirmation before updating the selected
atoms. The edit invalidates label-based analysis results and retains stored
energies and forces. The assigned labels and appearance survive View/Edit
switches and project save and reopen.

In **Per-label appearance**, editing the name replaces that exact label
throughout the trajectory, even if frame sizes, compositions and order vary.
Appearance and label-based rules move with a renamed label. A confirmed merge
uses the destination label's settings. Expand a row to find **Delete label**.
An unused label remains available until deleted. If it is used in a different
frame, the row shows **Used in other frames**. Choose a destination for its
atoms when deleting a label that is in use.

Do not reuse an atom index merely because the viewport looks similar. Verify
the active frame, count, labels, chemical elements, and any particle-ID array
before a coordinate-dependent operation.


## Example: inspect a recorded contact-removal run

Download {download}`crowded_c60_relaxation.traj <assets/examples/crowded_c60_relaxation.traj>`. Open it with **File → Open**, or run this in the folder containing the download:

```bash
v_ase gui crowded_c60_relaxation.traj
```

1. Drag the timeline to frame 1 and inspect the crowded input.
2. Play, pause and step one frame at a time to compare intermediate geometry.
3. Choose original frames for scientific inspection. Interpolation creates a
   visual path between stored frames and adds no calculated dynamics.
4. Keep atom identity consistent before applying index selections across frames.
5. Export the chosen range through [Video export](export-video.md).

```{vase-animation} assets/readme_relaxation.gif
:alt: A saved relaxation sequence used as a trajectory playback example.
:fallback: assets/readme_relaxation.png

A saved relaxation sequence used as a trajectory playback example.
```


## Energy and structural analysis

Turn on **Overlays → Energy graph** for recorded energies, or use
**Analyze → Distributions** for the current frame's pair statistics. For a
reaction path, first check the atom correspondence and how the coordinates
are wrapped. [Energy profiles and NEB fits](data-input.md#neb-fits-and-force-tangents)
· [Pair distributions](rdf.md)

## Analysis frame synchronization

Changing a displayed frame refreshes every enabled frame-dependent result:

- RDF or finite pair distribution;
- atom colorscale values;
- stored force vectors;
- displacement vectors; and
- frame-associated volumetric surfaces and planes.

Ordinary-sized RDF frame/results are prefetched for smooth playback; larger
products use a bounded rolling window. A pending result may leave the previous
curve visible until calculation completes, but semantic verification must
confirm the reported result frame. A missing frame-associated volumetric field
is hidden rather than reusing stale data.

## Coordinate precision

Cached and streamed browser coordinates retain the original double precision.
Visiting a frame and then editing or exporting it does not replace its scientific
coordinates with the GPU’s lower-precision vertex data.

## Delete atoms across frames

For a multi-frame source trajectory in Edit, choose **Current frame only** or
**All frames · same indices** in the deletion dialog. All frames removes those
zero-based indices regardless of element names; shorter frames skip indices
they do not contain. Remaining arrays, labels and supported constraints are
remapped per frame. Playback pauses before the choice. **Cancel** or Escape
leaves every frame unchanged; Undo restores the full operation, not just the
displayed frame. View-mode hiding remains a visual action.

## From playback to measurements

[Attach a LAMMPS data file](lammps.md) without replacing the trajectory. For a changing cell, [average the normalized RDFs](rdf.md#pair-counts) frame by frame. To track motion, preserve particle IDs and [inspect MSD versus lag](diffusion.md). For a structural change without a long diffusive trajectory, compare the distribution of [local order](crystallinity.md) across frames.
