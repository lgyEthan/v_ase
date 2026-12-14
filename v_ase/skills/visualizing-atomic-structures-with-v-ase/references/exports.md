# Exports

## Contents

1. Image and scene artifacts
2. Editable data and geometry
3. Movies and tables
4. Coordination polyhedra

## Image and scene artifacts

In the GUI, wait for **Complete** before evaluating viewport lighting and
edges. A moving draft can have a lower pixel count. The Sun points toward
the teal target. Moving the source with G translates both handles. Moving
only the target changes the light direction.

`vase_render` and image export return exact camera, options, dimensions and a
connection-owned artifact URI. Omitted dimensions use the stored image profile.
Publication mode neutralizes transient selection appearance while keeping the
live selection; interactive mode preserves selected outlines. Borders can be
omitted explicitly. Check scene readiness first when a prior operation failed.

Use `vase_inspect_image` for actual final image content. A URI or successful call
is not a visual inspection. Native hosts embed `read_artifact(uri)` bytes as image
input; MCP performs that conversion itself. Never dump Base64 into text.

## Editable data and geometry

Use project export for the human-editable scientific document.
`.vase` retains shared or per-frame cell origins in its
manifest because ASE `.traj` alone drops `celldisp`. Use a project when the cell
guide's displacement matters on reopening. Settings store
reusable appearance without atom data. Portable HTML can be a lightweight view
or explicitly embed the project. Geometry exports (Blender, OBJ, 3DM) are scene
representations, not a replacement for complete scientific arrays/constraints.
The GUI Save action can reuse only a retained browser file handle or a private
session binding for the exact `.vase`/editable-HTML project opened from a
server path. External modifications to that source produce a conflict; use
Reload or Save As. A browser download is a copy, never an overwrite guarantee.
Save As adopts the new format and target only after a successful write.
One-off exports do not change the document's project destination.
The human **Style → Visual presets** panel groups portable JSON export/import
and **Apply to Open Tab…**. Transfer only to the explicitly selected tab in
the same window. Site indices, manual bond pairs, field layers and scientific
edit controls remain local. Undo in the destination tab restores its prior
visual settings.
Semantic `vase_export_settings` additionally records the document and
scientific identity. A matching snapshot can restore selection-bound visual
settings on that document. Other documents apply those files as portable
presets.
An editable HTML project opened in another internal tab keeps its HTML output
profile, including dimensions and physical px/Å framing. Renderer-page changes
to shared lighting, quality and output scale update that profile; Cancel in a
one-shot export dialog leaves the committed profile unchanged. Save waits for
pending physical application and playback/frame work before taking its snapshot.
The poster uses the stored output framing. Its encoding preserves the editing
view's framing, including with the output camera locked to the viewport.
Close and Replace use the same pending-science settlement decision; a failed
apply cannot silently close. Invalid scientific form drafts stop Save before
destination selection. Undo/Redo restores the HTML-specific project output
profile separately from the general image profile. Internal-tab reload and
successful Save As retain the correct format, profile and available target.
The workspace restores the latest committed visual/camera state even after a
clean Save or Save As; repeated unsaved edits stay dirty after child reload.
The parent workspace also restores an unsaved child visual snapshot and its
separate saved baseline after an internal-tab reload.
Adding, combining or removing a field changes the persisted scientific identity
even when that dataset is not visible.
The GUI Image, Video and Interactive HTML routes put their format-specific
draft controls beside the export action. Open Render → Renderer for Render Area,
scale, lighting, quality and overlay controls. Video shows container,
FPS, interpolation/MIC and an output-duration estimate. HTML's optional
embedded-project choice affects that export. After a GUI image export,
Save a copy in the result card writes the completed bytes to another destination.
The Image dialog can override the viewport device for Cycles. In the saved
GUI profile, `options.exportDevice` is `current`, `auto`, `cpu` or `gpu`.
Use `renderComputeDevice` for a one-off render. CPU rendering selects a thread
count automatically. Cancel or Esc stops a path-traced export before writing.
The progress card distinguishes sampling, encoding and writing.
Browser-handle Save checks the accepted file version again immediately before
writing, but ordinary browser handles are not an atomic compare-and-swap against
an arbitrary writer racing after that check.
Property-radius factors apply to GUI, interpolated video, offline HTML,
Blender ordinary/instanced animation, OBJ and 3DM geometry; missing scalar
values use the documented neutral factor. Inspect rendered frames, not just
serialized mapping definitions.
3DM requires its optional dependency. POSCAR and pickle follow their scientific
format limitations; unsupported constraints must remain explicit errors.

## Movies and tables

Video uses loaded trajectory frames and requested interpolation/FPS; interpolated
frames are not new physical simulation samples. Choose supported even dimensions
and opaque background. RDF, commensurate and registry CSV exports retain scientific
parameters and conventions. Read the focused export schema for exact options.
Semantic export results report the bare media type, such as `text/csv`.
The HTTP response and data URL may retain charset parameters; CSV bytes remain
UTF-8. Do not mistake those transport parameters for a different artifact format.

Produced artifact paths are unique. Only artifacts created by this connection
can be read through it, with content integrity checks. Preserve the user's
original files unless replacement was requested. No publication/upload follows
from an ordinary local export request.

## Coordination polyhedra

Standard Blender animation follows each frame's bonds and cell edges in
individual-object and instanced modes when atom labels and order match.
An explicitly empty manual bond list creates no bond objects.

Polyhedra rules are retained in projects and matching document snapshots. Exact image/video output
waits for current hull geometry, including interpolated positions and cells.
Offline HTML embeds per-frame hulls. OBJ and 3DM export real faces and edge
geometry with color/opacity; Blender carries per-frame geometry with a frame
handler. Atom-only formats do not carry coordination display settings.

Polyhedra exports retain completed ligand images and optional center–ligand
connectors with base indices/cell offsets, without adding physical atoms. Blender
animation updates sites, connectors, faces and edges together. Display repetition
uses the same centered cell offsets as the GUI (three cells: −1, 0, 1). Exact
2D shading is guaranteed by PNG/HTML; editable geometry uses its host renderer.

Animation export supports MOV, AVI and GIF. Choose inclusive zero-based
`startFrame`/`endFrame` to render a source interval and GIF `loop` for repeat.
A source interval of N frames at multiplier k produces (N-1)k+1 frames. The
editable-canvas output guide shows crop geometry, not a second rendered inset;
output lighting is applied at capture. Display DPI never resizes the encoder.

Insertion-region editing guides are excluded from image and movie captures,
even while placement is active; their interactive visibility is restored after
capture. Scientific constraint visuals instead follow Objects → Constraints.

Enabled stored-force layers refresh after physical edits and on project reload.
Wait for scene readiness before capture; missing data yields no arrows rather than
a permanently stale layer, and visualization never triggers force calculation.

The human Image inspector exposes the same committed size/framing profile used
by exact rendering, including px units, format, transparency and framing preview.
Its output summary updates with those dimensions. The actual scientific stage
excludes the inspector, so preview centering must not subtract that width again.
Orthographic cameras report `zoom: 1`; effective scale is already in `ortho_scale`.
Perspective zoom retains its normal meaning.

Offline HTML retains the selected Graphite/Slate/Stone/Moss interface palette and
System/Light/Dark appearance. Scientific background and export composition remain
independent. Legacy or malformed presentation metadata falls back to Dark and
Graphite; no arbitrary palette or attribute text is interpolated into the template.
