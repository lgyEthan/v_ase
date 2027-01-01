"""Small deterministic examples. The reference uses complex harmonics directly."""

import json
from pathlib import Path

import numpy as np
import pytest
from ase import Atoms
from ase.build import bulk
from ase.io import read

from v_ase.crystallinity import (
    describe_frame,
    inspect_shells,
    local_crystallinity as order,
)


def copper():
    return bulk("Cu", "fcc", a=3.61, cubic=True) * (3, 3, 3)


def perturbed():
    a = copper()
    a.rattle(0.11, seed=671)
    return a


def reference(a, l, k=7):
    # Independent minimum-image matrix for a cell with distinct first-shell sites.
    from scipy import special

    v = a.get_all_distances(mic=True, vector=True)
    r = np.linalg.norm(v, axis=-1)
    idx = np.argsort(r, axis=1)[:, 1 : k + 1]
    rows = np.arange(len(a))[:, None]
    x, y, z = v[rows, idx].transpose(2, 0, 1)
    az = np.arctan2(y, x)
    polar = np.arccos(np.clip(z / r[rows, idx], -1, 1))
    m = np.arange(-l, l + 1)
    if hasattr(special, "sph_harm_y"):
        ylm = special.sph_harm_y(l, m, polar[:, :, None], az[:, :, None])
    else:
        ylm = special.sph_harm(m, l, az[:, :, None], polar[:, :, None])
    q = ylm.mean(axis=1) * np.sqrt(4 * np.pi / (2 * l + 1))
    avg = (q + q[idx].sum(1)) / (k + 1)
    norm = np.linalg.norm(q, axis=-1)
    unit = q / norm[:, None]
    coherence = (unit[:, None, :].conj() * unit[idx]).sum(2).real.mean(1)
    return dict(
        steinhardt=norm, averaged=np.linalg.norm(avg, axis=1), coherence=coherence
    )


@pytest.mark.parametrize("degree", [2, 4, 5, 6, 8, 12])
@pytest.mark.parametrize("skew", [False, True])
def test_complex_harmonics(degree, skew):
    a = perturbed()
    if skew:
        a.set_cell(
            [[10.8, 0.0, 0.0], [1.3, 10.8, 0.0], [0.2, -0.4, 10.8]], scale_atoms=True
        )
        a.positions[0] += 3 * a.cell[1]
    for method, expected in reference(a, degree).items():
        got = order(a, method=method, degree=degree, k=7)
        assert not np.any(got["tied"])
        np.testing.assert_allclose(got["values"], expected, atol=2e-11)


def test_boundaries_and_images():
    for a in (copper(), bulk("Cu", "fcc", a=3.61)):
        result = order(a, k=7)
        assert np.all(result["tied"]) and np.all(result["counts"] == 12)
        np.testing.assert_allclose(result["values"], np.sqrt(169 / 512), atol=1e-12)
        np.testing.assert_allclose(
            order(a, k=12)["values"], result["values"], atol=1e-12
        )
        assert not order(a, k=12)["tied"].any()
        np.testing.assert_allclose(
            order(a, method="coherence")["values"], 1, atol=1e-12
        )
        assert np.argmax(inspect_shells(a)["gaps"]) == 11
        np.testing.assert_allclose(
            order(a, neighbors="cutoff", cutoff=3.0)["values"], result["values"]
        )
    assert not order(
        Atoms("Cu", positions=[[0, 0, 0]], cell=[3, 3, 3], pbc=True),
        neighbors="cutoff",
        cutoff=3.0,
    )["counts"].any()


def test_rigid_transform_wrapping_and_permutation():
    a = perturbed()
    p = np.random.default_rng(33).permutation(len(a))
    expected = order(a)["values"][p]
    b = a[p]
    b.rotate(27, [0.3, 0.25, 0.15], rotate_cell=True)
    b.translate([1.0, 30.0, -80.0])
    b.wrap()
    np.testing.assert_allclose(order(b)["values"], expected, atol=1e-11)


def test_empty_sites_and_invalid_data():
    a = copper()
    row = describe_frame(a, 0, dict(neighbors="cutoff", cutoff=0.1))
    assert row["mean"] is None and row["valid"] == 0
    json.dumps(row, allow_nan=False)
    assert np.isnan(order(a, method="coherence", degree=3)["values"]).all()
    for kw in [
        dict(degree=True),
        dict(k=0),
        dict(k=1.5),
        dict(degree=20),
        dict(neighbors="unknown"),
        dict(cutoff=np.nan),
        dict(method="unknown"),
    ]:
        with pytest.raises(ValueError):
            order(a, **kw)
    a.pbc[2] = False
    with pytest.raises(ValueError, match="periodic"):
        order(a)
    a.pbc = True
    a.positions[3] = a.positions[1]
    with pytest.raises(ValueError, match="Overlapping"):
        order(a)


def test_optional_voronoi():
    pytest.importorskip("freud")
    for nb in ("area", "voronoi"):
        np.testing.assert_allclose(
            order(copper(), neighbors=nb)["values"], np.sqrt(169 / 512), atol=3e-6
        )


def test_optional_ptm():
    pytest.importorskip("mdapy")
    got = order(copper(), method="ptm")
    assert np.all(got["templates"] == 1)
    assert np.max(got["values"]) < 1e-5


def test_session_read_only_and_stale_rejection():
    from v_ase.session import EditorSession
    from v_ase.server import _crystallinity_frames

    a, b = copper(), perturbed()
    ses = EditorSession("local-test", a.copy(), a.copy(), trajectory_frames=[a, b])
    initial = ses.scientific_content_identity()
    result = _crystallinity_frames(ses, dict(frames=[1, 0], detail=False))
    assert result["revision"] == initial and ses.current_frame == 0
    assert [f["frame"] for f in result["frames"]] == [1, 0]
    assert result["frames"][0]["mean"] == pytest.approx(order(b)["values"].mean())
    assert "values" not in result["frames"][0]
    maps = _crystallinity_frames(ses, dict(frames=[1, 0], detail=True, revision=initial))
    for frame, source, summary in zip(maps["frames"], [b, a], result["frames"]):
        np.testing.assert_allclose(frame["values"], order(source)["values"])
        assert all(frame[key] == value for key, value in summary.items())
    with pytest.raises(ValueError, match="changed"):
        _crystallinity_frames(ses, dict(frames=[0], revision="stale"))
    for req in (
        dict(frames=[0] * 17),
        dict(frames=[1] * 33, detail=False),
        dict(frames=[False]),
        dict(frames=[-1]),
        dict(frames=[0], options=dict(unknown=3)),
    ):
        with pytest.raises((ValueError, IndexError)):
            _crystallinity_frames(ses, req)
    np.testing.assert_array_equal(ses.working_atoms.positions, a.positions)
