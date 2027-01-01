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
        [0.398127095, 0.211444985, 0.151400265, 0.152130766],
        atol=1e-7,
    )
    table = np.genfromtxt(base.parent / "docs/assets/local-order/interface.csv",
                          delimiter=",", names=True)
    for key in table.dtype.names:
        np.testing.assert_allclose(table[key], [r[key] for r in stats], rtol=1e-10)
    assert stats[0]["ties"] == 0
    legacy = describe_frame(frames[0], 0, {"k": 7}, detail=False)
    assert legacy["ties"] == 480
    np.testing.assert_allclose(legacy["mean"], 0.427961187, atol=1e-7)
    assert stats[32]["q75"] < stats[0]["q25"]
