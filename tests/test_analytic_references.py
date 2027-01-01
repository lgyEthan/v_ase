"""Compare analysis, file and editing results with independent analytic values."""
from types import SimpleNamespace
import gzip

import numpy as np
import pytest
from ase import Atoms
from ase.constraints import FixAtoms, FixCartesian, FixedLine
from ase.io import read, write
from ase.units import Bohr, fs

from v_ase.charge_density import frozen_geometry, vacuum_intervals
from v_ase.commensurate import _hexagonal_candidates
from v_ase.export import _atoms_for_vasp_export
from v_ase.io import (read_custom_lammps_data, read_fast_lammps_dump,
                      read_indexed_trajectory, read_structure_frames)
from v_ase.msd import compute_msd
from v_ase.relax import _intersect_constraints


def dump(columns="x y z", row=lambda t: f"{t} 0 0"):
    return "".join(f"""ITEM: TIMESTEP
{t}
ITEM: NUMBER OF ATOMS
1
ITEM: BOX BOUNDS pp pp pp
0 10
0 10
0 10
ITEM: ATOMS id type {columns} vx vy vz pe
14 2 {row(t)} 2 0 0 3
""" for t in range(6))


@pytest.mark.parametrize("style,factor", [("real", 1.), ("metal", 0.001),
                                         ("electron", Bohr)])
def test_view_units_slice_and_source_guard(tmp_path, style, factor):
    file = tmp_path / "box.lammpstrj"
    file.write_text(dump())
    view = read_fast_lammps_dump(file, index="2:5", units=style).trajectory
    assert view.frame_count == 3
    for i in range(3):
        np.testing.assert_allclose(view.read_scalar_values(i, "array::vx::scalar"),
                                   [2 * factor], rtol=2e-6)
        assert view.read_atoms(i).info["timestep"] == i + 2
    other = tmp_path / "other"
    other.write_text(dump().replace("14 2", "15 2"))
    other.replace(file)
    with pytest.raises(ValueError, match="source changed"):
        view.read_positions(2)


@pytest.mark.parametrize("style,factor", [("real", 1.), ("metal", 0.001),
                                         ("electron", Bohr), ("lj", None), (None, None)])
def test_data_velocity_by_id_and_box_origin(tmp_path, style, factor):
    file = tmp_path / "box.data"
    file.write_text("""sample

2 atoms
1 atom types

1.5 11.5 xlo xhi
-2 7 ylo yhi
0.5 8.5 zlo zhi

Masses

1 12.011 # C

Atoms # atomic

1 1 2 3 4
2 1 2 4 5

Velocities

2 3 0 0
1 2 0 0
""")
    a, = read_custom_lammps_data(file, units=style)
    np.testing.assert_allclose(a.get_celldisp().ravel(),
                               np.array([1.5, -2., .5]) * (Bohr if style == "electron" else 1.),
                               rtol=2e-6)
    if factor is None:
        assert "momenta" not in a.arrays
    else:
        np.testing.assert_allclose(a.get_velocities()[:, 0] * fs,
                                   np.array([2., 3.]) * factor, rtol=2e-6)


def test_gzip_dump_retains_identity_and_native_units(tmp_path):
    path = tmp_path / "box.lammpstrj.gz"
    path.write_bytes(gzip.compress(dump().encode()))
    a, = read_structure_frames(path, 4, lammps_units="lj")
    assert a.arrays["lammps_id"].tolist() == [14]
    assert a.info["lammps_units"] == "lj"
    with pytest.raises(ValueError, match="Å"):
        compute_msd([a, a])


@pytest.mark.parametrize("image", [True, False])
@pytest.mark.parametrize("mic", [True, False])
def test_super_half_cell_step_survives_wrapping(tmp_path, image, mic):
    path = tmp_path / "box.dump"
    path.write_text(dump("x y z " + ("ix iy iz" if image else "xu yu zu"),
                         lambda t: f"{6*t%10} 0 0 {6*t//10 if image else 6*t} 0 0"))
    frames = read_structure_frames(path, lammps_units="metal")
    msd = compute_msd(frames, mic=mic)
    np.testing.assert_allclose(msd["components"][:, 0], (6 * np.arange(6))**2, atol=1e-10)
    assert not msd["mic_applied"]


def test_reject_nonfinite_dump(tmp_path):
    path = tmp_path / "bad.dump"
    path.write_text(dump(row=lambda t: "nan 0 0"))
    with pytest.raises(ValueError):
        read_structure_frames(path)


def test_stale_ase_offsets(tmp_path):
    path = tmp_path / "test.traj"
    write(path, [Atoms("He"), Atoms("He")])
    source = read_indexed_trajectory(path).trajectory
    write(path, [Atoms("Li"), Atoms("Li")])
    with pytest.raises(ValueError, match="source changed"):
        source.read_atoms(1)


@pytest.mark.parametrize("sites", ["Cu 0 0 0 0.5", "Cu 0 0 0 1\nCu 0.0005 0 0 1"])
def test_cif_unresolved_composition_or_overlap(tmp_path, sites):
    path = tmp_path / "test.cif"
    path.write_text("""data_a
_cell_length_a 5
_cell_length_b 5
_cell_length_c 5
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
loop_
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
""" + sites + "\n")
    with pytest.raises(ValueError, match="CIF"):
        read_structure_frames(path)


def test_poscar_allowed_motion_roundtrip_and_unrepresentable(tmp_path):
    a = Atoms("C3", cell=[[0, 3, 0], [-3, 0, 0], [0, 0, 4]], pbc=True)
    a.set_constraint([FixAtoms([0, 1]), FixCartesian(2, mask=(True, False, False))])
    path = tmp_path / "POSCAR"
    write(path, _atoms_for_vasp_export(a), format="vasp")
    b = read(path, format="vasp")
    for direction in np.eye(3):
        c = b.copy()
        c.set_positions(c.positions + direction)
        np.testing.assert_allclose(c.positions[:2], 0, atol=1e-12)
        np.testing.assert_allclose(c.positions[2], direction * [0, 1, 1], atol=1e-12)
    a.cell[0, 0] = 1
    with pytest.raises(ValueError, match="Direct"):
        _atoms_for_vasp_export(a)


def test_intersection_has_zero_movable_directions():
    a = Atoms("C", cell=[3]*3)
    a.set_constraint([FixCartesian(0, mask=[False, False, True]), FixedLine(0, [1, 0, 1])])
    _intersect_constraints(a)
    a.set_positions([[1., 2., 3.]])
    np.testing.assert_allclose(a.positions, 0., atol=1e-12)


def profile(z, y, heights):
    field = SimpleNamespace(atoms=Atoms("Cu2", positions=[[0, 0, h] for h in heights]),
                            origin=np.zeros(3), source_format="vasp-potential",
                            quantity="electrostatic_potential")
    return vacuum_intervals(field, dict(distance_angstrom=z, mean=y,
                            normal=np.array([0., 0., 1.]), height_angstrom=40.))


@pytest.mark.parametrize("step", [.05, .1, .2])
def test_vacuum_labels_and_slope_invariant_to_sampling(step):
    z = np.arange(0., 40., step)
    regions = profile(z, np.where(z < 20, 4., 4.5), [17, 22])
    assert {r["side"]: r["mean_eV"] for r in regions} == {"upper": 4.5, "lower": 4.}
    assert not profile(z, .0192*z, [17, 22])
    shared, = profile(z, np.ones_like(z), [2., 38.])
    assert shared["side"] == "shared"


def test_periodic_fragment_union():
    a = Atoms("CO", positions=[[0., 0., 0.], [1., 0., 0.]], cell=[4]*3, pbc=True)
    fields = [SimpleNamespace(atoms=b, cell=b.cell.array, pbc=b.pbc) for b in (a, a[:1], a[1:])]
    fields[1].atoms.positions[0, 0] += 4.
    assert frozen_geometry(fields) == "verified"
    fields[1].atoms.positions[0, 0] += 1.
    with pytest.raises(ValueError, match="Frozen"):
        frozen_geometry(fields)


def test_hex_coincidence_index_and_complement():
    h = np.array([[1., 0.], [.5, np.sqrt(.75)]])
    rows = list(_hexagonal_candidates(h, 5, False))
    for row in rows:
        for key in ("source_matrix", "target_matrix"):
            assert np.linalg.det(row[key]) == pytest.approx(row["area"])
        assert row["strain"] < 1e-12
    angles = [abs(r["angle_deg"]) for r in rows if r["area"] == 7]
    for expected in (21.7867892983, 38.2132107017):
        assert min(abs(expected - a) for a in angles) < 1e-8



def test_tilted_cell_plane_perpendicular_to_two_lattice_vectors():
    from ase.constraints import FixedPlane, FixScaled
    a = Atoms("H", cell=[[10, 0, 0], [1, 9, 0], [.5, .8, 8]], pbc=True)
    a.set_constraint(FixedPlane(0, [0, 0, 1]))
    c, = _atoms_for_vasp_export(a).constraints
    assert isinstance(c, FixScaled)
    assert c.mask.tolist() == [False, False, True]


@pytest.mark.parametrize("kind", ["identity", "shear", "multiple"])
def test_polar_rotation_ignores_shared_boundary_basis(kind):
    from v_ase.commensurate import _optimal_rotation_deformation
    s = np.array([[2., .2], [.4, 3.]])
    q = np.array([[0., 1.], [-1., 0.]])
    d = np.diag([1.01, .995])
    w = {"identity": np.eye(2), "shear": [[1, 2], [0, 1]], "multiple": [[2, 1], [0, 3]]}[kind]
    angle, strain, rotation, residual = _optimal_rotation_deformation(w @ s, w @ s @ q @ d)
    assert angle == pytest.approx(90.)
    assert strain == pytest.approx(.01)
    np.testing.assert_allclose(rotation, q, atol=1e-12)
    np.testing.assert_allclose(residual, d, atol=1e-12)


def test_rectangular_twists_have_primitive_area_three():
    from v_ase.commensurate import find_commensurate_angles
    result = find_commensurate_angles(np.diag([3., 4.2, 20.]), [True, True, False],
                                       "Z", max_index=8, strain_tolerance=.02)
    rows = result["candidates"]
    assert any(abs(abs(r["angle_deg"]) - 180) < 1e-8 and r["area_ratio"] == 1 for r in rows)
    for sign in (-1, 1):
        assert any(abs(r["angle_deg"] - sign*109.654) < .3 and r["area_ratio"] == 3 for r in rows)


def test_contact_images_against_direct_sum():
    from itertools import product
    from v_ase.registry import calculate_registry_map
    from ase.data import covalent_radii
    a = Atoms("CAu", positions=[[.3, .2, 0.], [0., 0., 2.]],
              cell=[2.46, 2.46, 10.], pbc=[1, 1, 0])
    r = sum(covalent_radii[a.numbers])
    shifts = np.array([[i, j, 0] for i, j in product(range(-5, 6), repeat=2)]) @ a.cell.array
    expected = np.exp(-(np.linalg.norm(a.positions[1] - a.positions[0] + shifts, axis=1) / r)**6)
    actual = calculate_registry_map(a, [1], grid_x=5, grid_y=5)
    assert actual.values[0, 0] == pytest.approx(expected.sum(), abs=1e-12)


@pytest.mark.parametrize("silicon", [False, True])
def test_periodic_bond_count_in_export(silicon):
    from ase.build import bulk
    from ase.data import covalent_radii
    from v_ase.export import _display_bonds
    atoms = bulk("Si", "diamond", a=5.43) if silicon else Atoms(
        "C", cell=[1.4, 10., 10.], pbc=[1, 0, 0])
    d = dict(positions=atoms.positions.tolist(), cell=atoms.cell.tolist(), pbc=atoms.pbc.tolist(),
             symbols=atoms.get_chemical_symbols(),
             visual={"bond_radii": covalent_radii[atoms.numbers].tolist()})
    bonds = _display_bonds(d, {"showPeriodicBonds": True})
    assert len(bonds) == (4 if silicon else 1)
    assert len({tuple(b["end"]) for b in bonds}) == len(bonds)
    assert all(b["length"] == pytest.approx(5.43*np.sqrt(3)/4 if silicon else 1.4) for b in bonds)


def test_local_order_full_near_degenerate_shell():
    from ase.build import bulk
    from v_ase.crystallinity import local_crystallinity
    a = bulk("Mg", "hcp", a=3.2, covera=np.sqrt(8/3))
    means = []
    for scale in [1., .999, 1.001]:
        b = a.copy()
        b.set_cell(np.diag([1., 1., scale]) @ a.cell.array, scale_atoms=True)
        r = local_crystallinity(b)
        assert np.all(r["counts"] == 12)
        means.append(np.mean(r["values"]))
    assert np.ptp(means) < .002


def test_fit_reversal_and_no_tracking_by_geometry():
    from v_ase.msd import fit_msd
    frames = [Atoms("H", positions=[[t, 0, 0]]) for t in (0, 1, 2, 3, 4, 2, 1, 0)]
    a = compute_msd(frames, origins="first", frame_interval_fs=1.)
    fit = fit_msd(a, axes="x", fit_start=2, fit_end=5)
    assert "msd_reversal" in fit["flags"]
    frames[2].info["v_ase_geometric_match"] = True
    with pytest.raises(ValueError):
        compute_msd(frames)


def test_untrusted_origin_and_local_capability_boundaries():
    from starlette.responses import PlainTextResponse
    from starlette.testclient import TestClient
    from v_ase.local_access import LocalAccess

    async def handler(scope, receive, send):
        await PlainTextResponse("ok")(scope, receive, send)

    app = LocalAccess(handler, sessions={"fixture": object()}, workspaces={})
    client = TestClient(app, base_url="http://localhost")
    assert client.get("/", headers={"Origin": "https://other.invalid"}).status_code == 403
    assert client.get("/", headers={"Host": "other.invalid"}).status_code == 403
    assert client.get("/api/tutorial/progress").status_code == 403
    headers = {"X-Vase-Capability": "fixture", "Origin": "http://localhost"}
    valid = client.get("/api/tutorial/progress", headers=headers)
    assert valid.status_code == 200 and valid.headers["referrer-policy"] == "no-referrer"
    assert client.post("/api/render/cycles", content="text", headers=headers).status_code == 403
    assert client.post("/api/render/cycles", json={}, headers=headers).status_code == 200


def test_stale_coordinates_rejected_without_mutation():
    from v_ase.server import _validate_save_snapshot, HTTPException
    from v_ase.session import EditorSession
    a = Atoms("H", positions=[[0, 0, 1]])
    session = EditorSession("save-guard", a.copy(), a.copy(), config={"viz_only": False})
    with pytest.raises(HTTPException) as exc:
        _validate_save_snapshot(session, {"positions": [[0, 0, 0]]})
    assert exc.value.status_code == 409
    np.testing.assert_array_equal(session.working_atoms.positions, a.positions)


def test_atom_identity_updates_standard_mass_but_retains_custom_mass():
    from v_ase.server import update_atom_identity_on_atoms
    from ase.data import atomic_masses
    a = Atoms("OO", masses=[atomic_masses[8], 18.])
    updated = update_atom_identity_on_atoms(a, [0, 1], "Au", "Au")
    np.testing.assert_allclose(updated.get_masses(), [atomic_masses[79], 18.])


def test_density_recipe_and_combine_reject_incompatible_fields():
    from v_ase.charge_density import charge_density_difference, DENSITY_UNITS
    from v_ase.volumetric import VolumetricData, combine_volumetric_datasets
    atoms = Atoms("CO", positions=[[0., 0., 0.], [1., 0., 0.]], cell=[4]*3, pbc=True)
    fields = [VolumetricData(str(i), np.zeros((2, 2, 2)), atoms.cell.array,
              quantity="charge_density", source_format="vasp-charge", units=DENSITY_UNITS,
              atoms=a, metadata={"dft_code": "vasp"})
              for i, a in enumerate((atoms, atoms[:1], atoms[1:]))]
    for method in (charge_density_difference, lambda ds: combine_volumetric_datasets(ds, [1, -1, -1])):
        fields[2].metadata["dft_code"] = "qe"
        with pytest.raises(ValueError, match="DFT codes"):
            method(fields)
        fields[2].metadata["dft_code"] = "vasp"
        fields[2].atoms.positions[0, 0] += 1.
        with pytest.raises(ValueError, match="Frozen"):
            method(fields)
        fields[2].atoms.positions[0, 0] -= 1.
        assert method(fields).metadata["geometry_check"] == "verified"



def test_cu111_documented_vacuum_values_from_source(tmp_path):
    from v_ase.charge_density import planar_average
    from v_ase.server import _tutorial_locpot
    from v_ase.volumetric import read_volumetric_file
    infile = tmp_path / "LOCPOT"
    infile.write_bytes(_tutorial_locpot())
    field, = read_volumetric_file(infile, precision="float64")
    avg = planar_average(field, 2)
    region, = vacuum_intervals(field, avg)
    assert region["side"] == "shared" and region["wraps"]
    assert region["sample_count"] == 229
    assert region["width_angstrom"] == pytest.approx(15.57801224)
    x, y = np.asarray(avg["distance_angstrom"]), np.asarray(avg["mean"])
    # Independently integrate the same two displayed pieces, weighting each
    # original sample once (the two pieces have different sample counts).
    np.testing.assert_allclose(x[[region["start"], region["end"]]], [26.647, 7.789], atol=5e-4)
    assert y[390:].mean() == pytest.approx(4.52684538, abs=1e-7)
    assert y[:115].mean() == pytest.approx(4.52682017, abs=1e-7)
    assert region["mean_eV"] == pytest.approx(np.r_[y[390:], y[:115]].mean(), abs=1e-12, rel=0)


def test_geometric_matching_does_not_mark_input_and_time_stride_is_explicit():
    from v_ase.trajectory_tools import match_trajectory_indices
    frames = [Atoms("O", positions=[[t, 0, 0]], info={"timestep": t*500}) for t in range(4)]
    result = match_trajectory_indices(frames, mode="cartesian")
    with pytest.raises(ValueError):
        compute_msd(result)
    assert all("v_ase_geometric_match" not in at.info for at in frames)
    raw = compute_msd(frames, frame_interval_fs=1000.)
    assert any("500 steps" in note for note in raw["warnings"])


def test_fixed_cell_deformation_preserves_directions_and_origin():
    from v_ase.cell_transform import _affine_cell_change
    from ase.constraints import FixedPlane
    a = Atoms("Cu2", positions=[[1., 3., 3.], [2., 1., 2.]], cell=np.eye(3),
              celldisp=[1., 2., 3.], momenta=np.ones((2, 3)))
    a.set_constraint([FixedLine(0, [1, 1, 0]), FixedPlane(1, [0, 0, 1])])
    d = np.array([[1.2, .3, .2], [0., .9, 0.], [0., 0., 1.]])
    b = _affine_cell_change(a, d)
    line, plane = b.constraints
    np.testing.assert_allclose(plane.dir @ d[:2].T, 0., atol=1e-14)
    np.testing.assert_allclose(np.cross(line.dir, d[0]+d[1]), 0., atol=1e-14)
    np.testing.assert_allclose(b.positions[0], [1., 2.9, 3.])
    np.testing.assert_allclose(b.get_momenta(), np.ones((2, 3)) @ d)


def test_rigid_groups_are_disjoint_slicable_and_scale_independent():
    from v_ase.add_atoms import RigidMoleculeConstraint
    a = Atoms("C4", positions=[[0, 0, 0], [1, 0, 0], [2, .001, 0], [0, 0, 1]])
    with pytest.raises(ValueError, match="overlap"):
        RigidMoleculeConstraint([[0, 1, 2], [2, 3]], [a.positions[:3], a.positions[2:]])
    for scale in (.001, 1., 100.):
        a.set_constraint(RigidMoleculeConstraint([[0, 1, 2]], [scale*a.positions[:3]]))
        assert a.constraints[0].get_removed_dof(a) == 3
        np.testing.assert_array_equal(a[:2].constraints[0].groups[0], [0, 1])


def test_staged_rigid_body_cannot_be_reflected():
    from v_ase.add_atoms import start_atom_addition, apply_atom_addition_positions
    from v_ase.session import EditorSession
    a = Atoms("C", cell=[20]*3, pbc=True)
    session = EditorSession("rigid-review", a.copy(), a.copy())
    summary = start_atom_addition(session, {
        "content_kind": "molecules",
        "molecules": [{"name": "CH4", "label": "methane", "count": 1}],
        "region_mode": "cell", "random_orientation": False,
        "rigid_molecules": True, "seed": 912,
    })
    original = session.working_atoms.positions.copy()
    proposal = original.copy()
    idx = summary["molecule_groups"][0]
    proposal[idx, 0] = 2*proposal[idx, 0].mean() - proposal[idx, 0]
    with pytest.raises(ValueError, match="complete rigid body"):
        apply_atom_addition_positions(session, proposal)
    np.testing.assert_array_equal(session.working_atoms.positions, original)


def test_periodic_vacuum_warns_while_preserving_bulk_normalization():
    from v_ase.analysis import calculate_rdf
    a = Atoms("Cu2", positions=[[0, 0, 1.], [1.3, 0, 1.]], cell=[5., 5., 15.], pbc=True)
    r = calculate_rdf(a, cutoff=2., bins=20)
    assert any("vacuum" in message for message in r.warnings)
    a.cell[2, 2] *= 2.
    doubled = calculate_rdf(a, cutoff=2., bins=20)
    assert max(r.total) > 0
    np.testing.assert_allclose(doubled.total, 2*r.total)


def test_multiple_batches_density_uses_all_inserted_masses():
    from v_ase.add_atoms import start_atom_addition
    from v_ase.session import EditorSession
    host = Atoms("Cu", cell=[20.]*3, pbc=True)
    s = EditorSession("mixed-density", host.copy(), host.copy())
    for seed, name in enumerate(["H2O", "CH3OH"], start=1):
        summary = start_atom_addition(s, {
            "content_kind": "molecules", "molecule_quantity_mode": "density",
            "target_density_g_cm3": .1, "molecules": [{"name": name, "count": 1}],
            "seed": seed,
        })
        expected = sum(s.working_atoms.get_masses()[1:]) * 1.66053906660 / 8000.
        assert summary["density"]["actual_g_cm3"] == pytest.approx(expected, abs=1e-8)


def test_flexible_inserted_molecule_does_not_repel_itself():
    from ase.build import molecule
    from v_ase.add_atoms import AdditionRepulsionCalculator
    a = molecule("CO2")
    a.set_tags([3]*3)
    a.cell = np.eye(3)*20
    a.pbc = True
    a.calc = AdditionRepulsionCalculator(
        min_bondinfo={"C-O": 3., "O-O": 3.}, k_repulsion=5.,
        cutoff_scale=1., mic=True, work_on_relax_atoms_too=False,
        molecule_groups=[[0, 1, 2]],
    )
    np.testing.assert_allclose(a.get_forces(), 0., atol=1e-12)
    assert a.get_potential_energy() == pytest.approx(0., abs=1e-12)
