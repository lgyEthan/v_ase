"""Batch jobs keep frame identity, graph markers and scheduler resource limits."""
import json
from argparse import Namespace
from io import BytesIO
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import pytest
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
from PIL import Image

from v_ase.project import EditorSession, write_project_archive
from v_ase.render_batch import cpu_budget, frame_numbers
from v_ase.render_job import pack


def test_job_indices_and_scheduler_ceiling(monkeypatch):
    assert frame_numbers('0:6:2', range(6)) == [0, 2, 4]
    assert frame_numbers('all', {4: None, 7: None}) == [4, 7]
    assert frame_numbers('first', {4: None, 7: None}) == [4]
    for spec in ('1:1', '-1', '0:4:0', '1:8', '5'):
        with pytest.raises(ValueError):
            frame_numbers(spec, range(4))
    monkeypatch.setenv('SLURM_JOB_ID', '1')
    monkeypatch.delenv('SLURM_CPUS_PER_TASK', raising=False)
    assert cpu_budget(24) == 1
    monkeypatch.setenv('SLURM_CPUS_PER_TASK', '4')
    monkeypatch.setenv('V_ASE_RENDER_THREADS', '2')
    assert 1 <= cpu_budget(24) <= 2


def test_packed_job_contains_current_graph_and_shared_mesh(tmp_path):
    frames = []
    for i in range(3):
        atoms = Atoms('CuO', positions=[[0, 0, 0], [1.8 + .15*i, 0, 0]])
        atoms.calc = SinglePointCalculator(atoms, energy=float(i % 2))
        frames.append(atoms)
    project = tmp_path / 'energy.vase'
    settings = {'display': {'energyOverlay': {'visible': True}, 'showGrid': False,
                            'showAxes': False, 'showBonds': False}}
    write_project_archive(project, EditorSession('graph', atoms.copy(), atoms), settings,
                          frame_snapshot=(frames, 0))
    output = tmp_path / 'job.zip'
    pack(Namespace(project=project, output=output, width=640, height=400,
                   frames='all', fps=24, no_graphs=False, transparent=False))
    with ZipFile(output) as archive:
        meta = json.loads(archive.read('job.json'))
        assert [entry['index'] for entry in meta['frames']] == [0, 1, 2]
        assert {'render.py', 'render_spheres.py', 'render_gpu.cu'} <= set(archive.namelist())
        for script in ('render.slurm', 'render.pbs'):
            assert b'export V_ASE_RENDER_THREADS=1' in archive.read(script)
        layers = []
        meshes = []
        for i in range(3):
            root = ET.fromstring(archive.read(f'frame-{i:06}.xml'))
            meshes.append({node.get('src') for node in root.iter('include')})
            with Image.open(BytesIO(archive.read(f'layer-{i:06}.png'))) as image:
                assert image.size == (640, 400)
                assert image.getbbox() is not None
                layers.append(image.tobytes())
        assert len(set(layers)) == 3
        assert meshes[0] == meshes[1] == meshes[2]
        assert meshes[0] and meshes[0] <= set(archive.namelist())
