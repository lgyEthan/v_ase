"""Regression checks for scientific results associated with an exact structure."""

import asyncio

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.singlepoint import SinglePointCalculator
from ase.constraints import FixAtoms
from ase.spacegroup import Spacegroup
from ase.units import fs
from fastapi import HTTPException

from v_ase.atom_scalars import atom_force_vectors, atom_scalar_catalog, atom_scalar_values
from v_ase.export import export_html_response
from v_ase.project import read_project_archive, read_project_document, write_project_archive
from v_ase.serialization import atoms_to_json
from v_ase.server import apply_positions, duplicate_indices_in_atoms, duplicate_trajectory_frame
from v_ase.session import EditorSession, copy_atoms_with_calc, sessions
from v_ase.viewer import ASEEditor


@pytest.fixture
def result_session(monkeypatch):
    atoms = Atoms("H", constraint=FixAtoms([0]))
    atoms.calc = SinglePointCalculator(atoms, energy=11., forces=[[1., 2., 3.]])
    session = EditorSession("result-provenance", atoms, copy_atoms_with_calc(atoms))
    monkeypatch.setitem(sessions, session.session_id, session)
    return session


@pytest.mark.parametrize("embed_html", [False, True])
@pytest.mark.parametrize("previously_edited", [False, True])
def test_save_does_not_attach_old_results_to_new_coordinates(
    tmp_path, result_session, embed_html, previously_edited,
):
    session = result_session
    positions = [[1., 0., 0.]]
    if previously_edited:
        session.working_atoms.set_positions(positions, apply_constraint=False)
        positions = None
    if embed_html:
        response = export_html_response(session, {"positions": positions, "embed_project": True})
        html = tmp_path / "edited.html"
        html.write_bytes(response.body)
        reopened = read_project_document(html)
    else:
        path = tmp_path / "edited.vase"
        write_project_archive(path, session, {}, current_positions=positions)
        reopened = read_project_archive(path)
    assert reopened.frames[0].positions.tolist() == [[1., 0., 0.]]
    assert reopened.frames[0].calc is None
    assert atom_force_vectors(reopened.frames[0]) is None
    assert result_session.original_atoms.get_potential_energy() == 11.


def test_raw_force_round_trip_and_geometry_bound_array_results(tmp_path, result_session):
    session = result_session
    original = session.working_atoms
    assert original.get_forces().tolist() == [[0., 0., 0.]]
    assert atoms_to_json(original)["forces"] == [[1., 2., 3.]]
    assert atom_scalar_values(original, "force:norm").tolist() == [pytest.approx(np.sqrt(14))]

    raw = Atoms("H", info={"energy_eV": 9., "occupancy": {"0": {"H": .75}},
                           "spacegroup": Spacegroup(1)})
    raw.set_array("forces", np.ones((1, 3)))
    editor = ASEEditor(session.session_id, 0)
    editor.set_atoms(raw)
    path = write_project_archive(tmp_path / "saved.vase", session, {})
    reopened = read_project_archive(path).frames[0]
    assert reopened.info["spacegroup"] == Spacegroup(1)
    assert reopened.info["occupancy"]["0"]["H"] == .75
    assert reopened.info["energy_eV"] == 9.
    np.testing.assert_array_equal(atom_force_vectors(reopened), np.ones((1, 3)))

    write_project_archive(path, session, {}, current_positions=[[1., 0., 0.]])
    edited = read_project_archive(path).frames[0]
    assert "forces" not in edited.arrays and "energy_eV" not in edited.info
    assert edited.info["occupancy"] == raw.info["occupancy"]


def test_frame_duplication_and_undo_preserve_current_single_point_results(result_session):
    session = result_session
    asyncio.run(duplicate_trajectory_frame(session.session_id, {"placement": "end"}))
    assert session.frame_count == 2
    assert session.working_atoms.get_potential_energy() == 11.
    session.push_history()
    session.working_atoms.positions[0, 0] = 0.5
    assert "energy" not in atoms_to_json(session.working_atoms)["metadata"]
    assert atom_force_vectors(session.working_atoms) is None
    session.undo()
    assert session.working_atoms.get_potential_energy() == 11.
    assert atoms_to_json(session.working_atoms)["forces"] == [[1., 2., 3.]]


def test_topology_duplicate_drops_calculator_observables_but_keeps_site_data():
    atoms = Atoms("H6", info={"energy": 11.})
    atoms.calc = SinglePointCalculator(atoms, energy=11., stress=np.arange(6.),
                                      stresses=np.ones((6, 6)), forces=np.ones((6, 3)))
    atoms.set_array("site_id", np.arange(6))
    atoms.set_array("forces", np.ones((6, 3)))
    catalog = atom_scalar_catalog(atoms)
    assert all(field["name"] != "stress" for field in catalog)
    assert any(field["label"] == "stresses [xy]" for field in catalog)
    np.testing.assert_allclose(atom_scalar_values(atoms, "result::stresses::norm"), np.full(6, 3.))
    duplicate, new_indices = duplicate_indices_in_atoms(atoms, [2])
    assert new_indices == [6]
    assert duplicate.calc is None
    assert "forces" not in duplicate.arrays and "energy" not in duplicate.info
    assert duplicate.arrays["site_id"].tolist() == [0, 1, 2, 3, 4, 5, 2]


def test_descriptive_reads_leave_live_calculator_and_momentum_intact(tmp_path):
    class CountingCalculator(Calculator):
        implemented_properties = ["energy", "forces"]
        evaluations = 0

        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            super().calculate(atoms, properties, system_changes)
            self.evaluations += 1
            self.results = {"energy": 3., "forces": np.ones((len(atoms), 3))}

    atoms = Atoms("H", momenta=[[1., 0, 0]])
    atoms.calc = CountingCalculator()
    atoms.set_array("interaction_energy_custom", np.array([2.]))
    assert "energy" not in atoms_to_json(atoms)["metadata"]
    assert {field["name"]: field["unit"] for field in atom_scalar_catalog(atoms)}["interaction_energy_custom"] == ""
    assert atom_scalar_values(atoms, "array::momenta::component::0").tolist() == [fs]
    assert atoms.calc.evaluations == 0
    assert atoms.get_potential_energy() == 3.
    assert atoms_to_json(atoms)["metadata"]["energy"] == 3.
    assert atoms.calc.evaluations == 1
    atoms.positions[0, 0] += 0.2
    session = EditorSession("live-results", atoms.copy(), copy_atoms_with_calc(atoms))
    path = write_project_archive(tmp_path / "live.vase", session, {})
    assert read_project_archive(path).frames[0].calc is None
    assert atoms.calc.evaluations == 1


def test_python_replacement_survives_navigation_and_undo(result_session):
    session = result_session
    asyncio.run(duplicate_trajectory_frame(session.session_id, {"placement": "end"}))
    session.set_frame(0)
    handle = ASEEditor(session.session_id, 0)
    original_identity = session.scientific_content_identity()
    handle.set_atoms(Atoms("O", positions=[[5., 0., 0.]]))
    assert session.scientific_content_identity() != original_identity
    session.set_frame(1)
    assert handle.get_positions().tolist() == [[0., 0., 0.]]
    session.set_frame(0)
    assert handle.get_positions().tolist() == [[5., 0., 0.]]
    session.undo()
    assert handle.get_atoms().get_potential_energy() == 11.


@pytest.mark.parametrize("frame_index", [True, 0.75, "0"])
def test_raw_rest_mutation_rejects_wrong_frame_index_type(result_session, frame_index):
    session = result_session
    with pytest.raises(HTTPException, match="frame_index must be an integer"):
        asyncio.run(apply_positions(session.session_id, {
            "frame_index": frame_index, "positions": [[4., 0., 0.]], "apply_constraint": False,
        }))
    assert session.working_atoms.positions.tolist() == [[0., 0., 0.]]
