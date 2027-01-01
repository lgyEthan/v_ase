"""Cross-check physical invariants at trajectory and scalar-grid boundaries."""
import numpy as np
import pytest
from ase import Atoms

from v_ase.msd import compute_msd
from v_ase.trajectory_tools import displacement_correspondence, interpolated_segments
from v_ase.volumetric import VolumetricData, generate_isosurface


@pytest.mark.parametrize("key", ["atom_id", "atom_ids", "particle_id", "lammps_id", "id", "ids"])
def test_interpolation_uses_periodic_rows_and_preserves_exact_ids(key):
    a = Atoms("MgO", positions=[[0, 0, 0], [1, 1, 0]],
              cell=[[3, 0, 0], [0, 4, 0], [15, -8, 5]], pbc=[True, True, False])
    a.set_array(key, np.array([2**60, 2**60 + 1], dtype=np.uint64))
    b = a.copy()
    b.positions[1] += [3.1, -.4, 2]
    end = b.positions.copy()
    mid = interpolated_segments([a, b], 0, 1, 3, mic=True)[0][0]
    np.testing.assert_allclose(mid.positions[1], [1.05, .8, 1], atol=1e-14, rtol=0)
    np.testing.assert_array_equal(b.positions, end)
    np.testing.assert_array_equal(mid.arrays[key], a.arrays[key])
    b.arrays[key] = a.arrays[key][::-1]
    with pytest.raises(ValueError, match="particle IDs"):
        interpolated_segments([a, b], 0, 1, 3)


def test_parallel_identity_namespaces_must_agree_on_mapping():
    a = Atoms("Ni3")
    a.set_array("lammps_id", np.array([55, 25, 12]))
    a.set_array("atom_ids", np.array(["u", "v", "w"]))
    b = a[[1, 2, 0]]
    assert displacement_correspondence(b, a)[1] == [1, 2, 0]
    assert displacement_correspondence(b[:2], a)[1] == [1, 2]
    for wrong in [["u", "v", "w"], ["u", "u", "w"]]:
        b.arrays["atom_ids"][:] = wrong
        with pytest.raises(ValueError, match="particle IDs"):
            compute_msd([a, b])


@pytest.mark.parametrize("origins", ["all", "first"])
@pytest.mark.parametrize("n", [95, 96, 97])
def test_large_image_offset_preserves_small_steps_and_affine_drift(origins, n):
    frames = []
    for k in range(n):
        a = Atoms("LiF", positions=[[.7 + k * .001, .1, .1], [.5, .2, .3]],
                  cell=[2, 4 + .001 * k, 6], pbc=True)
        a.info["lammps_dump"] = True
        a.set_array("lammps_id", np.array([32, 18]))
        for key, value in zip(["ix", "iy", "iz"], [2**52, 2, 0]):
            a.set_array(key, np.array([value, 0], dtype=np.uint64))
        frames.append(a[::-1] if k % 2 else a)
    result = compute_msd(frames, origins=origins, selection_frame=1)
    expect = np.arange(n)[:, None] ** 2 * np.array([1e-6, 4e-6, 0]) / 2
    np.testing.assert_allclose(result["components"], expect, rtol=0, atol=1e-12)


def test_incomplete_or_nonintegral_images_are_not_a_wrapped_path():
    a = Atoms("Cu2", cell=[3, 3, 3], pbc=True)
    a.info["lammps_dump"] = True
    a.set_array("ix", np.zeros(2))
    with pytest.raises(ValueError, match="Incomplete"):
        compute_msd([a, a])
    a.set_array("iy", np.zeros(2))
    a.set_array("iz", np.array([0, .25]))
    with pytest.raises(ValueError, match="Invalid"):
        compute_msd([a, a])
    a.info["lammps_unwrapped"] = True
    assert compute_msd([a, a])["coordinate_source"] == "unwrapped"


@pytest.mark.parametrize("hand", [-1, 1])
@pytest.mark.parametrize("scale", [1., 1e-60, 1e-19, 1e50])
def test_scalar_rescaling_and_lattice_reflection_preserve_cartesian_normals(hand, scale):
    x, y, z = np.mgrid[0:1:17j, 0:1:13j, 0:1:15j]
    dataset = VolumetricData("ramp", (x + .1 * y + .2 * z) * scale,
                             cell=np.diag([2, 3 * hand, 4]), pbc=[False] * 3,
                             precision="float64", endpoint_inclusive=True)
    m = generate_isosurface(dataset, .573 * scale, smoothing_iterations=0)
    gradient = np.array([.5, .1 * hand / 3, .05])
    np.testing.assert_allclose(m.vertices @ gradient, .573, rtol=0, atol=2e-7)
    a, b, c = m.vertices[m.faces].transpose(1, 0, 2)
    assert np.all(np.cross(b - a, c - a) @ gradient > 0)
