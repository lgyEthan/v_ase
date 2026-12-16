"""The example should rise naturally in either time-origin mode."""
from pathlib import Path

from ase.io import read
import numpy as np
import pytest

import v_ase
from v_ase.msd import compute_msd, fit_msd


def test_molten_salt_trajectory_and_fit():
    sample = Path(v_ase.__file__).parent / "data/tutorial/molten-NaCl.traj"
    docs = Path(__file__).parents[1] / "docs/assets/examples" / sample.name
    assert sample.read_bytes() == docs.read_bytes()
    frames = read(sample, index=":")
    assert len(frames) == 41
    lengths = frames[0].cell.lengths()
    for element in ("Na", "Cl"):
        coords = np.array([f.positions[f.symbols == element] for f in frames])
        delta = np.diff(coords, axis=0)
        path = np.concatenate([coords[:1], coords[:1] + np.cumsum(delta - lengths*np.rint(delta/lengths), axis=0)])
        for origins in ("all", "first"):
            data = compute_msd(frames, label=element, origins=origins, mic=True)
            assert data["frame_interval_fs"] == 500 and data["atom_count"] == 256
            assert not data["near_boundary"]
            series = fit_msd(data)
            assert series["fit"] is None
            ref = []
            for k in range(len(frames)):
                count = 1 if origins == "first" else len(frames) - k
                ref.append(np.mean(((path[k:k+count] - path[:count])**2).sum(axis=2)))
            np.testing.assert_allclose(series["msd"], ref, rtol=0, atol=1e-10)
            assert np.all(np.diff(ref) > 0)
            if element == "Cl" and origins == "all":
                fit = fit_msd(data, fit_start=3, fit_end=21)["fit"]
                assert ref[-1] == pytest.approx(97.05171562)
                assert fit["d_cm2_s"] == pytest.approx(7.709862355e-5, rel=1e-8)
