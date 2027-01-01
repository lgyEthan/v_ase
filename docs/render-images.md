# Render images

Open **Render → Image** and choose the output size, format and background. Click
**Preview framing** to see where the saved image will end. If the output is wider
than the viewport, check the edges of the crop. You can also set the scale in px/Å.
For lighting, camera and quality settings, expand **Advanced render settings** or
open **Render → Renderer**.

If the WebGL context is lost during capture, let the viewport recover and
check the scene before retrying. If the drawing buffer cannot supply the
requested dimensions, reduce the output size. A failed capture stops export.

## Example: export the styled Cu surface

Download {download}`cu5o4-labeled.extxyz <assets/examples/cu5o4-labeled.extxyz>` and follow the
[appearance example](appearance.md). Then:

1. Set the camera and open Render Area. Choose **1600 × 1000** pixels.
2. Adjust the frame until the whole oxide and the intended substrate layers fit.
3. Choose whether to include the unit cell, axes and grid; use a white or
   transparent background according to the destination.
4. Export PNG, open the saved image and check its dimensions and edges.
5. Save a project as well if you will refine the figure later.

```{figure} assets/readme_cu5o4_view_appearance.png
:alt: Use this surface composition as the input; the exported image excludes the surrounding GUI.

Use this surface composition as the input; the exported image excludes the surrounding GUI.
```


## Render lighting

1. Open **Render → Renderer** (or use `⌘Shift+A` on macOS, `Ctrl+Shift+A` on Windows/Linux). The sphere button in the canvas **View** menu opens the same lighting controls.
2. Choose **Modeling**, **Studio Sun**, **Sun + Soft Shadow**, **GPU Path Tracing**, or **Cycles**.
3. For the sun modes, adjust **Brightness**, source and target coordinates.
4. Close with **×**, **Escape**, or a click outside the panel.

These lighting settings apply to the live scene and exported images.

```{figure} assets/render-lighting-controls.png
:alt: Open Render Lighting controls above the Cu surface viewport, with the Renderer selector accessible outside the scrolling toolbar.
:width: 900px

The sphere button opens a separate panel; it remains clickable below the toolbar.
```

### Path tracing

**GPU Path Tracing** uses the graphics card and is ready to use when the graphics
driver supports it. **Cycles** is an optional renderer in the desktop app. It
offers **Auto**, **GPU only**, and **CPU only** under **Compute device**.
Auto runs a short comparison when a compatible GPU is available. It uses
the CPU if the GPU shows no clear speed advantage.

Move the view to get a quick draft. Pause to refine it at the target
viewport resolution. The lower-left status reports progress during rendering.
The draft may show coarse edges. **Complete** appears once the final viewport
image is ready. The viewport uses up to 1920 pixels on its longer side.
Use **Samples per pixel** to control the quality of an exported image.
On first use Cycles can spend several minutes preparing a GPU.

Click **Cancel** during
preparation or sampling to restore the previous renderer, or choose a different
renderer directly. If a graphics feature is unavailable or device allocation
fails, a message at the lower left identifies the cause and active renderer.

For a single frame or a trajectory with viewport plots, see
[Render on a compute node](server-rendering.md).

To render a still on the CPU while navigating in **Modeling**, open
**Export Image**. Under **Rendering**, choose **Cycles** and set **Compute
device** to **CPU only**. Set **Samples per pixel** and click **Export**.
**Renderer setting** follows the device selected for the viewport.

Cycles defaults to half the available logical CPUs, with a minimum of one
thread. The desktop app caps this at two threads and the Python viewer
at four. Set `V_ASE_RENDER_THREADS` before starting
v_ase to lower that ceiling. The progress card shows
the device, elapsed time and sample count. A time estimate appears when the
renderer has reported enough samples. Export finishes after the image is
encoded and saved. Choose **Cancel** or press **Esc** before writing begins
to return to the export dialog with your settings intact.

Cycles runs as a separate, optional renderer. For an Apple silicon disk
image with a PKG installer, select **Cycles renderer** when installing
v_ase or reopen **Install v_ase** later and check **Install Cycles renderer**. This works offline. On builds
that offer a separate download,
choose **Install Cycles…**. The desktop menu lists Cycles when it is installed
or available to enable or download. The Python package uses a standalone Cycles named by the `CYCLES`
environment variable or `--cycles PATH` (see [Server rendering](server-rendering.md)).

## Render Area

The render area defines the camera and crop used for image, video and HTML
output. Open **Render → Renderer → Render area & scale**, choose the output
width and height, and turn on the **Camera** icon to see the frame.

Type in **Output scale** to zoom the structure in the canvas and change the
output framing at the same time. This works in **Viewport** and **Physical
scale**, with the frame visible or hidden. Doubling px/Å doubles the projected
size in both views. In perspective, px/Å is measured at the camera target.

| Control | When to use it |
| --- | --- |
| **Camera icon** | Show or hide the camera and frame. Turning it on returns to the saved camera view. The viewport and Renderer icons control the same object. |
| **Align camera to current view** | Replace the output viewpoint with the view you have just arranged. |
| **Lock camera to viewport** | Adjust the composition while keeping the frame on screen. Turn it off to inspect or edit the structure from another angle without moving the output camera. |
| **Viewport** | Keep the camera's vertical span when the output height changes. The field shows the resulting output px/Å. |
| **Physical scale** | Keep the specified output px/Å when the output dimensions change. |
| **Copy viewport scale** in the export dialog | Use the current viewing scale as a starting point for a physical-scale export. |

With **Lock camera to viewport** off, hold the middle mouse button and
drag. As soon as the view turns, the outline of the saved frame appears
among the atoms. Click the camera icon again to return to the same shot.
Hiding the render area also releases the lock and keeps the saved composition.

### Move or resize the render area

Click the **Camera** badge on the frame, or the camera outline in the scene.
Press **G** to move, **R** to rotate or **S** to scale it; use **X/Y/Z** for an
axis constraint. **Enter** applies and **Esc** cancels. Camera transforms work in
View and Edit modes and do not change atom coordinates.

With **S**, an axis that projects into the frame changes its width or height
according to the projection. An axis along the camera's line of sight changes
magnification. **Fix ratio** in **Render area & scale** keeps width and height
proportional during an axis resize or a dimension edit. The option starts off.
With **Lock camera to viewport** enabled, moving, rotating, or changing
magnification keeps the frame in place while the scene moves within it.

### Choose what appears in the output

Use the visibility controls in **Scene** for atoms, bonds, cell, grid, axes and
constraints. The Atoms eye hides glyphs only and retains bonds and constraints.
These choices also apply to rendering. Constraint visibility is independent of
constraint enforcement.

Set **2D flat / 3D spheres** under **Style → Viewport** or the Renderer quality
controls. In flat mode, **Outline width** sets one stroke width in Å for the
atom rims and the bond edges. **Thickness** in Bonds sets the total ribbon
width. **Atom & bond segments** controls geometry quality in both modes.
Lighting and materials apply to 3D spheres.

Image opens with exact dimensions, framing, background and format. Video and
Interactive HTML expose their own format settings and export action. Open
**Render → Renderer** to set the Render Area, scale, lighting and quality.
With **Viewport** locked, zoom changes the framing inside a fixed rectangle.
With **Physical scale** locked, zoom resizes the rectangle on screen while
preserving the output pixels per Å. The lower-left status identifies the
compute device used by the renderer. GPU availability depends on the renderer
and hardware.

After saving an image, its filename appears beside the canvas. Smaller raster
outputs show a thumbnail. **Save a copy** writes the completed image to another
destination. Use the close button to dismiss the result.
Output scale is independent of atom size: changing px/Å magnifies the figure,
while changing atom radius changes the spheres themselves.

## Image output

Images support:

- optimized PNG;
- JPEG;
- lossless WebP; and
- a single-page 300 dpi PDF containing the rendered pixels.

Choose dimensions from 64 to 8192 pixels per side. PNG and WebP support a
transparent background; JPEG and PDF are opaque. The exported image uses the
render area rather than the size of the application window.


### Volumetric detail

With a scalar field loaded, set **Surface & plane detail** to **Full grid · 2048 px planes**. Isosurfaces use every source-grid interval. Visible planar sections are resampled with up to 2048 samples along their longer raster dimension. The export preserves the current level, smoothing, section orientation, repeats and any fixed color range. Use **Viewport detail** to export the visible meshes and textures directly.
