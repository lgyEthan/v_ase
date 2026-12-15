"""Image-resolved coordination checks, independent of the display lists."""
import math
from collections import Counter

import numpy as np
import pytest
from ase import Atoms
from ase.build import bulk
from ase.neighborlist import neighbor_list

from v_ase.polyhedra import automatic_rules, calculate_polyhedra


def mixed(axial=2.):
    return Atoms('TiO4N2', positions=[[0,0,0],[2,0,0],[-2,0,0],[0,2,0],[0,-2,0],
                                    [0,0,axial],[0,0,-axial]])


def calc(atoms, **options):
    rule = dict(id='one', centers={'indices':[0]}, **options)
    return calculate_polyhedra(atoms, [rule])


@pytest.mark.parametrize('method', ['covalent', 'voronoi', 'crystalnn', 'distance', 'exact'])
def test_mixed_ligands_and_ideal_octahedron(method):
    atoms = mixed()
    rule = automatic_rules(atoms)[0]
    rule['method'] = method
    if method == 'exact':
        rule['explicit'] = [{'center':0,'vertices':[{'index':i} for i in range(1,7)]}]
    result = calculate_polyhedra(atoms,[rule])
    assert result['centerCount'] == result['polyhedronCount'] == 1
    site, = result['polyhedra']
    assert site['hullVertexCount'] == site['neighborCount'] == 6
    assert Counter(v['element'] for v in site['vertices']) == {'O':4,'N':2}
    assert site['referenceShape'] == 'octahedron' and not site['warnings']
    assert site['volume'] == pytest.approx(32/3)
    assert site['area'] == pytest.approx(16*math.sqrt(3))
    assert site['quadraticElongation'] == pytest.approx(1.)
    assert site['bondAngleVariance'] == pytest.approx(0.)
    assert site['distortionIndex'] == pytest.approx(0.)


def test_pair_specific_limits_and_distinct_centers_across_rules():
    atoms = mixed(2.87)
    atoms += Atoms('O', positions=[[2.,2.,.4]])  # 2.857 Å, outside Ti–O but inside Ti–N
    rules = automatic_rules(atoms)
    assert len(rules) == 1
    data = calculate_polyhedra(atoms, rules + [dict(rules[0], id='duplicate')])
    assert data['centerCount'] == 1 and data['ruleCenterCount'] == 2
    assert {v['index'] for v in data['polyhedra'][0]['vertices']} == set(range(1,7))


def test_distorted_sites_use_observed_lengths_and_do_not_impose_ideal_geometry():
    a = mixed(2.5)
    before = a.positions.copy()
    p, = calc(a, maxDistance=3)['polyhedra']
    avg = 13/6
    assert p['distortionIndex'] == pytest.approx((4*(avg-2)+2*(2.5-avg))/(6*avg))
    assert p['quadraticElongation'] == pytest.approx((4*4+2*6.25)/(6*10**(2/3)))
    assert p['bondAngleVariance'] == pytest.approx(0)
    np.testing.assert_array_equal(a.positions,before)
    # Move one axis by ten degrees. Two of the twelve edge angles change.
    a.positions[5] = 2.5*np.array([np.sin(np.pi/18),0,np.cos(np.pi/18)])
    p, = calc(a,maxDistance=3)['polyhedra']
    assert p['bondAngleVariance'] == pytest.approx(200/11)


def test_nonvertex_and_outside_warnings_and_unsupported_geometry():
    a = mixed() + Atoms('O', positions=[[.5,0,0]])
    p, = calc(a,maxDistance=3)['polyhedra']
    assert (p['neighborCount'], p['hullVertexCount']) == (7,6)
    assert p['warnings'] == ['nonvertex-neighbors']
    assert p['quadraticElongation'] is p['bondAngleVariance'] is None
    a = mixed()
    a.positions[0] = [3,0,0]
    p, = calc(a,maxDistance=6)['polyhedra']
    assert 'center-outside-hull' in p['warnings']
    assert p['referenceShape'] is None
    # Six vertices on a triangular prism do not make an octahedron.
    xyz = [[math.cos(t), math.sin(t), z] for z in (-1,1) for t in (0,2*math.pi/3,4*math.pi/3)]
    p, = calc(Atoms('TiO6',positions=[[0,0,0], *xyz]),maxDistance=2)['polyhedra']
    assert p['bondAngleVariance'] is p['quadraticElongation'] is None


def test_periodic_self_sharing_and_volume_in_primitive_perovskite():
    a = 3.905
    atoms = Atoms('TiSrO3',scaled_positions=[[.5,.5,.5],[0,0,0],[.5,.5,0],[.5,0,.5],[0,.5,.5]],cell=[a]*3,pbc=True)
    for method in ('covalent','crystalnn','voronoi'):
        p, = calc(atoms,method=method,ligands={'elements':['O']})['polyhedra']
        assert p['volume'] == pytest.approx(a**3/6)
        assert p['sharingCounts'] == {'corner':6}
        assert {tuple(s['cellOffset']) for s in p['sharing']} == set(map(tuple, np.r_[np.eye(3),-np.eye(3)]))
        assert all(s['center']==0 for s in p['sharing'])


@pytest.mark.parametrize('n,kind',[(1,'corner'),(2,'edge'),(3,'face')])
def test_shared_faces_and_edges(n,kind):
    xyz = [[0,0,0],[2,2,2],[2,0,0],[0,2,0],[0,0,2],[-1,-1,-1],[3,3,0],[3,0,3],[0,3,3]]
    a = Atoms('Ti2O7',positions=xyz)
    groups = [{'center':i,'vertices':[{'index':v} for v in indices]}
              for i,indices in enumerate([[2,3,4,5], list(range(2,2+n))+list(range(6,10-n))])]
    result = calculate_polyhedra(a,[dict(id='x',centers={'indices':[0,1]},explicit=groups)])
    for p in result['polyhedra']:
        assert p['sharingCounts'] == {kind:1}


def test_open_voronoi_cells_are_reported_and_not_artificially_closed():
    atoms = mixed()[:-1]
    for method in ('voronoi','crystalnn'):
        data = calc(atoms,method=method)
        assert not data['polyhedra']
        assert data['diagnostics'][0]['neighborCount'] is None
        assert data['diagnostics'][0]['status']=='open-voronoi-cell'


def test_periodic_mixed_sites_match_ase_cutoffs():
    a = mixed(2.1)
    a.set_cell([[7.,0,0],[1.1,7.,0],[0,0,8.]])
    a.pbc = [True,True,False]
    a.positions[1] += a.cell[1]-2*a.cell[0]
    i,j,s = neighbor_list('ijS', a, {('Ti','O'):2.825, ('Ti','N'):2.8875})
    expected = {(k,tuple(shift)) for c,k,shift in zip(i,j,s) if c==0}
    p, = calculate_polyhedra(a,automatic_rules(a))['polyhedra']
    assert {(v['index'],tuple(v['cellOffset'])) for v in p['vertices']} == expected


def test_crystalnn_and_voronoi_match_independent_reference():
    pytest.importorskip('pymatgen.core')
    from pymatgen.core import Structure
    from pymatgen.analysis.local_env import CrystalNN, VoronoiNN
    for a in [bulk('NaCl','rocksalt',a=5.64),bulk('Fe','bcc',a=2.86),bulk('Si','diamond',a=5.43)]:
        struct = Structure(a.cell.array,a.get_chemical_symbols(),a.get_scaled_positions(wrap=False))
        for method, ref in [('crystalnn',CrystalNN()),('voronoi',VoronoiNN())]:
            p, = calc(a,method=method)['polyhedra']
            expected = {(v['site_index'], tuple(v['image'])) for v in ref.get_nn_info(struct,0)}
            assert {(v['index'],tuple(v['cellOffset'])) for v in p['vertices']} == expected


@pytest.mark.parametrize('file,count', [
    ('SrTiO3_primitive.traj',18),('IrO2_polyhedra.extxyz',144),
    ('IrO2_110_polyhedra.extxyz',270),('vermiculite.cif',136)])
def test_all_568_automatic_neighbors_match_ase(file, count):
    from pathlib import Path
    from ase.io import read
    from v_ase.io import read_structure_frames
    root = Path(__file__).resolve().parents[1]
    if file.endswith('.cif'):
        atoms = read_structure_frames(root/'tests/fixtures'/file)[0]
    else:
        atoms = read(root/'docs/assets/examples'/file)
    result = calculate_polyhedra(atoms,automatic_rules(atoms))
    limits = {('Ti','O'):2.825,('Ir','O'):2.5875,('Sr','O'):3.2625,('Si','O'):2.2125,('Mg','O'):2.5875}
    i,j,s = neighbor_list('ijS',atoms,limits)
    expected = {(c,k,tuple(shift)) for c,k,shift in zip(i,j,s) if atoms[c].symbol!='O'}
    observed = {(r['center'],v['index'],tuple(v['cellOffset'])) for r in result['polyhedra'] for v in r['vertices']}
    assert observed == expected
    assert len(observed)==count==result['vertexCount']


@pytest.mark.parametrize('method',['crystalnn','voronoi'])
def test_slab_exposed_centers_do_not_acquire_fictitious_caps(method):
    atoms = Atoms('Cu',positions=[[0,0,0]],cell=[2,2,0],pbc=[True,True,False])
    data = calc(atoms,method=method)
    assert data['diagnostics'][0]['status']=='open-voronoi-cell'
    assert data['diagnostics'][0]['neighborCount'] is None
