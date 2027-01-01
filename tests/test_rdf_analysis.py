from __future__ import annotations

import asyncio
from itertools import product

import numpy as np
import pytest
from ase import Atoms

from v_ase.analysis import calculate_rdf, rdf_csv, safe_rdf_cutoff
from v_ase.io import set_atom_labels
from v_ase.server import radial_distribution_analysis, radial_distribution_csv
from v_ase.session import EditorSession, sessions


def _random_periodic_atoms(seed=7, count=1800):
    rng = np.random.default_rng(seed)
    cell = np.array(
        [[22.0, 0.0, 0.0], [3.0, 21.0, 0.0], [1.0, 2.0, 20.0]]
    )
    positions = rng.random((count, 3)) @ cell
    symbols = ["Cu" if index % 2 == 0 else "O" for index in range(count)]
    atoms = Atoms(symbols, positions=positions, cell=cell, pbc=True)
    set_atom_labels(
        atoms,
        ["Cu_surface" if index % 2 == 0 else "O_ads" for index in range(count)],
    )
    return atoms


def test_rdf_is_flat_for_uniform_periodic_structure_across_multiple_cutoffs():
    atoms = _random_periodic_atoms()
    safe = safe_rdf_cutoff(atoms)
    for fraction in (0.35, 0.6, 0.9):
        result = calculate_rdf(atoms, cutoff=safe * fraction, bins=48, pair_mode="none")
        middle = result.total[8:-4]
        assert np.mean(middle) == pytest.approx(1.0, abs=0.10)
        assert np.std(middle) < 0.18


def test_rdf_keeps_requested_cutoff_beyond_unique_mic_radius():
    atoms = _random_periodic_atoms(count=400)
    safe = safe_rdf_cutoff(atoms)
    requested = safe * 1.35
    result = calculate_rdf(atoms, cutoff=requested, bins=32, pair_mode="none")
    assert result.cutoff == pytest.approx(requested)
    assert result.requested_cutoff == pytest.approx(requested)
    assert result.warnings == ()
    assert max(result.periodic_image_extent) >= 1


def test_rdf_automatically_counts_images_beyond_a_two_by_two_by_two_cell():
    primitive = Atoms(
        "H",
        positions=[[0.0, 0.0, 0.0]],
        cell=np.eye(3) * 2.0,
        pbc=True,
    )
    cutoff = 5.01
    primitive_result = calculate_rdf(
        primitive,
        cutoff=cutoff,
        bins=101,
        pair_mode="none",
    )

    # The requested sphere reaches shifts +/-2 in every direction. A fixed
    # 2x2x2 construction cannot contain those images, whereas matscipy's
    # periodic neighbor search enumerates them directly.
    assert primitive_result.periodic_image_extent == (2, 2, 2)
    assert primitive_result.periodic_image_span == (5, 5, 5)
    assert primitive_result.cutoff == pytest.approx(cutoff)
    assert primitive_result.payload()["unique_mic_cutoff"] == pytest.approx(1.0)

    repeated = primitive.repeat((2, 2, 2))
    repeated_result = calculate_rdf(
        repeated,
        cutoff=cutoff,
        bins=101,
        pair_mode="none",
    )
    np.testing.assert_allclose(
        repeated_result.total,
        primitive_result.total,
        rtol=0,
        atol=1e-12,
    )


def test_rdf_includes_nonzero_shift_copies_of_a_single_basis_atom():
    atoms = Atoms(
        "He",
        positions=[[0.0, 0.0, 0.0]],
        cell=np.eye(3) * 2.0,
        pbc=True,
    )
    result = calculate_rdf(atoms, cutoff=2.05, bins=82, pair_mode="all")
    shell_index = int(np.searchsorted(
        np.linspace(0.0, result.cutoff, result.bins + 1),
        2.0,
        side="right",
    ) - 1)
    edges = np.linspace(0.0, result.cutoff, result.bins + 1)
    shell_volume = (4.0 * np.pi / 3.0) * (
        edges[shell_index + 1] ** 3 - edges[shell_index] ** 3
    )
    expected = 6.0 / ((1.0 / atoms.get_volume()) * shell_volume)

    assert result.total[shell_index] == pytest.approx(expected)
    assert result.partial["He|He"][shell_index] == pytest.approx(expected)


def test_long_cutoff_triclinic_rdf_matches_independent_periodic_enumeration():
    cell = np.array([
        [2.0, 0.0, 0.0],
        [0.7, 2.3, 0.0],
        [0.4, 0.3, 1.9],
    ])
    positions = np.array([
        [0.1, 0.2, 0.3],
        [1.4, 1.0, 1.2],
        [0.7, 1.8, 0.5],
    ])
    atoms = Atoms("HHeLi", positions=positions, cell=cell, pbc=True)
    cutoff = 5.5
    bins = 110

    result = calculate_rdf(atoms, cutoff=cutoff, bins=bins, pair_mode="none")

    brute_distances = []
    brute_shifts = []
    for atom_i in range(len(atoms)):
        for atom_j in range(len(atoms)):
            for shift in product(range(-5, 6), repeat=3):
                if atom_i == atom_j and shift == (0, 0, 0):
                    continue
                displacement = (
                    positions[atom_j]
                    - positions[atom_i]
                    + np.asarray(shift, dtype=float) @ cell
                )
                distance = float(np.linalg.norm(displacement))
                if distance < cutoff:
                    brute_distances.append(distance)
                    brute_shifts.append(shift)

    edges = np.linspace(0.0, cutoff, bins + 1)
    shell_volume = (4.0 * np.pi / 3.0) * (
        edges[1:] ** 3 - edges[:-1] ** 3
    )
    histogram = np.histogram(brute_distances, bins=edges)[0]
    normalization = (
        len(atoms) ** 2
        / atoms.get_volume()
        * shell_volume
    )
    expected = histogram / normalization
    expected_extent = tuple(
        int(value)
        for value in np.max(np.abs(np.asarray(brute_shifts)), axis=0)
    )

    np.testing.assert_allclose(result.total, expected, rtol=0, atol=1e-12)
    assert result.periodic_image_extent == expected_extent == (3, 3, 3)
    assert result.periodic_image_span == (7, 7, 7)


def test_pairwise_rdf_uses_labels_and_active_pair_selection():
    atoms = _random_periodic_atoms(count=500)
    result = calculate_rdf(
        atoms,
        cutoff=5.0,
        bins=40,
        pair_mode="active",
        active_pairs=["Cu_surface|O_ads"],
    )
    assert list(result.partial) == ["Cu_surface|O_ads"]
    assert len(result.partial["Cu_surface|O_ads"]) == 40
    csv_text = rdf_csv(result).decode("utf-8")
    assert csv_text.splitlines()[0] == "r_angstrom,total_g_r,Cu_surface|O_ads"


def test_selected_active_bond_mode_uses_explicit_selected_label_pairs():
    atoms = _random_periodic_atoms(count=320)
    result = calculate_rdf(
        atoms,
        cutoff=4.5,
        bins=36,
        pair_mode="selected",
        active_pairs=[["Cu_surface", "O_ads"]],
    )

    assert result.pair_mode == "selected"
    assert list(result.partial) == ["Cu_surface|O_ads"]

    total_only = calculate_rdf(
        atoms,
        cutoff=4.5,
        bins=36,
        pair_mode="selected",
        active_pairs=[],
    )
    assert total_only.pair_mode == "selected"
    assert total_only.partial == {}


def test_pairwise_rdf_preserves_distinct_labels_with_long_common_prefix():
    atoms = _random_periodic_atoms(count=160)
    prefix = "surface_site_" + ("x" * 70)
    first_label = f"{prefix}_alpha"
    second_label = f"{prefix}_beta"
    labels = [
        first_label if index % 2 == 0 else second_label
        for index in range(len(atoms))
    ]
    set_atom_labels(atoms, labels)

    result = calculate_rdf(
        atoms,
        cutoff=4.0,
        bins=24,
        pair_mode="active",
        active_pairs=[[first_label, second_label]],
    )

    assert list(result.partial) == [f"{first_label}|{second_label}"]


def test_all_partial_rdfs_reconstruct_total_with_concentration_weights():
    atoms = _random_periodic_atoms(count=500)
    result = calculate_rdf(
        atoms,
        cutoff=5.0,
        bins=40,
        pair_mode="all",
    )
    reconstructed = (
        0.25 * result.partial["Cu_surface|Cu_surface"]
        + 0.50 * result.partial["Cu_surface|O_ads"]
        + 0.25 * result.partial["O_ads|O_ads"]
    )
    np.testing.assert_allclose(reconstructed, result.total, atol=1e-12)


def test_all_pairwise_rdf_keeps_mixed_pair_when_label_order_is_not_sorted():
    atoms = Atoms(
        "ZrCuCuZr",
        positions=[
            [0.0, 0.0, 0.0],
            [2.2, 0.0, 0.0],
            [0.0, 2.2, 0.0],
            [2.2, 2.2, 0.0],
        ],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    set_atom_labels(
        atoms,
        ["Zr_glass", "Cu_glass", "Cu_glass", "Zr_glass"],
    )

    result = calculate_rdf(atoms, cutoff=3.8, bins=38, pair_mode="all")

    assert set(result.partial) == {
        "Cu_glass|Cu_glass",
        "Cu_glass|Zr_glass",
        "Zr_glass|Zr_glass",
    }


@pytest.mark.parametrize("periodic", [[True, True, False], [True, False, False]])
def test_partial_pbc_counts_physical_images_without_vacuum_normalization(periodic):
    atoms = Atoms(
        "CuO",
        positions=[[.25, 0, 0], [7.75, 0, 0]],
        cell=[[8, 0, 0], [1, 8, 0], [0, 0, 20]],
        pbc=periodic,
    )
    result = calculate_rdf(atoms, cutoff=2.07, bins=20, pair_mode="all")
    assert safe_rdf_cutoff(atoms) <= 4
    assert result.analysis_kind == "periodic-pair-distribution"
    assert result.y_label == "Neighbors per atom / Å"
    assert result.periodic_image_extent == (1, 0, 0)
    assert np.flatnonzero(result.total).tolist() == [4]
    assert result.total.sum() * (result.cutoff / result.bins) == pytest.approx(1)
    np.testing.assert_allclose(sum(result.partial.values()), result.total)
    with_vacuum = atoms.copy()
    with_vacuum.cell[2, 2] = 60
    np.testing.assert_allclose(calculate_rdf(with_vacuum, cutoff=2.07, bins=20).total, result.total)
    assert "total_neighbors_per_atom_per_angstrom" in rdf_csv(result).decode().splitlines()[0]

    cartesian = calculate_rdf(atoms, cutoff=8.03, bins=80, use_pbc=False)
    assert cartesian.analysis_kind == "pair-distribution"
    assert cartesian.periodic_image_extent == (0, 0, 0)
    assert np.flatnonzero(cartesian.total).tolist() == [74]
    assert atoms.pbc.tolist() == periodic


def test_finite_structure_reports_normalized_pair_distribution_without_cell():
    atoms = Atoms(
        "H4",
        positions=[[0, 0, 0], [1, 0, 0], [0, 2, 0], [0, 0, 3]],
        pbc=False,
    )
    set_atom_labels(atoms, ["H_a", "H_a", "H_b", "H_b"])

    result = calculate_rdf(atoms, bins=120, pair_mode="all")

    assert result.analysis_kind == "pair-distribution"
    assert result.title == "Pair-distribution function"
    assert result.periodic_image_span == (1, 1, 1)
    dr = result.cutoff / result.bins
    assert np.sum(result.total) * dr == pytest.approx(1.0, abs=1e-12)
    assert set(result.partial) == {"H_a|H_a", "H_a|H_b", "H_b|H_b"}
    assert rdf_csv(result).decode("utf-8").splitlines()[0] == (
        "r_angstrom,total_pair_probability_per_angstrom,H_a|H_a,H_a|H_b,H_b|H_b"
    )


def test_finite_pair_distribution_respects_explicit_cutoff_probability_mass():
    atoms = Atoms("H3", positions=[[0, 0, 0], [1, 0, 0], [4, 0, 0]], pbc=False)

    result = calculate_rdf(atoms, cutoff=1.5, bins=30, pair_mode="none")

    dr = result.cutoff / result.bins
    # One of the three unordered pairs lies inside the requested interval.
    assert np.sum(result.total) * dr == pytest.approx(1.0 / 3.0, abs=1e-12)


def test_finite_pair_distribution_includes_auto_cutoff_boundary_pairs():
    positions = [
        [0.02 * (index % 5), 0.02 * ((index // 5) % 4), 0.02 * (index // 20)]
        for index in range(40)
    ]
    atoms = Atoms("H40", positions=positions, pbc=False)

    result = calculate_rdf(atoms, bins=64, pair_mode="none")

    dr = result.cutoff / result.bins
    assert np.sum(result.total) * dr == pytest.approx(1.0, abs=1e-12)


def test_finite_pair_distribution_matches_independent_unordered_pair_histogram():
    rng = np.random.default_rng(511)
    atoms = Atoms("H60", positions=rng.normal(size=(60, 3)) * 4.0, pbc=False)
    set_atom_labels(
        atoms,
        ["H_a" if index % 3 else "H_b" for index in range(len(atoms))],
    )
    cutoff = 3.75
    bins = 75
    result = calculate_rdf(atoms, cutoff=cutoff, bins=bins, pair_mode="all")

    first, second = np.triu_indices(len(atoms), k=1)
    distances = np.linalg.norm(atoms.positions[second] - atoms.positions[first], axis=1)
    edges = np.linspace(0.0, cutoff, bins + 1)
    expected_histogram = np.histogram(distances, bins=edges)[0]
    expected = expected_histogram / (
        (len(atoms) * (len(atoms) - 1) / 2) * np.diff(edges)
    )

    np.testing.assert_allclose(result.total, expected, rtol=0, atol=1e-12)


def test_rdf_http_contract_returns_plot_payload_and_matching_csv():
    atoms = _random_periodic_atoms(count=240)
    session = EditorSession("rdf-api", atoms.copy(), atoms.copy())
    sessions[session.session_id] = session
    payload = {
        "cutoff": 4.5,
        "bins": 36,
        "pair_mode": "active",
        "active_pairs": [["Cu_surface", "O_ads"]],
    }
    try:
        result = asyncio.run(radial_distribution_analysis(session.session_id, payload))
        response = asyncio.run(radial_distribution_csv(session.session_id, payload))
    finally:
        sessions.pop(session.session_id, None)

    assert result["schema"] == "v_ase.rdf.v1"
    assert len(result["radius"]) == 36
    assert result["unique_mic_cutoff"] == pytest.approx(result["safe_cutoff"])
    assert result["periodic_image_span"] == [3, 3, 3]
    assert list(result["partial"]) == ["Cu_surface|O_ads"]
    assert response.media_type == "text/csv"
    header = response.body.decode("utf-8").splitlines()[0]
    assert header == "r_angstrom,total_g_r,Cu_surface|O_ads"


@pytest.mark.parametrize("endpoint", [radial_distribution_analysis, radial_distribution_csv])
@pytest.mark.parametrize(("payload", "detail"), [
    ({"bins": 8.5}, "RDF bins must be an integer"),
    ({"frame_index": 1}, "out of range"),
])
def test_rdf_http_contract_rejects_invalid_bins_and_frame(endpoint, payload, detail):
    from fastapi import HTTPException

    atoms = Atoms("H2", positions=[[0, 0, 0], [1, 0, 0]], pbc=False)
    session = EditorSession("rdf-invalid", atoms.copy(), atoms.copy())
    sessions[session.session_id] = session
    try:
        with pytest.raises(HTTPException, match=detail) as error:
            asyncio.run(endpoint(session.session_id, payload))
        assert error.value.status_code == 400
    finally:
        sessions.pop(session.session_id, None)


def test_rdf_http_contract_uses_displayed_positions_without_mutating_session():
    atoms = Atoms("H2", positions=[[0, 0, 0], [10, 0, 0]], pbc=False)
    baseline = atoms.positions.copy()
    session = EditorSession("rdf-displayed", atoms.copy(), atoms.copy())
    sessions[session.session_id] = session
    payload = {
        "cutoff": 2.0,
        "bins": 20,
        "pair_mode": "none",
        "positions": [[0, 0, 0], [1, 0, 0]],
    }
    try:
        result = asyncio.run(radial_distribution_analysis(session.session_id, payload))
    finally:
        sessions.pop(session.session_id, None)

    dr = result["cutoff"] / result["bins"]
    assert np.sum(result["total"]) * dr == pytest.approx(1.0, abs=1e-12)
    np.testing.assert_allclose(session.working_atoms.positions, baseline)


def test_rdf_prefetches_another_trajectory_frame_without_moving_live_session():
    first = Atoms("H3", positions=[[0, 0, 0], [1, 0, 0], [0, 2, 0]], pbc=False)
    second = Atoms("H3", positions=[[0, 0, 0], [1.5, 0, 0], [0, 3, 0]], pbc=False)
    session = EditorSession(
        "rdf-prefetch",
        first.copy(),
        first.copy(),
        trajectory_frames=[first.copy(), second.copy()],
    )
    sessions[session.session_id] = session
    baseline = session.working_atoms.positions.copy()
    try:
        result = asyncio.run(radial_distribution_analysis(session.session_id, {
            "frame_index": 1,
            "cutoff": 4.0,
            "bins": 40,
            "pair_mode": "none",
        }))
    finally:
        sessions.pop(session.session_id, None)

    assert result["frame_index"] == 1
    assert session.current_frame == 0
    np.testing.assert_allclose(session.working_atoms.positions, baseline)


def test_delimited_rdf_pairs_are_independent_and_ambiguous_legacy_input_is_rejected():
    atoms = Atoms("Cu4", positions=[[0., 0., 0.], [1., 0., 0.], [0., 5., 0.], [2., 5., 0.]])
    set_atom_labels(atoms, ["A|B", "C", "A", "B|C"])
    result = calculate_rdf(atoms, cutoff=8., bins=80, pair_mode="all")
    key_ab_c, key_a_bc = '["A|B","C"]', '["A","B|C"]'
    # Six distinct cross pairs and four undefined like pairs, all unambiguous.
    assert len(result.partial_counts) == 10
    assert len(result.partial) == 6
    assert set(result.partial) == {k for k, n in result.partial_counts.items() if n}
    assert result.radius[np.argmax(result.partial[key_ab_c])] == pytest.approx(1.05)
    assert result.radius[np.argmax(result.partial[key_a_bc])] == pytest.approx(2.05)
    assert np.sum(result.total) * .1 == pytest.approx(1.)
    for active in ([["A|B", "C"]], [key_ab_c]):
        selected = calculate_rdf(atoms, cutoff=8., bins=80, pair_mode="selected", active_pairs=active)
        assert set(selected.partial) == {key_ab_c}
    with pytest.raises(ValueError, match="Ambiguous RDF pair"):
        calculate_rdf(atoms, cutoff=8., bins=80, pair_mode="selected", active_pairs=["A|B|C"])


@pytest.mark.parametrize("pbc", [False, [True, False, False], True])
@pytest.mark.parametrize("separation, has_pair", [(1.01, False), (1.0, True)])
def test_rdf_hard_cutoff_is_independent_of_large_translation(pbc, separation, has_pair):
    atoms = Atoms("H2", positions=[[0., 0., 0.], [separation, 0., 0.]], cell=[16., 16., 16.], pbc=pbc)
    result = calculate_rdf(atoms, cutoff=1., bins=10, pair_mode="none")
    atoms.translate([1e12, 1e12, 1e12])
    moved = calculate_rdf(atoms, cutoff=1., bins=10, pair_mode="none")
    assert bool(np.count_nonzero(result.total)) == has_pair
    np.testing.assert_array_equal(moved.total, result.total)
