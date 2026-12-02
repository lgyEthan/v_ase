import numpy as np
import pytest
from ase import Atoms
from ase.io import write
from playwright.sync_api import expect, sync_playwright

from tests.ui_navigation import open_editor_route
from v_ase.io import read_indexed_trajectory
from v_ase.viewer import find_free_port, view


FIRST = [[2.0, 0., 0.], [.8, 3., 0.], [-.2, .4, 4.]]
SLAB = [[3., 0., 0.], [1.2, 3., 0.], [0., 0., 0.]]


def assert_lattice(page, cell, units):
    vectors = np.asarray(cell)
    lengths = np.linalg.norm(vectors, axis=1)
    expected = list(lengths)
    for a, b in ((1, 2), (2, 0), (0, 1)):
        expected.append(np.degrees(np.arccos(
            np.clip(vectors[a] @ vectors[b] / (lengths[a] * lengths[b]), -1., 1.)
        )) if lengths[a] and lengths[b] else None)
    expect(page.locator("#lattice-length-units")).to_have_text(f"Lengths in {units}")
    for name, value in zip(("a", "b", "c", "alpha", "beta", "gamma"), expected):
        readout = page.locator(f"#lattice-parameter-{name}").inner_text()
        if value is None:
            assert readout == "—"
        else:
            assert float(readout.rstrip("°")) == pytest.approx(value, rel=6e-6, abs=1e-8)


@pytest.mark.parametrize("indexed", [False, True])
def test_measure_lattice_updates_for_physical_frames_without_selection(tmp_path, indexed):
    first = Atoms("Cu", positions=[[.3, .4, .5]], cell=FIRST, pbc=True)
    slab = Atoms("Cu", positions=[[.4, .5, .2]], cell=SLAB, pbc=[True, True, False])
    slab.info["v_ase_position_unit"] = "dimensionless (lj)" if indexed else "file-native"
    frames = [first, slab]
    options = {}
    if indexed:
        path = tmp_path / "changing.traj"
        write(path, frames)
        source = read_indexed_trajectory(path)
        frames = source.atoms
        options["trajectory_source"] = source.trajectory
    editor = view(frames, notebook=True, open_browser=False, block=False, port=find_free_port(),
                  close_on_disconnect=False, viz_only=indexed, initial_frame=0, **options)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 940})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            assert page.evaluate("window.__ASE_APP__.state.atoms.metadata.virtual_trajectory") is indexed
            page.get_by_role("button", name="Find tools", exact=True).click()
            search = page.locator("#editor-command-search")
            search.fill("cell lengths")
            search.press("Enter")
            expect(page.locator("#lattice-parameters")).to_be_focused()
            assert_lattice(page, FIRST, "Å")

            open_editor_route(page, "cell-replication")
            page.locator("#super-x").fill("2")
            page.locator("#super-x").press("Enter")
            page.wait_for_function("window.__ASE_APP__.state.display.supercell[0] === 2")
            page.locator("#tool-measure").click()
            expect(page.locator("#lattice-parameters")).to_be_visible()
            assert_lattice(page, FIRST, "Å")
            assert not page.evaluate("window.__ASE_APP__.selectionEntries().length")

            if indexed:
                page.locator("#movie-fps").fill("1")
                page.locator("#movie-fps").press("Enter")
                page.locator("#btn-play").click()
                page.wait_for_function("""() => {
                    const app = window.__ASE_APP__;
                    return app.state.atoms.metadata.current_frame === 1
                        && app.state.trajectoryTimer && document.getElementById('lattice-parameter-alpha').textContent === '—';
                }""")
                page.locator("#btn-play").click()
                page.wait_for_function("!window.__ASE_APP__.state.trajectoryTimer")
            else:
                page.locator("#btn-frame-next").click()
                page.wait_for_function("window.__ASE_APP__.state.atoms.metadata.current_frame === 1")
            assert_lattice(page, SLAB, "reduced Lennard-Jones units" if indexed else "file-native units")

            if not indexed:
                page.locator("#btn-frame-prev").click()
                page.wait_for_function("window.__ASE_APP__.state.atoms.metadata.current_frame === 0")
                changed = [[4., 0., 0.], [0., 5., 0.], [0., 0., 6.]]
                page.evaluate("""cell => window.v_aseAI.apply({operation: {
                    name: 'set-unit-cell', cell, pbc: [true, true, true]
                }})""", changed)
                assert_lattice(page, changed, "Å")
                page.evaluate("window.__ASE_APP__.performUndo()")
                assert_lattice(page, FIRST, "Å")
            browser.close()
    finally:
        editor.close()
