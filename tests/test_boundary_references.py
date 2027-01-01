"""Check boundary cases of analysis, files and live sessions against analytic values."""
import time

import numpy as np
import pytest
from ase import Atoms
from ase.build import molecule
from ase.constraints import FixedLine, FixedPlane, Hookean
from ase.io import write
from fastapi.testclient import TestClient

from v_ase.add_atoms import (AdditionRepulsionCalculator, start_atom_addition,
                             start_atom_addition_relaxation)
from v_ase.analysis import calculate_rdf, rdf_csv, trajectory_rdf
from v_ase.cell_transform import _affine_cell_change, to_new_cell
from v_ase.charge_density import planar_average, vacuum_intervals
from v_ase.io import read_structure_frames
from v_ase.msd import compute_msd
from v_ase.polyhedra import calculate_polyhedra
from v_ase.project_files import bind_project_source, current_project_binding
from v_ase.server import app
from v_ase.session import EditorSession, sessions
from v_ase.volumetric import VolumetricData, read_volumetric_file


XYZ = "1\nProperties=species:S:1:pos:R:3\nCu {} 0 0\n"
POSCAR = "test\n1\n5 0 0\n0 5 0\n0 0 5\nCu\n1\nCartesian\n{} 0 0\n"
DATA = ("test\n\n1 atoms\n1 atom types\n\n0 5 xlo xhi\n0 5 ylo yhi\n0 5 zlo zhi\n"
        "\nMasses\n\n1 63.546 # Cu\n\nAtoms # atomic\n\n1 1 {} 0 0\n")
DUMP = ("ITEM: TIMESTEP\n0\nITEM: NUMBER OF ATOMS\n1\nITEM: BOX BOUNDS pp pp pp\n"
        "0 5\n0 5\n0 5\nITEM: ATOMS id type x y z\n1 1 {} 0 0\n")


@pytest.mark.parametrize("mode", ["edit", "view"])
def test_invalid_upload_is_atomic(tmp_path, mode, monkeypatch):
    a = Atoms("Au", positions=[[1., 2., 3.]])
    s = EditorSession("boundary", a.copy(), a.copy(), trajectory_frames=[a.copy(), a.copy()],
                      original_frames=[a.copy(), a.copy()], config={"viz_only": False})
    monkeypatch.setitem(sessions, s.session_id, s)
    s.config["launch_directory"] = str(tmp_path)
    s.set_frame(1)
    s.push_history()
    s.working_atoms.positions[0, 0] = 4
    s.sync_current_frame()
    s.collaboration_revision = 7
    original = tmp_path / "saved.vase"
    original.write_bytes(b"keep")
    bind_project_source(s, original, "vase")
    binding = current_project_binding(s)
    previous = s.history[0]
    client = TestClient(app)
    url = "/api/file/load/boundary"
    for name, template in [("a.extxyz", XYZ), ("later.extxyz", XYZ.format(0) + XYZ),
                           ("gap.extxyz", XYZ.format(0) + "\n" + XYZ),
                           ("POSCAR", POSCAR), ("test.data", DATA),
                           ("bad.dump", DUMP.format(0) + DUMP)]:
        path = tmp_path / name
        for value in ("nan", "inf", "-inf"):
            path.write_text(template.format(value))
            with pytest.raises(ValueError):
                read_structure_frames(path)
            response = client.post(url, params={"filename": name, "runtime_mode": mode},
                                   content=path.read_bytes())
            assert response.status_code == 400, response.text[:150]
            disk = client.post("/api/file/load-path/boundary", json={"path": name, "runtime_mode": mode})
            assert disk.status_code == 400, disk.text[:150]
            assert path.read_text() == template.format(value)
            assert sessions["boundary"] is s and (s.current_frame, s.frame_count) == (1, 2)
            assert not s.config["viz_only"] and s.collaboration_revision == 7
            assert current_project_binding(s) == binding and original.read_bytes() == b"keep"
            assert s.history[0] is previous and not s.temporary_files
            np.testing.assert_array_equal(s.working_atoms.positions, [[4, 2, 3]])
    path = tmp_path / "later.traj"
    bad = a.copy()
    bad.positions[0, 0] = np.nan
    write(path, [a, bad])
    assert client.post(url, params={"filename": path.name, "runtime_mode": mode},
                       content=path.read_bytes()).status_code == 400
    s.undo()
    np.testing.assert_array_equal(s.working_atoms.positions, a.positions)
    assert client.post(url, params={"filename": "ok.extxyz", "runtime_mode": mode},
                       content=XYZ.format(.25).encode()).status_code == 200
    assert s.working_atoms.cell.rank == 0 and s.working_atoms.positions[0, 0] == .25


@pytest.mark.parametrize("field", ["cell", "origin"])
def test_invalid_geometry_even_for_fallback_reader(monkeypatch, field):
    a = Atoms("H")
    if field == "cell":
        a.cell[1, 0] = np.inf
    else:
        a.set_celldisp([0., np.nan, 0.])
    monkeypatch.setattr("v_ase.io.read", lambda *args, **kwargs: [Atoms("H"), a])
    with pytest.raises(ValueError, match="finite"):
        read_structure_frames("file.xyz.gz", fmt="extxyz")


def repulsion(a, groups, cutoff=2.2):
    a.set_tags([3] * len(a))
    a.calc = AdditionRepulsionCalculator(
        min_bondinfo={"H-O": cutoff, "H-H": cutoff}, k_repulsion=5.,
        cutoff_scale=1., mic=True, work_on_relax_atoms_too=False, molecule_groups=groups)
    return a.get_potential_energy(), a.get_forces()


def test_flexible_images_and_real_contacts():
    a = molecule("H2O")
    a.cell = [[9, 0, 0], [1, 10, 0], [2, 1, 10]]
    a.pbc = [True, False, True]
    a.positions += [5, 5, .1] - a.positions[0]
    for _ in range(2):
        energy, forces = repulsion(a, [[0, 1, 2]])
        assert energy == pytest.approx(0, abs=1e-12)
        np.testing.assert_allclose(forces, 0, atol=1e-12)
        a.wrap()
    # The closest pair is internal. The next image at 1.6 Å is a real contact.
    h = Atoms("H2", positions=[[0, 0, 0], [1.6, 0, 0]], cell=[2, 6, 6], pbc=True)
    energy, forces = repulsion(h, [[0, 1]], 1.8)
    assert energy == pytest.approx(.5 * 5 * .2**2)
    np.testing.assert_allclose(forces[:, 0], [-1., 1.], atol=1e-10)
    energy, forces = repulsion(h, [[0], [1]], 1.8)
    assert energy == pytest.approx(.5 * 5 * (.2**2 + 1.4**2))
    np.testing.assert_allclose(forces.sum(axis=0), 0, atol=1e-12)


@pytest.mark.parametrize("z,explicit", [(5., True), (.1, False), (.1, True)])
def test_flexible_water_relaxation(z, explicit):
    box = Atoms(cell=[10]*3, pbc=True)
    s = EditorSession("water", box, box.copy())
    start_atom_addition(s, dict(content_kind="molecules", molecules=[dict(name="H2O", count=1)],
                                placement_mode="random", seed=42, rigid_molecules=False,
                                constrain_to_domain=True))
    a = s.working_atoms
    pos = molecule("H2O").positions
    a.positions[:] = pos - pos[0] + [5, 5, z]
    a.wrap()
    expected = np.linalg.norm(pos[1:] - pos[0], axis=1)
    options = {"pair_cutoffs": {"H-O": 2.2, "H-H": 2.2}} if explicit else {}
    start_atom_addition_relaxation(s, dict(**options, fmax=.05, steps=80, cutoff_mode="absolute",
                                           cutoff_distance=2.2, k_repulsion=5., k_boundary=5.,
                                           constrain_to_domain=True))
    deadline = time.monotonic() + 20
    while s.atom_addition.is_relaxing:
        assert time.monotonic() < deadline
        time.sleep(.01)
    assert s.atom_addition.status == "converged"
    assert s.atom_addition.pair_cutoffs["H-O"] == pytest.approx(2.2 if explicit else .97)
    np.testing.assert_allclose(s.working_atoms.get_distances(0, [1, 2], mic=True), expected,
                               atol=1e-10, rtol=0)


def test_cscl_faces_are_scale_stable_but_not_forced_on_warped_cubes():
    a = Atoms("CsCl", scaled_positions=[[0]*3, [.5]*3], cell=[4.12]*3, pbc=True).repeat((2, 2, 2))
    noise = np.random.default_rng(55).normal(size=a.positions.shape)
    for sigma in (0, 1e-6, 1e-4, 1e-3, .03):
        for scale in (.1, 1., 10.):
            b = a.copy()
            b.cell *= scale
            b.positions[:] = (a.positions + sigma * noise) * scale
            result = calculate_polyhedra(b, [dict(id="cscl", centers={"elements": ["Cs"]},
                ligands={"elements": ["Cl"]}, maxDistance=3.8*scale)])
            cubes = result["polyhedra"]
            assert len(cubes) == 8
            if sigma > .01:
                assert any(len(p["faces"]) > 6 for p in cubes)
                continue
            for p in cubes:
                assert len(p["faces"]) == 6 and p["referenceShape"] == "cube"
                assert p["sharingCounts"]["face"] == 6
                assert p["quadraticElongation"] is not None and p["bondAngleVariance"] is not None
                assert p["volume"] / scale**3 == pytest.approx(4.12**3, rel=.003)


@pytest.mark.parametrize("inclusive", [False, True])
def test_periodic_plateau_is_one_run(inclusive):
    x = np.arange(300 + int(inclusive)) * .1
    for shift in (0., .3, 15., 29.5):
        z = (x - shift + 15) % 30 - 15
        y = np.where(abs(z) < .801, 4.5, z)
        a = Atoms("Cu2", positions=[[0, 0, (i+shift) % 30] for i in (12, 18)],
                  cell=[3, 3, 30], pbc=True)
        field = VolumetricData("test", np.tile(y, (2, 2, 1)), a.cell.array,
                               quantity="electrostatic_potential", units="eV",
                               source_format="vasp-potential", atoms=a, endpoint_inclusive=inclusive)
        profile = planar_average(field, 2)
        r, = vacuum_intervals(field, profile)
        assert r["width_angstrom"] == pytest.approx(1.6)
        assert r["side"] == "shared" and r["mean_eV"] == pytest.approx(4.5)
        assert r["sample_count"] == 17 and r["wraps"] == (shift != 15.)
        assert not vacuum_intervals(field, profile, width=1.61)
        if shift == 0:
            field.pbc[2] = False
            assert not vacuum_intervals(field, profile)


@pytest.mark.parametrize("key", ["step", "timestep", "time", "Time", "time_fs"])
@pytest.mark.parametrize("dt", [None, 5.])
def test_no_invented_clock(key, dt):
    frames = [Atoms("Li", positions=[[i, 0, 0]], info={key: v} if v is not None else {})
              for i, v in enumerate([0, 10, None, 50])]
    with pytest.raises(ValueError, match=key):
        compute_msd(frames, frame_interval_fs=dt)


def test_conditional_rdf_and_independent_cn_counts():
    a = Atoms("CuO", positions=[[0, 0, 0], [3.5, 0, 0]], cell=[8]*3, pbc=True)
    b = a + Atoms("Cu", positions=[[1., 0, 0]])
    opts = dict(cutoff=2., bins=10, convention="lammps", pair_mode="all", coordination=True)
    reference = calculate_rdf(b, **opts)
    avg = trajectory_rdf([a, b], None, **opts)
    np.testing.assert_allclose(avg.partial["Cu|Cu"], reference.partial["Cu|Cu"])
    assert avg.partial_counts == {"Cu|Cu": 1, "Cu|O": 2, "O|O": 0}
    assert "O|O" not in avg.partial and np.all(avg.partial["Cu|O"] == 0)
    assert avg.coordination["Cu|Cu"][-1] == .5
    assert avg.coordination_counts["Cu|Cu"] == 2
    assert avg.payload()["partial_counts"] == avg.partial_counts
    assert "frames Cu|Cu" in rdf_csv(avg).decode().splitlines()[0]
    opts["convention"] = "density"
    avg = trajectory_rdf([a, b], None, **opts)
    np.testing.assert_allclose(avg.partial["Cu|Cu"], calculate_rdf(b, **opts).partial["Cu|Cu"] / 2)
    assert "frames Cu|Cu" not in rdf_csv(avg).decode().splitlines()[0]


def chg(position, blocks):
    return POSCAR.format(position) + "".join("\n2 2 2\n" + " ".join([str(v)]*8) + "\n" for v in blocks)


@pytest.mark.parametrize("fmt", [None, "chg", "vasp-chg", "vasp-density"])
def test_chg_frames_and_components(tmp_path, fmt):
    path = tmp_path / "CHG"
    path.write_text(chg(1, range(1, 5)) + chg(2, range(5, 9)))
    fields = read_volumetric_file(path, fmt, precision="float64")
    assert [f.component for f in fields] == ["total", "magnetization_x", "magnetization_y",
                                               "magnetization_z"] * 2
    for i, f in enumerate(fields):
        assert f.metadata["trajectory_frame"] == i // 4
        assert f.atoms.positions[0, 0] == 1 + i // 4
        np.testing.assert_allclose(f.values, (i + 1) / 125)
    for invalid in (chg(1, range(3)), chg(1, range(5)), chg(1, range(4)) + chg(2, range(2)),
                    chg(1, range(4))[:-5]):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            read_volumetric_file(path, fmt)


def test_point_anchor_and_axial_spin_transform():
    a = Atoms("Fe", positions=[[-.1, 1, 1]], cell=[10]*3, pbc=True)
    a.set_constraint(Hookean(0, [0, 0, 0], k=3., rt=.5))
    b = to_new_cell(a)
    np.testing.assert_allclose(b.constraints[0].origin, [10, 0, 0])
    assert b.constraints[0].adjust_potential_energy(b) == pytest.approx(
        a.constraints[0].adjust_potential_energy(a))
    a.set_constraint()
    a.set_initial_magnetic_moments([[1., 2., 3.]])
    for q in (np.diag([-1., 1., 1.]), np.array([[0, 1., 0], [-1., 0, 0], [0, 0, 1.]])):
        b = _affine_cell_change(a, a.cell.array @ q)
        np.testing.assert_allclose(b.get_initial_magnetic_moments(), np.linalg.det(q) * np.array([[1., 2., 3.]]) @ q)
        c = _affine_cell_change(b, a.cell.array)
        np.testing.assert_allclose(c.get_initial_magnetic_moments(), [[1., 2., 3.]])
    with pytest.raises(ValueError, match="magnetic"):
        _affine_cell_change(a, np.diag([11., 10., 10.]))
    a.set_initial_magnetic_moments(None)
    a.set_initial_magnetic_moments([2.])
    assert _affine_cell_change(a, np.diag([11., 10., 10.])).get_initial_magnetic_moments()[0] == 2.


def test_chgcar_does_not_scan_past_a_second_structure(tmp_path):
    path = tmp_path / "renamed.dat"
    path.write_text(chg(1, [1]) + chg(2, [2]))
    for fmt in ("chgcar", "vasp-density"):
        with pytest.raises(ValueError, match="multiple configurations"):
            read_volumetric_file(path, fmt)
    path.write_text(chg(1, [1]) + "augmentation occupancies 1 3\n.2 .3 .4\n"
                    + "\n2 2 2\n" + "2 " * 8 + "\n")
    fields = read_volumetric_file(path, "chgcar")
    assert [f.component for f in fields] == ["total", "spin_difference"]
    np.testing.assert_allclose(fields[1].values, 2/125)


def test_optimizer_keeps_individual_constraints(tmp_path):
    from v_ase.project import read_project_archive, write_project_archive
    from v_ase.relax import run_opt_thread
    a = Atoms("Cu2", positions=[[0, 0, 0], [2., 0, 0]], cell=[10]*3)
    a.set_constraint([FixedLine(0, [1, 0, 1]), FixedPlane(0, [0, 0, 1])])
    s = EditorSession("constraints", a.copy(), a.copy())
    s.push_history()
    run_opt_thread(s, .05, 2, 0)
    np.testing.assert_allclose(s.working_atoms.positions[0], 0., atol=1e-12)
    published = s.working_atoms.copy()
    path = tmp_path / "saved.vase"
    write_project_archive(path, s, {"display": {}})
    restored = read_project_archive(path).frames[0]
    s.undo()
    for model in (published, restored, s.working_atoms):
        assert [type(c) for c in model.constraints] == [FixedLine, FixedPlane]
        for actual, expected in zip(model.constraints, a.constraints):
            np.testing.assert_allclose(actual.dir, expected.dir)
            np.testing.assert_array_equal(actual.index, expected.index)


@pytest.mark.parametrize("outcome", ["stopped", "error"])
def test_optimizer_keeps_constraints_on_interruption(monkeypatch, outcome):
    from v_ase import relax
    a = Atoms("Cu2", positions=[[0, 0, 0], [2., 0, 0]], cell=[10]*3)
    a.set_constraint([FixedLine(0, [1, 0, 1]), FixedPlane(0, [0, 0, 1])])
    s = EditorSession("interrupted", a.copy(), a.copy())
    messages = []
    monkeypatch.setattr(relax.ws_manager, "broadcast_sync", lambda message, *_: messages.append(message))

    def interrupt(dyn, **kwargs):
        dyn.call_observers()
        assert [type(c) for c in s.working_atoms.constraints] == [FixedLine, FixedPlane]
        if outcome == "error":
            raise ValueError("test interruption")
        s.stop_relax = True
        dyn.call_observers()

    monkeypatch.setattr(relax.QuasiNewton, "run", interrupt)
    relax.run_opt_thread(s, .05, 2, 0)
    assert messages[-1]["status"] == outcome
    if outcome == "error":
        assert "test interruption" in messages[-1]["message"]
    assert [type(c) for c in s.working_atoms.constraints] == [FixedLine, FixedPlane]
    assert not s.is_relaxing

def test_clock_error_reaches_api_and_cli_without_writing_a_fit(tmp_path, monkeypatch):
    from v_ase.trajectory_analysis import main

    frames = [Atoms("Li", positions=[[i, 0, 0]], info={"time_fs": i * 5.})
              for i in range(4)]
    for i in (0, 1, 3):
        frames[i].info["step"] = i * 10
    source = tmp_path / "interrupted.traj"
    write(source, frames)
    session = EditorSession("clock", frames[0].copy(), frames[0].copy(),
                            trajectory_frames=frames)
    monkeypatch.setitem(sessions, "clock", session)
    response = TestClient(app).post("/api/analysis/msd/clock", json={
        "frame_interval_fs": 5., "fit_start": 1, "fit_end": 4})
    assert response.status_code == 400 and "step" in response.json()["detail"]
    target = tmp_path / "fit.json"
    with pytest.raises(ValueError, match="Incomplete.*step"):
        main(["msd", str(source), "--dt-fs", "5", "--fit", "1", "4", "-o", str(target)])
    assert not target.exists()


def test_finite_cluster_undefined_like_pair_has_no_weight():
    a = Atoms("CuO", positions=[[0, 0, 0], [3., 0, 0]])
    b = a + Atoms("Cu", positions=[[1., 0, 0]])
    avg = trajectory_rdf([a, b], None, cutoff=4., bins=20, pair_mode="all")
    assert avg.partial_counts == {"Cu|Cu": 1, "Cu|O": 2, "O|O": 0}
    assert "O|O" not in avg.partial
    assert avg.partial["Cu|Cu"].sum() * .2 == pytest.approx(1.)

def test_chg_upload_and_project_preserve_noncollinear_grids(monkeypatch, tmp_path):
    from v_ase.project import read_project_archive, write_project_archive

    session = EditorSession("spin", Atoms(), Atoms())
    monkeypatch.setitem(sessions, "spin", session)
    client = TestClient(app)
    payload = chg(1, range(1, 5)) + chg(2, range(5, 9))
    response = client.post("/api/file/load/spin", params={"filename": "CHG", "runtime_mode": "edit"},
                           content=payload.encode())
    assert response.status_code == 200, response.text[:200]
    dest = tmp_path / "spin.vase"
    write_project_archive(dest, session, {"display": {}})
    restored = read_project_archive(dest)
    for frames, fields in ((session.trajectory_frames, session.volumetric_datasets),
                           (restored.frames, restored.volumetric_datasets)):
        assert len(frames) == 2 and len(fields) == 8
        for i, field in enumerate(fields):
            assert field.metadata["trajectory_frame"] == i // 4
            assert field.component == ["total", "magnetization_x",
                                       "magnetization_y", "magnetization_z"][i % 4]
            assert frames[i // 4].positions[0, 0] == 1 + i // 4
            np.testing.assert_allclose(field.values, (i + 1) / 125, rtol=1e-6)


def test_six_separate_boundary_waters_have_no_spurious_repulsion():
    box = Atoms(cell=[15, 12, 10], pbc=True)
    groups = []
    for x in (2., 7., 12.):
        for y in (3., 9.):
            water = molecule("H2O")
            water.positions += [x, y, .1] - water.positions[0]
            groups.append(list(range(len(box), len(box) + 3)))
            box += water
    box.wrap()
    energy, forces = repulsion(box, groups)
    assert energy == pytest.approx(0, abs=1e-12)
    np.testing.assert_allclose(forces, 0., atol=1e-12)
    for o, h1, h2 in groups:
        np.testing.assert_allclose(box.get_distances(o, [h1, h2], mic=True),
                                   .968565018262585, atol=1e-12, rtol=0)


@pytest.mark.parametrize("mode", ["view", "edit"])
@pytest.mark.parametrize("disk", [True, False])
def test_explicit_chg_preserves_frame_volumes_and_document(tmp_path, monkeypatch, mode, disk):
    seed = Atoms("Au")
    session = EditorSession("volumes", seed, seed.copy(), config={"launch_directory": str(tmp_path)})
    monkeypatch.setitem(sessions, "volumes", session)
    session.push_history()
    previous = session.history[-1]
    client = TestClient(app)
    path = tmp_path / "renamed.dat"
    first = chg(1, range(1, 5)).replace("5 0 0", "4 0 0")

    def load(position, fmt):
        path.write_text(first + chg(position, range(5, 9)))
        options = dict(input_format=fmt, runtime_mode=mode, index=":")
        if disk:
            return client.post("/api/file/load-path/volumes", json=dict(path=path.name, **options))
        return client.post("/api/file/load/volumes", params=dict(filename=path.name, **options),
                           content=path.read_bytes())

    for fmt in ("chg", "vasp-chg"):
        assert load("nan", fmt).status_code == 400
        assert session.working_atoms.symbols == "Au" and session.history[-1] is previous
    for fmt in ("chg", "vasp-chg"):
        assert load(2, fmt).status_code == 200
        assert session.frame_count == 2 and len(session.volumetric_datasets) == 8
        for i, field in enumerate(session.volumetric_datasets):
            assert field.metadata["trajectory_frame"] == i // 4
            np.testing.assert_allclose(field.values, (i + 1) / (100 if i < 4 else 125), rtol=1e-6)


@pytest.mark.parametrize("suffix", [".extxyz", ".xyz", ".extxyz.gz", ""])
def test_xyz_rejects_unconsumed_input(tmp_path, suffix):
    import gzip

    path = tmp_path / ("incomplete" + suffix)
    for tail in ("\n" + XYZ.format(1), "\n1\n", "1\ncomment\nCu 1 2\n", "\ntrailing data"):
        data = (XYZ.format(0) + tail).encode()
        path.write_bytes(gzip.compress(data) if suffix.endswith(".gz") else data)
        with pytest.raises(ValueError):
            read_structure_frames(path, index=":")


def test_dump_row_boundaries_match_in_view_and_edit(tmp_path):
    from v_ase.io import read_fast_lammps_dump

    good = DUMP.format(0).replace("ATOMS\n1\n", "ATOMS\n2\n") + "2 1 5 6 7\n"
    bad = good.replace("1 1 0 0 0\n2 1", "1 1 0 0\n4 2 1")
    path = tmp_path / "shift.dump"
    for text in (bad, good + bad):
        path.write_text(text)
        for reader in (read_fast_lammps_dump, read_structure_frames):
            with pytest.raises(ValueError, match="row"):
                reader(path)


@pytest.mark.parametrize("length,cutoff", [(2., .62), (2.7, 1.4)])
@pytest.mark.parametrize("y", [1., .1])
def test_flexible_water_replica_and_restart(length, cutoff, y, monkeypatch):
    from v_ase import add_atoms
    from v_ase.relax import clear_relaxation_trajectory

    box = Atoms(cell=[8, length, 8], pbc=True)
    s = EditorSession("replica", box, box.copy())
    start_atom_addition(s, dict(content_kind="molecules", molecules=[dict(name="H2O", count=1)],
                                placement_mode="random", seed=42, rigid_molecules=False,
                                constrain_to_domain=True))
    water = molecule("H2O")
    s.working_atoms.positions[:] = water.positions - water.positions[0] + [4, y, 4]
    overlap = cutoff - (length - water.get_distance(1, 2))
    messages = []
    monkeypatch.setattr(add_atoms.ws_manager, "broadcast_sync", lambda msg, *_: messages.append(msg))
    options = {} if length == 2. else {"pair_cutoffs": {"H-H": cutoff}}
    for _ in range(2):
        start_atom_addition_relaxation(s, dict(**options, k_repulsion=5., fmax=.05,
                                               steps=1, constrain_to_domain=True))
        deadline = time.monotonic() + 10
        while s.atom_addition.is_relaxing:
            assert time.monotonic() < deadline
            time.sleep(.01)
        initial = next(m for m in messages if m["type"] == "add_atoms_relax_step")
        assert s.atom_addition.pair_cutoffs["H-H"] == pytest.approx(cutoff)
        assert initial["energy"] == pytest.approx(2.5 * overlap**2, abs=1e-10)
        assert initial["fmax"] == pytest.approx(5 * overlap, abs=1e-10)
        assert s.atom_addition.step == 1
        assert messages[-1]["type"] == "add_atoms_relax_finished"
        np.testing.assert_array_equal(messages[-1]["positions"], s.working_atoms.positions)
        assert bool(messages[-1]["molecule_images"]) == (y == .1)
        messages.clear()
        overlap = cutoff - s.working_atoms.get_distance(1, 2, mic=True)
        assert overlap > 0
    payload = dict(kind="add-atoms", retain="displayed", positions=initial["positions"])
    with pytest.raises(ValueError, match="Invalid molecule image"):
        clear_relaxation_trajectory(s, dict(**payload, molecule_images=[[12, 1, 0, 0]]))
    clear_relaxation_trajectory(s, dict(**payload, molecule_images=initial["molecule_images"]))
    restored = s.working_atoms.copy()
    add_atoms._restore_molecule_images(restored, s.atom_addition)
    assert restored.get_distance(1, 2) == pytest.approx(
        length - cutoff + initial["fmax"] / 5, abs=1e-10)
    clear_relaxation_trajectory(s, dict(kind="add-atoms", retain="initial",
                                      positions=(water.positions-water.positions[0]+[4, y, 4]).tolist()))
    assert s.atom_addition.molecule_images is None


def test_merged_hull_boundary_and_sharing():
    from collections import Counter
    from itertools import product

    for dz in (.002, .0001):
        positions = [[0, 0, 0], [0, 0, 2], *product((-1, 1), (-1, 1), (-1, 1, 3)), [0, 0, 1 + dz]]
        a = Atoms("Cs2Cl13", positions=positions)
        result = calculate_polyhedra(a, [dict(id="cubes", centers={"elements": ["Cs"]},
            ligands={"elements": ["Cl"]}, maxDistance=2.)])
        assert len(result["polyhedra"]) == 2
        for p in result["polyhedra"]:
            boundaries = Counter(tuple(sorted((u, v))) for face in p["faces"]
                                 for u, v in zip(face, face[1:] + face[:1]))
            assert set(boundaries.values()) == {2}
            assert set(boundaries) == {tuple(sorted(e)) for e in p["edges"]}
            assert p["hullVertexCount"] == 8
            assert p["hullVertexCount"] - len(p["edges"]) + len(p["faces"]) == 2
            assert p["sharingCounts"] == {"face": 1}
            assert "nonvertex-neighbors" in p["warnings"] and p["quadraticElongation"] is None


@pytest.mark.parametrize("separation", [1., 1.6, 3.6])
def test_whole_molecule_contacts_match_explicit_replica_sum_and_gradient(separation):
    # The first case is a tie. In the last case the internal pair crosses
    # more than one repeat. Only the zero translation belongs to this H2.
    cell = np.array([[2., .25, 0], [0., 6., 0], [.5, .1, 8.]])
    a = Atoms("H2", positions=[[0., 0., 0.], separation * cell[0] / 2],
              cell=cell, pbc=(True, False, True), tags=[3, 3])
    a.calc = AdditionRepulsionCalculator(
        min_bondinfo={"H-H": 1.8}, k_repulsion=5., cutoff_scale=1., mic=True,
        molecule_groups=[[0, 1]], molecules_unwrapped=True)
    expected = 0.
    for shift in range(-4, 5):
        if shift:
            distance = np.linalg.norm(a.positions[1] + shift * cell[0])
            expected += 2.5 * max(1.8 - distance, 0.)**2
    assert a.get_potential_energy() == pytest.approx(expected, abs=1e-12)
    forces = a.get_forces()
    np.testing.assert_allclose(forces.sum(axis=0), 0., atol=1e-12)
    step = 1e-6
    for axis in range(3):
        initial = a.positions[1, axis]
        a.positions[1, axis] = initial + step
        plus = a.get_potential_energy()
        a.positions[1, axis] = initial - step
        minus = a.get_potential_energy()
        a.positions[1, axis] = initial
        assert forces[1, axis] == pytest.approx((minus - plus)/(2*step), abs=2e-8)


def test_absolute_noise_is_not_invariant_under_rescaling():
    a = Atoms("CsCl", scaled_positions=[[0]*3, [.5]*3], cell=[.412]*3, pbc=True).repeat((2, 2, 2))
    a.positions += np.random.default_rng(55).normal(scale=.001, size=a.positions.shape)
    cubes = calculate_polyhedra(a, [dict(id="small", centers={"elements": ["Cs"]},
        ligands={"elements": ["Cl"]}, maxDistance=.38)])["polyhedra"]
    assert len(cubes) == 8
    assert all(len(p["faces"]) > 6 and p["quadraticElongation"] is None for p in cubes)


def test_rdf_never_coexisting_pair_reports_zero():
    import csv

    frames = [Atoms(symbols, positions=[[0, 0, 0], [1, 0, 0]], cell=[10]*3, pbc=True)
              for symbols in ("Cu2", "O2")]
    options = dict(active_pairs=[["Cu", "O"]], coordination=True, cutoff=4, bins=20)
    for result in (calculate_rdf(frames[0], **options), trajectory_rdf(frames, None, **options)):
        assert not result.partial and result.partial_counts == {"Cu|O": 0}
        assert result.coordination_counts == {"total": result.frame_count, "Cu|O": 0, "reverse Cu|O": 0}
        assert set(result.coordination) == {"total"}
        assert any("Cu|O" in msg for msg in result.warnings)
        row = next(csv.DictReader(rdf_csv(result).decode().splitlines()))
        assert row["frames Cu|O"] == row["frames CN Cu|O"] == row["frames CN reverse Cu|O"] == "0"
    for frame in frames:
        frame.pbc = [True, True, False]
    avg = trajectory_rdf(frames, None, pair_mode="all", cutoff=4, bins=20)
    assert avg.partial_counts == {"Cu|Cu": 1, "O|O": 1}
    np.testing.assert_allclose(sum(avg.partial.values()), 2 * avg.total)


def test_shared_linear_direction_survives_preview_apply_export_and_undo(monkeypatch):
    from ase.calculators.singlepoint import SinglePointCalculator
    from v_ase.export import _export_atoms_snapshot

    a = Atoms("Cu", positions=[[1., 2., 3.]])
    first, second = np.array([1., 1., 0.]), np.array([0., 1., 1.])
    a.set_constraint([FixedPlane(0, first), FixedPlane(0, second)])
    s = EditorSession("direction", a.copy(), a.copy())
    monkeypatch.setitem(sessions, "direction", s)
    axis = np.cross(first, second)
    projector = np.outer(axis, axis) / (axis @ axis)
    delta = np.array([[.3, .2, .5]])
    expected = a.positions + delta @ projector
    s.working_atoms.calc = SinglePointCalculator(s.working_atoms, forces=delta)
    np.testing.assert_allclose(s.working_atoms.get_forces(), delta @ projector, atol=1e-12)
    assert s.working_atoms.get_number_of_degrees_of_freedom() == 1
    payload = {"positions": (a.positions + delta).tolist(), "apply_constraint": True}
    np.testing.assert_allclose(_export_atoms_snapshot(s, payload).positions, expected, atol=1e-12)
    client = TestClient(app)
    preview = client.post("/api/constrain/direction", json=payload)
    np.testing.assert_allclose(preview.json()["positions"], expected, atol=1e-12)
    np.testing.assert_array_equal(s.working_atoms.positions, a.positions)
    assert client.post("/api/apply/direction", json=payload).status_code == 200
    np.testing.assert_allclose(s.working_atoms.positions, expected, atol=1e-12)
    s.undo()
    np.testing.assert_array_equal(s.working_atoms.positions, a.positions)
    assert len(s.working_atoms.constraints) == 2
    payload["apply_constraint"] = False
    assert client.post("/api/apply/direction", json=payload).status_code == 200
    np.testing.assert_allclose(s.working_atoms.positions, a.positions + delta, atol=1e-12)


@pytest.mark.parametrize("reverse", [True, False])
def test_apply_and_restart_use_same_intersection(monkeypatch, reverse):
    from ase.constraints import FixAtoms

    a = Atoms("Cu2", positions=[[0., 0, 0], [1.5, 0, 0]])
    original = [FixedLine(0, [1, 0, 1]), FixedPlane(0, [0, 0, 1]), FixAtoms([1])]
    a.set_constraint(original[::-1] if reverse else original)
    s = EditorSession("restart", a.copy(), a.copy())
    monkeypatch.setitem(sessions, "restart", s)
    client = TestClient(app)
    for action, dx in (("relax/start", 0.), ("relax/start", .3), ("apply", .4)):
        r = client.post(f"/api/{action}/restart", json=dict(
            positions=[[dx, 0, 0], [1.5, 0, 0]], apply_constraint=True, steps=2))
        assert r.status_code == 200, r.text[:200]
        deadline = time.monotonic() + 10
        while s.is_relaxing:
            assert time.monotonic() < deadline
            time.sleep(.01)
        np.testing.assert_allclose(s.working_atoms.positions, a.positions, atol=1e-12)
        assert list(map(type, s.working_atoms.constraints)) == list(map(type, a.constraints))
        assert np.linalg.norm(s.working_atoms.get_forces(apply_constraint=False)) > 0
        np.testing.assert_allclose(s.working_atoms.get_forces(), 0., atol=1e-12)
