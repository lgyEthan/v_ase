from ase import Atoms
import numpy as np
import pytest

from v_ase.charge_density import (
    charge_density_difference, fit_section, planar_average, planar_density_profile, vacuum_intervals,
)
from v_ase.volumetric import VolumetricData, generate_volumetric_plane


def density(name, values, cell, **kwargs):
    return VolumetricData(
        name, values, cell, quantity="charge_density", units="1/angstrom^3",
        precision="float64", **kwargs,
    )


def test_charge_difference_keeps_sign_precision_and_registration():
    cell = np.eye(3) * 4
    grid = np.ones((4, 4, 4))
    a = density("A", 12 * grid, cell)
    b = density("B", 7 * grid, cell)
    expected = np.broadcast_to(np.array([-2e-9, 0, 2e-9, 0]), grid.shape)
    total = density("Full", 19 * grid + expected, cell)
    diff = charge_density_difference([total, a, b])
    assert diff.quantity == "charge_density_difference"
    assert diff.values.dtype == np.float64
    np.testing.assert_allclose(diff.values, expected, rtol=0, atol=2e-16)
    assert abs(diff.integral) < 1e-13
    with pytest.raises(ValueError, match="three distinct"):
        charge_density_difference([total, a, a])
    shifted = density("Shifted", 7 * grid, cell, origin=[0.001, 0, 0])
    with pytest.raises(ValueError, match="same origin"):
        charge_density_difference([total, a, shifted])


@pytest.mark.parametrize("axis", range(3))
def test_periodic_profile_integrates_a_skew_cell(axis):
    cell = np.array([[3, 0, 0], [1, 4, 0], [1, 2, 5]])
    fractions = np.indices((8, 12, 16), dtype=float)
    n = fractions.shape[axis + 1]
    grid = 0.3 + 0.2 * np.cos(2 * np.pi * fractions[axis] / n)
    dataset = density("Periodic density", grid, cell)
    profile = planar_density_profile(dataset, axis)
    normal = np.array(profile["normal"])
    distance = np.array(profile["distance_angstrom"])
    np.testing.assert_allclose(np.delete(cell @ normal, axis), 0, atol=1e-14)
    assert distance[-1] == pytest.approx(cell[axis] @ normal)
    np.testing.assert_allclose(profile["mean_e_per_angstrom3"], 0.3 + 0.2 * np.cos(2 * np.pi * np.arange(n + 1) / n))
    assert profile["cumulative_electrons"][-1] == pytest.approx(dataset.integral, abs=1e-13)


def test_mixed_boundary_profile_matches_integral_and_plane_coordinates():
    x, y, z = np.indices((5, 5, 5), dtype=float) / 4
    grid = x + 2 * y + np.sin(2 * np.pi * z)
    dataset = density("Slab", grid, np.eye(3) * 4, endpoint_inclusive=True,
                      pbc=[False, False, True], origin=[8, -2, 1])
    for axis in range(3):
        assert planar_density_profile(dataset, axis)["cumulative_electrons"][-1] == pytest.approx(dataset.integral)
    plane = generate_volumetric_plane(dataset, [1, 1, 0], 4 / np.sqrt(2), resolution=32)
    metadata = plane.metadata
    centroid = np.asarray(metadata["centroid_angstrom"])
    assert (centroid - dataset.origin) @ plane.normal == pytest.approx(4 / np.sqrt(2), abs=1e-7)
    basis = np.asarray([metadata["basis_u"], metadata["basis_v"]])
    np.testing.assert_allclose(basis @ basis.T, np.eye(2), atol=1e-14)
    uv = (plane.polygon_vertices - centroid) @ basis.T
    bounds = metadata["bounds_uv_angstrom"]
    np.testing.assert_allclose(np.column_stack([uv.min(axis=0), uv.max(axis=0)]).ravel(), bounds, atol=1e-6)


@pytest.mark.parametrize("axis", range(3))
def test_vasp_sample_centers_follow_reciprocal_normal(axis):
    cell = np.array([[3, 0, 0], [1, 4, 0], [1, 2, 5]])
    grid = np.arange(60.).reshape(3, 4, 5)
    result = planar_average(density("test", grid, cell), axis)
    normal = np.array(result["normal"])
    mean = grid.mean(axis=tuple(i for i in range(3) if i != axis))
    np.testing.assert_allclose(result["mean"], mean)
    np.testing.assert_allclose(result["distance_angstrom"], np.arange(len(mean)) * (cell[axis] @ normal) / len(mean))
    assert result["height_angstrom"] * result["area_angstrom2"] == pytest.approx(60)


def test_selection_plane_with_skew_cell_and_displaced_origin():
    dataset = density("test", np.ones((4, 5, 6)), [[3, 0, 0], [1, 4, 0], [1, 2, 5]], origin=[0, 0, 1])
    xyz = np.array([[0., 0., 3.], [2., 0., 3.], [0., 3., 3.], [2., 3., 3.]])
    exact = fit_section(dataset, xyz[:3])
    np.testing.assert_allclose(exact["hkl"], [0, 0, 1], atol=1e-14)
    assert exact["offset"] == pytest.approx(2.)
    xyz[:, 2] += [.1, -.1, -.1, .1]
    fit = fit_section(dataset, xyz)
    assert fit["rms"] == pytest.approx(.1)
    assert fit["offset"] == pytest.approx(2.)
    np.testing.assert_allclose(fit["hkl"], [0, 0, 1], atol=1e-14)
    with pytest.raises(ValueError, match="non-collinear"):
        fit_section(dataset, [[0, 0, 0], [1, 2, 3], [2, 4, 6]])


def test_asymmetric_locpot_reports_separate_raw_plateaus():
    samples = np.r_[np.full(14, 4.), np.arange(12), np.full(14, 6.)]
    atoms = Atoms("Cu", positions=[[2, 2, 10]], cell=[4, 4, 20], pbc=True)
    potential = VolumetricData("test", np.tile(samples, (3, 3, 1)), atoms.cell.array,
                               quantity="electrostatic_potential", units="eV", source_format="vasp-potential", atoms=atoms)
    profile = planar_average(potential, 2)
    regions = vacuum_intervals(potential, profile)
    assert [(r["side"], r["mean_eV"]) for r in regions] == [("lower", 4.), ("upper", 6.)]
    assert vacuum_intervals(potential, profile, width=8.) == []
    with pytest.raises(ValueError, match="positive"):
        vacuum_intervals(potential, profile, threshold=0.)
