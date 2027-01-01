# Export structures and 3D scenes

For another calculation, save the atom positions and cell as POSCAR or ASE Pickle
from **File**. For a model you can open in Blender or Rhino, go to **Render →
Geometry** and choose a scene format.

## Structure and data output

For POSCAR, selective dynamics fixes **Direct** components even when
coordinates are written in Cartesian form. The exporter tests the allowed
displacements in the actual cell. It stops if a direction or restraint
cannot be represented. Check the reloaded degrees of freedom before
restarting a constrained calculation.

| Output | Contents and intended use |
| --- | --- |
| POSCAR | Current physical ASE structure in VASP format |
| ASE Pickle | Current `Atoms`, labels, constraints, arrays, and safe stored calculator results |
| RDF CSV | Radius, total distribution, and requested label-pair curves |
| Commensurate CSV | Candidate angles/matrices, area ratios, residual strain, search metadata |
| Registry CSV | Complete translation grid, plane basis, Cartesian vectors, metric values |

The CLI `-o/--output` path writes the finalized physical structure through ASE;
`--output-format` overrides ambiguous output detection.

## Example: continue a surface figure in Blender

1. Open and style the [oxide/support example](bonds.md).
2. Choose Blender export and optimized label-group geometry.
3. Include the camera, bonds, cell or trajectory only as needed.
4. Import in Blender and inspect the atom groups, material mapping and camera.
5. For a simulation instead, export the ASE structure and verify chemical
   elements, physical atom count, cell and PBC. Display replicas are not atoms.

```{figure} assets/readme_bonds.png
:alt: Source oxide/support figure before export; this screenshot is from v_ase, not Blender.

Source oxide/support figure before export; this screenshot is from v_ase, not Blender.
```


## 3D scene output

### Blender

The generated Python scene carries atom and bond materials, visible cell
repetitions, the current trajectory frame and Sun settings. Its camera follows
the visible Render Area when enabled and the viewport otherwise. The exported
camera keeps the framing, roll and zoom in either projection. Both optimized
instances and individual atom objects use Shade Smooth. Graph overlays are
omitted from the Blender scene. Use individual objects for atom-by-atom edits.
Blender uses its own material and lighting renderer for the resulting scene.

**Render → Geometry → Blender** downloads
`v_ase_blender_scene.py`. In Blender's Scripting workspace, open that file in the
Text Editor and choose **Run Script**. Run generated scripts only from trusted
projects. The export sets up the scene; use a new Blender file if you have an
unrelated scene open.

The water object, `v_ase_water_surface`, is an editable mesh with smooth normals,
color, opacity, roughness and lit/unlit material. Its physical mesh matches the
viewport's density grid, smoothing and subdivision. Only displayed water copies
are included; hidden molecular atoms/bonds stay hidden, while ions and solids
remain atomistic. Source coordinates and molecule IDs are unchanged.

For trajectories, scrub Blender's timeline after running the script to see the
water surface change with each frame. Save a `.blend` for a static editable scene. To resume
procedural trajectory playback after reopening, run the generated script again;
the animation is not baked as independent mesh objects for every frame.

Export rejects more than four million refined water triangles in a frame or two
million combined surface vertices/sites across animation frames. Lower water
subdivision, repetitions, or export a shorter source trajectory. The scientific
isovalue is not automatically altered. Blender needs neither ASE nor a running
v_ase server to run the generated file.

For a field isosurface or planar section, use v_ase image export. The Blender
script does not carry these scalar-field geometries. In a trajectory without
water, polyhedra, displayed repetitions or explicit bond bridges, the standard
Blender path animates atoms with matching labels and order. Bonds and cell
edges follow the saved frames. Constraint glyphs show the frame active at
export. Run the generated script again after reopening to restore its timeline
handlers. To export a scene
with no bonds, turn off **Show Bonds**. An empty manual bond list with bonds
visible can acquire distance-based bonds during 3D export.

### OBJ/MTL

OBJ export is a static scene packaged with MTL plus camera/metadata sidecar
information. It has no optional Python dependency.

### Rhino 3DM

The 3DM file contains atom and bond instances, metadata, materials and saved
views. The desktop app includes the exporter. For Python, install the Rhino
extra to use rhino3dm 8 or 9:

```bash
python -m pip install "v_ase-gui[rhino]"
```
