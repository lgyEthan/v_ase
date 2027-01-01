"""Physical invariants and integration checks for the trajectory MSD inspector."""

import asyncio
import json
import uuid
from itertools import product

import numpy as np
import pytest
from ase import Atoms
from fastapi import HTTPException

from v_ase.io import set_atom_labels
from v_ase.msd import AXES, compute_msd, fit_msd
from v_ase.server import msd_analysis
from v_ase.session import EditorSession, sessions


def line(x):
    return [Atoms("Li", positions=[[a, 0.0, 0.0]]) for a in x]


@pytest.mark.parametrize("edit", [False, True])
def test_lammps_counter_precision_and_missing_elapsed(tmp_path, edit):
    from v_ase.trajectory_analysis import LammpsFrames

    def load(steps, times=(None,) * 4):
        path = tmp_path / f"clock-{steps[-1]}.dump"
        records = []
        for i, (step, time) in enumerate(zip(steps, times)):
            stamp = "" if time is None else f"ITEM: TIME\n{time}\n"
            records.append(f"{stamp}ITEM: TIMESTEP\n{step}\nITEM: NUMBER OF ATOMS\n1\n"
                           "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
                           f"ITEM: ATOMS id type xu yu zu\n1 1 {i} 0 0\n")
        path.write_text("".join(records))
        return LammpsFrames(path, units="real", edit=edit)

    frames = load([2**53 + i for i in range(4)])
    result = compute_msd(frames, frame_interval_fs=5)
    np.testing.assert_allclose(result["components"][:, 0], [0, 1, 4, 9])
    for offsets in ([0, 2, 5, 6], [0, 10**7, 2*10**7+1, 3*10**7]):
        with pytest.raises(ValueError, match="uniformly"):
            compute_msd(load([2**53 + i for i in offsets]), frame_interval_fs=5)
    frames = load([0, 5, 10, 15], [10, 15, None, 25])
    assert "time_fs" not in frames[2].info and "lammps_time" not in frames[2].info
    with pytest.raises(ValueError, match="Incomplete"):
        compute_msd(frames, frame_interval_fs=5)


def test_origin_averaging_is_not_binning():
    frames = line([0, 1, 3, 6])
    all_lags = fit_msd(compute_msd(frames))
    first = fit_msd(compute_msd(frames, origins="first"))
    assert all_lags["msd"] == pytest.approx([0, 14 / 3, 17, 36])
    assert all_lags["n_origins"] == [4, 3, 2, 1]
    assert first["msd"] == [0, 1, 9, 36]
    assert first["rmsd"] == [0, 1, 3, 6]
    assert first["n_origins"] == [1] * 4
    assert first["fit"] is None


@pytest.mark.parametrize("axes", AXES)
def test_dimensional_einstein_slope_units_and_free_intercept(axes):
    # Averaging over the complete ensemble of independent signs gives
    # exactly <(x(t+k)-x(t))²> = k*sigma² for every starting point.
    signs = np.array(list(product([-1.0, 1.0], repeat=6)))
    walk = np.column_stack((np.zeros(len(signs)), np.cumsum(signs, axis=1)))
    frames = [
        Atoms("Li64", positions=w[:, None] * [1, 2, 3], info={"time_ps": 10 + 0.25 * k})
        for k, w in enumerate(walk.T)
    ]
    out = fit_msd(compute_msd(frames), axes=axes, fit_start=2, fit_end=5)
    f = out["fit"]
    variance = sum(("xyz".index(a) + 1) ** 2 for a in axes)
    diffusivity = 4 * variance / (2 * len(axes))
    np.testing.assert_allclose(out["msd"], variance * np.arange(7))
    assert f["points"] == 4 and f["dimensions"] == len(axes)
    assert f["r_squared"] == pytest.approx(1) and f["log_slope"] == pytest.approx(1)
    assert f["d_A2_ps"] == pytest.approx(diffusivity)
    assert f["d_cm2_s"] == pytest.approx(diffusivity * 1e-4)
    assert f["d_m2_s"] == pytest.approx(diffusivity * 1e-8)


def test_nonzero_intercept_and_window_includes_endpoints():
    frames = line(np.sqrt([0, 7, 9, 11, 13, 122]))
    f = fit_msd(
        compute_msd(frames, origins="first", frame_interval_fs=20), axes="x", fit_start=2, fit_end=5
    )["fit"]
    assert f["slope"] == pytest.approx(100)
    assert f["intercept"] == pytest.approx(5)
    assert f["d_cm2_s"] == pytest.approx(0.005)


def test_id_mapping_subset_and_labels_use_selection_frame():
    frames = []
    for k in range(4):
        a = Atoms("Li2O", positions=[[k, 0, 0], [7, 0, 0], [0, 0, 0]])
        a.set_array("atom_id", np.array([123, 178, 1]))
        set_atom_labels(a, ["Li-A" if k == 1 else "Li", "Li-B", "O"])
        frames.append(a[[2, 1, 0]] if k % 2 else a)
    label = compute_msd(frames, selection_frame=1, label="Li-A")
    assert label["indices"] == [2] and label["mapping"] == "particle-id:atom_id"
    for s, expected in [
        (label, 9),
        (compute_msd(frames, indices=[0]), 9),
        (compute_msd(frames, element="Li"), 4.5),
        (compute_msd(frames), 3),
    ]:
        assert s["components"][-1, 0] == pytest.approx(expected)
    for ids in ([123, 123, 1], [123, 179, 1], None):
        frames[2].set_array("atom_id", None if ids is None else np.asarray(ids))
        with pytest.raises(ValueError):
            compute_msd(frames)


def test_crossings_use_adjacent_signed_steps_before_projection():
    raw = line(9 + np.arange(8) * 3)
    for a in raw:
        a.set_cell([10, 0, 0])
        a.set_pbc([True, False, False])
    frames = [a.copy() for a in raw]
    for a in frames:
        a.wrap()
    truth = (np.arange(8) * 3) ** 2
    np.testing.assert_allclose(compute_msd(frames)["components"][:, 0], truth, atol=1e-12)
    np.testing.assert_allclose(compute_msd(raw, mic=False)["components"][:, 0], truth)
    assert compute_msd(frames, mic=False)["components"][-1, 0] == pytest.approx(81)
    assert fit_msd(compute_msd(line([0, 2, 0, -2, 0])))["msd"][-1] == 0


@pytest.mark.parametrize("pbc", [(True, True, False), (True, True, True), (False, True, False)])
def test_oblique_cell_against_integer_enumeration(pbc):
    rng = np.random.default_rng(21)
    lattice = np.array([[5.0, 0.0, 0.0], [3.7, 3.1, 0.0], [4.4, 2.1, 8.1]])
    shifts = np.asarray(list(product(*(range(-6, 7) if b else [0] for b in pbc)))) @ lattice
    pos = rng.uniform(-1.1, 1.1, size=(12, 4, 3)) @ lattice
    steps = []
    for delta in np.diff(pos, axis=0):
        candidates = delta[:, None, :] + shifts
        best = np.argmin(np.sum(candidates**2, axis=2), axis=1)
        steps.append(candidates[np.arange(4), best])
    expected = np.mean(np.cumsum(steps, axis=0) ** 2, axis=1)
    frames = [Atoms("Li4", positions=x, cell=lattice, pbc=pbc) for x in pos]
    np.testing.assert_allclose(compute_msd(frames, origins="first")["components"][1:], expected, atol=1e-10)


def test_ambiguous_or_changing_cells_are_not_silently_interpreted():
    a, b = line([1, 6])
    for atom in (a, b):
        atom.set_cell([10, 10, 10])
        atom.set_pbc(True)
    with pytest.raises(ValueError, match="Ambiguous"):
        compute_msd([a, b])
    b.positions[0, 0] = 5.8
    assert any("boundary" in x for x in compute_msd([a, b])["warnings"])
    b.cell[0, 0] = 11
    with pytest.raises(ValueError, match="NPT"):
        compute_msd([a, b])
    assert any("Cell changes" in x for x in compute_msd([a, b], mic=False)["warnings"])
    b.pbc = False
    with pytest.raises(ValueError, match="axes"):
        compute_msd([a, b])
    b.pbc = True
    a.cell[1] = a.cell[0]
    with pytest.raises(ValueError, match="independent"):
        compute_msd([a, b])


def test_raw_displacement_includes_common_translation_and_can_fall():
    frames = [Atoms("LiO", positions=[[x, 0, 0], [x, 1, 0]]) for x in (0, 1, 2, 1, 0)]
    result = fit_msd(compute_msd(frames, indices=[0]))
    assert result["n_origins"] == [5, 4, 3, 2, 1]
    np.testing.assert_allclose(result["msd"], [0, 1, 8 / 3, 1, 0])
    assert result["fit"] is None


def test_fft_matches_every_brute_force_lag_and_repeated_positions():
    rng = np.random.default_rng(240)
    pos = 1e6 + np.cumsum(rng.normal(size=(211, 11, 3)), axis=0)
    pos[:, :, 1] = 0
    pos[:, :, 2] = np.arange(len(pos))[:, None] % 2
    frames = [Atoms("Li11", positions=x) for x in pos]
    truth = np.asarray(
        [np.mean((pos[k:] - pos[: len(pos) - k]) ** 2, axis=(0, 1)) for k in range(len(pos))]
    )
    measured = compute_msd(frames)["components"]
    np.testing.assert_allclose(measured, truth, atol=2e-10, rtol=1e-11)
    assert np.all(measured[::2, 2] == 0) and np.all(measured[:, 1] == 0)


@pytest.mark.parametrize("indices", [[], [-1], [True], [0, 0], [0.2], [1]])
def test_invalid_indices(indices):
    with pytest.raises(ValueError):
        compute_msd(line([0, 1]), indices=indices)


@pytest.mark.parametrize(
    "options",
    [
        dict(axes="yx"),
        dict(fit_start=0, fit_end=3),
        dict(fit_start=1, fit_end=2),
        dict(fit_start=4, fit_end=2),
        dict(fit_start=1, fit_end=5),
        dict(fit_start=2),
        dict(axes="u"),
        dict(fit_start=2, fit_end=1),
    ],
)
def test_bad_windows(options):
    with pytest.raises(ValueError):
        fit_msd(compute_msd(line(range(4))), **options)


def test_timestamps_not_playback_rate_or_step_counter():
    frames = line(range(4))
    for i, a in enumerate(frames):
        a.info.update(step=i * 10, time=0.25 * i)
    s = compute_msd(frames)
    f = fit_msd(s, fit_start=1, fit_end=4)["fit"]
    assert f["d_m2_s"] is None and f["slope_unit"] == "Å²/frame"
    assert compute_msd(frames, frame_interval_fs=20)["frame_interval_fs"] == 20
    for i, a in enumerate(frames):
        a.info["time_ns"] = i * 2e-5
    assert compute_msd(frames)["frame_interval_fs"] == pytest.approx(20)
    with pytest.raises(ValueError, match="timestamps"):
        compute_msd(frames, frame_interval_fs=2)
    frames[2].info["time_ns"] = 4.1e-5
    with pytest.raises(ValueError, match="uniformly"):
        compute_msd(frames)
    del frames[2].info["time_ns"]
    with pytest.raises(ValueError, match="Incomplete"):
        compute_msd(frames)


def test_refuse_invalid_geometry_and_non_md_images():
    frames = line([1, 2, 3])
    for dt in [0, -1, float("inf"), float("nan"), True]:
        with pytest.raises(ValueError):
            compute_msd(frames, frame_interval_fs=dt)
    frames[2].info["v_ase_interpolated"] = True
    with pytest.raises(ValueError, match="Interpolated"):
        compute_msd(frames)
    frames[2].info.clear()
    frames[0].info["v_ase_position_unit"] = "bohr"
    with pytest.raises(ValueError, match="Å"):
        compute_msd(frames)
    frames[0].info.clear()
    frames[1].numbers[0] = 8
    with pytest.raises(ValueError, match="elements"):
        compute_msd(frames)
    frames[1].numbers[0] = 3
    frames[1].positions[0] = np.nan
    with pytest.raises(ValueError, match="Nonfinite"):
        compute_msd(frames)


def test_ballistic_slope_and_nonpositive_fits():
    v = compute_msd(line(range(10)), frame_interval_fs=20)
    f = fit_msd(v, fit_start=2, fit_end=8)
    assert f["fit"]["log_slope"] == pytest.approx(2)
    assert "nonlinear_log_slope" in f["flags"]
    for x in ([0, 4, 3, 2], [0, 0, 0, 0]):
        f = fit_msd(compute_msd(line(x), origins="first", frame_interval_fs=10), fit_start=2, fit_end=4)
        assert f["fit"]["slope"] <= 0 and f["fit"]["d_A2_ps"] is None
        json.dumps(f, allow_nan=False)


def test_server_caches_only_geometry_keeps_playhead_and_rejects_stale_results(monkeypatch):
    frames = line([0, 1, 2, 3, 4])
    sid = str(uuid.uuid4())
    session = EditorSession(
        sid,
        frames[2].copy(),
        frames[2].copy(),
        trajectory_frames=frames,
        current_frame=2,
        config={"viz_only": True},
    )
    monkeypatch.setitem(sessions, sid, session)

    def post(**params):
        return asyncio.run(msd_analysis(sid, params))

    before = session.scientific_content_identity()
    out = post(label="Li-A", frame_labels=["Li-A"], selection_frame=2, revision=before)
    entry = session._msd_cache
    second = post(
        label="Li-A",
        frame_labels=["Li-A"],
        selection_frame=2,
        revision=before,
        axes="z",
        fit_start=2,
        fit_end=5,
    )
    assert session._msd_cache is entry
    assert out["msd"][-1] == 16 and second["msd"][-1] == 0
    assert session.current_frame == 2 and before == session.scientific_content_identity()
    session.working_atoms.positions[0, 0] = 2.5
    with pytest.raises(HTTPException) as old:
        post(revision=before)
    assert old.value.status_code == 400
    assert post()["msd"][1] != out["msd"][1]
    for params in [dict(indices=[]), dict(fake=True), dict(mic=1), dict(frame_labels="Li")]:
        with pytest.raises(HTTPException):
            post(**params)
    session.config["interpolated_frames"] = [1]
    with pytest.raises(HTTPException):
        post()
