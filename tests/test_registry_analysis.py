import numpy as np
import pytest
import asyncio
from ase import Atoms
from ase.data import covalent_radii

from v_ase.io import set_atom_labels
from v_ase.registry import calculate_registry_map, lattice_plane, normalized_hkl, registry_map_csv
from v_ase.registry_relax import _validated_selection
from v_ase.server import registry_analysis, registry_analysis_csv
from v_ase.session import EditorSession, sessions


def interface_atoms():
    return Atoms(
        "C2N",
        positions=[
            [0.0, 0.0, 0.0],
            [1.5, 1.5, 0.0],
            [0.1, 0.1, 2.0],
        ],
        cell=np.diag([3.0, 3.0, 12.0]),
        pbc=[True, True, False],
    )


def test_registry_map_scans_one_periodic_cell_and_reports_the_optimum():
    progress = []
    result = calculate_registry_map(
        interface_atoms(),
        [2],
        grid_x=12,
        grid_y=10,
        progress_callback=lambda value, stage: progress.append((value, stage)),
    )

    assert result.values.shape == (10, 12)
    assert result.periodic_axes == (0, 1)
    assert result.translation_basis == pytest.approx(
        np.asarray([[3.0, 0.0, 0.0], [0.0, 3.0, 0.0]])
    )
    assert 0 <= result.optimum_fractional[0] < 1
    assert 0 <= result.optimum_fractional[1] < 1
    assert result.optimum_value == pytest.approx(np.min(result.values))
    assert progress[0][0] == 0
    assert progress[-1][0] == 1


def test_registry_bond_strain_requires_and_uses_enabled_interfacial_pairs():
    atoms = interface_atoms()
    atoms.positions[2] = [0.0, 0.0, 1.45]
    result = calculate_registry_map(
        atoms,
        [2],
        grid_x=8,
        grid_y=8,
        metric="bond-strain",
        pair_cutoffs={"C|N": {"enabled": True, "max": 1.7}},
    )
    assert result.baseline_pair_count >= 1
    assert result.metric_label == "Interfacial pair-length mismatch RMS"

    with pytest.raises(ValueError, match="enabled pairwise bond cutoff"):
        calculate_registry_map(atoms, [2], metric="bond-strain")


def test_registry_bond_strain_reversibly_identifies_delimited_labels():
    atoms = Atoms("H4", positions=[[0, 0, 0], [0, 0, 1.], [4, 4, 0], [4, 4, 1.5]],
                  cell=[8, 8, 8], pbc=[True, True, False])
    set_atom_labels(atoms, ["A", "B|C", "A|B", "C"])
    for pair, distance in ((('A', 'B|C'), 1.), (('A|B', 'C'), 1.5)):
        result = calculate_registry_map(
            atoms, [0, 2], grid_x=4, grid_y=4, metric="bond-strain",
            pair_cutoffs=[{"left": pair[0], "right": pair[1], "max": 2.}],
        )
        assert result.baseline_pair_count == 1
        assert result.values[0, 0] == pytest.approx(abs(distance / (2 * covalent_radii[1]) - 1))

    with pytest.raises(ValueError, match="enabled pairwise bond cutoff"):
        calculate_registry_map(atoms, [0, 2], metric="bond-strain", pair_cutoffs={"A|B|C": 2.})


def test_registry_map_rejects_an_empty_selection_and_exports_csv():
    atoms = interface_atoms()
    with pytest.raises(ValueError, match="Select the guest"):
        calculate_registry_map(atoms, [])

    result = calculate_registry_map(atoms, [2], grid_x=4, grid_y=4)
    text = registry_map_csv(result).decode("utf-8")
    assert "v_ase.registry-map.v2" in text
    assert "x_fractional,y_fractional,dx_angstrom,dy_angstrom,dz_angstrom,value" in text
    assert "translation_basis_a_angstrom" in text
    assert "reference_component,unselected-host" in text
    assert "mobile_component,selected-guest" in text
    assert "Geometry-only score" in text


def test_registry_api_returns_the_plotted_grid_and_the_same_csv_columns():
    atoms = interface_atoms()
    session = EditorSession("registry-api", atoms.copy(), atoms.copy())
    sessions[session.session_id] = session
    payload = {
        "selected_indices": [2],
        "grid_x": 6,
        "grid_y": 5,
        "metric": "short-contact",
        "frame_index": 0,
    }
    result = asyncio.run(registry_analysis(session.session_id, payload))
    response = asyncio.run(registry_analysis_csv(session.session_id, payload))

    assert result["schema"] == "v_ase.registry-map.v2"
    assert result["reference_component"] == "unselected-host"
    assert result["mobile_component"] == "selected-guest"
    assert result["translation_domain_fractional"] == [[0.0, 1.0], [0.0, 1.0]]
    assert np.asarray(result["values"]).shape == (5, 6)
    assert (
        b"x_fractional,y_fractional,dx_angstrom,dy_angstrom,dz_angstrom,value"
        in response.body
    )


def test_arbitrary_hkl_plane_uses_exact_periodic_lattice_vectors_in_a_skew_cell():
    cell = np.asarray([
        [5.7, 0.2, 0.4],
        [1.1, 5.1, 0.3],
        [0.6, 0.8, 8.4],
    ])
    plane = lattice_plane(cell, [True, True, True], (2, 1, 1))

    assert plane.hkl == (2, 1, 1)
    np.testing.assert_array_equal(plane.integer_basis @ np.asarray(plane.hkl), [0, 0])
    np.testing.assert_array_equal(
        np.cross(plane.integer_basis[0], plane.integer_basis[1]),
        plane.hkl,
    )
    np.testing.assert_allclose(plane.translation_basis, plane.integer_basis @ cell)
    np.testing.assert_allclose(
        plane.translation_basis @ plane.normal,
        [0.0, 0.0],
        atol=1e-12,
    )
    np.testing.assert_allclose(
        plane.translation_basis_2d,
        plane.translation_basis @ plane.plane_basis.T,
        atol=1e-12,
    )

    atoms = Atoms(
        "C2N",
        positions=[[0.2, 0.3, 0.4], [2.1, 1.7, 0.8], [1.0, 1.2, 2.4]],
        cell=cell,
        pbc=True,
    )
    result = calculate_registry_map(atoms, [2], grid_x=5, grid_y=4, hkl=(2, 1, 1))
    assert result.values.shape == (4, 5)
    assert result.hkl == (2, 1, 1)
    np.testing.assert_array_equal(result.plane_integer_basis, plane.integer_basis)
    np.testing.assert_allclose(result.translation_basis, plane.translation_basis)


def test_hkl_plane_rejects_translations_along_a_nonperiodic_cell_vector():
    with pytest.raises(ValueError, match="does not contain two translations"):
        lattice_plane(np.diag([4.0, 5.0, 6.0]), [True, False, True], (0, 0, 1))


@pytest.mark.parametrize("hkl", [(100000.1, 0, 1), (np.inf, 0, 1), (2**63, 0, 1)])
def test_hkl_rejects_noninteger_nonfinite_and_overflowing_values(hkl):
    with pytest.raises(ValueError):
        normalized_hkl(hkl)


@pytest.mark.parametrize("selection", [[1.5], [True], [np.nan], [[1]], [-1], [3]])
def test_registry_map_and_relaxation_reject_ambiguous_atom_identities(selection):
    with pytest.raises(ValueError, match="index|indices"):
        calculate_registry_map(interface_atoms(), selection, grid_x=4, grid_y=4)
    with pytest.raises(ValueError, match="index|indices"):
        _validated_selection(3, selection)


@pytest.mark.parametrize("grid", [4.5, True, np.nan])
def test_registry_grid_rejects_silent_rounding(grid):
    with pytest.raises(ValueError, match="finite integers"):
        calculate_registry_map(interface_atoms(), [2], grid_x=grid, grid_y=4)
