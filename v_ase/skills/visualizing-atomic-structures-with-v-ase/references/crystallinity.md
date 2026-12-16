# Local crystallinity

Use the GUI under **Analyze → Local crystallinity**, or import `local_crystallinity`
and `describe_frame` from `v_ase.crystallinity`. There is no dedicated semantic
or MCP command for these actions. Read the host frame with ASE, retain its
physical periodic cell and do not include visual replicas or overlays.

Start with `method="averaged", degree=6, neighbors="nearest", k=7`. For FCC
repeat with k=12 to check the full first shell. Use `neighbors="area"` with
`method="coherence"` for an area-weighted correlation. Voronoi needs
freud-analysis and PTM needs mdapy. In frame summaries retain valid counts,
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
