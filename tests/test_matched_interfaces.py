"""Crystal and slab regressions with independent geometric reference values."""

import asyncio
from itertools import product
from pathlib import Path

import numpy as np
import pytest
from ase import Atoms
from ase.io import read
from fastapi import HTTPException

from v_ase import server
from v_ase.commensurate import find_lattice_matches, commensurate_csv
from v_ase.neighbors import minimum_cross_distance
from v_ase.session import EditorSession, sessions

EXAMPLES = Path(__file__).resolve().parents[1] / 'docs' / 'assets' / 'examples'
XY = [True, True, False]


def match(host, guest, **options):
    return find_lattice_matches(
        host.cell, host.pbc, guest.cell, guest.pbc,
        host_atom_count=len(host), guest_atom_count=len(guest), **options,
    )['candidates']


def hex_cell(a, height=20):
    return np.array([[a, 0, 0], [a / 2, a * np.sqrt(3) / 2, 0], [0, 0, height]])


@pytest.mark.parametrize('periodic', [True, False])
def test_slab_coordinates_are_not_wrapped_in_z(periodic):
    pbc = [True, True, periodic]
    h = Atoms('Cu', positions=[[0, 0, 3]], cell=[4, 4, 20], pbc=pbc)
    g = Atoms('N', positions=[[0, 0, -1]], cell=[4, 4, 10], pbc=pbc)
    row = match(h, g, max_area_ratio=1)[0]
    for offset, options in [([0, 0, 7], {}), ([0, 0, 0], dict(guest_gap=3))]:
        result = server.materialize_host_guest_atoms(h, g, row, offset, **options)
        np.testing.assert_allclose(result.positions[:, 2], [3, 6])
        np.testing.assert_equal(result.pbc, pbc)
        assert result.get_distance(0, 1, mic=True) == pytest.approx(3)
    np.testing.assert_equal(g.positions[0], [0, 0, -1])


def test_overlapping_periodic_images_block_apply_without_consuming_guest(monkeypatch):
    h = Atoms('Cu', cell=[4, 4, 3], pbc=True)
    g = Atoms('O', cell=[4, 4, 10], pbc=True)
    sid = 'collision'
    session = EditorSession(sid, h.copy(), h.copy())
    session.commensurate_guest_atoms = g
    monkeypatch.setitem(sessions, sid, session)
    opts = dict(mode='host-guest', max_area_ratio=1, guest_gap=3, show_atoms=True)
    opts['candidate'] = server._run_commensurate_search(session, opts)['candidates'][0]
    preview = asyncio.run(server.preview_commensurate_supercell(sid, opts))
    assert not preview['materialization_supported']
    assert preview['preview']['interface']['minimum_distance'] == pytest.approx(0)
    with pytest.raises(HTTPException) as err:
        asyncio.run(server.apply_commensurate_supercell(sid, opts))
    assert err.value.status_code == 400 and 'overlap' in err.value.detail
    assert session.commensurate_guest_atoms is g and len(session.working_atoms) == 1
    opts['cell_height'] = 3.5
    checks = asyncio.run(server.preview_commensurate_supercell(sid, opts))['preview']['interface']
    assert len(checks['warnings']) == 2
    del opts['cell_height']
    opts['vacuum'] = 12
    result = asyncio.run(server.preview_commensurate_supercell(sid, opts))
    assert result['materialization_supported'] and not result['preview']['interface']['warnings']
    asyncio.run(server.apply_commensurate_supercell(sid, opts))
    assert session.working_atoms.cell[2, 2] == pytest.approx(15)
    assert session.working_atoms.get_distance(0, 1, mic=True) == pytest.approx(3)


@pytest.mark.parametrize('pbc', [XY, [True, True, True], [False, True, True]])
def test_interface_mic_matches_explicit_translations(pbc):
    rng = np.random.default_rng(665)
    shifts = np.array(list(product(*(range(-6, 7) if p else [0] for p in pbc))))
    for _ in range(12):
        cell = np.diag([4., 5., 6.]) + rng.uniform(-1., 1., (3, 3))
        h, g = rng.uniform(-1, 2, (2, 5, 3)) @ cell
        delta = h[:, None, None] - g[None, :, None] - (shifts @ cell)
        assert minimum_cross_distance(h, g, cell, pbc) == pytest.approx(
            np.linalg.norm(delta, axis=-1).min(), abs=1e-10
        )


@pytest.mark.parametrize('name,angle,area,mult,edge,atoms,eps', [
    ('WSe2', 0., 16, 3, 9.858, 86, 0.00182926829),
    ('WS2', 30., 27, 4, 12.620, 150, -0.01271539333),
])
def test_delaware_examples_and_applied_cell(monkeypatch, name, angle, area, mult, edge, atoms, eps):
    h = read(EXAMPLES / (name + '-host.extxyz'))
    g = read(EXAMPLES / 'graphene-guest.extxyz')
    sid = 'validation-' + name
    session = EditorSession(sid, h.copy(), h.copy())
    session.commensurate_guest_atoms = g
    monkeypatch.setitem(sessions, sid, session)
    opts = dict(mode='host-guest', max_area_ratio=area, strain_tolerance=.015, guest_gap=3.)
    result = server._run_commensurate_search(session, opts)
    row = next(c for c in result['candidates'] if c['angle_deg'] == pytest.approx(angle)
               and c['host_area_ratio'] == mult**2 and c['guest_area_ratio'] == area)
    assert row['total_atom_count'] == atoms
    assert row['area_angstrom2'] == pytest.approx(edge**2 * np.sqrt(3) / 2)
    np.testing.assert_allclose(row['guest_signed_principal_strains'], [eps, eps], atol=1e-10)
    assert row['cellmatch_strain'] == pytest.approx(abs((1 + eps)**2 - 1) * np.sqrt(2) / 6)
    opts.update(candidate=row, show_atoms=True)
    original = server._interface_preview(h, g, row, dict(opts, preview_mode='original'))
    assert original['parent_lattices_fixed']
    assert np.linalg.norm(original['guest_primitive_vectors'][0]) == pytest.approx(2.46)
    preview = asyncio.run(server.preview_commensurate_supercell(sid, opts))['preview']
    assert np.linalg.norm(preview['guest_primitive_vectors'][0]) == pytest.approx(2.46 * (1 + eps))
    assert preview['preview_atom_count'] == len(preview['lattice_indices']) == atoms
    asyncio.run(server.apply_commensurate_supercell(sid, opts))
    built = session.working_atoms
    np.testing.assert_allclose(built.cell.array, preview['cell'])
    np.testing.assert_allclose(built.positions, preview['positions'])
    np.testing.assert_allclose(built.positions, read(EXAMPLES / (name + '-graphene.extxyz')).positions, atol=1.e-7)
    assert built.get_chemical_symbols() == preview['chemical_symbols']
    assert len(built) == atoms
    assert b'host_original_matrix' in commensurate_csv(result)


def test_ir332_graphene_lazic_appendix_b():
    # Lazić, Comput. Phys. Commun. 197, 324 (2015), Appendix B.
    # Fractional heights are ordered by layer. The isolated "20" is the page number.
    scaled = np.array([
        [0.000000, 0.862386, 0.430931],
        [0.500000, 0.044204, 0.448723],
        [0.000000, 0.226023, 0.466515],
        [0.500000, 0.407840, 0.484308],
        [0.000000, 0.589659, 0.502100],
        [0.500000, 0.771477, 0.519892],
        [0.000000, 0.953295, 0.537685],
        [0.500000, 0.135113, 0.555477],
        [0.000000, 0.316932, 0.573269],
        [0.500000, 0.498750, 0.591062],
        [0.000000, 0.680568, 0.608854],
        [0.500000, 0.862386, 0.626646],
        [0.000000, 0.044204, 0.644438],
        [0.500000, 0.226022, 0.662231],
        [0.000000, 0.407841, 0.680023],
        [0.500000, 0.589659, 0.697815],
        [0.000000, 0.771477, 0.715608],
        [0.500000, 0.953295, 0.733400],
        [0.000000, 0.135113, 0.751192],
        [0.500000, 0.316931, 0.768985],
        [0.000000, 0.498750, 0.786777],
        [0.500000, 0.680568, 0.804569],
        [0.000000, 0.862386, 0.822362],
        [0.500000, 0.044204, 0.840154],
        [0.000000, 0.226022, 0.857946],
        [0.500000, 0.407840, 0.875739],
        [0.000000, 0.589659, 0.893531],
        [0.500000, 0.771477, 0.911323],
        [0.000000, 0.953295, 0.929115],
        [0.500000, 0.135113, 0.946908],
        [0, 0.316932, 0.964700],
        [0.500000, 0.498750, 0.982492],
    ])
    h = Atoms('Ir32', cell=[2.740553, 12.854334, 23.220926], scaled_positions=scaled, pbc=True)
    g = Atoms('C2', cell=hex_cell(2.4680008987391253, 23.220926),
              positions=[[0, 0, 0], [2.4680008987391164, 1.424900983247267, 0]], pbc=True)
    rows = match(h, g, max_area_ratio=60, strain_tolerance=.015, strain_metric='cellmatch')
    zero = {c['total_atom_count']: c for c in rows if abs(c['angle_deg']) < 1.e-6}
    best = zero[408]
    assert zero[364]['cellmatch_strain'] == pytest.approx(.00435935321)
    assert best['cellmatch_strain'] == pytest.approx(.00081232369)
    assert best['strain'] == pytest.approx(.00235690067)
    assert best['mean_absolute_strain'] == pytest.approx(.000988658705)
    assert best['area_angstrom2'] == pytest.approx(317.05185246)
    paper = np.array([[-24.664977, 0], [-24.664977, -12.854334]])
    transform = paper @ np.linalg.inv(np.array(best['suggested_cell'])[:2, :2])
    np.testing.assert_allclose(transform, transform.round(), atol=1.e-8)
    assert np.linalg.det(transform) == pytest.approx(1.)
    built = server.materialize_host_guest_atoms(h, g, best, [0, 0, 0], guest_gap=3.)
    assert built.get_chemical_symbols() == ['Ir'] * 288 + ['C'] * 120


def test_hbn_six_distinct_stacks_at_one_primitive_cell():
    h = Atoms('BN', cell=hex_cell(2.50), scaled_positions=[[0, 0, .5], [1/3, 1/3, .5]], pbc=XY)
    rows = match(h, h, max_area_ratio=1, strain_tolerance=0.)
    assert {r['angle_deg'] % 360 for r in rows} == set(range(0, 360, 60))
    assert all(r['total_atom_count'] == 4 and r['pareto_optimal'] for r in rows)


@pytest.mark.parametrize('ranking', ['atoms', 'area', 'strain', 'pareto'])
def test_same_angle_keeps_exact_and_small_cells(ranking):
    h = Atoms('C', cell=[3., 6., 20.], pbc=XY)
    g = Atoms('BN', cell=[3.1, 6., 20.], pbc=XY)
    candidates = match(h, g, ranking=ranking, max_area_ratio=32, strain_tolerance=.04)
    zero = [row for row in candidates if abs(row['angle_deg']) < 1.e-7]
    assert {3, 91}.issubset({row['total_atom_count'] for row in zero})
    assert zero[0]['total_atom_count'] == (3 if ranking in ['area', 'atoms'] else 91)
    assert zero[0]['pareto_optimal']


def test_shared_deformation_maps_both_boundaries_to_their_midpoint():
    h = Atoms('C', cell=[3., 4., 20.], pbc=XY)
    g = Atoms('B', cell=[3.12, 4., 20.], pbc=XY)
    assert not match(h, g, max_area_ratio=1, strain_tolerance=.021)
    row = match(h, g, max_area_ratio=1, strain_tolerance=.021, strain_target='shared')[0]
    assert row['host_strain'] == pytest.approx(.02)
    assert row['guest_strain'] == pytest.approx(1 - 3.06 / 3.12)
    for side in ('host', 'guest'):
        ref = 'host_supercell' if side == 'host' else 'rotated_guest_cell'
        np.testing.assert_allclose(np.array(row[ref]) @ row[side + '_deformation_matrix'],
                                   row['suggested_cell'], atol=1.e-9)
