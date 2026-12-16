from pathlib import Path

import numpy as np
from ase.io import read

from v_ase.crystallinity import describe_frame


def test_cu_emt_tutorial():
    base = Path(__file__).resolve().parents[1] / "v_ase"
    frames = read(base / "data/tutorial/Cu_EMT_interface.traj", ":")
    assert len(frames) == 41
    for f, a in enumerate(frames):
        assert len(a) == 1024 and np.all(a.numbers == 29) and a.pbc.all()
        assert a.info["time_ps"] == f and a.info["target_K"] == 1400
    stats = [describe_frame(a, i, {}, detail=False) for i, a in enumerate(frames)]
    assert all(r["valid"] == 1024 for r in stats)
    np.testing.assert_allclose(
        [stats[i]["mean"] for i in (0, 10, 32, 40)],
        [0.427961187, 0.276198708, 0.226454543, 0.227240290],
        atol=1e-7,
    )
    assert stats[0]["ties"] == 480
    assert stats[32]["q75"] < stats[0]["q25"]
