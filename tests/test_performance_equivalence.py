"""Numerical and ownership checks for the bounded-memory analysis paths."""

import itertools
from types import SimpleNamespace

import numpy as np
import pytest
from ase import Atoms

from v_ase.analysis import _pair_histograms
from v_ase.atom_scalars import atom_property_snapshot
from v_ase.charge_density import frozen_geometry, planar_average
from v_ase.io import set_atom_labels
from v_ase.neighbors import find_mic
from v_ase.server import trajectory_layout_compatible, trajectory_position_array
from v_ase.session import EditorSession
from v_ase.volumetric import VolumetricData, _periodic_marching_grid, generate_isosurface


@pytest.mark.parametrize("pbc", [(1, 1, 1), (1, 0, 1), (0, 1, 0)])
def test_batch_minimum_images_match_individual_images_at_ties(pbc):
    cell = np.diag([8.0, -6.0, 4.0])
    # Several entries tie on two faces, and other entries need a nonzero shift.
    fractional = np.array(list(itertools.product([-1.5, -.5, 0, .49, .5, .87, 2.5], repeat=3)))
    vectors = fractional @ cell
    actual, lengths = find_mic(vectors, cell, pbc)
    expected = np.array([find_mic(v, cell, pbc)[0] for v in vectors])
    np.testing.assert_allclose(actual, expected, atol=1e-14, rtol=0)
    np.testing.assert_allclose(lengths, np.linalg.norm(expected, axis=1), atol=1e-14, rtol=0)


def test_sparse_rdf_uses_exact_bin_edges_and_includes_unrequested_pairs_in_total():
    labels = [f"long label {i}" for i in range(300)]
    edges = np.linspace(0, 4, 9)
    d = np.resize([0, .5, np.nextafter(.5, 0), np.nextafter(.5, 1), 3.5, 4], 131079)
    left = np.resize([99, 3, 12, 99, 4, 3], len(d))
    right = np.resize([3, 99, 11, 3, 299, 99], len(d))
    selected = {(labels[3], labels[99]), (labels[3], labels[3])}
    total, partial = _pair_histograms(np.array(labels), labels, selected, left, right, d, edges)
    mask = ((left == 3) & (right == 99)) | ((left == 99) & (right == 3))
    np.testing.assert_array_equal(total, np.histogram(d, edges)[0])
    np.testing.assert_array_equal(partial[labels[3], labels[99]], np.histogram(d[mask], edges)[0])
    assert not partial[labels[3], labels[3]].any()


@pytest.mark.parametrize("pbc", itertools.product([False, True], repeat=3))
def test_closing_faces_and_strided_isosurface_match_expanded_reference(pbc):
    data = np.random.default_rng(96).normal(size=(8, 11, 9)) + 1.e8
    cell = [[7, 0, 0], [2, 8, 0], [0, 1, 9]]
    field = VolumetricData("grid", data, cell, pbc=pbc, precision="float64")
    expanded = np.pad(data, [(0, int(flag)) for flag in pbc], mode="wrap")
    np.testing.assert_array_equal(_periodic_marching_grid(field)[0], expanded)
    # An explicitly closed grid spans (n-1)/n of each finite cell direction.
    scale = (np.array(expanded.shape) - 1) / np.array(data.shape)
    closed = VolumetricData("closed", expanded, np.array(cell) * scale[:, None],
                            pbc=pbc, precision="float64", endpoint_inclusive=True)
    coarse = generate_isosurface(field, 1.e8, step_size=3, smoothing_iterations=0)
    reference = generate_isosurface(closed, 1.e8, step_size=3, smoothing_iterations=0)
    np.testing.assert_array_equal(coarse.faces, reference.faces)
    np.testing.assert_allclose(coarse.vertices, reference.vertices, rtol=1e-6, atol=1e-6)
    before = expanded.copy()
    for axis in range(3):
        profile = planar_average(closed, axis)
        expected = expanded
        for direction in reversed(range(3)):
            if direction == axis:
                continue
            if pbc[direction]:
                expected = np.take(expected, range(expected.shape[direction]-1), axis=direction).mean(axis=direction)
            else:
                weights = np.ones(expected.shape[direction])
                weights[[0, -1]] = .5
                expected = np.average(expected, axis=direction, weights=weights)
        np.testing.assert_allclose(profile["mean"], expected, rtol=5e-16)
    np.testing.assert_array_equal(expanded, before)


def test_fragment_matching_checks_species_duplicate_targets_and_mic():
    atoms = Atoms("NaCl" * 20, positions=np.arange(120).reshape(40, 3),
                  cell=[128, 130, 132], pbc=True)
    first, second = atoms[1::2], atoms[::2]
    second.translate([256., -130., 0.])
    fields = [SimpleNamespace(atoms=a, cell=a.cell.array, pbc=a.pbc) for a in (atoms, first, second)]
    assert frozen_geometry(fields) == "verified"
    second.positions[1] = second.positions[0]
    with pytest.raises(ValueError, match="uniquely"):
        frozen_geometry(fields)


def test_repeated_frames_recheck_labels_elements_and_keep_buffers_independent():
    first = Atoms("NaCl", positions=[[0., 0., 0.], [2., 2., 2.]])
    set_atom_labels(first, ["01", "02"])
    frames = [first.copy() for _ in range(4)]
    s = EditorSession("fast-labels", first.copy(), first.copy(), trajectory_frames=frames)
    assert s.refresh_trajectory_identity()["counts"] == {"1": 4, "2": 4}
    saved = trajectory_position_array(s, dtype=np.float64)
    saved[1, 1, 1] = 42
    assert s.trajectory_frames[1].positions[1, 1] == 2
    s.trajectory_frames[-1].numbers[:] = [17, 11]
    s.invalidate_trajectory_layout()
    info = s.refresh_trajectory_identity()
    assert info["elements"] == {"1": ["Na", "Cl"], "2": ["Cl", "Na"]}
    assert s.config["trajectory_match_compatible"]
    assert not trajectory_layout_compatible(s)
    set_atom_labels(s.trajectory_frames[-1], ["7", "2"])
    s.trajectory_frames[-1].numbers[:] = [11, 11]
    assert s.refresh_trajectory_identity()["counts"] == {"1": 3, "2": 4, "7": 1}
    assert not s.config["trajectory_match_compatible"]


def test_one_atom_properties_read_ase_defaults_and_vector_moments():
    atoms = Atoms("FeCo", magmoms=[[1., 0., 0.], [0., 2., 0.]])
    atoms.set_tags([2, 9])
    props = {x["name"]: x for x in atom_property_snapshot(atoms, 1)}
    assert props["mass"]["value"] == atoms.get_masses()[1]
    assert props["initial_charge"]["value"] == 0.
    assert props["tag"]["value"] == 9
    assert props["initial_magmom"]["value"] == [0., 2., 0.]


def test_playback_budget_includes_loading_and_never_skips_a_frame():
    """Drive the app's live playback method against a deterministic timer."""
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to exercise the playback scheduler")
    main = (Path(__file__).resolve().parents[1] / "v_ase/static/main.js").read_text()
    start = main.index("    async startPlayback() {")
    end = main.index("\n    }", start) + len("\n    }")
    script = r"""
        import assert from 'node:assert/strict';
        let now = 0, index = 0, pending = null;
        const performance = {now: () => now};
        function setTimeout(tick, delay) {
            assert.equal(pending, null);
            pending = {tick, delay};
            return 1;
        }
        const frames = [];
        const app = {
            state: {},
            primaryTimelineSource: () => 'loaded',
            timelineFrameCount: () => 3,
            timelineFrameIndex: () => index,
            currentPlaybackFps: () => 10,
            currentPlaybackStep: () => 1,
            updateTrajectoryUI() {},
            async stepFrame(step) {
                await Promise.resolve();
                assert.equal(pending, null);
                now += index === 0 ? 40 : 150;
                index += step;
                frames.push(index);
            },
            stopPlayback() { this.state.trajectoryTimer = null; },
    """ + main[start:end] + r"""
        };
        await app.startPlayback();
        for (const expected of [0, 60, 0]) {
            const {tick, delay} = pending;
            pending = null;
            assert.equal(delay, expected);
            now += delay;
            await tick();
        }
        assert.deepEqual(frames, [1, 2]);
        assert.equal(pending, null);
        assert.equal(app.state.trajectoryTimer, null);
    """
    subprocess.run([node, "--input-type=module", "-e", script], check=True, timeout=10)


def test_mixed_numeric_and_text_labels_do_not_share_normalization():
    from v_ase.io import atom_labels

    atoms = Atoms("Si6")
    set_atom_labels(atoms, iter([1.0, "1.0", np.float64(1), "001", "1.0", "Si_site"]))
    assert atom_labels(atoms) == ["1", "1.0", "1", "1", "1.0", "Si_site"]


@pytest.mark.parametrize("closed", [True, False])
def test_oblique_plane_matches_single_strip_when_last_strip_is_short(monkeypatch, closed):
    from v_ase import volumetric

    arr = np.random.default_rng(171).normal(size=(19, 17, 23))
    field = VolumetricData("grid", arr, [[8, 0, 0], [2, 7, 0], [0, -1, 8]],
                           pbc=[True, False, True], precision="float64",
                           endpoint_inclusive=closed)
    args = (field, [1, 2, 1], 3.)
    reference = volumetric.generate_volumetric_plane(*args, resolution=79)
    field._plane_cache.clear()
    monkeypatch.setattr(volumetric, "PLANE_SAMPLE_BATCH_PIXELS", 251)
    actual = volumetric.generate_volumetric_plane(*args, resolution=79)
    np.testing.assert_array_equal(actual.values, reference.values)
    assert (actual.minimum, actual.maximum) == (reference.minimum, reference.maximum)


@pytest.mark.parametrize("shape,dtype", [((7, 3), "f4"), ((2, 4, 3), "f8"), ((4, 0, 3), "f8")])
def test_binary_snapshots_have_exact_byte_length_and_readonly_body(shape, dtype):
    from v_ase.server import _packed_response

    data = np.arange(np.prod(shape), dtype=dtype).reshape(shape)
    response = _packed_response(data, {})
    assert response.headers["content-length"] == str(data.nbytes)
    assert memoryview(response.body).readonly
    assert bytes(response.body) == data.tobytes()
