"""Independent checks of small faces, periodic closure and mesh axis order."""
import numpy as np
import pytest
from ase import Atoms
from ase.build import bulk

from v_ase.crystallinity import _voronoi, local_crystallinity
from v_ase.volumetric import VolumetricData, generate_isosurface


@pytest.mark.parametrize("symbol,kind,length,count", [
    ("Si", "diamond", 5.43, 1288),
    ("NaCl", "rocksalt", 5.64, 1022),
    ("MgO", "rocksalt", 4.22, 1018),
])
def test_small_voronoi_faces_survive_translation_and_reindexing(symbol, kind, length, count):
    # Directed positive-area ridges from a separate 27-cell tessellation.
    a = bulk(symbol, kind, a=length, cubic=True) * (2, 2, 2)
    a.rattle(.043, seed=842)
    i, j, v, area, _ = _voronoi(a, True)
    assert len(i) == count
    assert 0 < area.min() < 2e-5
    assert np.dot(np.linalg.norm(v, axis=1), area) / 6 == pytest.approx(a.get_volume())
    indices = np.lexsort((area, j, i))
    reverse = np.lexsort((area, i, j))
    np.testing.assert_array_equal(i[indices], j[reverse])
    np.testing.assert_allclose(v[indices], -v[reverse], atol=1e-10)
    np.testing.assert_allclose(area[indices], area[reverse], atol=1e-10)
    b = a[::-1]
    b.translate([.34, -1.11, 2.5])
    b.wrap()
    for kind in ("voronoi", "area"):
        left = local_crystallinity(a, method="coherence", neighbors=kind)
        right = local_crystallinity(b, method="coherence", neighbors=kind)
        np.testing.assert_array_equal(left["counts"], right["counts"][::-1])
        np.testing.assert_allclose(left["values"], right["values"][::-1], atol=1e-9)


def test_one_site_sheared_basis_keeps_all_six_periodic_faces():
    # Equivalent to an orthogonal 2 x 3 x 5 lattice by an integer basis change.
    a = Atoms("Ar", cell=[[2, 0, 0], [12, 3, 0], [4, -6, 5]], pbc=True)
    i, j, v, area, _ = _voronoi(a, True)
    np.testing.assert_array_equal(i, [0] * 6)
    np.testing.assert_array_equal(j, i)
    np.testing.assert_allclose(np.sort(area), [6, 6, 10, 10, 15, 15])
    np.testing.assert_allclose(np.sort(np.linalg.norm(v, axis=1)), [2, 2, 3, 3, 5, 5])


@pytest.mark.parametrize("axis,area", [(0, 1.04352501013), (1, 1.04394961201), (2, 1.04394961201)])
def test_nonplanar_quad_uses_x_fastest_vtk_diagonal(axis, area):
    # vtkMarchingCubes with x-fastest point data. Different diagonals of
    # this warped quad have identical vertices but measurably different area.
    field = -np.ones((2, 2, 2))
    field[tuple(1 if i == axis else slice(None) for i in range(3))] = [[1, 3], [4, 8]]
    d = VolumetricData("quad", field, np.eye(3), pbc=False, endpoint_inclusive=True)
    mesh = generate_isosurface(d, 0, smoothing_iterations=0)
    x, y, z = mesh.vertices[mesh.faces].astype(float).transpose(1, 0, 2)
    normals = np.cross(y - x, z - x)
    assert np.linalg.norm(normals, axis=1).sum() / 2 == pytest.approx(area, abs=1e-7)
    assert np.all(normals[:, axis] > 0)
