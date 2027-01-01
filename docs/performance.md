# Working with large structures and grids

Choose **View only** to inspect a large trajectory. Some formats load frames
on demand. Switching to **Edit structure** loads the frames into memory so
they can be changed. Use an input frame range if you only need part of a
trajectory. See [Open files and trajectories](data-input.md).

## Keep navigation responsive

- Reduce the display repetitions in **Style → Cell**. This changes the
  viewport without changing the stored unit cell.
- Hide bonds, grid layers or graphs you are not using. Use **Modeling** lighting
  while navigating and set the output lighting before rendering.
- Lower **Atom & bond segments** for an overview and raise the setting when
  preparing a close-up. Keep browser hardware acceleration enabled.

## Display large scalar fields

Use FP32 when its precision is sufficient. Import in FP64 when differences
between large, nearly equal values matter. To lighten an isosurface, increase
its sampling step or reduce mesh refinement. The integral and field
arithmetic still use the stored grid.

[Field processing and precision](field-processing.md) ·
[Isosurface controls](isosurfaces.md) ·
[Image output](render-images.md)

## Trajectory precision and playback

The browser requests double-precision positions for both the initial trajectory
cache and individual streamed frames. Binary API clients should set
`precision=float64` for quantitative work. The default binary preview uses
float32, which can merge nearby coordinates far from the origin.

Playback subtracts frame loading time from the requested frame interval.
Slow rendering can still reduce the achieved rate. **Skip** controls which
frames are displayed. Use the saved time interval for transport analysis.
