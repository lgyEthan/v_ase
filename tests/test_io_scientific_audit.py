"""Scientific values and atom identity must survive fast display I/O."""
from pathlib import Path

import numpy as np
import pytest

from v_ase.io import read_custom_lammps_dump, read_fast_lammps_dump


def write_frames(path: Path, rows, timestep=0):
    blocks = []
    for index, frame in enumerate(rows):
        blocks.append(
            f"ITEM: TIMESTEP\n{timestep + index}\nITEM: NUMBER OF ATOMS\n{len(frame)}\n"
            "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
            "ITEM: ATOMS id type mol x y z fx fy fz q\n"
            + "\n".join(frame) + "\n"
        )
    path.write_text("".join(blocks))


@pytest.mark.parametrize("base", [2**24, 2**53, 2**63 - 3])
def test_large_integer_ids_track_atoms_exactly_across_reordered_frames(tmp_path, base):
    path = tmp_path / "ids.lammpstrj"
    write_frames(path, [
        [f"{base} 1 {base+1} 1 0 0 0 0 0 0", f"{base+1} 1 {base} 2 0 0 0 0 0 0"],
        [f"{base+1} 1 {base} 3 0 0 0 0 0 0", f"{base} 1 {base+1} 4 0 0 0 0 0 0"],
    ], timestep=2**53 + 17)
    result = read_fast_lammps_dump(path)
    np.testing.assert_array_equal(result.atoms.arrays["lammps_id"], [base, base + 1])
    np.testing.assert_array_equal(result.trajectory.read_positions(1)[:, 0], [4, 3])
    for frame in [result.trajectory.read_atoms(1), read_custom_lammps_dump(path)[1]]:
        np.testing.assert_array_equal(frame.arrays["lammps_id"], [base, base + 1])
        np.testing.assert_array_equal(frame.arrays["mol"], [base + 1, base])
        np.testing.assert_array_equal(frame.positions[:, 0], [4, 3])
        assert frame.info["timestep"] == 2**53 + 18


def test_scientific_materialization_rereads_fp64_while_display_stream_stays_fp32(tmp_path):
    path = tmp_path / "precision.lammpstrj"
    write_frames(path, [["1 1 0 100000000.125 0 0 100000000.25 0 0 0.123456789123456"]])
    original = path.read_bytes()
    result = read_fast_lammps_dump(path)
    preview = result.trajectory.read_positions(0)
    assert preview.dtype == np.float32
    assert preview[0, 0] == 100000000
    for atoms in [result.atoms, result.trajectory.read_atoms(0)]:
        assert atoms.positions[0, 0] == 100000000.125
        assert atoms.arrays["forces"][0, 0] == 100000000.25
        assert atoms.get_initial_charges()[0] == 0.123456789123456
    assert path.read_bytes() == original


@pytest.mark.parametrize("reader", [read_fast_lammps_dump, read_custom_lammps_dump])
@pytest.mark.parametrize("ids", [(3, 3), (0, 1), (-2, 1)])
def test_invalid_identity_never_silently_becomes_a_valid_trajectory(tmp_path, reader, ids):
    path = tmp_path / "invalid.lammpstrj"
    write_frames(path, [[f"{i} 1 0 {j} 0 0 0 0 0 0" for j, i in enumerate(ids)]])
    with pytest.raises(ValueError, match="positive and unique"):
        reader(path)


def test_large_identity_change_is_rejected_even_when_float32_values_coincide(tmp_path):
    path = tmp_path / "changed.lammpstrj"
    base = 2**53
    write_frames(path, [[f"{base} 1 0 1 0 0 0 0 0 0"], [f"{base+1} 1 0 2 0 0 0 0 0 0"]])
    result = read_fast_lammps_dump(path)
    with pytest.raises(ValueError, match="ids changed"):
        result.trajectory.read_positions(1)


def test_virtual_dump_rejects_species_changes_and_safe_reader_preserves_them(tmp_path):
    import asyncio
    from fastapi import HTTPException
    from v_ase.server import get_frame_positions
    from v_ase.session import EditorSession, sessions

    path = tmp_path / "reactive.lammpstrj"
    write_frames(path, [["1 1 0 1 0 0 0 0 0 0"], ["1 8 0 2 0 0 0 0 0 0"]])
    result = read_fast_lammps_dump(path)
    with pytest.raises(ValueError, match="atom types changed.*Edit mode"):
        result.trajectory.read_positions(1)
    with pytest.raises(ValueError, match="atom types changed"):
        result.trajectory.read_atoms(1)
    assert [atoms.get_chemical_symbols() for atoms in read_custom_lammps_dump(path)] == [["H"], ["O"]]
    session = EditorSession("changing-species", result.atoms.copy(), result.atoms.copy(),
                            trajectory_source=result.trajectory)
    sessions[session.session_id] = session
    with pytest.raises(HTTPException, match="atom types changed") as error:
        asyncio.run(get_frame_positions(session.session_id, 1))
    assert error.value.status_code == 400
    assert session.current_frame == 0
    np.testing.assert_array_equal(session.working_atoms.positions, result.atoms.positions)


@pytest.mark.parametrize("changed", ["cell", "origin"])
def test_small_lattice_changes_cannot_use_a_positions_only_cache(changed):
    from ase import Atoms
    from v_ase.server import trajectory_layout_compatible
    from v_ase.session import EditorSession

    first = Atoms("H", cell=[10, 10, 10], pbc=True)
    second = first.copy()
    if changed == "cell":
        second.cell[0, 0] += 1e-6
    else:
        second.set_celldisp([1e-6, 0, 0])
    session = EditorSession("changing-lattice", first.copy(), first.copy(),
                            trajectory_frames=[first, second])
    assert trajectory_layout_compatible(session) is False


@pytest.mark.parametrize("coordinates", ["x y z", "xs ys zs", "xu yu zu", "xsu ysu zsu"])
@pytest.mark.parametrize("general", [False, True])
def test_triclinic_dump_cell_boundary_flags_and_cartesian_origin(tmp_path, coordinates, general):
    # Restricted box bounds enclose all eight corners; they are not cell lengths.
    cell = np.array([[4., 0, 0], [-1.5, 5, 0], [0.75, -0.5, 6]])
    origin = np.array([2., -3., 1.])
    fractional = np.array([[.2, .3, .4], [.8, .6, .1]])
    if general:
        rotation = np.array([[0., 1., 0], [-1., 0, 0], [0, 0, 1]])
        cell = cell @ rotation
        header = "abc origin pp ff pp"
        bounds = "\n".join(" ".join(map(str, [*row, offset])) for row, offset in zip(cell, origin))
    else:
        header = "xy xz yz pp ff pp"
        bounds = ".5 6.75 -1.5\n-3.5 2 .75\n1 7 -.5"
    expected = fractional @ cell + origin
    scaled = coordinates.startswith(("xs ", "xsu "))
    values = fractional if scaled else expected
    path = tmp_path / "skew.lammpstrj"
    path.write_text("ITEM: TIMESTEP\n0\nITEM: NUMBER OF ATOMS\n2\nITEM: BOX BOUNDS "
                    + header + "\n" + bounds + "\nITEM: ATOMS id type " + coordinates + "\n"
                    + "\n".join(f"{i+1} 1 " + " ".join(map(str, row)) for i, row in enumerate(values)) + "\n")
    fast = read_fast_lammps_dump(path)
    for atoms in [fast.atoms, fast.trajectory.read_atoms(0), read_custom_lammps_dump(path)[0]]:
        np.testing.assert_allclose(atoms.cell, cell, atol=1e-12)
        np.testing.assert_array_equal(atoms.pbc, [True, False, True])
        np.testing.assert_allclose(atoms.positions, expected, atol=1e-12)
        np.testing.assert_allclose(atoms.get_celldisp(), origin, atol=1e-12)
    np.testing.assert_allclose(fast.trajectory.read_positions(0), expected, atol=5e-7)


@pytest.mark.parametrize("reader", [read_fast_lammps_dump, read_custom_lammps_dump])
def test_dump_explicit_element_units_and_custom_array_are_preserved(tmp_path, reader):
    from v_ase.atom_scalars import atom_scalar_catalog

    path = tmp_path / "real.lammpstrj"
    path.write_text(
        "ITEM: UNITS\nreal\n"
        "ITEM: TIME\n0\nITEM: TIMESTEP\n0\nITEM: NUMBER OF ATOMS\n2\n"
        "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
        "ITEM: ATOMS id type element mass x y z fx fy fz c_custom\n"
        "2 1 Cu 1.008 0 0 0 1 0 0 23.0123456789\n"
        "1 29 H 63.546 1 0 0 0 2 0 35\n"
        "ITEM: TIME\n1\nITEM: TIMESTEP\n1\nITEM: NUMBER OF ATOMS\n2\n"
        "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
        "ITEM: ATOMS id type element mass x y z fx fy fz c_custom\n"
        "1 29 H 63.546 1 0 0 0 3 0 35\n"
        "2 1 Cu 1.008 0 0 0 1 0 0 23.0123456789\n"
    )
    result = reader(path)
    frame = result.trajectory.read_atoms(1) if hasattr(result, "trajectory") else result[1]
    assert frame.get_chemical_symbols() == ["H", "Cu"]
    np.testing.assert_array_equal(frame.arrays["lammps_type"], [29, 1])
    np.testing.assert_array_equal(frame.arrays["lammps_element_source"], ["element", "element"])
    np.testing.assert_allclose(frame.arrays["forces"], [[0, 3 * 0.0433641, 0], [0.0433641, 0, 0]], rtol=1e-5)
    np.testing.assert_array_equal(frame.arrays["c_custom"], [35., 23.0123456789])
    assert next(item["unit"] for item in atom_scalar_catalog(frame) if item["id"] == "force:norm") == "eV/A"
    if hasattr(result, "trajectory"):
        np.testing.assert_array_equal(result.trajectory.read_force_vectors(1), frame.arrays["forces"])


def test_dump_unknown_units_and_ambiguous_mass_are_explicit(tmp_path):
    from v_ase.atom_scalars import atom_scalar_catalog

    path = tmp_path / "unspecified.lammpstrj"
    path.write_text(
        "ITEM: TIMESTEP\n0\nITEM: NUMBER OF ATOMS\n1\n"
        "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
        "ITEM: ATOMS id type mass x y z fx fy fz\n1 1 40.0 0 0 0 2 0 0\n"
    )
    atoms = read_custom_lammps_dump(path)[0]
    assert atoms.get_chemical_symbols() == ["X"]
    assert atoms.arrays["lammps_element_source"].tolist() == ["ambiguous_mass"]
    assert atoms.arrays["forces"][0, 0] == 2.
    assert next(item["unit"] for item in atom_scalar_catalog(atoms) if item["id"] == "force:norm") == "file-native"
    declared = read_fast_lammps_dump(path, units="real").atoms
    assert declared.arrays["forces"][0, 0] == pytest.approx(2 * 0.0433641, rel=1e-5)


def test_custom_species_extxyz_keeps_ase_lattice_vector_order(tmp_path):
    from ase import Atoms
    from ase.io import write
    from v_ase.io import atom_labels, read_structure_frames

    path = tmp_path / "skew.extxyz"
    expected = np.array([[3., 0, 0], [1, 4, 0], [2, .3, 5]])
    write(path, Atoms("C", positions=[[.25, .5, 2.]], cell=expected, pbc=True))
    path.write_text(path.read_text().replace("\nC ", "\nC_sub "))
    frame = read_structure_frames(path)[0]
    np.testing.assert_array_equal(frame.cell.array, expected)
    assert atom_labels(frame) == ["C_sub"]


def test_lj_dump_cannot_produce_angstrom_rdf_or_si_force_tangents(tmp_path, monkeypatch):
    import asyncio

    from v_ase.analysis import calculate_rdf
    from v_ase.serialization import atoms_to_json
    from v_ase.server import get_trajectory_energy
    from v_ase.session import EditorSession, sessions

    path = tmp_path / "lj.lammpstrj"
    write_frames(path, [["1 1 0 1 0 0 1 0 0 0"], ["1 1 0 2 0 0 1 0 0 0"]])
    frames = read_custom_lammps_dump(path, units="lj")
    for index, frame in enumerate(frames):
        frame.info["energy_eV"] = float(index)
    payload = atoms_to_json(frames[0])
    assert payload["metadata"]["units"] == "dimensionless (lj)"
    assert payload["metadata"]["force_units"] == "dimensionless (lj)"
    with pytest.raises(ValueError, match="require coordinates in Å"):
        calculate_rdf(frames[0])
    session = EditorSession("lj-native-test", frames[0], frames[0].copy(), trajectory_frames=frames)
    monkeypatch.setitem(sessions, session.session_id, session)
    series = asyncio.run(get_trajectory_energy(session.session_id, neb_images=2))
    assert "needs positions in Å and saved forces in eV/Å" in series["nebError"]


@pytest.mark.parametrize("mode", ["view", "edit"])
def test_desktop_reader_choice_round_trips_through_mode_changes_and_project(tmp_path, monkeypatch, mode):
    import asyncio

    from ase import Atoms
    from v_ase.atom_scalars import atom_force_vectors
    from v_ase.project import read_project_archive, write_project_archive
    from v_ase.server import load_structure_path, update_session_mode
    from v_ase.session import EditorSession, sessions

    path = tmp_path / "undeclared.lammpstrj"
    write_frames(path, [
        ["1 1 0 1.000000000001 0 0 1 0 0 0"],
        ["1 1 0 2.000000000001 0 0 2 0 0 0"],
    ])
    empty = Atoms()
    session = EditorSession("reader-choice", empty, empty.copy(),
                            config={"launch_directory": str(tmp_path)})
    monkeypatch.setitem(sessions, session.session_id, session)
    data = asyncio.run(load_structure_path(session.session_id, {
        "path": path.name, "input_format": "lammpstrj:real", "runtime_mode": mode,
    }))
    assert data["metadata"]["lammps_units"] == "real"
    assert data["metadata"]["force_units"] == "eV/A"
    assert data["metadata"]["virtual_trajectory"] is (mode == "view")
    asyncio.run(update_session_mode(session.session_id, {"viz_only": False, "frame_index": 1}))
    assert session.working_atoms.positions[0, 0] == 2.000000000001
    assert atom_force_vectors(session.working_atoms)[0, 0] == pytest.approx(2 * 0.0433641, rel=1e-5)
    archive = write_project_archive(tmp_path / "converted.vase", session, {})
    reopened = read_project_archive(archive)
    assert reopened.current_frame == 1
    assert [frame.info["lammps_units"] for frame in reopened.frames] == ["real", "real"]
    assert atom_force_vectors(reopened.frames[1])[0, 0] == pytest.approx(2 * 0.0433641, rel=1e-5)
