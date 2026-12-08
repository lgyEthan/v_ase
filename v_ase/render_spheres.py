"""GPU preview of opaque atom spheres in an orthographic v_ase job."""
from pathlib import Path
import ctypes
import shutil
import subprocess
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image


def build_kernel(device, directory, environment):
    output = Path(directory) / 'spheres.so'
    if device == 'HIP':
        command = ['hipcc', '-fPIC', '-x', 'hip', '--offload-arch=native']
    elif device == 'CUDA':
        command = ['nvcc', '-Xcompiler', '-fPIC', '-arch=native']
    else:
        raise ValueError('Sphere preview requires --device HIP or CUDA.')
    if not shutil.which(command[0]):
        raise RuntimeError(f'Load the module containing {command[0]} on the compute node.')
    subprocess.run([*command, '-O2', '-shared', str(Path(__file__).with_name('render_gpu.cu')),
                    '-o', str(output)], env=environment, check=True)
    function = ctypes.CDLL(str(output)).render
    ptr, number = ctypes.c_void_p, ctypes.c_int
    function.argtypes = [ptr, number, ptr, number, ptr, number, number, number, ptr]
    function.restype = number
    return function


def atom_tree(atoms):
    """Partition atom indices without duplicating their geometry."""
    nodes = []
    order = np.arange(len(atoms))

    def split(start, end):
        points = atoms[order[start:end], :4]
        center, radius = points[:, :3], points[:, 3:4]
        low = (center - radius).min(axis=0)
        high = (center + radius).max(axis=0)
        index = len(nodes)
        nodes.append(None)
        if end - start > 8:
            axis = np.argmax(high - low)
            mid = (start + end) // 2
            partition = np.argpartition(center[:, axis], mid - start)
            order[start:end] = order[start:end][partition]
            split(start, mid)
            split(mid, end)
            start = end = 0
        nodes[index] = (*low, *high, len(nodes), start, end)

    split(0, len(atoms))
    dtype = [(k, 'f4' if k < 'g' else 'i4') for k in 'abcdefghi']
    return np.array(nodes, dtype=dtype), atoms[order]


def render_spheres(kernel, xml, width, height, samples):
    root = ET.parse(xml)
    materials = {}
    for shader in root.findall('shader'):
        surface = shader.find('principled_bsdf')
        if surface is None:
            continue
        if float(surface.get('alpha')) < 1 or float(surface.get('transmission_weight')) > 0:
            raise ValueError('Transparent materials require Cycles.')
        materials[shader.get('name')] = [*map(float, surface.get('base_color').split()),
                                         float(surface.get('roughness')), float(surface.get('metallic'))]
    checked = set()
    atoms = []
    sun, strength = [0, 0, 1], [0, 0, 0]
    for element in root.findall('transform'):
        matrix = np.fromstring(element.get('matrix'), sep=' ').reshape(4, 4)
        camera = element.find('camera')
        if camera is not None:
            if camera.get('camera_type') != 'orthograph':
                raise ValueError('Choose an orthographic camera for sphere preview.')
            matrix[0] *= max(1, width / height)
            matrix[1] *= max(1, height / width)
            eye = matrix[:, :3].ravel()
            far = float(camera.get('farclip'))
            continue
        state = element.find('state')
        light = state.find('light')
        if light is not None:
            sun = matrix[2, :3]
            strength = list(map(float, light.get('strength').split()))
            continue
        name = state.find('include').get('src')
        if name not in checked:
            mesh = ET.parse(xml.with_name(name)).getroot().find('mesh')
            xyz = np.fromstring(mesh.get('P'), sep=' ').reshape(-1, 3)
            if not np.allclose(np.linalg.norm(xyz, axis=1), 1) or not np.allclose(xyz.min(0), -1, atol=.1):
                raise ValueError('Sphere preview needs round atoms. Hide bonds and surfaces or choose Cycles.')
            checked.add(name)
        radii = np.linalg.norm(matrix[:3, :3], axis=1)
        if not np.allclose(radii, radii[0]):
            raise ValueError('Nonuniformly scaled objects require Cycles.')
        atoms.append([*matrix[3, :3], radii[0], *materials[state.get('shader')]])
    nodes, spheres = atom_tree(np.asarray(atoms, dtype='f4'))
    camera = np.array([*eye, *sun, *strength, far], dtype='f4')
    output = np.empty((height, width, 4), dtype='uint8')
    status = kernel(nodes.ctypes.data, len(nodes), spheres.ctypes.data, len(atoms), camera.ctypes.data,
                    width, height, samples, output.ctypes.data)
    if status:
        raise RuntimeError(f'GPU render failed with device error {status}')
    return Image.fromarray(output)
