# Camera, projection and lighting

Use the camera to line up a view of the surface for a figure. You can do this in
either **View** or **Edit**. To change the orientation of a molecule in the saved
coordinates, [rotate the atoms](rotate.md).

## Find a useful view

| Control | Action |
| --- | --- |
| Middle-mouse drag | Orbit around the target |
| Shift + middle-mouse drag | Pan |
| Wheel | Zoom; atomic scale updates in pixels per Å |
| `X`, `Y`, `Z` outside a transform | Align to a canonical Cartesian view |
| Same axis key again from that exact pose | Flip to the opposite axis view |
| Camera toolbar arrows | View-relative tilt, orbit and roll |

New documents use orthographic projection. Change **Projection** in **Style →
Display & guides**. Orthographic projection gives the same pixels per Å at every depth. In perspective, the displayed physical scale applies at the camera target. Atoms closer to the camera appear larger. Use orthographic projection when comparing lengths directly in a figure.

**Fit view** frames the structure using the effective field of view, including
optical zoom in perspective.

Grid, Cartesian axes, lattice axes, cell and background have independent
display controls. The viewport camera toolbar starts open in a single row. Use
the right-hand chevron to fold it. The camera icon button fills with the accent
color when you look through the Render Area camera.
Navigating returns to the regular view. Enable
**Lock camera to viewport** to update the stored camera as you navigate.

## Example: show a surface from the side

Download {download}`cu5o4-labeled.extxyz <assets/examples/cu5o4-labeled.extxyz>`. Open it with **File → Open**, or run this in the folder containing the download:

```bash
v_ase gui cu5o4-labeled.extxyz
```

1. In View, press `X` to look along x. The slab thickness is visible.
2. Pan and zoom until the slab and oxide fit. Use the toolbar to tilt the view
   slightly if atoms overlap along the viewing direction.
3. Choose a white viewport background and hide the grid. Keep the unit cell
   visible when periodic geometry needs to be communicated.
4. For a polished sphere view, choose Studio Sun or Sun + Soft Shadow and
   adjust the Sun direction. Set an [image render area](render-images.md)
   before exporting; viewport size alone does not define output pixels.

```{figure} assets/readme_cu5o4_view_appearance.png
:alt: A tilted surface view reveals substrate and oxide layers.

A tilted surface view reveals substrate and oxide layers.
```


## Render camera and Sun

The render camera stores a position and orientation in the structure’s
world coordinates. Orbit the viewport to inspect the camera plane from the
side. The output framing stays fixed. **Lock camera to viewport** makes the
camera follow your viewpoint as you navigate. Unlock it to keep that framing
while inspecting the structure from another direction.

Turn on **Direction handles**. The Sun is the light source. Select it and
press **G** to translate both handles together and preserve the light
direction. Select the teal diamond and press **G** to move only the target.
Press **R** to rotate the direction around the source. Click to confirm.
Watch the shadows on the opposite side of the atoms.

## Lighting, quality, and theme

Viewport quality controls include antialiasing and atom smoothness. Lighting
supports the current modeling/studio choices, a user-controlled Sun, and
shadowed rendering where available. For output composition and physical scale, see [Render area](render-images.md#render-area).

The **System** appearance follows the browser/OS preference; explicit Light or
Dark persists locally. The independent palette offers Graphite (default), Slate,
Stone and Moss. These change interface colors only, preserving any saved
scientific background and export profile. Set the viewport background separately
in **Style → Display & guides**.

## Panel geometry and orthographic scale

The renderer occupies the visible stage. Opening/resizing the inspector changes
horizontal space without invoking Fit, translating atoms or changing camera
direction, target or pixels per Å. Width-only orthographic resizes keep the
vertical frustum and internal zoom exact. The semantic/export camera reports
`zoom: 1` for orthographic views because `ortho_scale` already contains the
effective world height; perspective zoom remains explicit.
