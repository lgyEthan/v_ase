"""Independent geometry and Edit-transaction checks for To New Cell."""

import asyncio

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
from ase.constraints import FixCartesian, FixScaled, FixedLine, FixedPlane, Hookean
from fastapi import HTTPException

from v_ase import to_new_cell
from v_ase.io import atom_labels, set_atom_labels
from v_ase.server import apply_to_new_cell, undo
from v_ase.session import EditorSession, copy_atoms_with_calc, sessions
from v_ase.volumetric import VolumetricData


def rotated_frame(*, left_handed=False, slab=False):
    cell = np.array([[3., 0., 0.], [1., 4., 0.], [-0.4, 0.2, 5.]])
    # Rotation about a non-axis-aligned vector, with independently known inverse.
    rotation = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.], [0.48, 0.64, 0.6]])
    if left_handed:
        rotation[:, 2] *= -1
    if slab:
        cell[2] = 0
    position_cell = cell.copy()
    if slab:
        position_cell[2] = [0., 0., 1.]
    scaled = np.array([[1.25, 0.3, 1.6], [0.15, 0.8, -0.2], [-0.2, 0.7, 0.3]])
    atoms = Atoms(
        "CON",
        positions=scaled @ position_cell @ rotation,
        cell=cell @ rotation,
        pbc=[True, False, not slab],
        celldisp=np.array([0.2, -0.4, 0.7]) @ rotation,
        info={"energy_eV": -8., "occupancy": {"0": {"C": 0.75}}},
    )
    set_atom_labels(atoms, ["C_site", "O_top", "N_surface"])
    momenta = np.array([[1., 2., 3.], [0.5, -0.4, 0.2], [0., 0.1, -2.]])
    atoms.set_momenta(momenta @ rotation)
    atoms.set_initial_magnetic_moments(momenta @ rotation)
    atoms.set_array("site_id", np.array([20, 30, 10]))
    atoms.set_array("forces", np.arange(9, dtype=float).reshape(3, 3))
    atoms.calc = SinglePointCalculator(atoms, energy=-8., forces=atoms.arrays["forces"])
    return atoms, cell, rotation


@pytest.mark.parametrize("left_handed", [False, True])
def test_public_aligns_cell_wrapped_coordinates_and_vectors_without_mutating_input(left_handed):
    atoms, expected_cell, rotation = rotated_frame(left_handed=left_handed)
    initial_positions = atoms.positions.copy()
    initial_cell = atoms.cell.array.copy()
    initial_momenta = atoms.get_momenta()
    initial_moments = atoms.get_initial_magnetic_moments()

    aligned = to_new_cell(atoms, decimals=None)
    wrapped = np.array([[0.25, 0.3, 0.6], [0.15, 0.8, 0.8], [0.8, 0.7, 0.3]])
    np.testing.assert_allclose(aligned.cell.array, expected_cell, atol=2e-15)
    np.testing.assert_allclose(aligned.positions, wrapped @ expected_cell, atol=2e-15)
    np.testing.assert_allclose(aligned.get_scaled_positions(wrap=False), wrapped, atol=2e-15)
    np.testing.assert_allclose(aligned.cell.cellpar(), atoms.cell.cellpar(), rtol=1e-14)
    np.testing.assert_allclose(aligned.get_momenta(), initial_momenta @ rotation.T, atol=2e-15)
    np.testing.assert_allclose(aligned.get_initial_magnetic_moments(),
                               (-1 if left_handed else 1) * initial_moments @ rotation.T, atol=2e-15)
    np.testing.assert_allclose(aligned.get_celldisp().reshape(3), [0.2, -0.4, 0.7], atol=2e-15)
    np.testing.assert_array_equal(aligned.arrays["site_id"], [20, 30, 10])
    assert aligned.pbc.tolist() == [True, False, True]
    assert atom_labels(aligned) == atom_labels(atoms)
    assert aligned.calc is None
    assert "energy_eV" not in aligned.info and "forces" not in aligned.arrays
    aligned.info["occupancy"]["0"]["C"] = 0.25
    assert atoms.info["occupancy"]["0"]["C"] == 0.75
    assert atoms.calc.results["energy"] == -8.
    np.testing.assert_array_equal(atoms.positions, initial_positions)
    np.testing.assert_array_equal(atoms.cell.array, initial_cell)


@pytest.mark.parametrize("cell", [
    [[2.9, 0.7, -1.1], [0.75, 4.2, 0.2], [-0.6, 0.5, 3.0]],
    [[2.9, 0.7, 1.1], [0.75, 4.2, -0.2], [-0.6, 0.5, -3.0]],
    [[-1.2, 2.0, 0.2], [3.6, -1.7, -0.3], [0.8, 0.2, 5.0]],
])
def test_matches_lengths_and_angles_construction(cell):
    atoms = Atoms(
        "SiO", cell=cell, pbc=[True, False, True],
        scaled_positions=[[1.27, -0.2, 0.4], [-0.7, 1.9, -1.4]],
    )
    a, b, c, alpha, beta, gamma = atoms.cell.cellpar()
    alpha, beta, gamma = np.deg2rad([alpha, beta, gamma])
    bx = b * np.cos(gamma)
    by = b * np.sin(gamma)
    cx = c * np.cos(beta)
    cy = c * (np.cos(alpha) - np.cos(beta) * np.cos(gamma)) / np.sin(gamma)
    cz = np.sqrt(c**2 - cx**2 - cy**2)
    reference = np.array([[a, 0, 0], [bx, by, 0], [cx, cy, cz]])
    scaled = atoms.get_scaled_positions()

    for decimals in (None, 13, 6):
        aligned = to_new_cell(atoms) if decimals == 13 else to_new_cell(atoms, decimals)
        expected = reference if decimals is None else np.round(reference, decimals)
        np.testing.assert_allclose(aligned.cell.array, expected, atol=4e-15, rtol=0)
        np.testing.assert_allclose(aligned.positions, scaled @ expected, atol=6e-15, rtol=0)


def test_rank_two_slab_keeps_missing_cell_vector_and_cartesian_height():
    atoms, expected_cell, _rotation = rotated_frame(slab=True)
    aligned = to_new_cell(atoms)
    np.testing.assert_allclose(aligned.cell, expected_cell, atol=1e-13)
    np.testing.assert_array_equal(aligned.cell[2], [0., 0., 0.])
    np.testing.assert_allclose(aligned.positions[:, 2], [1.6, -0.2, 0.3], atol=1e-13)
    np.testing.assert_allclose(aligned.get_scaled_positions(), atoms.get_scaled_positions(), atol=1e-13)
    assert aligned.pbc.tolist() == [True, False, False]


def test_near_collinear_positive_cell_and_integer_rounding_contract():
    cell = [[1., 0., 0.], [1., 1e-15, 0.], [0.2, 0.3, 2.]]
    atoms = Atoms("H", cell=cell)
    assert to_new_cell(atoms, decimals=None).cell[1, 1] == 1e-15
    with pytest.raises(ValueError, match="lost a lattice dimension"):
        to_new_cell(atoms)
    normal = Atoms("H", cell=[[26.2, 0, 0], [2, 45, 0], [1, 1, 77]])
    rounded = to_new_cell(normal, decimals=-1)
    np.testing.assert_array_equal(rounded.cell, np.round(normal.cell.array, -1))
    for invalid in [True, 2.5, "3"]:
        with pytest.raises(ValueError, match="integer or None"):
            to_new_cell(normal, decimals=invalid)


@pytest.mark.parametrize("cell", [
    [[0, 0, 0], [0, 4, 0], [0, 0, 6]],
    [[1, 1, 0], [2, 2, 0], [0, 0, 6]],
    [[1, 2, 0], [0, 4, 0], [1, 6, 0]],
    [[1, 2, 0], [0, 4, 0], [0, 0, 0]],
])
def test_invalid_basis_is_rejected_without_mutating_atoms(cell):
    atoms = Atoms("H", cell=cell, pbc=True)
    with pytest.raises(ValueError):
        to_new_cell(atoms)
    np.testing.assert_array_equal(atoms.cell, cell)


def test_directional_constraints_and_wrapped_hookean_plane_follow_structure():
    atoms, _cell, rotation = rotated_frame()
    atoms.set_constraint([
        FixCartesian(0, mask=[True, False, True]),
        FixCartesian(1, mask=[False, False, True]),
        FixScaled(2, mask=[True, False, True]),
        Hookean(0, [1., 0., 0., -1.], k=3.),
    ])
    initial = atoms.constraints[-1].adjust_potential_energy(atoms)
    assert initial > 0
    aligned = to_new_cell(atoms, decimals=None)
    line, plane, scaled, spring = aligned.constraints
    assert isinstance(line, FixedLine) and isinstance(plane, FixedPlane)
    np.testing.assert_allclose(line.dir, np.eye(3)[1] @ rotation.T, atol=1e-15)
    np.testing.assert_allclose(plane.dir, np.eye(3)[2] @ rotation.T, atol=1e-15)
    assert isinstance(scaled, FixScaled) and scaled.mask.tolist() == [True, False, True]
    assert spring.adjust_potential_energy(aligned) == pytest.approx(initial)


def test_exact_no_op_does_not_discard_current_single_point():
    atoms = Atoms("H", positions=[[1., 2., 3.]], cell=[4, 5, 6])
    atoms.calc = SinglePointCalculator(atoms, energy=-3., forces=np.ones((1, 3)))
    aligned = to_new_cell(atoms)
    np.testing.assert_array_equal(aligned.positions, atoms.positions)
    assert aligned.calc is not atoms.calc
    assert aligned.get_potential_energy() == -3.


def make_session(monkeypatch, frames, **kwargs):
    working_frames = [copy_atoms_with_calc(frame) for frame in frames]
    session = EditorSession("align-cell-test", frames[0], copy_atoms_with_calc(frames[0]),
                            trajectory_frames=working_frames, original_frames=frames, **kwargs)
    monkeypatch.setitem(sessions, session.session_id, session)
    return session


def test_edit_endpoint_aligns_per_frame_accepts_live_positions_and_undoes_once(monkeypatch):
    first, first_cell, _ = rotated_frame()
    second, _, _ = rotated_frame(left_handed=True, slab=True)
    second.cell[2] = [0.1, 0.6, -4.]
    second.pbc[2] = True
    assert np.linalg.det(second.cell.array) < 0
    second.calc = SinglePointCalculator(second, energy=-4., forces=np.ones((3, 3)))
    session = make_session(monkeypatch, [first, second])
    later = second.positions + [0.2, 0.3, 0.4]
    response = asyncio.run(apply_to_new_cell(session.session_id, {
        "frame_index": 1, "positions": later.tolist(), "decimals": None,
    }))
    assert response["cell_alignment"]["reflected_frames"] == [1]
    assert response["metadata"]["current_frame"] == 1
    assert len(session.history) == 1
    np.testing.assert_allclose(session.trajectory_frames[0].cell, first_cell, atol=2e-15)
    expected_second = second.copy()
    expected_second.positions[:] = later
    np.testing.assert_allclose(session.working_atoms.positions, to_new_cell(expected_second, None).positions)
    np.testing.assert_allclose(session.working_atoms.cell.cellpar(), second.cell.cellpar())
    assert "energy" not in response["metadata"]

    asyncio.run(undo(session.session_id))
    assert session.current_frame == 0
    assert len(session.trajectory_frames) == 2
    np.testing.assert_array_equal(session.working_atoms.cell, first.cell)
    np.testing.assert_array_equal(session.trajectory_frames[1].positions, second.positions)
    assert session.working_atoms.get_potential_energy() == -8.
    assert session.trajectory_frames[1].get_potential_energy() == -4.


@pytest.mark.parametrize("blocked", ["invalid_frame", "field", "view", "unsupported_constraint"])
def test_edit_failure_leaves_all_frames_and_current_index_untouched(monkeypatch, blocked):
    first, _first_cell, _ = rotated_frame()
    second = first.copy()
    session = make_session(monkeypatch, [first, second])
    if blocked == "invalid_frame":
        session.trajectory_frames[1].cell[1] = 0
    elif blocked == "field":
        session.volumetric_datasets = [VolumetricData("grid", np.ones((2, 2, 2)), first.cell)]
    elif blocked == "view":
        session.config["viz_only"] = True
    else:
        from ase.constraints import FixInternals

        session.trajectory_frames[1].set_constraint(FixInternals(bonds=[[1.2, [0, 1]]]))
    before = session.scientific_content_identity()
    with pytest.raises(HTTPException) as error:
        asyncio.run(apply_to_new_cell(session.session_id, {"frame_index": 1}))
    assert error.value.status_code == {"invalid_frame": 400, "field": 409, "view": 403,
                                       "unsupported_constraint": 400}[blocked]
    assert session.current_frame == 0
    assert len(session.history) == 0
    assert session.scientific_content_identity() == before
