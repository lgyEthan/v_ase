# Local crystallinity

Keep the three historical axially adjusted Cu pairs separate from the eight
fixed-cell pairs. The latter measure preparation dependence at different
pressures. Use one summary per pair for an interval on the mean difference.

Use the GUI under **Analyze → Local crystallinity**, or import `local_crystallinity`
and `describe_frame` from `v_ase.crystallinity`. The read-only
`vase_calculate_crystallinity` query accepts a list of up to 32 zero-based
`frames` (16 with `detail=true`). Omit it for the current frame.
Use the returned revision to check consistency across batches. Retain the host's
physical periodic cell and do not include visual replicas or overlays.

Start with `method="averaged", degree=6, neighbors="nearest", k=12`. Check the first shell using the neighbor distance gaps. Partial shells can jump under small perturbations. Use `neighbors="area"` with
`method="coherence"` for an area-weighted correlation. Periodic Voronoi uses
double-precision SciPy with a checked image extent. Tiny faces can change
unweighted counts. PTM needs mdapy. In frame summaries retain valid counts,
tie counts, mean, quartiles and all settings. CSV uses zero-based indices.
Do not convert a score into a phase, crystal fraction or melting temperature
without an independent calibration. RMSD decreases for a closer template fit.
Clearing the panel restores the previous color scheme.

**Run trajectory** opens the mean and interquartile band above the current
frame's histogram in the viewport. Drag horizontally on the curve or focus it
and use the arrow keys, Home or End. The frame, histogram and atom colors
follow the timeline. Drag the title to move the plots, resize at the lower
right, or use **Dock in panel** and **Show in viewport**. The graphs and
their position are temporary. Use **Frames CSV** for summary statistics
and **Atoms CSV** for the current map.
