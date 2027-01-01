# Visualizer Shortcuts & Controls

The visualizer is designed to be familiar to Blender users.

Use the top-bar **View only / Edit structure** segment to select access to
physical editing without reopening the file. Document tabs span the top;
Scene is a separate sidebar. **Style**, **Build**, **Analyze** and **Render**
organize tools. The inspector title and **Find tools… (⌘F / Ctrl+F)** open the
same global search, including tools from other categories and document commands.
Native desktop menus live in the OS menu bar; browser/notebook hosts retain a
compact **…** menu. **Camera** groups camera presets, rotation, grid and lighting.
**Settings…** (Ctrl+, / ⌘,) holds the language, Graphite/Slate/Stone/Moss,
System/Light/Dark and the viewport defaults for new documents.

The canvas toolbar separates selection/measurement, Move/Rotate/Scale, Orbit and
Add atoms. Transform buttons activate when a suitable object is selected. Click
a transform and drag in the canvas; Apply/Enter commits, Cancel/Escape reverts,
and switching tools cancels a preview. At narrow widths the inspector stacks
below the viewport. Selecting an atom retains the chosen tool route.
Selected appearance is live in View and Edit, with automatic label separation
and an undoable first adjustment. Reusing a label asks to merge and inherit its
visual settings. See [Live selected appearance](appearance.md#live-selected-appearance).

Camera icons beside the axis presets and in the Renderer panel toggle camera
visibility together with Objects. Turning one on fits the saved view beside
the right panel; turning it off also releases **Lock camera to viewport**.
Without that optional lock, navigation leaves the output camera fixed in space.
Rotation arrows and the angle field stay inline when space permits; a chevron
expands or collapses them on narrower canvases (Escape collapses the controls).

In editable fields, Ctrl+A also selects the entire value on macOS; Command+A
continues to work. The Supercell shortcut selects the first input value; type `2`, Tab, `2` for
a 2 × 2 repeat. In the bond cutoff column, Tab/Shift+Tab moves directly to
the next/previous cutoff. Escape first returns Measure/Orbit to Select; it then
uses the existing modal/panel behavior.

## Mouse Controls
- **Left Click**: Select an atom or the visible Sun light object.
- **Left Click during G/R/S transform**: Confirm the current transform.
- **Shift + Left Click**: Add/Remove from selection.
- **Left Drag**: Box select; the yellow marquee shows the active selection area.
- **Middle Mouse**: Orbit camera.
- **Shift + Middle Mouse**: Pan camera.
- **Right Click**: Show actions for the object under the pointer and a
  separate group for a different atom selection. On macOS, Control-click
  also opens the menu. With the canvas focused, use **Shift+F10** or the
  **Menu** key, then arrows and Enter.
- **Right Drag**: Pan camera.
- **Scroll**: Zoom in/out.

Middle mouse orbit is an unrestricted Blender-style tumble; it does not clamp at
the top or bottom pole.

## Transformation Shortcuts
Press these keys to enter transformation mode:

| Key | Action | Description |
|-----|--------|-------------|
| **G** | **Grab** | Move selected atoms or the selected Sun object relative to the view plane. |
| **R** | **Rotate** | Rotate selected atoms around the configured pivot, or rotate the selected Sun direction. |
| **S** | **Scale spacing** | Physically scale selected atom spacing around the configured pivot without changing drawn radii or the unit cell. |
| **X** | **Align / Lock X** | In select mode, restore the canonical +X pose, including screen-up orientation. Press X again only from that exact pose to flip to -X. During G/R/S, lock the transform to X. |
| **Y** | **Align / Lock Y** | In select mode, restore the canonical +Y pose, including screen-up orientation. Press Y again only from that exact pose to flip to -Y. During G/R/S, lock the transform to Y. |
| **Z** | **Align / Lock Z** | In select mode, restore the canonical +Z pose, including screen-up orientation. Press Z again only from that exact pose to flip to -Z. During G/R/S, lock the transform to Z. |
| **A / B / C** | **Unit-cell view** | Look from +a / +b / +c toward the current target; repeat to view from the opposite side. Uses the current cell vectors, including skewed cells, not Cartesian axes or plane normals. A zero/missing vector disables that key. |
| **Esc** | **Cancel / Inspector** | Cancel a preview and reveal the hidden Transform panel, or close a modal. In the control panel, commit its active field and hand the keyboard back to the viewport (the panel stays open). With the keyboard already in the viewport, open or close the control panel. |
| **Enter / Left Click** | **Confirm** | Confirm the current atom or Sun transform. |
| **Shift+A** | **Invert selection** | Invert the current visible atom selection. |
| **Alt+A** | **Clear selection** | Deselect atoms without changing the structure. |
| **Delete / Backspace** | **Hide / Delete** | Hide exact visual instances in View; physically delete base atoms and remap supported constraints in Edit. |
| **Space** | **Play/Pause** | Toggle playback for the timeline selected below the viewport. |
| **F** | **Fit view** | Fit the structure with the existing camera when the viewport owns keyboard focus. |
| **↑ / ↓ / ← / →** | **Orbit / Tilt view** | Rotate the view by the configured camera step; atom coordinates and the active frame do not change. |
| **Tab** | **Inspector** | Open the control panel while it is collapsed. `Esc` can also open it. Once open, Tab remains normal form navigation and never closes the panel. |

## Platform shortcuts

The [desktop app](desktop.md) owns these Command/Ctrl commands in normal
windows as well as fullscreen. Browser reservation limits described below
apply to browser-hosted sessions.

| macOS | Windows / Linux | Action | Description |
| --- | --- | --- | --- |
| **⌘C** | **Ctrl+C** | **Copy** | In Edit, copy selected atoms to the editor clipboard. |
| **⌘V** | **Ctrl+V** | **Paste** | In Edit, paste copied atoms near the selected center. |
| **⌘Z** | **Ctrl+Z** | **Undo** | Restore the previous structure or visualization-setting action. Camera navigation is intentionally excluded. |
| **⌘Shift+Z** | **Ctrl+Shift+Z** | **Redo** | Reapply the next structure or visualization-setting action after undo. |
| **⌘Shift+B** | **Ctrl+Shift+B** | **Supercell** | Open Style → Cell → Supercell. |
| **⌘Shift+P** | **Ctrl+Shift+P** | **Atom properties** | Focus the Selected atoms label, or focus Atom size when there is no selection. |
| **⌘T** | **Ctrl+T** | **Duplicate to next frame** | In Edit, copy the current structure directly after the active frame and open the copy. Starts a trajectory when there is one frame. |
| **⌘Shift+T** | **Ctrl+Shift+T** | **Duplicate frame to end** | Put the copy after all other frames and open it. |
| **Home / End** | **Home / End** | **First / last frame** | Pause and jump to the corresponding end of the active timeline. |
| **⌘B** | **Ctrl+B** | **Bonding** | Open Style → Bonds. |
| **⌘Shift+A** | **Ctrl+Shift+A** | **Renderer** | Open Render → Renderer with lighting, quality, framing and output px/Å; focus framing or scale. Select All uses the unshifted chord. |
| **⌘E** | **Ctrl+E** | **Cell transformation** | Open Build → Cell matrix in either mode; View shows disabled physical controls and a Switch to Edit action. |
| **⌘W** | **Ctrl+W** | **Close document** | Close only the active internal tab after a Save/Discard/Cancel check. |
| **⌘S** | **Ctrl+S** | **Save** | Reuse the retained writable project target when available. |
| **⌘Shift+S** | **Ctrl+Shift+S** | **Save As** | Choose a new project target and keep the previous file. |
| **⌘O** | **Ctrl+O** | **Open** | Choose a structure or project and its destination. |
| **⌘N** | **Ctrl+N** | **New document** | Add one new internal document tab. |
| **⌘Option+← / ⌘Option+→** | **Ctrl+Alt+← / Ctrl+Alt+→** | **Previous / Next tab** | Switch internal document tabs, wrapping at the ends. |
| **⌘1–8** | **Ctrl+1–8** | **Numbered tab** | Select that tab in visible left-to-right order; an absent position does nothing. |
| **⌘9** | **Ctrl+9** | **Last tab** | Select the last internal document tab. |
| **⌘A** | **Ctrl+A** | **Select all** | Select all visible base atoms and eligible periodic images. |
| **Option+← / Option+→** | **Alt+← / Alt+→** | **Previous / Next Frame** | Move one frame in the selected source or relaxation timeline. |

Use Command (⌘) on macOS and Ctrl on Windows/Linux. Editor commands require
the exact modifier and Shift state when the browser delivers them to the active document
or workspace tab. A normal browser tab cannot universally override reserved
shortcuts such as ⌘W/⌘N or Ctrl+W/Ctrl+N. **Fullscreen editing** requests
application fullscreen and then Keyboard Lock where supported and permitted.
Its status distinguishes an active lock, unavailable support, and denial; even
an active lock cannot guarantee every OS shortcut. An embedded notebook editor
offers **Open full editor** for the same session. Use visible File actions when
the browser consumes a chord first. Modified letters do not fall through to
unmodified G/R/S/axis commands.
A/B/C changes only the camera and never selects atoms. Command/Ctrl+A selects all;
Shift+A inverts and Alt+A clears selection. Cell views project global Z into the
screen-up plane, with global Y then X as pole fallbacks. Other cell vectors do
not introduce roll; an a vector along global X therefore matches the X view.
In orthographic views the canvas axes include their full guide depth, so an
oblique C view does not clip the positive Z line at the nominal camera eye.
Atoms still occlude guides normally. A truly end-on Z view projects the Z axis
to a point; it does not create a false line direction.
They preserve the
view target, magnification and world-locked render camera; an active viewport
camera lock follows the view as for X/Y/Z. They do not fire while typing, holding
a modifier, composing text, or performing G/R/S.

Tab commands work while a field is focused, but wait for a modal or active
G/R/S operation to finish. Browser-native tab shortcuts may take precedence;
use the desktop app or visible document tabs. Native text undo is preserved in
editable fields. Arrow keys in input fields keep native text and number editing; finish or
cancel an active transform before using camera or timeline arrows.

## Sun Direction Controls

Enable `Direction handles` in the lighting card, then select the source or
target in the viewport. Direct dragging selects a handle but does not move it.

| Selection | Shortcut | Result |
|-----------|----------|--------|
| **Sun source** | **G** | Translate source and target together without changing direction. |
| **Sun target** | **G** | Move only the target to aim the directional light. |
| **Either handle** | **R** | Rotate the target around the source pivot. Mouse rotation follows the same on-screen direction as atom rotation. |

Sun transforms support `X`/`Y`/`Z`, numeric input, `Enter`, and `Esc`.

## Visualization-Mode Replica Selection

In the default visualization mode, repeated supercell atoms are selectable by
click, Shift-click, box selection, element checkboxes, and `⌘A`/`Ctrl+A`. Replica
identities include their cell offset (for example `12@[1,0,0]`), so center,
distance, and angle measurements use the positions actually shown on screen.
For base-cell atoms, the inspector, viewport overlay, and retained Measure HUD
show both direct-coordinate and minimum-image-convention (MIC) values.
Interactive mode keeps replicas unselectable until `Set Supercell as Cell` is
used, preventing a display-only image from entering an atom edit.

The bottom `MEASURE` HUD is tied to the retained selection, not the mouse
pointer. Ordered selections are labeled `a1` through `a4`: two atoms measure
`a1-a2`, three measure the `a1-a2-a3` angle at `a2`, and four measure the
signed `a1-a2-a3-a4` torsion. Direct and MIC results are displayed together.
Five or more atoms show the selected total followed by stable per-label
counts.
Box selection uses a deterministic visible order. The separate Hover HUD
continues to update atom metadata as the pointer moves.
Click **Measure** to switch to the ruler cursor. Click atoms in sequence,
including repeat visits. Each segment shows a distance, every interior point
shows an angle, and a four-point path also shows a signed torsion. Click empty
space to clear the path. Use **Select atoms** for box selection.

Move and rotate snapping can be set in the right-side Transform section. A zero
increment keeps motion continuous; non-zero increments make mouse transforms step
in Angstrom or degree units.

During every atom rotation, the viewport shows the active pivot axis, a fixed
neutral start reference, and an amber reference that follows the current
rotation. Commensurate or magnetic candidates use separate cyan guides.

For a specific-atom pivot, select the moving atoms first, Shift-select the
pivot atom last, and choose **Active atom (last selected)** under
**Build → Transform selection**. The active atom remains at the pivot while the
selected geometry rotates around it. In a periodic cell, turn on
**Minimum image (MIC) for R and S** to rotate a fragment split by the cell
boundary as one piece.

## Saving

The Render workspace keeps structure-independent settings separate from project
state:

- **Export ASE Pickle** writes the current ASE structure for Python use,
  including labels, cell/PBC, constraints, portable arrays, and valid
  `SinglePointCalculator` results. It does not include visualization settings.
- **Export Preset** writes JSON containing bonds, appearance, camera, lighting,
  quality, overlays, display supercell, and visual translation, but no atomic
  coordinates.
- **Set Current as Default** stores reusable visual choices for new structures
  and tabs under the current OS user. **Restore App Defaults** warns before
  deleting that preference and leaves structure data untouched.
- **Save Project** writes the complete structure or trajectory, current frame,
  edited coordinates, cell/PBC, constraints, labels, cached standard calculator
  results, and visual setup. The default compact output is `.vase`; enable the
  interactive rendered view to change the output to a restorable `.html`.
- **Export HTML View** writes one offline view-only browser document with the
  exact Render area camera crop, scene, and trajectory controls. Guide
  defaults follow Objects visibility. The default file is a smaller
  view-only handoff, with optional complete `.vase` embedding.
- The **Save Project** dialog clearly reports `.vase` or `.html` before writing;
  HTML project output always includes complete `.vase` recovery.
- Save reuses a previously approved writable file handle. Save As selects a new
  target; on browsers without that capability, a download is a copy, not a
  silently retained overwrite target.

Start with `v_ase gui` to open an empty workspace, then use the top-bar **Open**
command to launch the operating system file picker and load a structure,
trajectory, `.vase`, or project-embedded HTML. Choose **Replace this tab**, **Add to
this trajectory**, or **Open in new tab** after selecting the file. Appending
`.vase` imports structures only; replacing or opening it in a new tab restores
the complete saved project.

## Constraint Behavior

- Confirmed transforms are committed through ASE with constraints enabled.
- `FixAtoms` remains immobile.
- `FixedLine` moves only along its direction.
- `FixedPlane` moves only within its plane.
- `FixScaled` follows its allowed fractional cell directions.
- Disable **Respect constraints** for unrestricted editing without removing the
  saved constraints.

`FixedLine` and `FixedPlane` guides remain visible without selecting the atom.
They stay local to each constrained atom and scale with its displayed radius.
Starting `G` on a FixedLine atom shows a longer direction guide through its
original position. Starting `G` on a FixedPlane atom shows a larger
translucent permitted-plane guide at its original position. Both clear when
the move is confirmed or canceled.

## Calculator Controls
- Repulsion controls live under **Build → Relaxation** and appear only in
  Edit mode with the built-in v_ase calculator.
- `CPU` is the default device. `CUDA` is enabled only when torch and CUDA are
  available in the Python environment.
- Pair distances in Å are the default cutoff definition; strength defaults to
  `1.0`. Each label pair has an independent on/off switch and repulsion onset,
  initialized from covalent radii without reading the visible-bond table.
- **Reference distances × multiplier** is the optional alternative. Its
  contact-distance multiplier scales covalent or van der Waals reference
  radii together; a disabled pair or `0 Å` distance remains inactive.
- Torch is optional; NumPy fallback is used when torch is not installed.

On desktop, **⌘W / Ctrl+W** closes the current document. Closing the last
document leaves an empty tab. Press the shortcut again from that tab to close
the window. Closing the last window quits the app. Unsaved documents offer
**Save**, **Discard changes** or **Cancel**. Browser and notebook workspaces keep their
empty internal tab. When the output camera is selected, **G/R/S** apply
to its position, orientation and frame scale; **Enter/Escape** commit/cancel.

**Command/Ctrl+F** opens command and control search across all workspaces.
Use arrows to choose a result, Enter to open it, and Escape to return.
