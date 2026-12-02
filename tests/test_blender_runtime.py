from pathlib import Path
import shutil
import subprocess

import numpy as np
from ase import Atoms
from PIL import Image
import pytest

from v_ase.export import _blender_script, _display_bonds, export_blender_response
from v_ase.serialization import atoms_to_json
from v_ase.session import EditorSession


MACOS_BLENDER = Path("/Applications/Blender.app/Contents/MacOS/Blender")
BLENDER = shutil.which("blender") or (str(MACOS_BLENDER) if MACOS_BLENDER.exists() else None)


def test_export_preserves_an_empty_manual_bond_list():
    data = atoms_to_json(Atoms("CO", positions=[[0, 0, 0], [1.1, 0, 0]]))
    assert len(_display_bonds(data, {"bondMode": "auto"})) == 1
    assert _display_bonds(data, {"bondMode": "manual", "manualBondPairs": []}) == []
    assert _display_bonds(data, {"bondMode": "auto"}, []) == []


@pytest.mark.skipif(BLENDER is None, reason="Blender executable is not available")
@pytest.mark.parametrize("mode", ["objects", "instanced"])
def test_exported_blender_animation_tracks_bond_and_cell_geometry(tmp_path, mode):
    frames = [
        Atoms("CO", positions=[[0, 0, 0], [distance, 0, 0]], cell=[length, 5, 5], pbc=True)
        for distance, length in ((1.1, 5), (1.4, 6), (3.4, 7))
    ]
    session = EditorSession("blender-geometry", frames[0].copy(), frames[0].copy(),
                            trajectory_frames=frames)
    response = export_blender_response(session, {
        "display": {
            "bondMode": "auto", "blenderExportMode": mode, "showBonds": True,
            "bondColorMode": "custom", "bondStyle": "cylinder",
        },
    })
    path = Path(response.path)
    with path.open("a") as script:
        script.write("""
for frame, expected_center, expected_cell in ((1, 0.55, 5), (2, 0.7, 6), (3, None, 7), (1, 0.55, 5)):
    bpy.context.scene.frame_set(frame)
    bonds = [obj for obj in bpy.context.scene.objects if obj.name.startswith("bond_")]
    if expected_center is None:
        assert not bonds
    else:
        assert len(bonds) == 1
        bond = bonds[0]
        if bond.type == 'CURVE':
            points = bond.data.splines[0].points
            center = (points[0].co.x + points[1].co.x) / 2
        else:
            center = bond.location.x
        assert abs(center - expected_center) < 1e-5, (center, expected_center)
    cell = bpy.data.objects["unit_cell_edges"]
    extent = max(point.co.x for edge in cell.data.splines for point in edge.points)
    assert abs(extent - expected_cell) < 1e-5, (extent, expected_cell)
other_scene = bpy.data.scenes.new("Unrelated")
other_scene.frame_set(2)
assert STANDARD_FRAME == 0
assert bpy.data.objects["unit_cell_edges"] == cell
assert not other_scene.objects
""")
    try:
        result = subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
             "--python", str(path)], cwd=tmp_path, capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        path.unlink()


@pytest.mark.skipif(BLENDER is None, reason="Blender executable is not available")
def test_generated_scene_renders_principled_atom_colors_bonds_cell_and_sun(tmp_path):
    atoms = Atoms(
        "CuO",
        positions=[[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]],
        cell=[5.0, 5.0, 5.0],
        pbc=True,
    )
    data = atoms_to_json(atoms)
    moved = atoms.copy()
    moved.positions += [0.3, 0.2, 0.1]
    data["frames"] = [atoms_to_json(atoms), atoms_to_json(moved)]
    data["display"] = {
        "showBonds": True,
        "bondStyle": "cylinder",
        "bondThickness": 0.18,
        "bondColorMode": "split",
        "labelColors": {"Cu": "#c47a2c", "O": "#e51c23"},
        "labelMaterials": {"Cu": "metal", "O": "rubber"},
        "labelOpacities": {"Cu": 0.75},
        "lightingMode": "studio-shadow",
    }
    data["bonds"] = [{
        "i": 0,
        "j": 1,
        "start": [0.0, 0.0, 0.0],
        "end": [2.0, 0.0, 0.0],
        "length": 2.0,
    }]
    data["camera"] = {
        "position": [7.0, -9.0, 6.0],
        "target": [1.0, 0.0, 0.0],
        "projection": "orthographic",
        "ortho_scale": 7.0,
    }
    data["lighting"] = {
        "mode": "studio-shadow",
        "intensity": 3.4,
        "position": [7.0, -9.0, 12.0],
        "target": [1.0, 0.0, 0.0],
        "color": [1.0, 0.9, 0.8],
    }

    render_path = tmp_path / "render.png"
    script_path = tmp_path / "scene.py"
    validation = f'''
scene = bpy.context.scene
atom_materials = [mat for mat in bpy.data.materials if mat.name.startswith("atom ")]
assert len(atom_materials) == 2
for mat in atom_materials:
    assert mat.use_nodes
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    assert bsdf is not None
    color = bsdf.inputs["Base Color"].default_value
    assert max(color[:3]) - min(color[:3]) > 0.10
    if mat.name.startswith('atom Cu'):
        assert abs(color[0] - 0.5520114) < 1e-5
        assert abs(bsdf.inputs['Roughness'].default_value - 0.18) < 1e-5
        assert abs(bsdf.inputs['Metallic'].default_value - 0.90) < 1e-5
        assert abs(bsdf.inputs['Alpha'].default_value - 0.75) < 1e-5
    else:
        assert abs(bsdf.inputs['Roughness'].default_value - 0.88) < 1e-5
sun = bpy.data.objects.get("v_ase_studio_sun")
assert sun is not None and sun.data.type == "SUN"
assert sun.data.use_shadow
assert abs(sun.data.energy - 3.4) < 1e-5
assert tuple(round(value, 6) for value in sun["v_ase_target"]) == (1.0, 0.0, 0.0)
assert bpy.data.objects.get("v_ase_sun_source") is not None
assert bpy.data.objects.get("v_ase_sun_target") is not None
source = bpy.data.objects["v_ase_sun_source"]
target = bpy.data.objects["v_ase_sun_target"]
assert tuple(round(value, 6) for value in source.location) == (7.0, -9.0, 12.0)
assert tuple(round(value, 6) for value in target.location) == (1.0, 0.0, 0.0)
bpy.context.view_layer.update()
evaluated_sun = sun.evaluated_get(bpy.context.evaluated_depsgraph_get())
actual_direction = (evaluated_sun.matrix_world.to_quaternion() @ Vector((0, 0, -1))).normalized()
expected_direction = (target.matrix_world.translation - source.matrix_world.translation).normalized()
assert (actual_direction - expected_direction).length < 1e-5
atom_groups = [obj for obj in bpy.data.objects if obj.get("v_ase_atom_group")]
assert len(atom_groups) == 2
assert sum(int(obj.get("v_ase_atom_count", 0)) for obj in atom_groups) == 2
assert all(any(mod.type == "NODES" for mod in obj.modifiers) for obj in atom_groups)
assert all(obj.data.shape_keys is not None and len(obj.data.shape_keys.key_blocks) == 3 for obj in atom_groups)
scene.frame_set(2)
bpy.context.view_layer.update()
for group in atom_groups:
    atom_index = int(group.data.attributes["atom_index"].data[0].value)
    actual = group.data.shape_keys.key_blocks["frame_00002"].data[0].co
    expected = Vector({moved.positions.tolist()!r}[atom_index])
    assert (actual - expected).length < 1e-5
scene.frame_set(1)
assert bpy.data.objects.get("unit_cell_edges") is not None
assert len([obj for obj in bpy.data.objects if obj.name.startswith("bond_group_")]) == 2
scene.render.resolution_x = 320
scene.render.resolution_y = 240
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = {str(render_path)!r}
bpy.ops.render.render(write_still=True)
'''
    script_path.write_text(_blender_script(data) + validation, encoding="utf-8")

    result = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    blender_log = result.stdout + "\n" + result.stderr
    assert result.returncode == 0, blender_log
    assert "Traceback (most recent call last)" not in blender_log, blender_log
    assert render_path.exists() and render_path.stat().st_size > 1_000

    pixels = np.asarray(Image.open(render_path).convert("RGB"), dtype=np.int16)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    assert int(np.count_nonzero(chroma > 24)) > 100


@pytest.mark.skipif(BLENDER is None, reason="Blender executable is not available")
@pytest.mark.parametrize("mode", ["objects", "instanced"])
def test_blender_radius_mapping_changes_per_frame_without_radius_groups(tmp_path, mode):
    atoms = Atoms("H2", positions=[[0, 0, 0], [2, 0, 0]])
    data = atoms_to_json(atoms)
    data["display"] = {"showBonds": False, "blenderExportMode": mode}
    data['camera'] = {
        'position': [0, 0, 8], 'target': [0, 0, 0], 'up': [1, 0, 0],
        'width': 900, 'height': 600, 'fov': 49.0, 'zoom': 1.8,
        'projection': 'orthographic' if mode == 'objects' else 'perspective',
        'ortho_scale': 4,
    }
    data["atom_radius_factors"] = [0.0, 1.0]
    first = atoms_to_json(atoms)
    second = atoms_to_json(atoms)
    first["atom_radius_factors"] = [0.0, 1.0]
    second["atom_radius_factors"] = [1.0, 0.5]
    data["frames"] = [first, second]
    validation = '''
from bpy_extras.object_utils import world_to_camera_view

scene = bpy.context.scene
assert (scene.render.resolution_x, scene.render.resolution_y) == (900, 600)
origin = world_to_camera_view(scene, scene.camera, Vector((0, 0, 0)))
projection = world_to_camera_view(scene, scene.camera, Vector((1, 0, 0)))
view_height = 4 if scene.camera.data.type == 'ORTHO' else 16 * math.tan(math.radians(49) / 2) / 1.8
assert abs(origin.x - 0.5) < 1e-6 and abs(origin.y - 0.5) < 1e-6
assert abs(projection.x - 0.5) < 1e-6 and abs(projection.y - 0.5 - 1 / view_height) < 1e-6
scene.frame_set(1)
if BLENDER_OBJECT_MODE == "objects":
    atom_objects = [bpy.data.objects[f"atom_{index:04d}_H"] for index in range(2)]
    assert all(obj.data.polygons and all(p.use_smooth for p in obj.data.polygons) for obj in atom_objects)
    assert abs(atom_objects[0].scale.x) < 1e-8
    assert abs(atom_objects[1].scale.x - get_atom_radius(1, FRAMES[0])) < 1e-8
    scene.frame_set(2)
    assert abs(atom_objects[0].scale.x - get_atom_radius(0, FRAMES[1])) < 1e-8
    assert abs(atom_objects[1].scale.x - get_atom_radius(1, FRAMES[1])) < 1e-8
else:
    groups = [obj for obj in bpy.data.objects if obj.get("v_ase_atom_group")]
    assert len(groups) == 1
    group = groups[0]
    radii = [point.value for point in group.data.attributes["radius"].data]
    assert abs(radii[0]) < 1e-8
    assert abs(radii[1] - get_atom_radius(1, FRAMES[0])) < 1e-7
    scene.frame_set(2)
    radii = [point.value for point in group.data.attributes["radius"].data]
    assert abs(radii[0] - get_atom_radius(0, FRAMES[1])) < 1e-7
    assert abs(radii[1] - get_atom_radius(1, FRAMES[1])) < 1e-7
    tree = group.modifiers[0].node_group
    output = next(node for node in tree.nodes if node.type == 'GROUP_OUTPUT')
    input_socket = output.inputs['Geometry']
    instance_socket = input_socket.links[0].from_socket
    realize = tree.nodes.new('GeometryNodeRealizeInstances')
    tree.links.new(instance_socket, realize.inputs['Geometry'])
    tree.links.new(realize.outputs['Geometry'], input_socket)
    mesh = group.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert mesh.polygons and all(p.use_smooth for p in mesh.polygons)
'''
    script_path = tmp_path / f"mapped_{mode}.py"
    script_path.write_text(_blender_script(data) + validation, encoding="utf-8")
    result = subprocess.run(
        [BLENDER, "--background", "--factory-startup", "--python", str(script_path)],
        cwd=tmp_path, capture_output=True, text=True, timeout=90, check=False,
    )
    log = result.stdout + "\n" + result.stderr
    assert result.returncode == 0, log
    assert "Traceback (most recent call last)" not in log, log
