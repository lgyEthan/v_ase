import asyncio
import uuid
from itertools import product

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
from ase.constraints import FixAtoms, Hookean
from ase.utils.forcecurve import fit_images, fit_raw
from fastapi import HTTPException

from v_ase.io import atom_labels, set_atom_labels
from v_ase.neighbors import find_mic
from v_ase.project import read_project_archive, replace_session_from_project, write_project_archive
from v_ase.results import stored_result_array, stored_result_info
from v_ase.server import apply_positions, match_loaded_trajectory, redo, switch_session_mode, undo
from v_ase.session import EditorSession, copy_atoms_with_calc, sessions
from v_ase.trajectory_tools import match_trajectory_indices, trajectory_energy_series


@pytest.fixture
def registered_trajectory():
    created = []

    def register(frames):
        reference = frames[0]
        session = EditorSession(
            str(uuid.uuid4()), copy_atoms_with_calc(reference), copy_atoms_with_calc(reference),
            trajectory_frames=[copy_atoms_with_calc(frame) for frame in frames],
            original_frames=[copy_atoms_with_calc(frame) for frame in frames],
            config={"viz_only": False},
        )
        sessions[session.session_id] = session
        created.append(session.session_id)
        return session

    yield register
    for session in created:
        sessions.pop(session, None)


def test_mic_and_cartesian_matching_preserve_arrays_constraints_and_calculator(registered_trajectory):
    reference = Atoms("CuCuO", positions=[[.3, 0, 0], [4.9, 0, 0], [2, 1, 1]],
                      cell=[10, 7, 8], pbc=[True, False, False])
    moving = Atoms("OCuCu", positions=[[2, 1, 1], [4.7, 0, 0], [9.8, 0, 0]],
                   cell=reference.cell, pbc=reference.pbc)
    set_atom_labels(moving, ["O", "Cu_right", "Cu_left"])
    moving.set_array("serial", np.array([40, 20, 10]))
    moving.set_constraint(FixAtoms(indices=[2]))
    moving.calc = SinglePointCalculator(moving, energy=-5.0, forces=np.arange(9).reshape(3, 3))

    assert atom_labels(match_trajectory_indices([reference, moving], "cartesian")[1]) == [
        "Cu_right", "Cu_left", "O",
    ]
    session = registered_trajectory([reference, moving])
    asyncio.run(match_loaded_trajectory(session.session_id, {}))
    ordered = session.trajectory_frames[1]
    assert atom_labels(ordered) == ["Cu_left", "Cu_right", "O"]
    np.testing.assert_array_equal(ordered.positions, moving.positions[[2, 1, 0]])
    np.testing.assert_array_equal(ordered.arrays["serial"], [10, 20, 40])
    np.testing.assert_array_equal(ordered.constraints[0].get_indices(), [0])
    assert ordered.get_potential_energy() == -5.0
    np.testing.assert_array_equal(ordered.get_forces(apply_constraint=False), moving.calc.results["forces"][[2, 1, 0]])
    asyncio.run(undo(session.session_id))
    assert atom_labels(session.trajectory_frames[1]) == atom_labels(moving)
    asyncio.run(redo(session.session_id))
    assert atom_labels(session.trajectory_frames[1]) == atom_labels(ordered)


def test_matching_preserves_current_imported_results_without_reviving_stale_results(registered_trajectory):
    reference = Atoms('CuO', positions=[[0., 0., 0.], [3., 0., 0.]])
    forces = np.array([[1., 2., 3.], [4., 5., 6.]])
    reference.info.update(energy=-3., forces=forces.copy())
    reference.set_array('forces', forces.copy())
    reference.set_array('ids', np.array([11, 12]))
    current = reference[[1, 0]]
    current.info.update(energy=-2., forces=forces[[1, 0]])
    session = registered_trajectory([reference, current, reference.copy()])

    # Change the last frame's rows without its saved data. Matching returns
    # the geometry to the original fingerprint, but its provenance is stale.
    stale = session.trajectory_frames[2]
    stale.numbers[:] = stale.numbers[[1, 0]]
    stale.positions[:] = stale.positions[[1, 0]]
    stale.arrays['ids'][:] = stale.arrays['ids'][[1, 0]]
    assert trajectory_energy_series(session.trajectory_frames)['values'] == [-3., -2., None]
    assert stored_result_array(stale, 'forces') is None

    asyncio.run(match_loaded_trajectory(session.session_id, {'mode': 'cartesian'}))
    _, ordered, reordered_stale = session.trajectory_frames
    assert trajectory_energy_series(session.trajectory_frames)['values'] == [-3., -2., None]
    np.testing.assert_array_equal(ordered.positions, reference.positions)
    np.testing.assert_array_equal(stored_result_array(ordered, 'forces'), forces)
    np.testing.assert_array_equal(stored_result_info(ordered, 'forces'), forces)
    np.testing.assert_array_equal(reordered_stale.positions, reference.positions)
    assert stored_result_array(reordered_stale, 'forces') is None
    assert stored_result_info(reordered_stale, 'forces') is None
    np.testing.assert_array_equal(reordered_stale.arrays['ids'], [11, 12])


@pytest.mark.parametrize("finite_row", [[25., 18., 6.], [0., 0., 0.]])
def test_mic_match_finds_assignment_in_periodic_plane(finite_row):
    cell = np.array([[4., 0., 0.], [1., 5., 0.], finite_row])
    reference = Atoms("Cu2", positions=[[9, 3, -1], [6, 2, 6]],
                      cell=cell, pbc=[True, True, False])
    moving = Atoms("Cu2", positions=[[7, -4, -9], [-1, -6, -4]],
                   cell=cell, pbc=reference.pbc)
    # Enumerate periodic translations without using the production MIC code.
    shifts = np.array(list(product(range(-10, 11), repeat=2))) @ cell[:2]
    vectors = moving.positions[None, :, :] - reference.positions[:, None, :]
    distances = np.linalg.norm(vectors[:, :, None, :] + shifts, axis=-1).min(axis=-1)
    assert distances[0, 1] + distances[1, 0] < distances[0, 0] + distances[1, 1]

    ordered = match_trajectory_indices([reference, moving], "mic")[1]
    np.testing.assert_array_equal(ordered.positions, moving.positions[[1, 0]])


def test_soap_translation_matches_wrapped_and_shuffled_positions():
    pytest.importorskip("dscribe")
    reference = Atoms("CuOCuCuO", scaled_positions=[
        [.06, .18, .20], [.24, .13, .20], [.42, .72, .36], [.72, .81, .34], [.89, .40, .38]
    ], cell=[[7, 0, 0], [-1, 7, 0], [0, 0, 14]], pbc=[True, True, False])
    moving = reference.copy()
    moving.translate([3.3, -3.5, 2.0])
    moving.wrap()
    order = [2, 3, 1, 0, 4]
    assert not np.array_equal(
        match_trajectory_indices([reference, moving[order]], "mic")[1].positions, moving.positions,
    )
    result = match_trajectory_indices([reference, moving[order]], "soap-translation")
    shifts = result[1].positions - moving.positions
    np.testing.assert_allclose(shifts, np.broadcast_to(shifts[0], shifts.shape), atol=1e-10)
    _, distances = find_mic(result[1].positions - reference.positions, reference.cell, reference.pbc)
    np.testing.assert_allclose(distances, 0, atol=1e-10)
    np.testing.assert_array_equal(result[0].positions, reference.positions)


def test_soap_translation_commits_a_single_shift_and_updates_absolute_restraint():
    pytest.importorskip("dscribe")
    reference = Atoms("CuOH", positions=[[1, 2, 3], [3, 2, 4], [3, 3, 4]])
    moving = reference[[2, 0, 1]]
    shift = [2.5, -1.25, 0.75]
    moving.translate(shift)
    moving.set_constraint(Hookean(1, np.array([1.0, 1.0, 3.0]) + shift, k=2.0, rt=1.0))
    moving.info["path_length_A"] = 4.3
    moving.calc = SinglePointCalculator(moving, energy=-5.0, forces=np.zeros((3, 3)))
    result = match_trajectory_indices([reference, moving], "soap-translation")[1]
    np.testing.assert_allclose(result.positions, reference.positions, atol=1e-10)
    assert result.constraints[0].index == 0
    np.testing.assert_allclose(result.constraints[0].origin, [1.0, 1.0, 3.0])
    assert result.calc is None
    assert "path_length_A" not in result.info
    assert moving.get_potential_energy() == -5.0


def test_legacy_view_labels_become_editable_frame_labels(tmp_path, registered_trajectory):
    source = registered_trajectory([
        Atoms("Cu2", positions=[[0, 0, 0], [distance, 0, 0]])
        for distance in (1, 1.5)
    ])
    path = tmp_path / "legacy-view.vase"
    write_project_archive(path, source, {
        "documentMode": "view",
        "viewIdentityOverrides": {"scope": "trajectory", "labels": ["Cu_sub", "Cu"]},
    })
    target = registered_trajectory([Atoms("He")])
    replace_session_from_project(target, read_project_archive(path))
    switch_session_mode(target, viz_only=False)
    asyncio.run(apply_positions(target.session_id, {"positions": [[0, .5, 0], [1, 0, 0]]}))
    for frame in target.trajectory_frames:
        assert atom_labels(frame) == ["Cu_sub", "Cu"]
        assert frame.get_chemical_symbols() == ["Cu", "Cu"]


def test_energy_series_uses_cached_results_and_marks_edited_frame_missing():
    frames = []
    for index in range(3):
        frame = Atoms("Cu", positions=[[index, 0, 0]])
        frame.info.update(path_length_A=index / 4, delta_energy_eV=index / 8)
        frame.calc = SinglePointCalculator(frame, energy=-2 + index / 8)
        frames.append(frame)
    frames[1].translate([0, .5, 0])
    assert trajectory_energy_series(frames) == {
        "values": [-2, None, -1.75], "path": [0, .25, .50], "relativeOnly": False,
    }


def test_neb_uses_ase_fit_and_force_tangents_for_the_last_band():
    frames = []
    for index, (x, energy, force) in enumerate(zip(
        (0., .25, .8, 1.4), (-8., -7.9, -7.5, -7.85), (0., -.6, -.15, .35),
    )):
        atoms = Atoms("CuO", positions=[[0, 0, 0], [x + .4, .1, .2]], cell=[8, 8, 8], pbc=True)
        atoms.set_constraint(FixAtoms(indices=[0]))
        atoms.calc = SinglePointCalculator(atoms, energy=energy, forces=[[2 * index, 0, 0], [force, 0, 0]])
        frames.append(atoms)
    expected = fit_images(frames[-3:])
    result = trajectory_energy_series(iter(frames), neb_images=3)
    band = result["neb"]
    assert band["start"] == 1
    np.testing.assert_allclose(band["path"], expected.path)
    np.testing.assert_allclose(band["fitPath"], expected.fit_path)
    np.testing.assert_allclose(band["fitEnergies"], expected.fit_energies)
    for tangent, (xs, ys) in zip(band["tangents"], expected.lines):
        assert tangent["halfWidth"] == pytest.approx((xs[-1] - xs[0]) / 2)
        assert tangent["slope"] == pytest.approx((ys[-1] - ys[0]) / (xs[-1] - xs[0]))
    assert "neb" not in trajectory_energy_series(frames)


def test_neb_reports_missing_saved_forces_without_losing_raw_energy():
    frames = [Atoms("Cu", positions=[[index, 0, 0]]) for index in range(3)]
    frames[0].calc = SinglePointCalculator(frames[0], energy=-4., forces=[[0., 0., 0.]])
    frames[1].calc = SinglePointCalculator(frames[1], energy=-3.)
    frames[2].calc = SinglePointCalculator(frames[2], energy=-3.5, forces=[[0., 0., 0.]])
    result = trajectory_energy_series(frames, neb_images=0)
    assert result["values"] == [-4., -3., -3.5]
    assert "Frame 2 has no valid saved per-atom forces" in result["nebError"]
    assert "neb" not in result


def test_neb_cartesian_fit_uses_stored_coordinates_after_periodic_index_matching():
    frames = []
    for x, energy, force in [(7.75, -4., .2), (0., -3.2, -.3), (.25, -3.6, .1)]:
        atoms = Atoms("CuO", positions=[[3, 0, 0], [x, 0, 0]], cell=[8, 9, 10], pbc=[True, False, False])
        atoms.calc = SinglePointCalculator(atoms, energy=energy, forces=[[0., 0., 0.], [force, 0., 0.]])
        frames.append(atoms)
    shuffled = frames[1][[1, 0]]
    shuffled.calc = SinglePointCalculator(shuffled, energy=frames[1].get_potential_energy(),
                                          forces=frames[1].calc.results["forces"][[1, 0]])
    ordered = match_trajectory_indices([frames[0], shuffled, frames[2]])
    before = [atoms.positions.copy() for atoms in ordered]
    minimum_image = trajectory_energy_series(ordered, neb_images=0)["neb"]
    cartesian = trajectory_energy_series(ordered, neb_images=0, neb_mic=False)["neb"]
    np.testing.assert_allclose(minimum_image["path"], [0, .25, .50])
    unwrapped = [frame.positions.copy() for frame in ordered]
    unwrapped[1][1, 0] += 8
    unwrapped[2][1, 0] += 8
    energies = [frame.calc.results["energy"] for frame in ordered]
    forces = [frame.calc.results["forces"] for frame in ordered]
    np.testing.assert_allclose(minimum_image["fitEnergies"], fit_raw(energies, forces, unwrapped).fit_energies)
    np.testing.assert_allclose(cartesian["fitEnergies"], fit_raw(energies, forces, before).fit_energies)
    np.testing.assert_allclose(cartesian["path"], [0, 7.75, 8.])
    assert minimum_image["tangents"][0] == pytest.approx({"slope": -.2, "halfWidth": .125})
    assert cartesian["tangents"][0] == pytest.approx({"slope": .2, "halfWidth": 3.875})
    for atoms, positions in zip(ordered, before):
        np.testing.assert_array_equal(atoms.positions, positions)
        assert atoms.pbc.tolist() == [True, False, False]
        assert not atoms.calc.check_state(atoms)


def test_periodic_neb_fit_is_invariant_to_wrapping_and_keeps_raw_samples():
    def band(coordinates):
        frames = []
        for x, energy in zip(coordinates, (0., 1., 2.)):
            atoms = Atoms("H", positions=[[x, 0, 0]], cell=[10, 10, 0], pbc=[True, True, False])
            atoms.calc = SinglePointCalculator(atoms, energy=energy, forces=[[-1., 0., 0.]])
            frames.append(atoms)
        return trajectory_energy_series(frames, neb_images=0)["neb"]

    unwrapped = band([9., 10., 11.])
    wrapped = band([9., 0., 1.])
    assert wrapped["path"] == pytest.approx([0., 1., 2.])
    assert [tangent["slope"] for tangent in wrapped["tangents"]] == pytest.approx([1., 1., 1.])
    np.testing.assert_allclose(wrapped["fitEnergies"], unwrapped["fitEnergies"], atol=1e-14)
    assert wrapped["fitEnergies"][5] == pytest.approx(.25)

    frames = []
    for distance in (1., 2., 3.):
        atoms = Atoms("H2", positions=[[0, 0, 0], [distance, 0, 0]])
        atoms.set_constraint(Hookean(0, 1, k=2, rt=1))
        atoms.calc = SinglePointCalculator(atoms, energy=0., forces=np.zeros((2, 3)))
        frames.append(atoms)
    assert [atoms.get_potential_energy() for atoms in frames] == [0., 1., 4.]
    result = trajectory_energy_series(frames, neb_images=0)
    assert result["neb"]["values"] == result["values"] == [0., 0., 0.]
    assert result["neb"]["fitEnergies"] == [0.] * 41


@pytest.mark.parametrize("name", ["lammps_id", "atom_id", "atom_ids", "particle_id", "ids", "id"])
def test_appearance_and_displacements_share_particle_id_aliases(name, registered_trajectory):
    from v_ase.export import _html_frame_displacement
    from v_ase.server import calculate_displacements
    from v_ase.trajectory_labels import appearance_scope_reason

    reference = Atoms("Cu2", positions=[[0., 0., 0.], [2., 0., 0.]])
    reference.set_array(name, np.array([5, 7]))
    current = reference[[1, 0]]
    labels = atom_labels(reference)
    reason = appearance_scope_reason(reference, labels, [(current, labels)], [0, 1], 0)
    assert "different atom IDs" in reason

    frames = [reference, current]
    session = registered_trajectory(frames)
    live = calculate_displacements(session, {"frame_index": 1, "mic": False})
    html = _html_frame_displacement(frames, 1, {"displacementMic": False})
    assert live["mapping"] == html["mapping"] == f"particle-id:{name}"
    assert live["reference_indices"] == [1, 0]
    np.testing.assert_array_equal(live["vectors"], np.zeros((2, 3)))
    np.testing.assert_array_equal(html["vectors"], np.zeros((2, 3)))


def test_displacement_uses_working_frame_and_reports_native_units(registered_trajectory):
    from v_ase.export import _html_frame_displacement
    from v_ase.server import displacement_analysis

    reference = Atoms("H", positions=[[1., 0., 0.]])
    reference.info["v_ase_position_unit"] = "dimensionless (lj)"
    moving = reference.copy()
    moving.positions[0, 0] = 2.
    session = registered_trajectory([reference, moving])
    session.set_frame(1)
    session.working_atoms.positions[0, 0] = 4.

    live = asyncio.run(displacement_analysis(session.session_id, {}))
    html = _html_frame_displacement([reference, session.working_atoms], 1, {})
    assert live["units"] == html["units"] == "dimensionless (lj)"
    assert live["starts"] == html["starts"] == [[4., 0., 0.]]
    assert live["magnitudes"] == html["magnitudes"] == [3.]
    assert live["stats"] == {"mean": 3., "rms": 3., "max": 3.}
    assert session.current_frame == 1

    session.working_atoms.info["v_ase_position_unit"] = "angstrom"
    with pytest.raises(HTTPException, match="matching coordinate units") as error:
        asyncio.run(displacement_analysis(session.session_id, {}))
    assert error.value.status_code == 400
    assert _html_frame_displacement([reference, session.working_atoms], 1, {}) is None


@pytest.mark.parametrize(("payload", "detail"), [
    ({"frame_index": 1.5}, "frame_index must be an integer"),
    ({"frame_index": 3}, "out of range"),
    ({"reference_frame": True}, "reference_frame must be an integer"),
    ({"reference_frame": 0.5}, "reference_frame must be an integer"),
    ({"positions": [[2., 3.]]}, "finite xyz row"),
    ({"mic": "false"}, "MIC must be true or false"),
])
def test_displacement_endpoint_rejects_ambiguous_parameters(registered_trajectory, payload, detail):
    from v_ase.server import displacement_analysis

    reference = Atoms("H", positions=[[1., 0., 0.]])
    moving = Atoms("H", positions=[[2., 0., 0.]])
    session = registered_trajectory([reference, moving])
    with pytest.raises(HTTPException, match=detail) as error:
        asyncio.run(displacement_analysis(session.session_id, {
            "frame_index": 1, "reference_mode": "frame", **payload,
        }))
    assert error.value.status_code == 400
    assert session.current_frame == 0


def test_neb_rejects_id_known_row_permutation_then_repeated_image():
    reference = Atoms("Cu2", positions=[[0, 0, 0], [3, 0, 0]])
    reference.new_array("id", np.array([7, 9]))
    shuffled = reference[[1, 0]]
    for frame in (reference, shuffled):
        frame.calc = SinglePointCalculator(frame, energy=0.0, forces=np.zeros((2, 3)))

    assert "different particle ID order" in trajectory_energy_series(
        [reference, shuffled], neb_images=2, neb_mic=False,
    )["nebError"]
    ordered = match_trajectory_indices([reference, shuffled], "cartesian")
    np.testing.assert_array_equal(ordered[1].get_array("id"), [7, 9])
    assert "repeated images" in trajectory_energy_series(
        ordered, neb_images=2, neb_mic=False,
    )["nebError"]


def test_match_rejects_mixed_units_and_incompatible_periodic_cells():
    reference = Atoms("Cu2", positions=[[0, 0, 0], [3, 0, 0]], cell=[10, 10, 10], pbc=True)
    moving = reference.copy()
    moving.info["v_ase_position_unit"] = "LJ sigma"
    with pytest.raises(ValueError, match="matching coordinate units"):
        match_trajectory_indices([reference, moving], "cartesian")
    del moving.info["v_ase_position_unit"]
    moving.cell[0, 0] = 9
    with pytest.raises(ValueError, match="different periodic cell vectors"):
        match_trajectory_indices([reference, moving], "mic")
    aligned = match_trajectory_indices([reference, moving], "cartesian")[1]
    assert aligned is not moving
    assert aligned.info["v_ase_geometric_match"]
    assert "v_ase_geometric_match" not in moving.info
    np.testing.assert_array_equal(aligned.positions, moving.positions)
    np.testing.assert_array_equal(aligned.cell.array, moving.cell.array)


def test_displacement_rejects_cross_element_rows_without_ids(registered_trajectory):
    from v_ase.export import _html_frame_displacement
    from v_ase.server import calculate_displacements

    current = Atoms("OC", positions=[[0.1, 0, 0], [3.2, 0, 0]])
    reference = Atoms("CO", positions=[[0, 0, 0], [3, 0, 0]])
    session = registered_trajectory([reference, current])
    with pytest.raises(ValueError, match="different elements"):
        calculate_displacements(session, {"frame_index": 1, "mic": False})
    assert _html_frame_displacement([reference, current], 1, {}) is None
    reference.new_array("id", np.array([1, 2]))
    current.new_array("id", np.array([2, 2]))
    with pytest.raises(ValueError, match="no common unique ID array"):
        calculate_displacements(registered_trajectory([reference, current]), {"frame_index": 1})
    assert _html_frame_displacement([reference, current], 1, {}) is None


def test_edit_frame_ranges(registered_trajectory):
    from v_ase.server import interpolate_trajectory_frames, delete_trajectory_frame
    frames = [Atoms("H",positions=[[x,0,0]],cell=[10,10,10],pbc=True) for x in [9,1,7,5,3]]
    s = registered_trajectory(frames)
    sid = s.session_id
    data = asyncio.run(interpolate_trajectory_frames(sid,dict(start=0,end=4,images=5,mic=True)))
    assert s.frame_count == 17
    assert data['metadata']['interpolated_frames'] == [i for i in range(17) if i % 4]
    assert [f.positions[0,0] for f in s.trajectory_frames] == pytest.approx([9,9.5,10,10.5,1,0,-1,-2,7,6.5,6,5.5,5,4.5,4,3.5,3])
    asyncio.run(delete_trajectory_frame(sid,dict(start=1,end=15)))
    assert s.frame_count == 2
    assert s.config['interpolated_frames'] == []
    asyncio.run(undo(sid))
    assert s.frame_count == 17 and len(s.config['interpolated_frames']) == 12
    asyncio.run(undo(sid))
    assert s.frame_count == 5 and not s.config['interpolated_frames']
    asyncio.run(redo(sid))
    assert s.frame_count == 17 and len(s.config['interpolated_frames']) == 12


def test_interpolate_skew_partial_and_invalid_ranges(registered_trajectory):
    from v_ase.server import interpolate_trajectory_frames, delete_trajectory_frame
    cell = [[4,0,0],[2,4,0],[0,0,9]]
    frames = [Atoms('Cu',cell=cell,pbc=[True,True,False],scaled_positions=[[0,x,x]]) for x in [.9,.1]]
    s = registered_trajectory(frames)
    sid = s.session_id
    for payload in [dict(start=0,end=0),dict(start=0,end=1,images=2),dict(start=0,end=1,mic=1)]:
        with pytest.raises(HTTPException):
            asyncio.run(interpolate_trajectory_frames(sid,payload))
    with pytest.raises(HTTPException):
        asyncio.run(delete_trajectory_frame(sid,dict(start=0,end=1)))
    assert s.frame_count == 2
    asyncio.run(interpolate_trajectory_frames(sid,dict(start=0,end=1,images=3)))
    assert s.trajectory_frames[1].positions[0] == pytest.approx([1,2,4.5])
    asyncio.run(undo(sid))
    asyncio.run(interpolate_trajectory_frames(sid,dict(start=0,end=1,images=3,mic=True)))
    assert s.trajectory_frames[1].positions[0] == pytest.approx([2,4,4.5])


@pytest.mark.parametrize("kind,expected", [("interpolate", 5), ("delete", 1), ("duplicate", 3)])
def test_frame_edit_tracks_fields_and_preserves_provenance(registered_trajectory, kind, expected):
    from v_ase.server import (delete_trajectory_frame, duplicate_trajectory_frame,
                              interpolate_trajectory_frames)
    from v_ase.volumetric import VolumetricData
    frames = [Atoms("H", positions=[[i, 0., 0.]], cell=[10]*3) for i in range(4)]
    s = registered_trajectory(frames)
    grid = VolumetricData(name="field", values=np.ones((2, 2, 2)),
                          cell=frames[2].cell.array, atoms=frames[2],
                          metadata={"trajectory_frame": 2, "source_frame": 2})
    s.original_volumetric_datasets = [grid]
    s.volumetric_datasets = [grid]
    if kind == "interpolate":
        asyncio.run(interpolate_trajectory_frames(s.session_id, dict(start=0, end=1, images=5)))
    elif kind == "delete":
        asyncio.run(delete_trajectory_frame(s.session_id, dict(start=1, end=1)))
    else:
        asyncio.run(duplicate_trajectory_frame(s.session_id, {}))
    for field in (s.volumetric_datasets[0], s.original_volumetric_datasets[0]):
        assert field.metadata["trajectory_frame"] == expected
        assert field.metadata["source_frame"] == 2
        np.testing.assert_array_equal(field.atoms.positions, s.trajectory_frames[expected].positions)
    asyncio.run(undo(s.session_id))
    assert s.volumetric_datasets[0].metadata["trajectory_frame"] == 2
    assert s.original_volumetric_datasets[0].metadata["trajectory_frame"] == 2


def test_interpolation_drops_dynamic_arrays_and_clock_even_after_duplication(registered_trajectory):
    from v_ase.server import duplicate_trajectory_frame, interpolate_trajectory_frames
    frames = [Atoms("O", positions=[[i, 0., 0.]], info={"time_fs": i}, charges=[1.],
                    magmoms=[2.], velocities=[[1., 0., 0.]]) for i in range(2)]
    frames[0].new_array("c_pe", np.array([3.]))
    frames[0].new_array("vx", np.array([1.]))
    s = registered_trajectory(frames)
    asyncio.run(interpolate_trajectory_frames(s.session_id, dict(start=0, end=1, images=3)))
    s.set_frame(1)
    asyncio.run(duplicate_trajectory_frame(s.session_id, {}))
    for f in s.trajectory_frames[1:3]:
        assert "time_fs" not in f.info
        assert f.info["v_ase_interpolated"]
        assert not {"initial_charges", "initial_magmoms", "c_pe", "vx", "momenta"} & set(f.arrays)
    assert s.trajectory_frames[0].info["time_fs"] == 0
    assert "initial_charges" in s.trajectory_frames[0].arrays
