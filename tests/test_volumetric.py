from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
import zipfile

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.vasp import VaspChargeDensity
from ase.io.cube import write_cube
from ase.io.xsf import write_xsf

from v_ase.volumetric import (
    ISOSURFACE_BINARY_MAGIC,
    MAX_ISOSURFACE_SMOOTHING_ITERATIONS,
    MAX_VOLUMETRIC_SMEARING_SIGMA,
    VOLUMETRIC_PLANE_BINARY_MAGIC,
    VolumetricData,
    _max_grid_points,
    _read_vasp_structure_configuration,
    _smear_scalar_grid,
    _smooth_mesh_vertices,
    combine_volumetric_datasets,
    generate_isosurface,
    generate_volumetric_plane,
    normalize_volumetric_precision,
    read_volumetric_file,
    resolve_volumetric_format,
    volumetric_frame_assignments,
)
from v_ase.project import (
    MAX_ARCHIVE_MEMBERS,
    read_project_archive,
    replace_session_from_project,
    write_project_archive,
)
from v_ase.server import (
    _append_session_from_file,
    _replace_session_from_file,
    apply_supercell,
    create_volumetric_difference,
    delete_volumetric_dataset,
    reset_coordinates,
    session_atoms_to_json,
    undo as undo_session,
    volumetric_isosurface,
    volumetric_plane,
)
from v_ase.session import EditorSession, sessions
from v_ase.viewer import view


def test_volumetric_format_detection_covers_vasp_and_qe_exchange_formats(tmp_path):
    assert resolve_volumetric_format(tmp_path / "CHGCAR") == "vasp-density"
    assert resolve_volumetric_format(tmp_path / "LOCPOT") == "vasp-potential"
    assert resolve_volumetric_format(tmp_path / "PARCHG") == "vasp-partial-density"
    assert resolve_volumetric_format(tmp_path / "PARCHG_m0.1_to_0.0") == "vasp-partial-density"
    assert resolve_volumetric_format(tmp_path / "LOCPOT-reference") == "vasp-potential"
    assert resolve_volumetric_format(tmp_path / "density.cube") == "cube"
    assert resolve_volumetric_format(tmp_path / "density.xsf") == "xsf"
    assert resolve_volumetric_format(tmp_path / "unknown.dat") is None
    assert resolve_volumetric_format(tmp_path / "anything", "qe-cube") == "cube"


def test_vasp_structure_reader_supports_ase_without_configuration_helper(
    monkeypatch,
):
    expected = Atoms("H", positions=[[0.0, 0.0, 0.0]])
    calls = []

    monkeypatch.delattr(
        "v_ase.volumetric.ase_vasp.read_vasp_configuration",
        raising=False,
    )

    def legacy_reader(handle):
        calls.append(handle)
        return expected

    monkeypatch.setattr("v_ase.volumetric.ase_vasp.read_vasp", legacy_reader)
    handle = io.StringIO("legacy ASE input")

    assert _read_vasp_structure_configuration(handle) is expected
    assert calls == [handle]


def test_documented_volumetric_grid_limit_environment_variable_is_authoritative(
    monkeypatch,
):
    monkeypatch.setenv("V_ASE_MAX_VOLUME_POINTS", "1100000")
    monkeypatch.setenv("V_ASE_MAX_VOLUMETRIC_POINTS", "1250000")
    assert _max_grid_points() == 1_250_000


def test_volumetric_precision_is_explicit_and_preserves_fp64_values():
    cell = np.eye(3) * 4.0
    base = np.ones((3, 3, 3), dtype=np.float64)
    base[1, 1, 1] += 2.0 ** -30

    fp32 = VolumetricData("fp32", base, cell, precision="fp32")
    fp64 = VolumetricData("fp64", base, cell, precision="fp64")

    assert normalize_volumetric_precision("double") == "float64"
    assert fp32.values.dtype == np.float32
    assert fp64.values.dtype == np.float64
    assert fp32.values[1, 1, 1] == np.float32(1.0)
    assert fp64.values[1, 1, 1] == pytest.approx(1.0 + 2.0 ** -30)
    assert fp64.summary()["precision"] == "float64"
    assert fp64.summary()["memory_bytes"] == fp64.values.nbytes


def test_volumetric_summary_contains_stable_source_distribution():
    values = np.concatenate((
        np.zeros(400, dtype=np.float32),
        np.ones(80, dtype=np.float32),
        np.full(32, 2.0, dtype=np.float32),
    )).reshape(8, 8, 8)
    dataset = VolumetricData("distribution", values, np.eye(3))

    histogram = dataset.summary()["histogram"]

    assert len(histogram["counts"]) == 256
    assert len(histogram["edges"]) == 257
    assert sum(histogram["counts"]) == values.size
    assert histogram["sample_count"] == values.size
    assert histogram["edges"][0] == pytest.approx(0.0)
    assert histogram["edges"][-1] == pytest.approx(2.0)
    assert histogram["maximum_count"] >= 400
    absolute_histogram = dataset.summary()["absolute_histogram"]
    assert len(absolute_histogram["counts"]) == 256
    assert len(absolute_histogram["edges"]) == 257
    assert sum(absolute_histogram["counts"]) == values.size
    assert absolute_histogram["sample_count"] == values.size
    assert absolute_histogram["edges"][0] == pytest.approx(0.0)
    assert absolute_histogram["edges"][-1] == pytest.approx(2.0)


def test_volumetric_plane_is_cell_clipped_and_trilinearly_sampled():
    shape = (21, 25, 29)
    fractional = np.stack(
        np.meshgrid(
            *[np.linspace(0.0, 1.0, count) for count in shape],
            indexing="ij",
        ),
        axis=-1,
    )
    values = fractional[..., 0] + 2.0 * fractional[..., 1] + 3.0 * fractional[..., 2]
    cell = np.asarray([[2.0, 0.0, 0.0], [0.4, 3.0, 0.0], [0.2, 0.3, 4.0]])
    origin = np.asarray([1.1, -0.4, 2.2])
    dataset = VolumetricData(
        "linear",
        values,
        cell,
        origin=origin,
        endpoint_inclusive=True,
        precision="float64",
        pbc=False,
    )

    plane = generate_volumetric_plane(
        dataset,
        [0, 0, 1],
        2.0,
        resolution=160,
    )

    assert plane.width == 160 or plane.height == 160
    assert plane.values.dtype == np.float64
    assert len(plane.polygon_vertices) == 4
    fractional_vertices = (plane.polygon_vertices - origin) @ np.linalg.inv(cell)
    assert np.all(fractional_vertices >= -1e-6)
    assert np.all(fractional_vertices <= 1.0 + 1e-6)
    assert np.max(np.abs(fractional_vertices[:, 2] - 0.5)) < 1e-6
    assert plane.minimum == pytest.approx(1.5, abs=3e-3)
    assert plane.maximum == pytest.approx(4.5, abs=3e-3)
    assert plane.offset_minimum == pytest.approx(0.0)
    assert plane.offset_maximum == pytest.approx(4.0)


def test_volumetric_plane_repeats_periodically_without_materializing_grid():
    count = 32
    fractional = np.stack(
        np.meshgrid(
            *[np.arange(count, dtype=float) / count for _ in range(3)],
            indexing="ij",
        ),
        axis=-1,
    )
    values = np.sin(2.0 * np.pi * fractional[..., 0])
    dataset = VolumetricData(
        "periodic",
        values,
        np.asarray([[3.0, 0.0, 0.0], [0.6, 4.0, 0.0], [0.2, 0.4, 5.0]]),
        pbc=True,
    )

    plane = generate_volumetric_plane(
        dataset,
        [0, 0, 1],
        2.5,
        repetitions=[2, 3, 1],
        resolution=256,
    )

    assert plane.repetitions.tolist() == [2, 3, 1]
    assert max(plane.width, plane.height) == 256
    assert plane.values.nbytes <= 256 * 256 * 4
    assert plane.minimum < -0.99
    assert plane.maximum > 0.99
    assert dataset.values.shape == (count, count, count)
    assert generate_volumetric_plane(
        dataset,
        [0, 0, 1],
        2.5,
        repetitions=[2, 3, 1],
        resolution=256,
    ) is plane


def test_volumetric_plane_rejects_invalid_orientation_and_outside_offset():
    dataset = VolumetricData("field", np.ones((8, 8, 8)), np.eye(3) * 4.0)

    with pytest.raises(ValueError, match="cannot be"):
        generate_volumetric_plane(dataset, [0, 0, 0], 0.0)
    with pytest.raises(ValueError, match="between"):
        generate_volumetric_plane(dataset, [1, 0, 0], 8.0)


def test_cube_reader_preserves_grid_cell_origin_and_atoms(tmp_path):
    atoms = Atoms(
        "HO",
        positions=[[0.2, 0.3, 0.4], [1.1, 1.0, 0.9]],
        cell=[[4.0, 0.0, 0.0], [0.4, 5.0, 0.0], [0.2, 0.3, 6.0]],
        pbc=True,
    )
    grid = np.arange(4 * 5 * 6, dtype=float).reshape(4, 5, 6) / 17.0
    path = tmp_path / "qe-density.cube"
    with path.open("w", encoding="utf-8") as handle:
        write_cube(handle, atoms, data=grid, origin=[0.1, 0.2, 0.3])

    datasets = read_volumetric_file(path)

    assert len(datasets) == 1
    dataset = datasets[0]
    np.testing.assert_allclose(dataset.values, grid, rtol=2e-6, atol=2e-6)
    np.testing.assert_allclose(dataset.cell, atoms.cell.array, rtol=2e-6, atol=2e-6)
    np.testing.assert_allclose(dataset.origin, [0.1, 0.2, 0.3], atol=2e-6)
    assert dataset.atoms is not None
    assert dataset.atoms.get_chemical_symbols() == ["H", "O"]
    assert dataset.source_format == "cube"

    fp64_dataset = read_volumetric_file(path, precision="fp64")[0]
    assert fp64_dataset.values.dtype == np.float64
    assert fp64_dataset.precision == "float64"


def test_python_view_path_forwards_fp64_precision_to_dataset_and_gui(
    tmp_path,
    monkeypatch,
):
    atoms = Atoms("He", positions=[[0.4, 0.5, 0.6]], cell=[3, 4, 5], pbc=True)
    values = np.ones((3, 4, 5), dtype=np.float64)
    values[1, 2, 3] += 2.0 ** -30
    path = tmp_path / "density.cube"
    with path.open("w", encoding="utf-8") as handle:
        write_cube(handle, atoms, data=values)

    monkeypatch.setattr("v_ase.viewer.find_free_port", lambda: 54321)
    monkeypatch.setattr(
        "v_ase.viewer.acquire_local_server",
        lambda _app, _port: object(),
    )
    monkeypatch.setattr(
        "v_ase.viewer.release_local_server",
        lambda *_args, **_kwargs: None,
    )
    editor = view(
        path,
        block=False,
        open_browser=False,
        volumetric_precision="fp64",
    )
    try:
        session = sessions[editor.session_id]
        dataset = session.volumetric_datasets[0]
        assert dataset.precision == "float64"
        assert dataset.values.dtype == np.float64
        assert session.config["initial_design_settings"]["display"][
            "volumetricPrecision"
        ] == "float64"
    finally:
        editor.close()


def test_vasp_reader_preserves_density_axis_order_and_locpot_native_values(tmp_path):
    atoms = Atoms(
        "SiO",
        positions=[[0.1, 0.2, 0.3], [1.0, 1.2, 1.4]],
        cell=[[4.0, 0.0, 0.0], [0.5, 5.0, 0.0], [0.2, 0.3, 6.0]],
        pbc=True,
    )
    density = np.arange(5 * 6 * 7, dtype=float).reshape(5, 6, 7) / 100.0
    writer = VaspChargeDensity(None)
    writer.atoms = [atoms]
    writer.chg = [density]
    chgcar = tmp_path / "CHGCAR"
    writer.write(chgcar, format="chgcar")

    loaded_density = read_volumetric_file(chgcar)[0]
    np.testing.assert_allclose(loaded_density.values, density, rtol=1e-6, atol=1e-7)
    assert loaded_density.quantity == "charge_density"
    assert loaded_density.units == "1/angstrom^3"

    potential = density * 3.25 - 1.75
    potential_writer = VaspChargeDensity(None)
    potential_writer.atoms = [atoms]
    potential_writer.chg = [potential / atoms.get_volume()]
    locpot = tmp_path / "LOCPOT"
    potential_writer.write(locpot, format="chgcar")

    loaded_potential = read_volumetric_file(locpot)[0]
    np.testing.assert_allclose(loaded_potential.values, potential, rtol=2e-6, atol=2e-6)
    assert loaded_potential.quantity == "electrostatic_potential"
    assert loaded_potential.units == "eV"


@pytest.mark.parametrize("precision", ["float32", "float64"])
def test_locpot_counts_only_numeric_fields(tmp_path, precision):
    path = tmp_path / "LOCPOT"
    header = "Cu\n1\n2 0 0\n0 2 0\n0 0 2\nCu\n1\nDirect\n0 0 0\n\n2 2 2\n"
    path.write_text(header + "\n  1 2 3\t4\r\n \t\n 5 6 7 8\n")
    values = read_volumetric_file(path, precision=precision)[0].values
    np.testing.assert_array_equal(values.ravel(order="F"), np.arange(1, 9))
    for data, reason in [("1 2 3 4\n5 6 7 8 9", "more values"),
                         ("1 2 3 4\n5 6 bad 8", "Invalid VASP scalar data"),
                         ("1 2 3 4\n5 6 7", "ended before")]:
        path.write_text(header + data + "\n")
        with pytest.raises(ValueError, match=reason):
            read_volumetric_file(path, precision=precision)


def test_vasp_reader_streams_spin_component_without_losing_grid_order(tmp_path):
    atoms = Atoms(
        "Fe",
        positions=[[0.3, 0.4, 0.5]],
        cell=[[4.0, 0.0, 0.0], [0.3, 4.5, 0.0], [0.1, 0.2, 5.0]],
        pbc=True,
    )
    total = np.arange(4 * 5 * 6, dtype=float).reshape(4, 5, 6) / 70.0
    magnetization = np.cos(
        np.linspace(0, 2 * np.pi, total.size, endpoint=False)
    ).reshape(total.shape)
    writer = VaspChargeDensity(None)
    writer.atoms = [atoms]
    writer.chg = [total]
    writer.chgdiff = [magnetization]
    path = tmp_path / "CHGCAR.spin"
    writer.write(path, format="chgcar")

    datasets = read_volumetric_file(path)

    assert len(datasets) == 2
    np.testing.assert_allclose(datasets[0].values, total, rtol=2e-6, atol=2e-6)
    np.testing.assert_allclose(
        datasets[1].values,
        magnetization,
        rtol=2e-6,
        atol=2e-6,
    )
    assert datasets[1].quantity == "magnetization_density"
    assert datasets[1].component == "spin_difference"


def test_xsf_reader_supports_qe_pp_exchange_grid(tmp_path):
    atoms = Atoms(
        "C2",
        positions=[[0.4, 0.5, 0.6], [1.6, 1.5, 1.4]],
        cell=[[4.0, 0.0, 0.0], [0.3, 4.5, 0.0], [0.1, 0.2, 5.0]],
        pbc=True,
    )
    values = np.sin(np.linspace(0, 2 * np.pi, 6 * 7 * 8)).reshape(6, 7, 8)
    path = tmp_path / "qe-pp.xsf"
    with path.open("w", encoding="utf-8") as handle:
        write_xsf(
            handle,
            [atoms],
            data=values,
            origin=[0.1, 0.2, 0.3],
            span_vectors=atoms.cell.array,
        )

    dataset = read_volumetric_file(path)[0]

    np.testing.assert_allclose(dataset.values, values, rtol=3e-5, atol=1e-6)
    np.testing.assert_allclose(dataset.origin, [0.1, 0.2, 0.3])
    np.testing.assert_allclose(dataset.cell, atoms.cell.array)
    assert dataset.endpoint_inclusive is True
    assert dataset.source_format == "xsf"


def test_multi_configuration_chg_uses_both_structures_and_grids_at_open(tmp_path, monkeypatch):
    original = tmp_path / "CHG.md"
    stored_upload = tmp_path / "random-upload.md"
    atoms = [Atoms("H", positions=[[i * .2, 0, 0]], cell=[3 + i, 4, 5], pbc=True) for i in range(2)]
    writer = VaspChargeDensity(None)
    writer.atoms = atoms
    writer.chg = [np.full((3, 3, 3), i + 1.) for i in range(2)]
    writer.chgdiff = [np.full((3, 3, 3), -(i + 1.)) for i in range(2)]
    writer.write(original, format="chg")
    stored_upload.write_bytes(original.read_bytes())

    assert len(read_volumetric_file(stored_upload, fmt="chg")) == 4
    expected = VaspChargeDensity(str(original))
    assert len(expected.atoms) == 2
    session = EditorSession("chg-open", Atoms(), Atoms())
    asyncio.run(_replace_session_from_file(
        session, stored_upload, original.name, None, ":", source_is_temporary=True,
    ))

    monkeypatch.setattr("v_ase.viewer.find_free_port", lambda: 54321)
    monkeypatch.setattr("v_ase.viewer.acquire_local_server", lambda *_args: object())
    monkeypatch.setattr("v_ase.viewer.release_local_server", lambda *_args, **_kwargs: None)
    editor = view(original, block=False, open_browser=False)
    try:
        for loaded in (session, sessions[editor.session_id]):
            assert loaded.frame_count == 2
            for frame, expected_atoms in zip(loaded.trajectory_frames, expected.atoms):
                np.testing.assert_allclose(frame.positions, expected_atoms.positions)
                np.testing.assert_allclose(frame.cell, expected_atoms.cell)
            fields = loaded.volumetric_datasets
            assert [field.metadata["source_file"] for field in fields] == [original.name] * 4
            assert [field.metadata["source_frame"] for field in fields] == [0, 0, 1, 1]
            assert [field.metadata["trajectory_frame"] for field in fields] == [0, 0, 1, 1]
            # Removing siblings cannot detach the remaining grid from its frame.
            assert volumetric_frame_assignments([fields[-1].metadata]) == [1]
            assert [field.component for field in fields] == ["total", "spin_difference"] * 2
            np.testing.assert_allclose([field.mean for field in fields], [1., -1., 2., -2.])
    finally:
        editor.close()

    append_to = EditorSession(
        "chg-append", atoms[0].copy(), atoms[0].copy(),
        trajectory_frames=[frame.copy() for frame in atoms],
    )
    asyncio.run(_append_session_from_file(append_to, stored_upload, original.name, None, ":"))
    assert [field.metadata["trajectory_frame"] for field in append_to.volumetric_datasets] == [0, 0, 1, 1]
    append_to.set_frame(1)
    with pytest.raises(ValueError, match="more trajectory frames than remain"):
        asyncio.run(_append_session_from_file(append_to, stored_upload, original.name, None, ":"))
    assert len(append_to.volumetric_datasets) == 4


def test_charge_density_difference_requires_matching_physical_grids():
    cell = np.diag([5.0, 6.0, 7.0])
    first = VolumetricData("first", np.ones((8, 9, 10)), cell, quantity="charge_density", units="1/angstrom^3")
    second = VolumetricData("second", np.full((8, 9, 10), 0.25), cell, quantity="charge_density", units="1/angstrom^3")

    difference = combine_volumetric_datasets([first, second], [1.0, -1.0])

    np.testing.assert_allclose(difference.values, 0.75)
    assert difference.quantity == "charge_density_difference"
    assert difference.metadata["sources"] == [first.dataset_id, second.dataset_id]
    with pytest.raises(ValueError, match="identical dimensions"):
        combine_volumetric_datasets(
            [first, VolumetricData("bad", np.zeros((7, 9, 10)), cell)],
            [1.0, -1.0],
        )


def test_volumetric_combination_promotes_to_highest_input_precision():
    cell = np.eye(3) * 5.0
    first = VolumetricData(
        "fp32",
        np.ones((4, 4, 4)),
        cell,
        precision="fp32",
        units="dimensionless",
    )
    second = VolumetricData(
        "fp64",
        np.full((4, 4, 4), 2.0 ** -30),
        cell,
        precision="fp64",
        units="dimensionless",
    )

    promoted = combine_volumetric_datasets([first, second], [1.0, 1.0])
    forced = combine_volumetric_datasets(
        [first, second],
        [1.0, 1.0],
        precision="fp32",
    )

    assert promoted.values.dtype == np.float64
    assert promoted.precision == "float64"
    assert forced.values.dtype == np.float32
    assert forced.precision == "float32"


def test_volumetric_supercell_preserves_endpoint_conventions_and_integral():
    cell = np.array([[4.0, 0.0, 0.0], [0.4, 5.0, 0.0], [0.2, 0.3, 6.0]])
    exclusive_values = np.arange(3 * 4 * 5, dtype=np.float32).reshape(3, 4, 5)
    exclusive = VolumetricData(
        "exclusive",
        exclusive_values,
        cell,
        pbc=True,
        endpoint_inclusive=False,
    )
    repeated_exclusive = exclusive.replicated([2, 1, 3])
    np.testing.assert_array_equal(
        repeated_exclusive.values,
        np.tile(exclusive_values, (2, 1, 3)),
    )
    np.testing.assert_allclose(
        repeated_exclusive.cell,
        np.diag([2, 1, 3]) @ cell,
    )
    assert repeated_exclusive.integral == pytest.approx(exclusive.integral * 6)

    core = np.arange(2 * 3 * 4, dtype=np.float32).reshape(2, 3, 4)
    inclusive_values = np.concatenate((core, core[:1]), axis=0)
    inclusive_values = np.concatenate(
        (inclusive_values, inclusive_values[:, :1]),
        axis=1,
    )
    inclusive_values = np.concatenate(
        (inclusive_values, inclusive_values[:, :, :1]),
        axis=2,
    )
    inclusive = VolumetricData(
        "inclusive",
        inclusive_values,
        cell,
        pbc=True,
        endpoint_inclusive=True,
    )
    repeated_inclusive = inclusive.replicated([2, 2, 1])
    assert repeated_inclusive.values.shape == (5, 7, 5)
    np.testing.assert_array_equal(
        repeated_inclusive.values[:-1, :-1, :-1],
        np.tile(core, (2, 2, 1)),
    )
    np.testing.assert_array_equal(
        repeated_inclusive.values[-1],
        repeated_inclusive.values[0],
    )
    assert repeated_inclusive.integral == pytest.approx(inclusive.integral * 4)
    with pytest.raises(ValueError, match="finite integers"):
        exclusive.replicated([1.5, 1, 1])


def test_set_supercell_as_cell_updates_and_undoes_volumetric_data_atomically():
    atoms = Atoms("He", positions=[[0.5, 0.5, 0.5]], cell=[3, 4, 5], pbc=True)
    values = np.arange(4 * 5 * 6, dtype=np.float32).reshape(4, 5, 6)
    dataset = VolumetricData(
        "density",
        values,
        atoms.cell.array,
        pbc=True,
        atoms=atoms,
    )
    session = EditorSession(
        "volumetric-supercell",
        atoms.copy(),
        atoms.copy(),
        volumetric_datasets=[dataset],
    )
    sessions[session.session_id] = session
    try:
        asyncio.run(apply_supercell(
            session.session_id,
            {
                "reps": [2, 1, 2],
                "positions": atoms.positions.tolist(),
                "frame_index": 0,
            },
        ))
        assert len(session.working_atoms) == 4
        repeated = session.volumetric_datasets[0]
        assert repeated.values.shape == (8, 5, 12)
        np.testing.assert_array_equal(repeated.values, np.tile(values, (2, 1, 2)))
        np.testing.assert_allclose(repeated.cell, np.diag([6, 4, 10]))

        asyncio.run(reset_coordinates(session.session_id))
        assert len(session.working_atoms) == 1
        reset_dataset = session.volumetric_datasets[0]
        np.testing.assert_array_equal(reset_dataset.values, values)
        np.testing.assert_allclose(reset_dataset.cell, atoms.cell.array)

        asyncio.run(undo_session(session.session_id))
        assert len(session.working_atoms) == 4
        repeated_again = session.volumetric_datasets[0]
        np.testing.assert_array_equal(
            repeated_again.values,
            np.tile(values, (2, 1, 2)),
        )
        np.testing.assert_allclose(repeated_again.cell, np.diag([6, 4, 10]))

        asyncio.run(undo_session(session.session_id))
        assert len(session.working_atoms) == 1
        restored = session.volumetric_datasets[0]
        np.testing.assert_array_equal(restored.values, values)
        np.testing.assert_allclose(restored.cell, atoms.cell.array)
    finally:
        sessions.pop(session.session_id, None)


def test_periodic_isosurface_closes_cell_seams_and_uses_cartesian_cell(monkeypatch):
    pytest.importorskip("skimage")
    shape = (18, 16, 14)
    fractional = np.stack(
        np.meshgrid(
            *[np.arange(size) / size for size in shape],
            indexing="ij",
        ),
        axis=-1,
    )
    center_delta = fractional - np.array([0.05, 0.5, 0.5])
    center_delta -= np.round(center_delta)
    values = 0.22 - np.linalg.norm(center_delta, axis=-1)
    cell = np.array([[4.0, 0.0, 0.0], [1.0, 5.0, 0.0], [0.2, 0.4, 6.0]])
    dataset = VolumetricData("periodic sphere", values, cell, pbc=[True, True, True])

    mesh = generate_isosurface(dataset, 0.0)
    payload = mesh.binary()

    assert payload.startswith(ISOSURFACE_BINARY_MAGIC)
    header_length = int.from_bytes(payload[8:12], "little")
    assert (12 + header_length) % 4 == 0
    assert len(mesh.faces) > 0
    assert np.min(mesh.vertices[:, 0]) < 0.5
    assert np.max(mesh.vertices[:, 0]) > 3.5
    assert np.all(np.isfinite(mesh.vertices))

    assert generate_isosurface(dataset, 0.0) is mesh


def test_field_smearing_preserves_precision_source_values_and_periodic_boundaries():
    pytest.importorskip("scipy")
    values = np.zeros((9, 8, 7), dtype=np.float64)
    values[0, 0, 3] = 1.0
    source = values.copy()
    dataset = VolumetricData(
        "periodic impulse",
        values,
        np.diag([9.0, 8.0, 7.0]),
        pbc=[True, False, False],
        precision="float64",
    )

    smoothed = _smear_scalar_grid(dataset, 1.0)

    assert smoothed.dtype == np.float64
    np.testing.assert_array_equal(dataset.values, source)
    assert smoothed[-1, 0, 3] > 0
    assert smoothed[0, -1, 3] == pytest.approx(0.0)
    assert _smear_scalar_grid(dataset, 1.0) is smoothed
    assert _smear_scalar_grid(dataset, 0.0) is dataset.values


def test_field_smearing_restores_redundant_planes_for_endpoint_inclusive_grid():
    pytest.importorskip("scipy")
    rng = np.random.default_rng(71)
    core = rng.normal(size=(7, 6, 5)).astype(np.float32)
    values = np.concatenate((core, core[:1]), axis=0)
    values = np.concatenate((values, values[:, :1]), axis=1)
    values = np.concatenate((values, values[:, :, :1]), axis=2)
    dataset = VolumetricData(
        "inclusive periodic grid",
        values,
        np.diag([7.0, 6.0, 5.0]),
        pbc=True,
        endpoint_inclusive=True,
        precision="float32",
    )

    smoothed = _smear_scalar_grid(dataset, 0.75)

    assert smoothed.shape == values.shape
    assert smoothed.dtype == np.float32
    np.testing.assert_allclose(smoothed[-1], smoothed[0])
    np.testing.assert_allclose(smoothed[:, -1], smoothed[:, 0])
    np.testing.assert_allclose(smoothed[:, :, -1], smoothed[:, :, 0])


def test_surface_smoothing_fairs_mesh_without_moving_domain_boundary_vertices():
    pytest.importorskip("skimage")
    pytest.importorskip("scipy")
    shape = (20, 18, 16)
    fractional = np.stack(
        np.meshgrid(
            *[np.arange(size) / size for size in shape],
            indexing="ij",
        ),
        axis=-1,
    )
    delta = fractional - np.array([0.04, 0.5, 0.5])
    delta -= np.round(delta)
    radius = np.linalg.norm(delta, axis=-1)
    values = (
        0.23
        - radius
        + 0.018 * np.sin(12 * np.pi * fractional[..., 1])
        * np.sin(10 * np.pi * fractional[..., 2])
    )
    dataset = VolumetricData(
        "coarse periodic sphere",
        values,
        np.diag([4.0, 5.0, 6.0]),
        pbc=True,
    )

    raw = generate_isosurface(
        dataset,
        0.0,
        smearing_sigma=0.0,
        smoothing_iterations=0,
    )
    refined = generate_isosurface(
        dataset,
        0.0,
        smearing_sigma=0.0,
        smoothing_iterations=6,
    )
    smeared = generate_isosurface(
        dataset,
        0.0,
        smearing_sigma=0.35,
        smoothing_iterations=0,
    )

    assert raw.faces.shape == refined.faces.shape
    assert raw.vertices.shape == refined.vertices.shape
    boundary = np.isclose(raw.vertices[:, 0], 0.0, atol=1e-6)
    assert np.any(boundary)
    np.testing.assert_allclose(refined.vertices[boundary], raw.vertices[boundary])
    assert not np.allclose(refined.vertices[~boundary], raw.vertices[~boundary])

    def laplacian_roughness(mesh):
        edges = np.concatenate(
            (
                mesh.faces[:, (0, 1)],
                mesh.faces[:, (1, 2)],
                mesh.faces[:, (2, 0)],
            ),
            axis=0,
        )
        edges = np.unique(np.sort(edges, axis=1), axis=0)
        sums = np.zeros_like(mesh.vertices, dtype=np.float64)
        counts = np.zeros(len(mesh.vertices), dtype=np.int64)
        np.add.at(sums, edges[:, 0], mesh.vertices[edges[:, 1]])
        np.add.at(sums, edges[:, 1], mesh.vertices[edges[:, 0]])
        np.add.at(counts, edges[:, 0], 1)
        np.add.at(counts, edges[:, 1], 1)
        residual = mesh.vertices - sums / counts[:, None]
        return float(np.mean(np.linalg.norm(residual[~boundary], axis=1)))

    assert laplacian_roughness(refined) < laplacian_roughness(raw)
    assert refined.metadata["smearing_sigma"] == pytest.approx(0.0)
    assert refined.metadata["smoothing_iterations"] == 6
    assert refined.metadata["fixed_boundary_vertices"] >= int(np.count_nonzero(boundary))
    assert smeared.metadata["smearing_sigma"] == pytest.approx(0.35)
    assert smeared.metadata["display_minimum"] < 0 < smeared.metadata["display_maximum"]


def test_volumetric_refinement_limits_are_strict():
    dataset = VolumetricData(
        "limits",
        np.linspace(-1, 1, 5 ** 3).reshape(5, 5, 5),
        np.eye(3),
    )
    with pytest.raises(ValueError, match="smearing sigma"):
        generate_isosurface(
            dataset,
            0.0,
            smearing_sigma=MAX_VOLUMETRIC_SMEARING_SIGMA + 0.1,
        )
    with pytest.raises(ValueError, match="smoothing passes"):
        _smooth_mesh_vertices(
            np.zeros((4, 3)),
            np.array([[0, 1, 2], [0, 2, 3]]),
            iterations=MAX_ISOSURFACE_SMOOTHING_ITERATIONS + 1,
        )
    with pytest.raises(ValueError, match="smoothing passes"):
        generate_isosurface(
            dataset,
            0.0,
            smoothing_iterations=1.5,
        )


def test_vase_project_roundtrips_volumetric_data_without_pickle(tmp_path):
    atoms = Atoms("Li", positions=[[0.5, 0.5, 0.5]], cell=[4, 5, 6], pbc=True)
    values = np.linspace(-0.4, 0.8, 7 * 8 * 9, dtype=np.float32).reshape(7, 8, 9)
    dataset = VolumetricData(
        "density difference",
        values,
        atoms.cell.array,
        quantity="charge_density_difference",
        units="1/angstrom^3",
        source_format="linear-combination",
        atoms=atoms,
        metadata={"sources": ["a", "b"], "coefficients": [1.0, -1.0]},
    )
    session = EditorSession(
        "volumetric-project",
        atoms.copy(),
        atoms.copy(),
        volumetric_datasets=[dataset],
    )
    destination = tmp_path / "volumetric.vase"

    write_project_archive(
        destination,
        session,
        {
            "display": {
                "showVolumetric": True,
                "volumetricDatasetId": dataset.dataset_id,
                "volumetricLevel": 0.15,
                "volumetricPlanes": [
                    {
                        "id": "plane-density-z",
                        "name": "Density z",
                        "datasetId": dataset.dataset_id,
                        "visible": True,
                        "hkl": [0, 0, 1],
                        "offsetAngstrom": 2.5,
                        "resolution": 512,
                        "colormap": "magma",
                        "reverse": True,
                        "autoRange": False,
                        "vmin": -0.2,
                        "vmax": 0.6,
                        "opacity": 0.73,
                    }
                ],
                "supercell": [2, 1, 1],
                "translation": [0.2, 0.3, 0.4],
            }
        },
    )
    restored = read_project_archive(destination)

    assert len(restored.volumetric_datasets) == 1
    loaded = restored.volumetric_datasets[0]
    assert loaded.dataset_id == dataset.dataset_id
    assert loaded.quantity == "charge_density_difference"
    assert loaded.units == "1/angstrom^3"
    np.testing.assert_array_equal(loaded.values, values)
    np.testing.assert_allclose(loaded.cell, atoms.cell.array)
    assert restored.settings["display"]["supercell"] == [2, 1, 1]
    assert restored.settings["display"]["translation"] == [0.2, 0.3, 0.4]
    assert restored.settings["display"]["volumetricPlanes"] == [
        {
            "id": "plane-density-z",
            "name": "Density z",
            "datasetId": dataset.dataset_id,
            "visible": True,
            "hkl": [0, 0, 1],
            "offsetAngstrom": 2.5,
            "resolution": 512,
            "colormap": "magma",
            "reverse": True,
            "autoRange": False,
            "vmin": -0.2,
            "vmax": 0.6,
            "opacity": 0.73,
        }
    ]


def test_vase_project_roundtrips_fp64_volumetric_data(tmp_path):
    atoms = Atoms("He", positions=[[0.2, 0.3, 0.4]], cell=[3, 4, 5], pbc=True)
    values = np.ones((5, 6, 7), dtype=np.float64)
    values[2, 3, 4] += 2.0 ** -35
    dataset = VolumetricData(
        "double precision",
        values,
        atoms.cell.array,
        precision="fp64",
        atoms=atoms,
    )
    session = EditorSession(
        "volumetric-project-fp64",
        atoms.copy(),
        atoms.copy(),
        volumetric_datasets=[dataset],
    )
    destination = tmp_path / "volumetric-fp64.vase"

    write_project_archive(destination, session, {})
    restored = read_project_archive(destination)
    loaded = restored.volumetric_datasets[0]

    assert loaded.precision == "float64"
    assert loaded.values.dtype == np.float64
    np.testing.assert_array_equal(loaded.values, values)


def test_vase_project_rejects_unexpected_nested_volumetric_arrays(tmp_path):
    atoms = Atoms("He", positions=[[0.5, 0.5, 0.5]], cell=[4, 4, 4], pbc=True)
    dataset = VolumetricData(
        "density",
        np.ones((4, 4, 4), dtype=np.float32),
        atoms.cell.array,
        atoms=atoms,
    )
    session = EditorSession(
        "nested-npz-security",
        atoms.copy(),
        atoms.copy(),
        volumetric_datasets=[dataset],
    )
    original = tmp_path / "original.vase"
    tampered = tmp_path / "tampered.vase"
    write_project_archive(original, session, {})

    nested = io.BytesIO()
    np.savez(
        nested,
        values=dataset.values,
        cell=dataset.cell,
        origin=dataset.origin,
        pbc=dataset.pbc,
        unexpected=np.ones(1, dtype=np.float32),
    )
    with zipfile.ZipFile(original, mode="r") as source:
        members = {
            info.filename: source.read(info.filename)
            for info in source.infolist()
        }
    members["volumetric/0000.npz"] = nested.getvalue()
    with zipfile.ZipFile(tampered, mode="w", compression=zipfile.ZIP_DEFLATED) as target:
        for name, payload in members.items():
            target.writestr(name, payload)

    with pytest.raises(ValueError, match="unexpected arrays"):
        read_project_archive(tampered)


def test_vase_project_rejects_excessive_archive_member_counts(tmp_path):
    archive_path = tmp_path / "member-bomb.vase"
    with zipfile.ZipFile(archive_path, mode="w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("manifest.json", b"{}")
        archive.writestr("structure.traj", b"")
        for index in range(MAX_ARCHIVE_MEMBERS - 1):
            archive.writestr(f"extra/{index:05d}", b"")

    with pytest.raises(ValueError, match="too many archive members"):
        read_project_archive(archive_path)


def test_volumetric_api_exposes_metadata_difference_and_binary_mesh():
    pytest.importorskip("skimage")
    atoms = Atoms("He", positions=[[1.5, 1.5, 1.5]], cell=[3, 3, 3], pbc=True)
    coordinates = np.stack(
        np.meshgrid(
            *[np.arange(12, dtype=float) / 12.0 for _ in range(3)],
            indexing="ij",
        ),
        axis=-1,
    )
    delta = coordinates - 0.5
    delta -= np.round(delta)
    first = VolumetricData(
        "first",
        0.3 - np.linalg.norm(delta, axis=-1),
        atoms.cell.array,
        units="1/angstrom^3",
        atoms=atoms,
    )
    second = VolumetricData(
        "second",
        np.full((12, 12, 12), 0.05),
        atoms.cell.array,
        units="1/angstrom^3",
        atoms=atoms,
    )
    session = EditorSession(
        "volumetric-api",
        atoms.copy(),
        atoms.copy(),
        volumetric_datasets=[first, second],
    )
    sessions[session.session_id] = session
    try:
        metadata = session_atoms_to_json(session)["metadata"]["volumetric_datasets"]
        assert [entry["id"] for entry in metadata] == [first.dataset_id, second.dataset_id]

        difference = asyncio.run(create_volumetric_difference(
            session.session_id,
            {
                "dataset_ids": [first.dataset_id, second.dataset_id],
                "coefficients": [1.0, -1.0],
                "name": "difference",
            },
        ))
        assert difference["dataset"]["name"] == "difference"
        assert len(session.volumetric_datasets) == 3

        response = asyncio.run(volumetric_isosurface(
            session.session_id,
            {
                "dataset_id": first.dataset_id,
                "level": 0.0,
                "step_size": 1,
                "smearing_sigma": 0.4,
                "smoothing_iterations": 5,
            },
        ))
        assert response.body.startswith(ISOSURFACE_BINARY_MAGIC)
        assert response.media_type == "application/vnd.v-ase.isosurface"
        header_size = int.from_bytes(response.body[8:12], "little")
        header = json.loads(response.body[12:12 + header_size])
        assert header["metadata"]["smearing_sigma"] == pytest.approx(0.4)
        assert header["metadata"]["smoothing_iterations"] == 5

        plane_response = asyncio.run(volumetric_plane(
            session.session_id,
            {
                "dataset_id": first.dataset_id,
                "hkl": [0, 0, 1],
                "offset_angstrom": 1.5,
                "repetitions": [2, 1, 1],
                "resolution": 96,
            },
        ))
        assert plane_response.body.startswith(VOLUMETRIC_PLANE_BINARY_MAGIC)
        assert plane_response.media_type == "application/vnd.v-ase.volumetric-plane"
        plane_header_size = int.from_bytes(plane_response.body[8:12], "little")
        plane_header = json.loads(plane_response.body[12:12 + plane_header_size])
        assert plane_header["schema"] == "v_ase.volumetric_plane.v1"
        assert plane_header["repetitions"] == [2, 1, 1]
        assert plane_header["width"] == 96 or plane_header["height"] == 96
        assert len(plane_header["polygon_vertices"]) == 4
        assert len(plane_response.body) == (
            12 + plane_header_size
            + plane_header["width"] * plane_header["height"] * 4
        )
    finally:
        sessions.pop(session.session_id, None)


def test_xsf_read_preserves_multiple_named_grids_in_file_order(tmp_path):
    path = tmp_path / "two-fields.xsf"
    blocks = []
    for name, value in (("first", 1), ("second", 9)):
        blocks.append(
            f"BEGIN_DATAGRID_3D_{name}\n2 2 2\n0 0 0\n1 0 0\n0 1 0\n0 0 1\n"
            + " ".join([str(value)] * 8) + "\nEND_DATAGRID_3D\n"
        )
    path.write_text("BEGIN_BLOCK_DATAGRID_3D\nvolumes\n" + "".join(blocks) + "END_BLOCK_DATAGRID_3D\n")
    grids = read_volumetric_file(path)
    assert [(grid.component, grid.mean) for grid in grids] == [("first", 1.), ("second", 9.)]
    assert grids[0].metadata["pbc_source"] == "assumed_nonperiodic"


def test_cube_periodicity_is_a_declared_or_recorded_boundary_assumption(tmp_path):
    atoms = Atoms("H", cell=np.eye(3) * 3)
    path = tmp_path / "finite.cube"
    with path.open("w") as handle:
        write_cube(handle, atoms, data=np.ones((4, 4, 4)))
    finite = read_volumetric_file(path)[0]
    periodic = read_volumetric_file(path, pbc=[True, False, True])[0]
    assert finite.pbc.tolist() == [False, False, False]
    assert finite.metadata["pbc_source"] == "assumed_nonperiodic"
    assert periodic.pbc.tolist() == [True, False, True]
    assert periodic.atoms.pbc.tolist() == periodic.pbc.tolist()
    assert periodic.metadata["pbc_source"] == "declared"


def test_field_combination_requires_verified_compatibility_and_describes_the_quantity():
    shape = (3, 3, 3)
    cell = np.eye(3)
    first = VolumetricData("unknown first", np.ones(shape), cell, source_format="cube")
    second = VolumetricData("unknown second", np.full(shape, 2), cell, source_format="xsf")
    with pytest.raises(ValueError, match="scalar units are unspecified"):
        combine_volumetric_datasets([first, second], [1, -1])
    combined = combine_volumetric_datasets([first, second], [1, -1], assume_compatible=True)
    assert combined.quantity == "scalar_field"
    assert combined.component == "difference"
    assert combined.metadata["units_compatibility"] == "user_declared"
    assert combined.mean == -1.

    potential = VolumetricData("potential", np.ones(shape), cell, units="eV", quantity="electrostatic_potential")
    orbital = VolumetricData("wrong quantity", np.ones(shape), cell, units="eV", quantity="orbital")
    with pytest.raises(ValueError, match="same scalar quantity"):
        combine_volumetric_datasets([potential, orbital], [1, -1], assume_compatible=True)
    summed = combine_volumetric_datasets([potential, potential], [1, 1])
    assert summed.quantity == "electrostatic_potential"
    assert summed.component == "linear_combination"


def test_volumetric_combination_resolves_binding_in_session_and_preserves_project_frame(tmp_path):
    from fastapi import HTTPException

    cell = np.eye(3) * 5.
    frames = [Atoms("H", positions=[[i + 1., 0., 0.]], cell=cell, pbc=True) for i in range(2)]
    session = EditorSession(
        "field-binding", frames[0].copy(), frames[0].copy(),
        trajectory_frames=[frame.copy() for frame in frames],
    )

    def grid(name, value, frame=None, **metadata):
        return VolumetricData(
            name, np.full((3, 3, 3), value), cell,
            atoms=frames[frame] if frame is not None else None,
            metadata=metadata, units="dimensionless",
        )

    global_1 = grid("global 1", 10, source_frame=0, source_file="single-config")
    global_2 = grid("global 2", 4, source_frame=0, source_file="legacy", trajectory_frame=None)
    legacy_0 = grid("legacy 0", 1, 0, source_frame=0, source_file="legacy")
    legacy_1 = grid("legacy 1", 2, 1, source_frame=1, source_file="legacy")
    # An appended file records its local index separately from the frame of
    # the document onto which it was placed.
    attached_1 = grid("attached 1", 3, 1, source_frame=0, trajectory_frame=1)
    session.volumetric_datasets = [global_1, global_2, legacy_0, legacy_1, attached_1]
    sessions[session.session_id] = session

    def combine(*selected, coefficients=(1, -1)):
        return asyncio.run(create_volumetric_difference(session.session_id, {
            "dataset_ids": [dataset.dataset_id for dataset in selected],
            "coefficients": list(coefficients),
        }))["dataset"]

    try:
        unbound = combine(global_1, global_2)
        assert "trajectory_frame" not in unbound["metadata"]
        bound = combine(legacy_1, attached_1)
        assert bound["metadata"]["trajectory_frame"] == 1
        assert bound["mean"] == -1.
        mixed = combine(global_1, legacy_1)
        assert mixed["metadata"]["trajectory_frame"] == 1
        assert mixed["mean"] == 8.
        zero = combine(global_1, legacy_1, legacy_0, coefficients=(1, -1, 0))
        assert zero["metadata"]["trajectory_frame"] == 1
        count = len(session.volumetric_datasets)
        with pytest.raises(HTTPException, match="different trajectory frames") as error:
            combine(legacy_0, attached_1)
        assert error.value.status_code == 400
        assert len(session.volumetric_datasets) == count
        assert session.current_frame == 0
        session.set_frame(1)

        path = tmp_path / "field-binding.vase"
        write_project_archive(path, session, {"display": {"volumetricDatasetId": bound["id"]}})
        reopened = read_project_archive(path)
        datasets = {dataset.dataset_id: dataset for dataset in reopened.volumetric_datasets}
        assert reopened.current_frame == 1
        assert reopened.settings["display"]["volumetricDatasetId"] == bound["id"]
        assert "trajectory_frame" not in datasets[unbound["id"]].metadata
        assert datasets[global_2.dataset_id].metadata["trajectory_frame"] is None
        assert "trajectory_frame" not in datasets[global_1.dataset_id].metadata
        for dataset_id in (bound["id"], mixed["id"], attached_1.dataset_id, legacy_1.dataset_id):
            dataset = datasets[dataset_id]
            assert dataset.metadata["trajectory_frame"] == 1
            np.testing.assert_allclose(dataset.atoms.positions, frames[1].positions)
            assert volumetric_frame_assignments([dataset.metadata]) == [1]
        np.testing.assert_array_equal(datasets[bound["id"]].values, np.full((3, 3, 3), -1.))
        replace_session_from_project(session, reopened)
        assert session.current_frame == 1
        asyncio.run(delete_volumetric_dataset(session.session_id, {"dataset_id": legacy_0.dataset_id}))
        metadata = [dataset.metadata for dataset in session.volumetric_datasets]
        assignments = dict(zip(
            (dataset.dataset_id for dataset in session.volumetric_datasets),
            volumetric_frame_assignments(metadata),
        ))
        assert assignments[bound["id"]] == assignments[legacy_1.dataset_id] == 1
        assert assignments[global_1.dataset_id] is assignments[global_2.dataset_id] is None
    finally:
        sessions.pop(session.session_id, None)


def test_float64_plane_binary_preserves_one_unit_span_on_large_baseline():
    import struct

    axes = np.linspace(0., 1., 7)[:, None, None]
    values = 1e8 + np.broadcast_to(axes, (7, 7, 7))
    dataset = VolumetricData("precision", values, np.eye(3), pbc=False,
                             precision="fp64", endpoint_inclusive=True)
    plane = generate_volumetric_plane(dataset, [0, 0, 1], .5, resolution=48)
    assert np.ptp(plane.values) == pytest.approx(1., abs=1e-7)
    binary = plane.binary()
    data_start = 12 + struct.unpack_from("<I", binary, 8)[0]
    header = json.loads(binary[12:data_start])
    assert header["value_dtype"] == "float64"
    np.testing.assert_array_equal(np.frombuffer(binary, dtype="<f8", offset=data_start).reshape(plane.values.shape),
                                  plane.values)


def test_open_cube_reader_choice_and_attached_structure_boundaries(tmp_path, monkeypatch):
    import asyncio

    from v_ase.server import append_structure_path, load_structure_path
    from v_ase.session import sessions

    crystal = Atoms("H", cell=[4, 4, 4], pbc=True)
    path = tmp_path / "chosen.cube"
    with path.open("w") as handle:
        write_cube(handle, crystal, data=np.ones((3, 3, 3)))
    host = EditorSession("cube-host-boundary", crystal, crystal.copy(),
                         config={"launch_directory": str(tmp_path)})
    monkeypatch.setitem(sessions, host.session_id, host)
    attached = asyncio.run(append_structure_path(host.session_id, {
        "path": path.name, "expected_source_kind": "volumetric",
    }))
    assert attached["metadata"]["volumetric_datasets"][0]["pbc"] == [True, True, True]
    assert attached["metadata"]["volumetric_datasets"][0]["metadata"]["pbc_source"] == "attached_structure"

    opened = asyncio.run(load_structure_path(host.session_id, {
        "path": path.name, "input_format": "cube:ppf", "runtime_mode": "view",
    }))
    assert opened["metadata"]["volumetric_datasets"][0]["pbc"] == [True, True, False]
    assert opened["metadata"]["volumetric_datasets"][0]["metadata"]["pbc_source"] == "declared"


def test_magnetization_requires_same_component_and_verified_spin_basis():
    from v_ase.volumetric import combine_volumetric_datasets

    def field(component, value, basis=None):
        return VolumetricData(
            name=component, values=np.full((2, 2, 2), value), cell=4 * np.eye(3),
            quantity="magnetization_density", component=component, units="1/angstrom^3",
            metadata={} if basis is None else {"spin_basis": basis},
        )

    fixed = np.eye(3)
    rotated = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]
    first = field("magnetization_x", 3, fixed)
    with pytest.raises(ValueError, match="same field component"):
        combine_volumetric_datasets([first, field("magnetization_y", 1, fixed)], [1, -1], assume_compatible=True)
    with pytest.raises(ValueError, match="different spin bases"):
        combine_volumetric_datasets([first, field("magnetization_x", 1, rotated)], [1, -1], assume_compatible=True)
    second = field("magnetization_x", 1)
    assert second.summary()["combination_requires_confirmation"]
    with pytest.raises(ValueError, match="spin basis is unspecified"):
        combine_volumetric_datasets([first, second], [1, -1])
    combined = combine_volumetric_datasets([first, second], [1, -1], assume_compatible=True)
    np.testing.assert_array_equal(combined.values, 2)
    assert combined.metadata["source_component"] == "magnetization_x"
    assert combined.metadata["spin_basis_compatibility"] == "user_declared"
    assert combined.summary()["combination_requires_confirmation"]
    third = field("magnetization_x", 2, fixed)
    verified = combine_volumetric_datasets([first, third], [1, -1])
    np.testing.assert_array_equal(verified.metadata["spin_basis"], fixed)
    assert not verified.summary()["combination_requires_confirmation"]


def test_export_plane_samples_shifted_oblique_field_at_cartesian_positions():
    cell = np.array([[4.0, 0.0, 0.0], [1.2, 4.0, 0.0], [0.5, -0.4, 5.0]])
    origin = np.array([3.5, -2.0, 7.1])
    fractions = np.stack(np.meshgrid(*[np.linspace(0, 1, n) for n in [9, 7, 11]], indexing="ij"), axis=-1)
    gradient = np.array([0.31, -0.44, 0.63])
    dataset = VolumetricData(
        "affine", (origin + fractions @ cell) @ gradient, cell,
        origin=origin, pbc=[False] * 3, endpoint_inclusive=True, precision="float64",
    )
    for hkl, offset in [([0, 0, 1], 2.0), ([0.3, -0.4, 1], 1.1), ([0.3, -0.4, 1], 2.3)]:
        section = generate_volumetric_plane(dataset, hkl, offset, resolution=2048, for_export=True)
        assert max(section.width, section.height) == 2048
        assert section.offset_angstrom == pytest.approx(offset)
        np.testing.assert_allclose((section.polygon_vertices - origin) @ section.normal, offset, atol=2e-13)
        u0, u1, v0, v1 = section.metadata["bounds_uv_angstrom"]
        u = np.linspace(u0, u1, section.width)
        v = np.linspace(v0, v1, section.height)
        rows = np.arange(section.height // 2 - 6, section.height // 2 + 7)
        columns = np.arange(section.width // 2 - 6, section.width // 2 + 7)
        coordinates = (
            section.centroid
            + u[columns][None, :, None] * section.metadata["basis_u"]
            + v[rows][:, None, None] * section.metadata["basis_v"]
        )
        np.testing.assert_allclose(section.values[np.ix_(rows, columns)], coordinates @ gradient, atol=2e-13)
    assert not dataset._plane_cache
    with pytest.raises(ValueError, match="1024"):
        generate_volumetric_plane(dataset, [0, 0, 1], 2.0, resolution=2048)


def test_increasing_levels_and_section_follow_the_same_smeared_grid():
    cell = np.diag([6.0, 4.0, 3.0])
    origin = np.array([1.0, 2.0, -3.0])
    samples = np.linspace(-1, 1, 13)
    source_values = np.broadcast_to(samples[:, None, None], (13, 9, 7)).copy()
    dataset = VolumetricData(
        "signed ramp", source_values, cell, origin=origin, pbc=[False]*3,
        endpoint_inclusive=True, precision="float64",
    )
    sigma = 0.8
    plane = generate_volumetric_plane(dataset, [0, 0, 1], 1.5, resolution=240, smearing_sigma=sigma)
    expected = _smear_scalar_grid(dataset, sigma)[:, 0, 0]
    previous = -np.inf
    for level in [-0.7, -0.25, 0.25, 0.7]:
        mesh = generate_isosurface(dataset, level, smearing_sigma=sigma, smoothing_iterations=0)
        expected_x = np.interp(level, expected, np.linspace(origin[0], origin[0] + cell[0, 0], 13))
        assert expected_x > previous
        previous = expected_x
        np.testing.assert_allclose(mesh.vertices[:, 0], expected_x, atol=1e-6)
        u0, u1, v0, v1 = plane.metadata["bounds_uv_angstrom"]
        points = (plane.centroid
                  + np.linspace(u0, u1, plane.width)[None, :, None] * plane.metadata["basis_u"]
                  + np.linspace(v0, v1, plane.height)[:, None, None] * plane.metadata["basis_v"])
        expected_plane_values = np.interp(points[..., 0],
                                          np.linspace(origin[0], origin[0] + cell[0, 0], 13), expected)
        np.testing.assert_allclose(plane.values, expected_plane_values, atol=1e-12)
    np.testing.assert_array_equal(dataset.values, source_values)


@pytest.mark.parametrize("reps, lower", [([3, 1, 1], [-1, 0]), ([4, 3, 1], [-1, -1]), ([2, 4, 1], [0, -1])])
def test_viewport_section_uses_centered_images(reps, lower):
    cell = np.array([[4., 0, 0], [1.2, 4., 0], [.5, -.4, 5.]])
    origin = np.array([3.5, -2., 7.1])
    field = VolumetricData("images", np.indices((8, 8, 8))[0].astype(float), cell, origin=origin, pbc=True)
    for export in [False, True]:
        section = generate_volumetric_plane(field, [0, 0, 1], 2.5, repetitions=reps,
                                           resolution=128, for_export=export)
        fractional = (section.polygon_vertices - origin) @ np.linalg.inv(cell)
        np.testing.assert_allclose(fractional.min(axis=0), [*lower, .5], atol=1e-12)
        np.testing.assert_allclose(fractional.max(axis=0), [*(np.add(lower, reps[:2])), .5], atol=1e-12)
        np.testing.assert_allclose((section.polygon_vertices - origin) @ section.normal, 2.5)
