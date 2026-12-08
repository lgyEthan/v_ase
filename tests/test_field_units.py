from pathlib import Path

import numpy as np
from ase.units import Bohr, Hartree, Rydberg
import pytest

from v_ase.charge_density import charge_density_difference, planar_density_profile
from v_ase.field_units import identify_field_units, prepare_import
from v_ase.project import read_project_archive
from v_ase.volumetric import VolumetricData, combine_volumetric_datasets, generate_volumetric_plane, read_volumetric_file


def test_vasp_electron_count_and_intensive_grid_units(tmp_path):
    header = """model
1.0
3 0 0
1 4 0
0 0 5
H
1
Direct
0 0 0
"""
    for name, scalar_units, value in (
        ("CHGCAR", "1/angstrom^3", 2.0),
        ("PARCHG", "1/angstrom^3", 2.0),
        ("LOCPOT", "eV", 2.0),
        ("ELFCAR", "dimensionless", 0.25),
    ):
        path = tmp_path / name
        path.write_text(header + "\n2 2 2\n" + " ".join([str(value)] * 8) + "\n")
        field, = read_volumetric_file(path, precision="float64")
        assert field.units == scalar_units
        assert field.metadata["dft_code"] == "vasp"
        if scalar_units == "1/angstrom^3":
            np.testing.assert_allclose(field.values, value / 60)
            assert field.integral == pytest.approx(value)
        else:
            np.testing.assert_array_equal(field.values, value)
        with pytest.raises(ValueError, match="unspecified"):
            identify_field_units(field, producer="quantum-espresso", output="pp-0")


def test_bundled_chgcar_integration_matches_source_nelect():
    path = Path(__file__).resolve().parents[1] / "v_ase" / "data" / "CO-on-Cu.vase"
    fields = read_project_archive(path).volumetric_datasets
    np.testing.assert_allclose([field.integral for field in fields[:3]], [282, 272, 10], rtol=0, atol=3e-6)
    assert abs(fields[-1].integral) < 3e-8
    assert fields[-1].integral == pytest.approx(
        planar_density_profile(fields[-1], 2)["cumulative_electrons"][-1], abs=1e-12
    )


@pytest.mark.parametrize(
    ("producer", "output", "format", "quantity", "unit", "factor"),
    [
        ("quantum-espresso", "pp-0", "xsf", "charge_density", "1/angstrom^3", Bohr ** -3),
        ("quantum-espresso", "pp-1", "cube", "electrostatic_potential", "eV", Rydberg),
        ("quantum-espresso", "pp-8", "cube", "electron_localization", "dimensionless", 1.0),
        ("quantum-espresso", "pp-9", "xsf", "charge_density_difference", "1/angstrom^3", Bohr ** -3),
        ("cp2k", "e-density-cube", "cube", "charge_density", "1/angstrom^3", Bohr ** -3),
        ("gpaw", "gpaw-ae-direct", "cube", "charge_density", "1/angstrom^3", 1.0),
        ("gpaw", "gpaw-ae-bader", "cube", "charge_density", "1/angstrom^3", Bohr ** -3),
    ],
)
def test_explicit_producer_normalization(producer, output, format, quantity, unit, factor):
    data = np.arange(24.0).reshape(2, 3, 4)
    native = VolumetricData("raw", data, np.eye(3) * 2, source_format=format, precision="float64")
    converted = identify_field_units(native, producer=producer, output=output)
    assert converted.quantity == quantity
    assert converted.units == unit
    assert native.units == "file_native"
    assert converted.metadata["source_dataset_id"] == native.dataset_id
    assert converted.dataset_id != native.dataset_id
    np.testing.assert_allclose(converted.values, data * factor)
    np.testing.assert_array_equal(converted.cell, native.cell)


def test_custom_calibration_and_reference_compatibility():
    native = VolumetricData("raw", np.ones((3, 3, 3)), np.eye(3), source_format="cube")
    hartree = identify_field_units(native, producer="manual", software="GPAW",
                                 quantity="electrostatic_potential", source_unit="Ha")
    assert hartree.mean == pytest.approx(Hartree)
    assert hartree.metadata["dft_software"] == "GPAW"
    with pytest.raises(ValueError, match="physical quantity"):
        identify_field_units(native, producer="manual", software="GPAW",
                             quantity="electrostatic_potential", source_unit="1/bohr^3")
    def raw():
        return VolumetricData("reference", native.values, native.cell, source_format="cube")

    pseudo = identify_field_units(raw(), producer="quantum-espresso", output="pp-0")
    all_electron = identify_field_units(raw(), producer="quantum-espresso", output="pp-21")
    valence = identify_field_units(raw(), producer="quantum-espresso", output="pp-17")
    with pytest.raises(ValueError, match="definitions"):
        charge_density_difference([pseudo, all_electron, valence])
    cp2k = identify_field_units(raw(), producer="cp2k", output="e-density-cube")
    with pytest.raises(ValueError, match="different DFT codes"):
        charge_density_difference([pseudo, all_electron, cp2k])


def _section_coordinates(section, dataset):
    metadata = section.metadata
    u0, u1, v0, v1 = metadata["bounds_uv_angstrom"]
    u = np.asarray(metadata["basis_u"])
    v = np.asarray(metadata["basis_v"])
    midpoint = np.asarray(metadata["centroid_angstrom"])
    return (
        midpoint - dataset.origin
        + np.linspace(u0, u1, section.width)[None, :, None] * u
        + np.linspace(v0, v1, section.height)[:, None, None] * v
    ) @ np.linalg.inv(dataset.cell)


def test_periodic_fill_does_not_clip_oblique_plane_and_pan_wraps():
    n = 8
    indices = np.indices((n, n, n))
    dataset = VolumetricData("Periodic", (indices[0] + 2 * indices[1]).astype(float),
                             np.eye(3) * 4, origin=[7, -9, 11], precision="float64")
    clipped = generate_volumetric_plane(dataset, [1, 1, 1], 2, repetitions=[2, 1, 1], resolution=48)
    filled = generate_volumetric_plane(dataset, [1, 1, 1], 2, repetitions=[2, 1, 1], resolution=48,
                                      extent="periodic", window_scale=2)
    assert len(clipped.polygon_uv) != 4
    np.testing.assert_array_equal(filled.polygon_uv, [[0, 0], [1, 0], [1, 1], [0, 1]])
    np.testing.assert_allclose(getattr(filled, "offset_angstrom"), clipped.offset_angstrom)
    # At a Cartesian (001) plane, translating one lattice period in u
    # yields the same sampled density, independently of the original origin.
    options = dict(extent="periodic", resolution=33)
    first = generate_volumetric_plane(dataset, [0, 0, 1], 1, window_bounds=[-1, 3, 0, 4], **options)
    next_cell = generate_volumetric_plane(dataset, [0, 0, 1], 1, window_bounds=[3, 7, 0, 4], **options)
    np.testing.assert_allclose(first.values, next_cell.values, atol=1e-12)
    fractional = _section_coordinates(first, dataset)
    np.testing.assert_allclose(fractional[0, :, 0], np.linspace(-0.25, 0.75, 33))
    with pytest.raises(ValueError, match="ordered"):
        generate_volumetric_plane(dataset, [0, 0, 1], 1, window_bounds=[0, 0, 0, 4], **options)


def test_periodic_fill_keeps_finite_skew_cell_boundaries():
    cell = np.array([[3., 0, 0], [1, 4, 0], [.5, 1, 6]])
    dataset = VolumetricData("Slab", np.ones((4, 5, 6)), cell, pbc=[True, True, False])
    plane = generate_volumetric_plane(dataset, [1, 1, 1], 2, extent="periodic", window_scale=3, resolution=64)
    fractional = plane.polygon_vertices @ np.linalg.inv(cell)
    assert np.all(fractional[:, 2] >= -1e-12)
    assert np.all(fractional[:, 2] <= 1 + 1e-12)
    assert np.any((fractional[:, :2] < 0) | (fractional[:, :2] > 1))
    np.testing.assert_allclose(plane.minimum, plane.maximum)
    assert np.any(plane.polygon_uv[:, 0] > 0) and np.any(plane.polygon_uv[:, 0] < 1)


def test_finite_cube_profile_uses_actual_nodes_and_matches_integrated_voxels():
    values = np.broadcast_to([1., 2., 3., 4.], (3, 3, 4)).copy()
    dataset = VolumetricData("Finite cube", values, np.diag([3., 3., 4.]),
                             pbc=[False] * 3, origin=[2, 3, 4], source_format="cube",
                             quantity="charge_density", units="1/angstrom^3")
    profile = planar_density_profile(dataset, 2)
    assert profile["quadrature"] == "left-voxel"
    np.testing.assert_allclose(profile["distance_angstrom"], [0, 1, 2, 3, 4])
    np.testing.assert_allclose(profile["mean_e_per_angstrom3"], [1, 2, 3, 4, 4])
    np.testing.assert_allclose(profile["cumulative_electrons"], [0, 9, 27, 54, 90])
    assert profile["cumulative_electrons"][-1] == pytest.approx(dataset.integral)
    slice_at_second_node = generate_volumetric_plane(dataset, [0, 0, 1], 1)
    np.testing.assert_allclose(slice_at_second_node.values, 2)


def test_one_calibration_source_cannot_supply_multiple_reference_fields():
    raw = VolumetricData("raw", np.ones((2, 2, 2)), np.eye(3), source_format="cube")
    copies = [identify_field_units(raw, producer="quantum-espresso", output="pp-0") for _ in range(3)]
    assert len({copy.dataset_id for copy in copies}) == 3
    with pytest.raises(ValueError, match="three distinct"):
        charge_density_difference(copies)


def test_result_only_claims_a_density_definition_shared_by_all_inputs():
    def raw():
        return VolumetricData("raw", np.ones((2, 2, 2)), np.eye(3), source_format="cube")

    total = identify_field_units(raw(), producer="gpaw", output="gpaw-ae-direct")
    unknown = [
        identify_field_units(raw(), producer="manual", software="GPAW",
                             quantity="charge_density", source_unit="1/angstrom^3")
        for _ in range(2)
    ]
    difference = charge_density_difference([total, *unknown])
    assert difference.metadata["dft_code"] == "gpaw"
    assert "density_definition" not in difference.metadata


def test_cube_rejects_nonstandard_signed_axis_counts_before_ase(tmp_path):
    fixture = tmp_path / "signed.cube"
    fixture.write_text("title\ncomment\n0 0 0 0\n-2 1 0 0\n2 0 1 0\n2 0 0 1\n")
    with pytest.raises(ValueError, match="ASE-compatible Bohr"):
        read_volumetric_file(fixture)


@pytest.mark.parametrize("count, components", [(2, ["spin_up", "spin_down"]), (4, ["total", "B1", "B2", "B3"])])
def test_renamed_locpot_retains_channels_and_definition(tmp_path, count, components):
    path = tmp_path / "renamed.dat"
    header = "test\n1\n3 0 0\n0 3 0\n0 0 3\nH\n1\nDirect\n0 0 0\n"
    path.write_text(header + "".join("\n2 2 2\n" + " ".join([str(i)] * 8) + "\n" for i in range(count)))

    def load(definition):
        grids = read_volumetric_file(path, "locpot")
        return prepare_import(grids, {"name": "slab", "potential": definition}, path.name)

    fields = load("LVHAR")
    assert [d.component for d in fields] == components
    for i, grid in enumerate(fields):
        assert grid.units == "eV"
        assert grid.name.startswith("slab · ")
        np.testing.assert_allclose(grid.values, i)
    with pytest.raises(ValueError, match="potential definition"):
        combine_volumetric_datasets([fields[0], load("LVTOT")[0]], [1, -1])
