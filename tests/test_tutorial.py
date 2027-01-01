"""In-app tutorial: progress persistence, bundled samples and packaging."""

from __future__ import annotations

import asyncio
import json
import re
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException

from v_ase.preferences import tutorial_progress
from v_ase.server import get_tutorial_asset, get_tutorial_progress, update_tutorial_progress

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "v_ase" / "static" / "guide"
DATA = ROOT / "v_ase" / "data"


@pytest.fixture
def isolated_preferences(tmp_path, monkeypatch):
    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path / "preferences"))
    return tmp_path / "preferences"


def test_progress_merges_by_step_id_and_survives_new_steps(isolated_preferences):
    assert tutorial_progress()["completed"] == []
    tutorial_progress({"completed": ["open.welcome", "open.drag-one"], "skipped": ["view.rotate"]})
    state = tutorial_progress({"completed": ["view.rotate"], "last_step": "view.zoom"})
    # Completing a skipped step moves it out of "skipped".
    assert state["completed"] == ["open.welcome", "open.drag-one", "view.rotate"]
    assert state["skipped"] == []
    assert state["last_step"] == "view.zoom"
    # Identifiers, not counts: a release that adds steps sees them as unseen.
    seen = set(state["completed"]) | set(state["skipped"])
    assert {"open.welcome", "open.new-step"} - seen == {"open.new-step"}


def test_progress_rejects_malformed_identifiers(isolated_preferences):
    state = tutorial_progress({"completed": ["../etc/passwd", "UPPER.case", 7, "ok.step"], "last_step": "<script>"})
    assert state["completed"] == ["ok.step"]
    assert state["last_step"] is None
    with pytest.raises(ValueError):
        tutorial_progress(["not", "a", "dict"])


def test_progress_endpoints_reset_and_report_version(isolated_preferences):
    asyncio.run(update_tutorial_progress({"completed": ["open.welcome"]}))
    state = asyncio.run(get_tutorial_progress())
    assert state["completed"] == ["open.welcome"] and state["version"]
    state = asyncio.run(update_tutorial_progress({"reset": True, "skipped": ["open.welcome"]}))
    assert state["completed"] == [] and state["skipped"] == ["open.welcome"]


@pytest.mark.parametrize("name", ["..%2Fserver.py", "../server.py", "tutorial", ".hidden", "a/b", ""])
def test_asset_endpoint_never_serves_arbitrary_paths(name):
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_tutorial_asset(name))
    assert error.value.status_code == 404


def test_locpot_sample_is_served_from_the_packaged_archive():
    response = asyncio.run(get_tutorial_asset("LOCPOT"))
    with zipfile.ZipFile(DATA / "tutorial" / "Cu111-LOCPOT.zip") as bundle:
        assert response.body == bundle.read("LOCPOT")


def test_every_sample_named_by_the_lessons_is_bundled():
    lessons = (GUIDE / "lessons.js").read_text(encoding="utf-8")
    names = set(re.findall(r"'([A-Za-z0-9_.-]+\.(?:traj|xyz|vase))'", lessons))
    names |= {f"C60_relax_{i:02d}.xyz" for i in range(1, 9)}
    assert names, "lessons.js names no samples"
    for name in names:
        response = asyncio.run(get_tutorial_asset(name))
        if name == "CO_Cu.traj":
            from ase.io import read
            import io
            assert read(io.BytesIO(response.body), format="traj").get_chemical_formula() == "CCu16O"
        else:
            assert Path(response.path).is_file(), name


def test_step_identifiers_are_unique_and_stable_format(tutorial_page):
    # The progress keys include steps built by helpers and historical group aliases.
    lesson_ids = tutorial_page.evaluate("guide.lessons.map(lesson => lesson.id)")
    assert len(lesson_ids) == len(set(lesson_ids)) == 18
    assert lesson_ids[:5] == ["view", "appearance", "edit", "open", "export"]
    assert lesson_ids[5:] == ["bonds", "supercell", "overlay", "rdf", "lammps", "planar", "cdd",
                              "create", "displacement", "msd", "measure", "path", "crystallinity"]
    keys = tutorial_page.evaluate("guide.allStepIds()")
    assert len(keys) == len(set(keys)) == 76
    assert all(re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+", key) for key in keys)
    assert [key for key in keys if key.startswith("msd.")] == ["msd.ions", "msd.curve", "msd.fit"]
    for lang in ("en", "ko"):
        path = ROOT / "docs" / "assets" / "tutorial" / lang / "lessons.json"
        assert [step["id"] for step in json.loads(path.read_text(encoding="utf-8"))] == keys


def test_guide_text_follows_naming_rules():
    for path in GUIDE.glob("*.*"):
        assert "codex" not in path.read_text(encoding="utf-8").lower(), path.name


def _lesson_block(lessons: str, lesson_id: str) -> str:
    start = lessons.index(f"id: '{lesson_id}', group:")
    following = re.search(r"^\s{8}id: '[a-z0-9-]+', group: ", lessons[start + 10:], re.M)
    return lessons[start: start + 10 + following.start()] if following else lessons[start:]


def test_open_lesson_teaches_new_tab_and_switching_instead_of_highlighting_the_open_tab():
    lessons = (GUIDE / "lessons.js").read_text(encoding="utf-8")
    block = _lesson_block(lessons, "open")
    steps = re.findall(r"^\s{16}id: '([a-z0-9-]+)'", block, re.M)
    assert steps == ["drag-one", "drag-many", "play", "copy"]
    assert "build-frames" not in lessons
    assert "ctx.ws.activeSessionId !== ctx.lmem.movieTab" in block
    assert "#document-tabs" in block and "Ctrl+Alt+" in block
    assert "document.querySelector('#new-document')" in lessons
    # "+" stays visible in the tutorial window; only close buttons are hidden.
    css = (GUIDE / "guide.css").read_text(encoding="utf-8")
    assert 'html[data-tutorial-window="true"] #new-document' not in css
    assert 'html[data-tutorial-window="true"] .document-close { display: none !important; }' in css


def test_progress_bar_is_docked_and_offers_the_steps_of_each_category():
    engine = (GUIDE / "engine.js").read_text(encoding="utf-8")
    css = (GUIDE / "guide.css").read_text(encoding="utf-8")
    assert "vg-hud-top" not in engine and "vg-hud-top" not in css
    assert "document.documentElement.dataset.vgDock = 'true';" in engine
    assert "html[data-vg-dock] body.workspace-shell .document-panes" in css
    assert "openStepMenu(li)" in engine and "data-vg-step" in engine
    assert "void this.go(li, Number(item.dataset.vgStep), 'jump');" in engine
    # The card keeps a named spot that is recomputed from the window each
    # layout, instead of fixed pixels, so it follows resizing.
    assert "candidates.find(c => c.key === this.cardPos.key)" in engine
    assert "window.addEventListener('resize'" in engine


def test_edit_lesson_teaches_the_active_atom_pivot_with_ferrocene():
    lessons = (GUIDE / "lessons.js").read_text(encoding="utf-8")
    block = _lesson_block(lessons, "edit")
    steps = re.findall(r"^\s{16}id: '([a-z0-9-]+)'", block, re.M)
    assert steps == ["edit-mode", "grab", "rotate", "rotate-active", "scale"]
    assert "phase: pivotPhase" in block
    assert "rotatePivot !== 'active'" in lessons
    assert "app.activeRotationPivotIndex(selected) === fe" in lessons
    assert "ironStayed" in block


@pytest.fixture
def tutorial_page(isolated_preferences):
    from ase.build import molecule
    from playwright.sync_api import sync_playwright

    from v_ase.session import create_workspace, sessions
    from v_ase.viewer import find_free_port, view

    port = find_free_port()
    editor = view(molecule("H2O"), notebook=True, block=False, port=port,
                  close_on_disconnect=False, open_browser=False)
    workspace = create_workspace(sessions[editor.session_id])
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1366, "height": 850})
            page.goto(f"http://127.0.0.1:{port}/workspace?workspace_id={workspace.workspace_id}&tutorial=edit.grab")
            page.wait_for_function("window.__V_ASE_WORKSPACE__?.tutorialEngine?.state === 'step'")
            page.evaluate("window.guide = window.__V_ASE_WORKSPACE__.tutorialEngine")
            yield page
            browser.close()
    finally:
        editor.close()


def test_tutorial_checks_committed_geometry_and_keeps_inspector_open(tutorial_page):
    page = tutorial_page

    def keys(*sequence):
        for key in sequence:
            page.keyboard.press(key)
        page.evaluate("() => guide.ctx.app.pendingApply")

    def next_step(name):
        page.locator('[data-vg="next"]').click()
        page.wait_for_function("name => guide.state === 'step' && guide.stepId() === name", arg=name)

    keys("g", "z", "2", "Escape")
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    keys("g", "z", "0", "Enter")
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    keys("g", "z", "0", ".", "5", "Enter")
    page.wait_for_function("guide.stepDone")
    next_step("edit.rotate")
    pivot = page.frame_locator('.document-pane:not([hidden])').locator('#rotate-pivot')
    pivot.select_option('selection')
    pivot.focus()
    keys("Escape")
    assert page.evaluate("guide.ctx.doc.activeElement === guide.ctx.app.renderer.domElement")
    assert page.evaluate("guide.ctx.routeIs('transform')")
    keys("r", "z", "0", "Enter")
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    keys("r", "z", "3", "6", "Enter")
    page.wait_for_function("guide.stepDone")
    next_step("edit.rotate-active")
    # Choosing the pivot must keep the ring selected and immediately teach
    # adding Fe without a Next click or a pre-selected iron atom.
    pivot.select_option("active")
    page.wait_for_function("guide.phaseKey==='iron'")
    assert page.evaluate("guide.ctx.selected().length===10 && !guide.stepDone")
    page.evaluate("guide.showMe()")
    page.wait_for_function("guide.stepDone && !guide.showing")
    next_step("edit.scale")
    cell = page.evaluate("guide.ctx.app.state.atoms.cell")
    keys("s", "1", ".", "1", "Enter")
    page.wait_for_function("guide.stepDone")
    assert page.evaluate("guide.ctx.app.state.atoms.cell") == cell


def test_tutorial_drops_unfinished_demo_and_resumes_the_last_unfinished_step(tutorial_page):
    page = tutorial_page
    before = page.evaluate("guide.ctx.app.state.atoms.positions")
    page.evaluate("() => { void guide.showMe(); void guide.showMe(); }")
    page.wait_for_function("guide.ctx.app.transform.mode === 'MOVE'")
    page.evaluate("guide.next()")
    page.wait_for_function("guide.showing == null")
    assert page.evaluate("guide.ctx.app.transform.mode === 'IDLE' && !guide.stepDone")
    assert page.evaluate("guide.ctx.app.state.atoms.positions") == before
    assert page.evaluate("guide.stepId(...guide.firstUnseen())") == "edit.rotate"
    page.evaluate("guide.seen = new Set(guide.allStepIds().slice(1)); void 0")
    assert page.evaluate("guide.stepId(...guide.firstUnseen())") == "view.rotate"


def test_tutorial_requires_correct_charge_density_inputs(tutorial_page):
    page = tutorial_page
    page.evaluate("guide.start('cdd.calculate')")
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'cdd.calculate'")
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    # Swapping total and substrate must fail before producing a difference grid.
    page.evaluate('''() => {
        const ctx = guide.ctx;
        const rows = [...ctx.doc.querySelectorAll('#volume-difference-terms select')];
        ctx.setValue(rows[0], 'subtract');
        ctx.setValue(rows[1], 'add');
        ctx.click('#btn-volume-difference');
    }''')
    page.wait_for_function("""guide.ctx.doc.body.innerText.includes('Frozen fragments')""")
    assert page.evaluate("guide.ctx.app.volumetricDatasets().length") == 3
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    page.locator('[data-vg="showme"]').click()
    page.wait_for_function("guide.stepDone")
    assert page.evaluate("guide.step.done(guide.ctx)")


def _guide_step(page, step):
    page.wait_for_function("step => guide.state === 'step' && guide.stepId() === 'open.' + step", arg=step)


def _drag_sample(page, name, *, cancel=False):
    row = page.locator(f'.vgx-row[data-name="{name}"]').bounding_box()
    target = page.evaluate("guide.resolve({viewport: true})[0]")
    page.mouse.move(row["x"] + 64, row["y"] + row["height"] / 2)
    page.mouse.down()
    page.mouse.move(target["x"] + target["w"] * .68, target["y"] + target["h"] * .4, steps=10)
    if cancel:
        page.keyboard.press("Escape")
    page.mouse.up()


def test_tutorial_drag_to_movie_and_back_preserves_both_real_tabs(tutorial_page):
    page = tutorial_page
    page.set_default_timeout(8000)
    editor = page.frame_locator('.document-pane:not([hidden])')
    next_step = page.locator('[data-vg="next"]')
    back = page.locator('[data-vg="prev"]')
    page.evaluate("void guide.start('open.drag-one')")
    page.locator('[data-vg=start]').click()
    _guide_step(page, "drag-one")
    _drag_sample(page, "ferrocene.traj")
    page.wait_for_function("guide.phaseKey === 'confirm'")
    assert not page.evaluate("guide.stepDone")
    editor.locator("#open-file-confirm").click()
    page.wait_for_function("guide.stepDone")
    iron = page.evaluate("guide.ws.activeSessionId")
    next_step.click()
    _guide_step(page, "drag-many")
    page.locator('.vgx-row[data-name="C60_relax_01.xyz"]').click()
    page.locator('.vgx-row[data-name="C60_relax_08.xyz"]').click(modifiers=["Shift"])
    _drag_sample(page, "C60_relax_04.xyz")
    editor.locator("#open-batch-confirm").wait_for()
    assert editor.locator("#open-batch-files li").count() == 8
    assert not page.evaluate("guide.stepDone || guide.step.done(guide.ctx)")
    assert not page.locator(".vg-explorer").is_visible()
    editor.locator('input[name="open-batch-mode"][value="trajectory"]').check()
    editor.locator("#open-batch-confirm").click()
    page.wait_for_function("guide.phaseKey === 'opened' && guide.ctx.app?.timelineFrameCount() === 8")
    movie = page.evaluate("guide.ws.activeSessionId")
    assert page.evaluate("[...guide.ws.tabs.keys()]") == [iron, movie]
    assert not page.evaluate("guide.stepDone")
    assert page.evaluate("""() => {
        const boxes = guide.resolve(guide.step.target);
        const plus = document.querySelector('#new-document').getBoundingClientRect();
        return boxes.length === 1 && boxes[0].x+boxes[0].w >= plus.right;
    }""")
    page.locator(".document-select").first.click()
    page.wait_for_function("guide.stepDone")
    assert page.evaluate("guide.ws.activeSessionId") == iron
    next_step.click()
    _guide_step(page, "play")
    repeat = editor.locator("#btn-playback-loop")
    repeat.click()
    assert repeat.get_attribute("aria-pressed") == "true"
    repeat.click()
    assert repeat.get_attribute("aria-pressed") == "false"
    editor.locator("#btn-play").click()
    page.wait_for_function("guide.stepDone")
    back.click()
    _guide_step(page, "drag-many")
    assert page.evaluate("guide.ws.activeSessionId") == movie
    page.locator(".document-select").first.click()
    page.wait_for_function("guide.stepDone")
    next_step.click()
    _guide_step(page, "play")
    assert page.evaluate("[...guide.ws.tabs.keys()]") == [iron, movie]
    assert page.evaluate("guide.ws.activeSessionId") == movie
    assert not page.evaluate("guide.ctx.modalOpen()")


def test_tutorial_movie_cancel_retry_next_and_show_me(tutorial_page):
    page = tutorial_page
    page.set_default_timeout(10000)
    page.set_viewport_size({"width": 1220, "height": 748})
    editor = page.frame_locator('.document-pane:not([hidden])')
    page.evaluate("guide.start('open.drag-many')")
    _guide_step(page, "drag-many")
    # An incomplete selection must not produce an unrelated one-file reader.
    _drag_sample(page, "C60_relax_01.xyz")
    assert not page.evaluate("guide.explorer.pending || guide.ctx.modalOpen() || guide.stepDone")
    page.locator('.vgx-row[data-name="C60_relax_08.xyz"]').click(modifiers=["Shift"])
    _drag_sample(page, "C60_relax_02.xyz", cancel=True)
    assert page.evaluate("guide.ghost.hidden && !guide.explorer.pending && guide.explorer.selected().length === 8")
    _drag_sample(page, "C60_relax_05.xyz")
    editor.locator("#open-batch-confirm").wait_for()
    page.wait_for_function("guide.phaseKey === 'choose'")
    assert page.locator('[data-vg="next"]').is_enabled()
    editor.locator("#open-batch-cancel").click()
    page.locator(".vg-explorer").wait_for()
    assert page.locator('.vgx-row[aria-selected="true"]').count() == 8
    assert not page.evaluate("guide.stepDone")
    _drag_sample(page, "C60_relax_05.xyz")
    editor.locator("#open-batch-confirm").wait_for()
    page.locator('[data-vg="prev"]').click()
    _guide_step(page, "drag-one")
    assert not page.evaluate("guide.ctx.modalOpen()")
    page.locator('[data-vg="next"]').click()
    _guide_step(page, "drag-many")
    page.locator('[data-vg="showme"]').click()
    page.wait_for_function("guide.hand.classList.contains('vg-hold') && !guide.ghost.hidden")
    x = page.evaluate("guide.hand.getBoundingClientRect().x")
    page.wait_for_function("x => guide.hand.getBoundingClientRect().x > x + 50",arg=x)
    page.wait_for_function("guide.phaseKey === 'choose' && guide.hand.classList.contains('vg-show')")
    page.wait_for_function("guide.stepDone && guide.showing == null",timeout=30000)
    assert page.evaluate("guide.ws.activeSessionId === guide.lmem.ferroceneTab")
    assert page.evaluate("guide.ws.tabs.size") == 2
    page.locator('[data-vg="next"]').click()
    _guide_step(page, "play")
    page.locator('[data-vg="showme"]').click()
    page.wait_for_function("guide.stepDone && guide.showing == null")
    assert page.evaluate("guide.ctx.app.timelineFrameCount()") == 8


def test_tutorial_early_ferrocene_confirmation_and_movie_resume(tutorial_page):
    page = tutorial_page
    page.set_default_timeout(10000)
    page.evaluate("void guide.start('open.drag-one')")
    page.locator('[data-vg=start]').click()
    _guide_step(page, "drag-one")
    page.wait_for_timeout(400)
    position = page.locator('.vg-card').bounding_box()
    _drag_sample(page, "ferrocene.traj")
    page.wait_for_function("guide.phaseKey === 'confirm'")
    page.wait_for_timeout(300)
    after = page.locator('.vg-card').bounding_box()
    assert (position['x'],position['y']) == (after['x'],after['y'])
    editor = page.frame_locator('.document-pane:not([hidden])')
    editor.locator("#open-file-confirm").click()
    page.wait_for_function("guide.stepDone && guide.ctx.app?.state.atoms.positions.length === 21")
    assert not page.evaluate("guide.ctx.modalOpen()")
    page.evaluate("guide.start('open.play')")
    _guide_step(page, "play")
    assert page.evaluate("guide.ctx.app.timelineFrameCount()") == 8
    assert page.evaluate("guide.ws.tabs.size") == 2
    page.locator('[data-vg="prev"]').click()
    _guide_step(page, "drag-many")
    assert page.evaluate("guide.ws.tabs.has(guide.lmem.ferroceneTab) && guide.ws.tabs.has(guide.lmem.movieTab)")


def test_tutorial_chgcar_imports_match_frozen_inputs_and_difference(tmp_path):
    import io
    import zipfile
    import numpy as np
    from v_ase.server import _tutorial_density_sample, _TUTORIAL_GRIDS, TUTORIAL_DATA_DIR
    from v_ase.volumetric import read_volumetric_file, combine_volumetric_datasets

    grids = []
    with zipfile.ZipFile(TUTORIAL_DATA_DIR / "CO-on-Cu.vase") as source:
        for index, name in enumerate(_TUTORIAL_GRIDS):
            path = tmp_path / name
            path.write_bytes(_tutorial_density_sample(name))
            grid, = read_volumetric_file(path, fmt="chgcar", precision="float64")
            with np.load(io.BytesIO(source.read(f"volumetric/{index:04d}.npz"))) as ref:
                np.testing.assert_allclose(grid.values, ref["values"], rtol=1e-13, atol=1e-15)
                np.testing.assert_allclose(grid.cell, ref["cell"], rtol=1e-13, atol=1e-15)
            grids.append(grid)
        result = combine_volumetric_datasets(grids, [1, -1, -1], precision="float64")
        with np.load(io.BytesIO(source.read("volumetric/0003.npz"))) as ref:
            np.testing.assert_allclose(result.values, ref["values"], rtol=1e-12, atol=1e-14)


def test_batch_append_and_tab_shortcut_across_category_boundaries(tutorial_page):
    page = tutorial_page
    editor = page.frame_locator('.document-pane:not([hidden])')
    page.evaluate("guide.start('open.drag-many')")
    _guide_step(page, "drag-many")
    original = page.evaluate("guide.ws.activeSessionId")
    page.locator('.vgx-row[data-name="C60_relax_01.xyz"]').click()
    page.locator('.vgx-row[data-name="C60_relax_08.xyz"]').click(modifiers=["Shift"])
    _drag_sample(page, "C60_relax_04.xyz")
    editor.locator('input[name="open-batch-mode"][value="append"]').check()
    editor.locator("#open-batch-confirm").click()
    page.wait_for_function("guide.mem.appended && guide.ctx.app.timelineFrameCount() === 9")
    assert page.evaluate("guide.ws.activeSessionId") == original
    assert not page.evaluate("guide.stepDone")
    _drag_sample(page, "C60_relax_03.xyz")
    editor.locator('input[name="open-batch-mode"][value="trajectory"]').check()
    editor.locator("#open-batch-confirm").click()
    page.wait_for_function("guide.phaseKey === 'opened'")
    new = page.evaluate("guide.ws.activeSessionId")
    assert new != original
    modifier = "Meta" if page.evaluate("guide.ctx.platform.mac") else "Control"
    page.keyboard.press(f"{modifier}+Alt+ArrowLeft")
    page.wait_for_function("guide.stepDone")
    assert page.evaluate("guide.ws.activeSessionId") == original
    page.locator("#new-document").click()
    page.wait_for_function("guide.ws.tabs.size === 3")
    page.locator('[data-vg=next]').click()
    _guide_step(page, "play")
    page.locator('[data-vg=next]').click()
    _guide_step(page, "copy")
    page.locator('[data-vg=showme]').click()
    page.wait_for_function("guide.stepDone && !guide.showing")
    assert page.evaluate("guide.ctx.app.loadedFrameCount()===1")
    for back in (True, False):
        page.locator('[data-vg=next]').click()
        page.wait_for_function("guide.state === 'intro' && guide.introReady")
        if back:
            page.locator('[data-vg=prev]').click()
            _guide_step(page, "copy")
    page.locator('[data-vg=dismiss-intro]').click()
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'export.sun-shadow'")


def test_plot_reference_uses_entire_plot_and_exports_with_its_plane(tutorial_page, tmp_path):
    page = tutorial_page
    page.evaluate("guide.start('planar.place')")
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'planar.place'")
    page.evaluate("guide.showMe()")
    page.evaluate("window.app = guide.ctx.app; window.graph = app.densityGraph.current; void 0")
    page.wait_for_function("graph?.lastExport && graph.profileView && graph.root.classList.contains('density-floating')")
    page.locator('[data-vg=min]').click()
    editor = page.frame_locator('.document-pane:not([hidden])')
    box = editor.locator('#density-graph-plot .nsewdrag').first.bounding_box()
    x, y = box["x"] + box["width"] * .44, box["y"] + box["height"] * .13
    page.mouse.move(x, y)
    page.wait_for_function("graph.probe && !graph.rule.hidden")
    page.mouse.click(x, y)
    page.mouse.move(30, 230)
    page.wait_for_function("graph.pinMeshes.length === 1 && graph.plot.layout.shapes?.length === 1 && !graph.probe")
    d = page.evaluate("graph.activePlane().plot.references[0].distance")
    assert page.evaluate("graph.plot.layout.shapes[0].x0") == pytest.approx(d)
    rim = page.evaluate("""() => {
        const mesh=graph.pinMeshes[0], points=mesh.children[0].geometry.attributes.position;
        const offset=mesh.position.z-graph.viewer.renderer.visualTranslationVector().z;
        return Array.from({length:points.count}, (_,i)=>points.getZ(i)+offset);
    }""")
    assert min(rim) < d < max(rim)
    assert (min(rim)+max(rim)) / 2 == pytest.approx(d)
    # A vacuum window is optional and independent of a pinned section.
    assert page.evaluate("guide.ctx.$('#vac-legend').hidden")
    editor.locator('#density-settings').click()
    if not editor.locator('#vac-region').is_visible():
        editor.locator('#density-vacuum > summary').click()
    editor.locator('#vac-region').select_option('0')
    page.wait_for_function("""!guide.ctx.$('#vac-legend').hidden &&
        graph.plot.layout.shapes.some(s=>s.type==='rect') && graph.pinMeshes.length===1""")
    band, other = page.evaluate("graph.plot.layout.shapes.filter(s=>s.type==='rect')")
    assert [band["x0"], band["x1"]] == pytest.approx([26.646600, 34.435606], abs=1e-5)
    assert [other["x0"], other["x1"]] == pytest.approx([0, 7.789006], abs=1e-5)
    assert "n=229" in editor.locator("#vac-result").inner_text()
    assert band["fillcolor"] == "rgba(239,163,36,.24)"
    assert page.evaluate("graph.plot.layout.shapes.find(s=>s.type==='line').x0") == pytest.approx(d)
    page.evaluate("guide.ctx.setValue('#vac-region', -1)")
    page.wait_for_function("""guide.ctx.$('#vac-legend').hidden &&
        graph.plot.layout.shapes.length===1 && graph.pinMeshes.length===1""")

    exported = page.evaluate("""async () => {
        const profile = app.currentImageExportProfile();
        const snapshot = await app.renderHtmlCompositionPreview({
            ...profile, options: {...profile.options, includeGraph:true}
        });
        window.profileForHtml = snapshot.contract;
        const [panel] = snapshot.contract.volumeGraphs;
        return {corners:panel.planes[0], size:panel.png.length};
    }""")
    assert exported["size"] > 1000
    assert [v[2] for v in exported["corners"]] == pytest.approx([d] * 4)
    html = page.evaluate("""async () => {
        const blob = await app.api.exportHtml(app.backendPositionsPayload(),
            app.projectSettingsSnapshot('html', profileForHtml), app.state.applyConstraints,
            [...app.state.selected], 'pin', false, profileForHtml);
        return await blob.text();
    }""")
    path = tmp_path / "planar.html"
    path.write_text(html, encoding="utf-8")
    viewer = page.context.browser.new_page()
    try:
        viewer.goto(path.as_uri())
        graph_image = viewer.locator('.volume-graph-capture img')
        graph_image.wait_for(state='visible')
        assert graph_image.evaluate("async image => { await image.decode(); return image.naturalWidth; }") > 0
        # A loaded PNG can still be invisible behind the WebGL canvas.
        assert viewer.evaluate("""() => {
            const panel = document.querySelector('.volume-graph-capture');
            const canvas = document.querySelector('#viewer-frame > canvas');
            const rect = panel.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0 &&
                Number(getComputedStyle(panel).zIndex) > Number(getComputedStyle(canvas).zIndex);
        }""")
    finally:
        viewer.close()
    page.mouse.move(x, y)
    editor.locator('.profile-remove').click(timeout=5000)
    page.wait_for_function("!graph.pinMeshes.length && !graph.activePlane().plot.references.length")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+40, y+50, steps=5)
    page.mouse.up()
    assert not page.evaluate("graph.activePlane().plot.references.length")


def test_camera_output_scale_and_viewport_use_distinct_wheel_behaviors(tutorial_page):
    page = tutorial_page
    page.evaluate("guide.start('export.framing')")
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'export.framing'")
    page.evaluate("""() => {
        const app = guide.ctx.app;
        app.setRenderCameraNavigation(true);
        window.measureFrame = () => [
            app.renderer.currentPixelsPerAngstrom(),
            app.rendererOutputScale(app.currentImageExportProfile()),
            guide.ctx.$('#export-preview-frame').getBoundingClientRect().width
        ];
    }""")
    for mode in ("viewport", "physical"):
        page.evaluate("mode => guide.ctx.setValue('#renderer-framing-mode', mode)", mode)
        page.wait_for_function("m => guide.ctx.app.currentImageExportProfile().options.scaleMode === m", arg=mode)
        for ctrl in (True, False):
            before, scale, width = page.evaluate("measureFrame()")
            page.evaluate("""ctrl => guide.ctx.app.renderer.domElement.dispatchEvent(
                new guide.ctx.win.WheelEvent('wheel', {
                    deltaY:-36, deltaMode:ctrl ? 0 : 1, ctrlKey:ctrl, bubbles:true, cancelable:true
                })
            )""", ctrl)
            page.wait_for_function("old => measureFrame()[0] > old", arg=before)
            index = 1 if mode == 'viewport' else 2
            page.wait_for_function("([i, old]) => measureFrame()[i] > old", arg=[index, scale if index == 1 else width])
            _, new_scale, new_width = page.evaluate("measureFrame()")
            if mode == 'viewport':
                assert new_width == pytest.approx(width, abs=.1)
            else:
                assert new_scale == pytest.approx(scale, rel=1e-6)


def test_intro_jump_and_lighting_follow_visible_controls(tutorial_page):
    page = tutorial_page
    page.evaluate("void guide.start('view')")
    page.wait_for_function("guide.state === 'intro' && guide.introReady")
    assert page.locator(".vg-hud.vg-hud-guide").is_visible()
    page.locator("[data-vg-jump='4']").click()
    page.locator("[data-vg-step='0']").click()
    page.wait_for_function("guide.state === 'intro' && guide.introReady && guide.stepId()==='export.sun-shadow'")
    page.locator("[data-vg='start']").click()
    page.wait_for_function("guide.phaseKey === 'open'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    assert not editor.locator("#lighting-card").is_visible()
    editor.locator("#btn-lighting-toggle").click()
    page.wait_for_function("guide.phaseKey === 'renderer'")
    assert page.evaluate("""() => {
        const [renderer] = guide.resolve('#lighting-mode');
        const card = guide.card.getBoundingClientRect();
        return card.right < renderer.x || card.left > renderer.x + renderer.w;
    }""")
    editor.locator("#lighting-mode").select_option("studio-shadow")
    page.wait_for_function("guide.phaseKey === 'handles'")
    editor.locator("#chk-sun-gizmo").check()
    page.wait_for_function("guide.stepDone && !guide.ctx.visible('#lighting-card')")
    assert page.evaluate("guide.stepId()") == "export.sun-shadow"
    page.locator('[data-vg="next"]').click()
    page.wait_for_function("guide.stepId()==='export.sun-move' && guide.state === 'step'")
    box = page.evaluate("guide.resolve(guide.step.target)[0]")
    page.mouse.click(box["x"] + box["w"]/2, box["y"] + box["h"]/2)
    page.wait_for_function("guide.ctx.app.state.sunSelected === 'target'")
    page.evaluate("guide.showMe()")
    assert page.evaluate("guide.stepDone")
    page.evaluate("guide.start('export.export-image')")
    assert not editor.locator("#inspector-tool-menu").is_visible()
    editor.locator("#inspector-tool-trigger").click()
    page.wait_for_function("guide.ctx.visible('#inspector-tool-menu')")
    assert page.evaluate("guide.step.target(guide.ctx)").endswith('[data-editor-route="render-image"]')


def _open_exercise(page, step):
    page.evaluate("id => {void guide.start(id)}", step)
    page.wait_for_function(
        "id => guide.state === 'step' && guide.stepId() === id", arg=step, timeout=45000)


@pytest.mark.parametrize('width,height,language', [
    (1100, 672, 'en'), (1366, 850, 'en'), (2352, 1300, 'en'), (1366, 850, 'ko'),
])
def test_molten_salt_tutorial_curve_and_optional_fit(tutorial_page, width, height, language):
    import csv

    page = tutorial_page
    page.set_viewport_size(dict(width=width, height=height))
    page.evaluate("lang => guide.ws.applyWorkspaceLanguage(lang)", language)
    page.locator('.vg-card select[data-vg-lang]').select_option('ko')
    page.evaluate("void guide.start('msd.ions')")
    page.locator("[data-vg=start]").click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='msd.ions'")
    editor = page.frame_locator(".document-pane:not([hidden])")
    page.wait_for_function("""() => {
        const card=guide.card.getBoundingClientRect(), frame=guide.ctx.frame.getBoundingClientRect();
        const scope=guide.ctx.$('#msd-scope').getBoundingClientRect();
        const gap=scope.x+frame.x-card.right;
        return gap>=0 && gap<300 && Math.abs(card.y+card.height/2-scope.y-frame.y)<140;
    }""", timeout=5000)
    body = page.locator(".vg-card-body")
    label = editor.locator('#msd-scope option[value=label]').text_content().strip()
    assert label in body.inner_text() and "고르세요" in body.inner_text()
    editor.locator("#msd-scope").select_option("label")
    editor.locator("#msd-label").select_option("Cl")
    page.wait_for_function("guide.stepDone")
    page.locator('[data-vg="next"]').click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='msd.curve'")
    assert editor.locator("#msd-open").inner_text() in body.inner_text()
    editor.locator("#msd-open").click()
    page.wait_for_function("guide.stepDone && guide.ctx.app.msdInspector.data?.atom_count===256")
    _assert_plot_clear(page, '#msd-plot')
    assert editor.locator('#msd-slope').evaluate('''el=>{
        const r=el.getBoundingClientRect();
        return el.ownerDocument.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el;
    }''')
    data = page.evaluate("guide.ctx.app.msdInspector.data")
    assert data["fit"] is None and data["label"] == "Cl"
    assert len(data["msd"]) == 41
    assert all(b > a for a, b in zip(data["msd"], data["msd"][1:]))
    assert data["msd"][-1] == pytest.approx(97.05171562)
    page.locator('[data-vg="next"]').click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='msd.fit'")
    checkbox = editor.locator("#msd-enable-fit")
    assert checkbox.locator("..").inner_text().strip() in body.inner_text()
    assert not checkbox.is_checked()
    checkbox.check()
    page.wait_for_function("guide.ctx.app.msdInspector.data?.fit?.end===41")
    assert editor.locator("#msd-start").input_value() == "1"
    assert editor.locator("#msd-end").input_value() == "41"
    for name, point in [("start", "3"), ("end", "21")]:
        field = editor.locator("#msd-" + name)
        field.fill(point)
        field.blur()
    page.wait_for_function("""() => {
        const f = guide.ctx.app.msdInspector.data?.fit;
        return guide.stepDone && f?.start === 3 && f?.end === 21;
    }""")
    _assert_plot_clear(page, "#msd-plot")
    assert page.evaluate("guide.ctx.app.msdInspector.data.fit.d_cm2_s") == pytest.approx(7.70986236e-5)
    exported = page.evaluate("""async () => {
        const app = guide.ctx.app, save = app.downloadBlob;
        let data;
        try {
            app.downloadBlob = blob => { data = blob.text(); };
            guide.ctx.$('#msd-csv').click();
            return await data;
        } finally { app.downloadBlob = save; }
    }""")
    rows = list(csv.DictReader(exported.splitlines()))
    assert len(rows) == 41 and float(rows[-1]["lag_ps"]) == 20.
    assert [int(r["frame"]) for r in rows if r["in_fit"] == "1"] == list(range(3, 22))
    assert float(rows[2]["D_cm2_s"]) == pytest.approx(7.70986236e-5)
    page.locator('[data-vg="prev"]').click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='msd.curve'")
    assert editor.locator("#msd-open").inner_text() in body.inner_text()


def test_hidden_inspector_waits_for_escape_on_transform(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'edit.rotate')
    page.evaluate('guide.ctx.focusViewport()')
    for key in ('g', 's', 'r'):
        page.keyboard.press('Escape')
        page.wait_for_function("guide.ctx.doc.body.classList.contains('inspector-collapsed')")
        page.keyboard.press(key)
        assert page.evaluate("""() => guide.ctx.app.transform.mode !== 'IDLE'
            && guide.ctx.app.editorRoute === 'transform'
            && guide.ctx.doc.body.classList.contains('inspector-collapsed')""")
        page.keyboard.press('Escape')
        assert page.evaluate("""() => guide.ctx.app.transform.mode === 'IDLE'
            && guide.ctx.routeIs('transform') && !guide.stepDone""")
    page.keyboard.press('z')
    page.keyboard.press('r')
    assert page.evaluate("guide.ctx.routeIs('transform')")
    page.keyboard.press('Escape')
    assert page.evaluate("guide.ctx.app.state.display.rotatePivot === 'selection'")
    assert page.evaluate("guide.ctx.selected().length === 10 && !guide.stepDone")


def test_free_transform_demos_do_not_type_numbers(tutorial_page):
    page = tutorial_page
    for step in ('grab', 'rotate', 'rotate-active', 'scale'):
        if step != 'grab':
            page.locator('[data-vg="next"]').click()
            page.wait_for_function("id => guide.state==='step' && guide.stepId()===id", arg='edit.'+step)
        page.evaluate("""() => {
            window.keys = [];
            guide.ctx.win.addEventListener('keydown', e => window.keys.push(e.key), true);
        }""")
        page.locator('[data-vg="showme"]').click()
        page.wait_for_function("guide.stepDone && !guide.showing", timeout=45000)
        assert not any(k.isdigit() or k == 'Enter' for k in page.evaluate("window.keys"))


def test_pair_distance_is_a_choice(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'insertion.relax')
    for distance in (1.8, 3, 3.6):
        page.evaluate("""distance => {
            const c = guide.ctx;
            c.$('.relax-calculator-details').open = true;
            c.setValue('#calc-device', 'cpu');
            c.setValue('#calc-cutoff-mode', 'absolute');
            c.setValue('#calc-cutoff-distance', distance);
        }""", distance)
        assert page.evaluate("guide.step.target(guide.ctx)") == '#btn-repulsion-set-all'
        page.evaluate("guide.ctx.click('#btn-repulsion-set-all')")
        page.wait_for_function("guide.step.target(guide.ctx) === '#btn-relax'")


def test_guide_names_follow_editor_language_independently(tutorial_page):
    page = tutorial_page
    page.evaluate("guide.ws.applyWorkspaceLanguage('ko')")
    page.locator('.vg-card select[data-vg-lang]').select_option("en")
    _open_exercise(page, 'insertion.batch')
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'insertion.batch'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    text = page.locator('.vg-card-body')
    assert "일괄" in text.inner_text()
    assert "Click" in text.inner_text()
    page.locator('.vg-card select[data-vg-lang]').select_option("ko")
    assert "일괄" in text.inner_text()
    editor.locator('#tool-add').click()
    assert editor.locator('#add-atoms-tab-batch').inner_text() in text.inner_text()


def test_lammps_to_planar_opens_bundled_grid_and_plots_all_samples(tutorial_page):
    import numpy as np

    page = tutorial_page
    page.set_viewport_size({"width": 1430, "height": 920})
    page.locator('.vg-card select[data-vg-lang]').select_option('ko')
    page.evaluate("guide.ws.applyWorkspaceTheme('dark')")
    _open_exercise(page, "lammps.export")
    page.locator('[data-vg=showme]').click()
    page.wait_for_function("guide.stepDone && !guide.showing")
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    page.locator('[data-vg=next]').click()
    page.wait_for_function("guide.stepId() === 'planar.axis' && guide.state === 'intro'")
    page.locator('[data-vg=start]').click()
    page.wait_for_function("guide.state === 'step' && guide.ctx.app.state.atoms.positions.length === 6")
    assert any("/api/tutorial/locpot/" in url for url in requests)
    assert not any("/api/tutorial/assets/LOCPOT" in url or "/api/file/load/" in url for url in requests)
    editor = page.frame_locator('.document-pane:not([hidden])')
    with page.expect_response(lambda r: "/api/volumetric/density-profile/" in r.url) as received:
        editor.locator('#volume-open-average').click()
    page.wait_for_function("guide.phaseKey === 'probe' && guide.ctx.visible('#density-graph-plot')")
    profile = received.value.json()
    expected = np.loadtxt(ROOT / "docs/assets/surface-analysis/cu111-potential.csv",
                          delimiter=",", skiprows=1)
    assert expected.shape == (504, 2)
    np.testing.assert_allclose(np.column_stack((profile["distance_angstrom"], profile["mean"])),
                               expected, rtol=0, atol=1e-9)


def test_planar_lesson_requires_a_visible_cross_section(tutorial_page):
    page = tutorial_page
    page.set_viewport_size({"width": 1100, "height": 700})
    page.evaluate("void guide.start('planar.axis')")
    page.locator('[data-vg=start]').click()
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'planar.axis'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    editor.locator('#volume-open-average').click()
    page.wait_for_function("guide.phaseKey === 'probe'")
    assert not page.evaluate("guide.stepDone")
    plot = editor.locator('#density-graph-plot .nsewdrag').first
    plot.hover()
    page.wait_for_function("guide.ctx.app.densityGraph.current.probe && guide.stepDone")
    page.locator('[data-vg=next]').click()
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'planar.place'")
    assert not page.evaluate("Boolean(guide.ctx.app.densityGraph.current.probe)")


def test_camera_exercise_demo_returns_to_camera_at_minimum_size(tutorial_page):
    page = tutorial_page
    page.set_viewport_size({"width": 1100, "height": 700})
    _open_exercise(page, 'export.frame-shot')
    camera = page.evaluate("guide.ctx.app.state.exportPreviewCamera")
    x, y = page.evaluate("""() => {
        const frame = guide.ctx.frame.getBoundingClientRect();
        const canvas = guide.ctx.app.renderer.domElement.getBoundingClientRect();
        return [frame.left + canvas.left + canvas.width * .38,
                frame.top + canvas.top + canvas.height * .38];
    }""")
    page.mouse.move(x, y)
    page.mouse.down(button='middle')
    page.mouse.move(x + 74, y + 33, steps=12)
    page.mouse.up(button='middle')
    page.wait_for_function("guide.mem.left && guide.ctx.app.renderer.renderAreaGizmoGroup.visible")
    assert page.evaluate("""() => {
        const r = guide.ctx.app.renderer, cam = r.camera;
        const points = r.renderAreaGizmoGroup.userData.outline.geometry.attributes.position;
        return [0, 2, 4, 6].every(i => {
            const p = cam.position.clone().fromBufferAttribute(points, i).project(cam);
            return Math.max(Math.abs(p.x), Math.abs(p.y)) < .98;
        });
    }""")
    assert camera and page.evaluate("guide.ctx.app.state.exportPreviewCamera") == camera
    page.locator('[data-vg="showme"]').click()
    page.wait_for_function("guide.stepDone && !guide.showing", timeout=35000)
    assert page.evaluate("guide.mem.left && guide.ctx.app.cameraViewActive")


def test_tutorial_repeat_supercell_does_not_multiply_a_second_time(tutorial_page):
    page = tutorial_page
    _open_exercise(page, "supercell.make-real")
    base = page.evaluate("guide.mem.baseCount")
    editor = page.frame_locator('.document-pane:not([hidden])')
    editor.locator("#btn-set-supercell").click()
    page.wait_for_function("guide.stepDone")
    assert page.evaluate("guide.ctx.app.state.atoms.positions.length") == base * 4
    page.locator('[data-vg="prev"]').click()
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'supercell.edit-pick'")
    assert page.evaluate("guide.ctx.app.state.atoms.positions.length") == base
    page.locator('[data-vg="next"]').click()
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'supercell.make-real'")
    assert page.evaluate("guide.mem.baseCount") == base


def test_card_keeps_a_small_structure_and_its_text_in_view(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'cdd.calculate')
    covered = """() => {
        const atoms = [...guide.ctx.app.state.atoms.positions.keys()];
        const card = guide.card.getBoundingClientRect();
        const [r] = guide.resolve({atoms});
        const w = Math.min(r.x + r.w, card.right) - Math.max(r.x, card.x);
        const h = Math.min(r.y + r.h, card.bottom) - Math.max(r.y, card.y);
        return Math.max(0, w) * Math.max(0, h) / (r.w * r.h);
    }"""
    page.wait_for_timeout(400)
    assert page.evaluate(covered) < .15
    page.locator('[data-vg=showme]').click()
    page.wait_for_function("guide.stepDone", timeout=60000)
    page.wait_for_timeout(400)
    assert page.evaluate(covered) < .15
    body = page.locator('.vg-card-body')
    assert body.evaluate("el => el.scrollHeight <= el.clientHeight + 1")


def _begin_oxygen_batch(page):
    page.set_viewport_size({"width": 1100, "height": 700})
    _open_exercise(page, 'insertion.batch')
    page.wait_for_function("guide.state==='step'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    editor.locator('#tool-add').click()
    editor.locator('#add-atoms-tab-batch').click()
    editor.locator('.add-atoms-entry-type').first.select_option('O')
    count = editor.locator('.add-atoms-entry-count').first
    count.fill('6')
    count.press('Tab')
    page.wait_for_function("guide.phaseKey==='#btn-add-atoms-allow-region'")
    assert not page.evaluate('guide.stepDone')
    editor.locator('#btn-add-atoms-allow-region').click(timeout=5000)


def test_insertion_fractional_preview_and_staged_positions(tutorial_page):
    import numpy as np

    page = tutorial_page
    _begin_oxygen_batch(page)
    editor = page.frame_locator('.document-pane:not([hidden])')
    assert editor.locator('#add-atoms-region-basis').input_value() == 'fractional'
    assert editor.locator('#add-atoms-region-basis').is_disabled()
    for key in ('xmin','xmax','ymin','ymax','zmin','zmax'):
        field = editor.locator('#add-atoms-' + key)
        assert field.input_value() == '' and field.get_attribute('placeholder') == 'None'
    editor.locator('#add-atoms-xmin').fill('0.2')
    editor.locator('#add-atoms-xmin').fill('')
    assert page.evaluate('guide.ctx.app.addAtomsRegions()[0].bounds') == [0,1,0,1,0,1]
    page.evaluate('''() => {
        const c=guide.ctx;
        for (const [k,v] of Object.entries({xmin:-200,xmax:200,ymin:.8,ymax:1.2,zmin:.3,zmax:1.2})) {
            c.setValue('#add-atoms-'+k,v);
        }
    }''')
    # A wrapped test box exercises the geometry without completing the
    # lesson, which asks for the narrow layer above the top Cu atoms.
    assert not page.evaluate('guide.stepDone')
    data = page.evaluate('''() => {
        const a=guide.ctx.app;
        const fills = a.renderer.addAtomsRegionGroup.children.filter(m=>!m.userData.cellEdgeInstances);
        return {cell:a.state.atoms.cell, pbc:a.state.atoms.pbc,
            vertices:fills.map(m=>Array.from(m.geometry.attributes.position.array))};
    }''')
    cell = np.array(data["cell"])
    assert abs(cell[1, 0]) > 1 and data["pbc"] == [True, True, False]
    assert len(data["vertices"]) == 2
    bounds = []
    for vertices in data["vertices"]:
        fractions = np.array(vertices).reshape((-1, 3)) @ np.linalg.inv(cell)
        bounds.append(np.stack((fractions.min(axis=0), fractions.max(axis=0))))
    np.testing.assert_allclose(sorted(bounds, key=lambda b: b[0, 1]),
                               [[[0, 0, .3], [1, .2, 1]], [[0, .8, .3], [1, 1, 1]]], atol=2e-6)
    page.evaluate("guide.ctx.setValue('#add-atoms-seed',2027)")
    editor.locator('#btn-add-atoms-scatter').click()
    page.wait_for_function("guide.ctx.app.addAtomsUI.active?.new_count===6")
    pos = page.evaluate("guide.ctx.app.state.atoms.positions.slice(-6)")
    f = np.array(pos) @ np.linalg.inv(cell)
    assert ((f >= 0) & (f <= 1)).all()
    assert (f[:, 2] >= .3).all() and ((f[:, 1] <= .2) | (f[:, 1] >= .8)).all()
    editor.locator('#btn-add-atoms-cancel').click()
    page.wait_for_function("guide.ctx.app.state.atoms.positions.length===144")


def test_placement_review_restores_real_prerequisites_and_finishes(tutorial_page):
    page = tutorial_page
    _open_exercise(page, "insertion.review")
    import numpy as np
    atoms = page.evaluate("guide.ctx.app.state.atoms")
    assert atoms["chemical_symbols"] == ["Cu"]*144 + ["O"]*100
    f = np.array(atoms["positions"]) @ np.linalg.inv(atoms["cell"])
    assert len(set(f[:144, 2].round(6))) == 4
    assert (f[144:, 2] > f[:144, 2].max()).all()
    assert ((f[144:, 2] >= .65-1e-6) & (f[144:, 2] <= .95+1e-6)).all()
    assert page.evaluate('''() => {
        const a=guide.ctx.app,s=a.addAtomsUI.active;
        return s.new_count===100 && s.cpu_threads>=1 && s.constrain_to_domain &&
            s.regions.every(r=>r.basis==='fractional') && s.regions.length===2 &&
            s.freeze_existing && !s.is_relaxing && a.relaxFrameCount()>1;
    }''')
    page.evaluate("guide.ctx.setValue('#frame-slider', 0)")
    page.wait_for_function("guide.stepDone")
    page.locator('[data-vg=next]').click()
    page.wait_for_function("guide.stepId()==='insertion.finish' && guide.state==='step'")
    page.frame_locator('.document-pane:not([hidden])').locator('#btn-add-atoms-finish').click()
    page.wait_for_function("guide.stepDone")
    assert page.evaluate('guide.ctx.app.state.atoms.positions.length') == 244


def test_displacements_style_and_synced_playback(tutorial_page):
    page = tutorial_page
    _open_exercise(page, "displacement.reference")
    assert page.evaluate("guide.lesson.steps.map(s=>s.id)") == ["show", "reference"]
    page.locator('[data-vg=showme]').click()
    page.wait_for_function("guide.stepDone && !guide.showing")
    stats = page.evaluate("guide.ctx.app.state.displacementStats")
    assert stats["matched"] == 60 and stats["reference_frame"] == 0 and stats["current_frame"] == 7
    import numpy as np
    from ase.io import read
    frames = read(DATA / "tutorial" / "C60_contraction.traj", ":")
    start, end = frames[0].positions, frames[-1].positions
    vectors = end - start
    assert ((start - start.mean(axis=0)) * vectors).sum(axis=1).max() < 0
    entries = page.evaluate("guide.ctx.app.renderer.displacementGroup.userData.entries")
    assert len(entries) == 60
    origins = np.array([e["start"] for e in entries])
    np.testing.assert_allclose([e["vector"] for e in entries], vectors, atol=1e-6)
    np.testing.assert_allclose(origins - origins.mean(axis=0), start - start.mean(axis=0), atol=1e-6)
    np.testing.assert_allclose(origins + vectors - origins.mean(axis=0), end - end.mean(axis=0), atol=1e-6)
    # Magnification remains available as a display control outside the lesson.
    page.evaluate("guide.ctx.setValue('#displacement-scale', 2.5)")
    page.wait_for_function("guide.ctx.app.state.display.displacementScale === 2.5")
    assert page.evaluate("guide.ctx.app.state.displacementStats.stats") == stats["stats"]
    for index in (2, 4, 6, 7):
        assert page.evaluate('''async i => {
            const a = guide.ctx.app;
            await a.loadFrame(i);
            return [a.state.atoms.metadata.current_frame, a.state.displacementStats.current_frame];
        }''', index) == [index, index]


def test_dual_timeline_lesson_switches_source_and_restores(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'create.timelines')
    editor = page.frame_locator('.document-pane:not([hidden])')
    assert not page.evaluate('guide.stepDone')
    assert editor.locator('#toast-container > :is(.toast.info,.toast.success)').count() == 0
    editor.locator('#timeline-source-select').select_option('loaded')
    page.wait_for_function("guide.stepDone && guide.ctx.app.state.displayedTimelineSource==='loaded'")
    assert editor.locator('#secondary-trajectory-row').get_attribute('data-source') == 'relax'
    assert editor.locator('#timeline-branch').is_visible()
    assert 'NaN' not in editor.locator('#timeline-branch path').get_attribute('d')
    assert page.evaluate('''async () => {
        const a = guide.ctx.app, t = a.state.relaxTrajectory;
        const final = t.frames.at(-1);
        await a.loadFrame(1 - t.sourceFrame);
        await a.loadFrame(t.sourceFrame);
        const shown = a.currentPositionsFromScene();
        return final.every((pos, i) => pos.every((x,j) => Math.abs(x - shown[i][j]) < 1e-6));
    }''')
    page.locator('[data-vg=next]').click()
    page.wait_for_function("guide.stepId()==='create.restore' && guide.state==='step'")
    editor.locator('#btn-exit-relax-mode').click()
    editor.locator('#relax-exit-restore').click()
    page.wait_for_function('guide.stepDone')
    assert page.evaluate('guide.ctx.app.relaxFrameCount()===0 && guide.ctx.app.loadedFrameCount()===2')


def test_different_oxygen_count_does_not_require_restart(tutorial_page):
    page = tutorial_page
    _open_exercise(page, "insertion.place")
    page.evaluate('''() => {
        guide.ctx.setValue('.add-atoms-entry-count','17');
        guide.ctx.click('#btn-add-atoms-scatter');
    }''')
    page.wait_for_function("guide.ctx.app.addAtomsUI.active?.new_count===17 && guide.stepDone")
    assert not page.locator('[data-vg-fix]').is_visible()
    page.locator('[data-vg=next]').click()
    page.wait_for_function("guide.stepId()==='insertion.relax' && guide.state==='step'")
    assert page.evaluate("guide.ctx.app.addAtomsUI.active.new_count") == 17
    assert page.evaluate("guide.ctx.$('#relax-steps').value") == "150"


def test_fractional_region_keyboard_move_scale_cancel(tutorial_page):
    import numpy as np

    page = tutorial_page
    _begin_oxygen_batch(page)
    region = "guide.ctx.app.addAtomsRegions()[0].bounds"
    initial = np.array(page.evaluate(region)).reshape(3, 2)
    cell = np.array(page.evaluate('guide.ctx.app.state.atoms.cell'))

    def transform(tool, value, confirm):
        page.evaluate("guide.ctx.focusViewport()")
        page.keyboard.press(tool)
        page.keyboard.press("y")
        page.keyboard.type(value)
        page.keyboard.press("Enter" if confirm else "Escape")
        page.wait_for_function("guide.ctx.app.transform.mode==='IDLE'")
        return np.array(page.evaluate(region)).reshape(3, 2)

    translated = transform("g", "1", True)
    np.testing.assert_allclose((translated - initial).T @ cell, [[0, 1, 0]]*2, atol=1e-8)
    np.testing.assert_allclose(transform("s", "2", False), translated, atol=1e-8)
    scaled = transform("s", "2", True)
    expected = translated.copy()
    expected[1] = 2 * translated[1] - translated[1].mean()
    np.testing.assert_allclose(scaled, expected, atol=1e-8)


def test_density_file_picker_checks_folder_before_loading(tutorial_page):
    page = tutorial_page
    page.evaluate("void guide.start('cdd.intro')")
    page.locator('[data-vg=start]').click(timeout=30000)
    page.wait_for_function("guide.state==='step' && guide.stepId()==='cdd.intro'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    add = editor.locator("#btn-volume-add")
    picker = page.locator(".vgx-picker")
    add.click()
    assert picker.locator("[data-name]").count() == 3
    picker.locator('[data-name="2_slab"]').dblclick()
    picker.locator('[data-name="CHGCAR"]').dblclick()
    assert not page.evaluate("guide.ctx.visible('#volume-import[open]')")
    assert page.evaluate("guide.ctx.app.volumetricDatasets().length") == 0
    picker.locator("[data-pick=back]").click()
    picker.locator("[data-pick=cancel]").click()
    assert not picker.is_visible()
    add.click()
    picker.locator('[data-name="1_total"]').dblclick()
    picker.locator('[data-name="CHGCAR"]').click()
    picker.locator("[data-pick=open]").click()
    page.wait_for_function("guide.ctx.visible('#volume-import[open]')", timeout=30000)
    assert not picker.is_visible()
    assert page.evaluate("guide.ctx.app.volumetricDatasets().length") == 0
    page.evaluate("""() => {
        const c=guide.ctx;
        c.setValue('#import-name','CO on Cu');
        c.setValue('#import-format','chgcar');
        c.setValue('#volume-import-precision','float64');
    }""")
    editor.locator("#volume-import [type=submit]").click()
    page.wait_for_function('guide.lmem.fields.length===1 && !guide.mem.pending', timeout=35000)
    assert not page.evaluate('guide.stepDone')
    assert page.evaluate('guide.stepId()') == 'cdd.intro'
    page.locator('.vg-checklist [data-complete]').wait_for()
    assert page.evaluate("guide.ctx.app.volumetricDatasets().length") == 1
    add.click()
    assert picker.locator('[data-name="2_slab"]').is_visible()


def test_cdd_2d_slice_through_co(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'cdd.slice')
    page.evaluate('''() => {
        guide.ctx.click('#btn-volume-plane-add');
        guide.ctx.click('[data-density-plane-axis="0"]');
        if (guide.ctx.$('#volume-open-section').getAttribute('aria-pressed') !== 'true')
            guide.ctx.click('#volume-open-section');
    }''')
    page.wait_for_function("guide.ctx.app.densityGraph.lastExport?.grid")
    # The default mid-cell plane misses the molecule even with the correct hkl.
    assert not page.evaluate('guide.stepDone || guide.step.done(guide.ctx)')
    page.evaluate('void guide.showMe()')
    page.wait_for_function('guide.stepDone && !guide.showing', timeout=45000)
    assert page.evaluate('''() => {
        const c = guide.ctx;
        return ['h','k','l'].map(v => Number(c.$('#volume-plane-'+v).value));
    }''') == [1, 0, 0]
    assert page.evaluate("guide.ctx.$('#volume-open-section').getAttribute('aria-pressed')") == 'true'
    assert page.evaluate("guide.ctx.visible('#density-graph-plot')")
    delta = page.evaluate("""() => {
        const app = guide.ctx.app, atoms = app.state.atoms;
        const id = app.densityGraph.current.id;
        const cut = app.state.volumetricPlanePayloads.get(id).header;
        return ['C','O'].map(s => atoms.positions[atoms.chemical_symbols.indexOf(s)][0] - cut.offset_angstrom);
    }""")
    assert delta == pytest.approx([0, 0], abs=1e-5)
    # A real pointer drag must not inherit the tall ratio of the original cell.
    page.wait_for_timeout(350)
    geo = """() => {
        const plot=guide.ctx.app.densityGraph.plot;
        const iframe=guide.ctx.frame.getBoundingClientRect();
        const r=plot.querySelector('.nsewdrag').getBoundingClientRect();
        const {xaxis:x,yaxis:y}=plot._fullLayout;
        return [r.left+iframe.left,r.top+iframe.top,r.width,r.height,
                x.range[1]-x.range[0],y.range[1]-y.range[0],Math.abs(x._m/y._m)];
    }"""
    l,t,w,h,dx,dy,_ = page.evaluate(geo)
    page.mouse.move(l+w*.10,t+h*.20)
    page.mouse.down()
    page.mouse.move(l+w*.90,t+h*.30,steps=12)
    page.mouse.up()
    page.wait_for_timeout(500)
    _,_,w2,h2,dx2,dy2,ratio = page.evaluate(geo)
    assert ratio == pytest.approx(1, rel=1e-5)
    assert dx2/dx == pytest.approx(.80, abs=.025)
    assert dy2/dy == pytest.approx(.10, abs=.012)
    assert w2/h2 == pytest.approx(dx2/dy2, rel=.02)
    # In periodic fill a plain drag pans. Shift-drag must allow a free box.
    page.evaluate("""() => {
        const c = guide.ctx, field = c.$('#density-graph-extent');
        field.value = 'periodic';
        field.dispatchEvent(new c.win.Event('change', {bubbles:true}));
    }""")
    page.wait_for_function("guide.ctx.app.densityGraph.plot._fullLayout.dragmode === 'pan'")
    page.wait_for_timeout(400)
    l,t,w,h,dx,dy,_ = page.evaluate(geo)
    page.keyboard.down("Shift")
    page.mouse.move(l+w*.10,t+h*.20)
    page.mouse.down()
    page.mouse.move(l+w*.90,t+h*.30,steps=12)
    page.mouse.up()
    page.keyboard.up("Shift")
    page.wait_for_timeout(500)
    _,_,w2,h2,dx2,dy2,ratio = page.evaluate(geo)
    assert ratio == pytest.approx(1, rel=1e-5)
    assert dx2/dx == pytest.approx(.80, abs=.025)
    assert dy2/dy == pytest.approx(.10, abs=.012)
    assert w2/h2 == pytest.approx(dx2/dy2, rel=.02)
    # A rectangular selection and a non-proportional resize must preserve Å per pixel.
    scales = page.evaluate("""async () => {
        const plot = guide.ctx.app.densityGraph.plot, P = guide.ctx.win.Plotly;
        const ratio = () => Math.abs(plot._fullLayout.xaxis._m / plot._fullLayout.yaxis._m);
        const results = [ratio()];
        await P.relayout(plot, {'xaxis.range':[.5, 5.5], 'yaxis.range':[13, 16]});
        results.push(ratio());
        await P.relayout(plot, {width: 420, height: 270});
        return [...results, ratio()];
    }""")
    assert scales == pytest.approx([1, 1, 1], rel=1e-5)


@pytest.mark.parametrize("from_ring", [False, True])
def test_path_drop_interpolate_and_trim(tutorial_page, from_ring):
    page = tutorial_page
    if from_ring:
        _open_exercise(page, "measure.longer")
        assert page.evaluate("guide.ctx.app.state.atoms.positions.length") == 21
        page.locator('[data-vg=next]').click()
    else:
        page.evaluate("void guide.start('path.endpoints')")
    page.wait_for_function("guide.state==='intro' && guide.introReady && guide.stepId()==='path.endpoints'")
    assert page.evaluate("guide.ws.tabs.size === 1 && !guide.ctx.app.state.atoms?.positions?.length")
    page.locator('[data-vg=start]').click()
    page.wait_for_function("guide.state==='step'")
    for name, count in (("endpoints", 2), ("interpolate", 5), ("trim", 2)):
        page.wait_for_function("name=>guide.state==='step' && guide.stepId()==='path.'+name", arg=name)
        page.locator('[data-vg=showme]').click()
        page.wait_for_function("guide.stepDone&&!guide.showing", timeout=45000)
        assert page.evaluate('guide.ctx.app.loadedFrameCount()') == count
        assert page.evaluate('guide.ctx.app.state.atoms.positions.length') == 28
        if name == "interpolate":
            assert page.evaluate('guide.ctx.app.state.atoms.metadata.interpolated_frames') == [1,2,3]
            page.wait_for_function('''() => {
                const panel = guide.ctx.$('#trajectory-panel').getBoundingClientRect();
                const top = guide.ctx.frame.getBoundingClientRect().top + panel.top;
                return guide.card.getBoundingClientRect().bottom <= top;
            }''')
            assert page.locator('.vg-ring:visible').count() == 0
            assert page.evaluate("""() => {
                const s=guide.ctx.$('#frame-slider'), c=s.nextElementSibling;
                const x=c.getBoundingClientRect(), y=s.getBoundingClientRect();
                const pixel=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;
                return Math.abs(x.top+x.height/2-y.top-y.height/2)<1 && pixel[1]>pixel[0]+40;
            }""")
            assert page.evaluate("""async () => {
                const app = guide.ctx.app;
                await app.loadFrame(2);
                return ['#val-energy', '#val-fmax'].map(s => guide.ctx.$(s).textContent);
            }""") == ['-', '-']
        if name != 'trim':
            page.locator('[data-vg=next]').click()


def test_next_skips_and_mini_resets_then_marker_context_copies_exact_frame(tutorial_page):
    page=tutorial_page
    _open_exercise(page,'open.play')
    page.locator('[data-vg=min]').click()
    mini = page.locator('.vg-mini')
    box = mini.bounding_box()
    assert box["x"] < 30 and box["y"] > 700
    page.evaluate('void guide.next()')
    _guide_step(page, "copy")
    assert not mini.is_visible() and page.locator('.vg-card').is_visible()
    editor=page.frame_locator('.document-pane:not([hidden])')
    slider=editor.locator('#frame-slider')
    box=slider.bounding_box()
    page.mouse.click(box['x']+box['width']-7,box['y']+box['height']/2,button='right')
    button=editor.locator('[data-command=copy-frame]')
    button.wait_for()
    assert '8' in button.inner_text()
    page.wait_for_function("!document.querySelector('.vg-ring:not([hidden])')")
    button.click()
    page.wait_for_function('guide.stepDone')
    assert page.evaluate('guide.ctx.app.loadedFrameCount()') == 1


def test_movie_step_clamps_until_repeat_is_enabled(tutorial_page):
    page=tutorial_page
    _open_exercise(page,'open.play')
    page.evaluate("window.a=guide.ctx.app; a.loadFrame(7)")
    page.evaluate("guide.ctx.focusViewport()")
    page.keyboard.press('Alt+ArrowRight')
    page.frame_locator('.document-pane:not([hidden])').locator('#btn-frame-next').click()
    page.evaluate('a.timelineStepQueue')
    assert page.evaluate('a.timelineFrameIndex()') == 7
    page.evaluate("guide.ctx.click('#btn-playback-loop')")
    page.evaluate("a.requestFrameStep(1)")
    assert page.evaluate('a.timelineFrameIndex()') == 0


def test_ring_drag_after_lost_release_and_sticky_transform_escape(tutorial_page):
    page=tutorial_page
    page.evaluate("guide.go(2,0,'back')")
    page.wait_for_function("guide.state==='step'")
    page.evaluate("window.a=guide.ctx.app; a.state.suppressNextPointerUp=true")
    page.wait_for_timeout(350)
    rect=page.locator('.vg-ring').first.bounding_box()
    for reverse in [False,True]:
        page.evaluate("guide.ctx.select([]);a.state.suppressNextPointerUp=true")
        corners=[(rect['x']-5,rect['y']-5),(rect['x']+rect['width']+5,rect['y']+rect['height']+5)]
        if reverse:
            corners.reverse()
        page.mouse.move(*corners[0])
        page.mouse.down()
        if reverse:
            page.evaluate('''() => {
                const canvas=a.renderer.domElement;
                if(canvas.hasPointerCapture(a.selectionPointerId)) canvas.releasePointerCapture(a.selectionPointerId);
            }''')
        page.mouse.move(*corners[1],steps=10)
        page.mouse.up()
        assert page.evaluate("guide.ctx.selected().length") == 10
    # Release over the inspector, then make another selection.
    page.mouse.move(rect['x']-5,rect['y']-5)
    page.mouse.down()
    page.mouse.move(1250,rect['y']+rect['height']+4,steps=12)
    page.mouse.up()
    assert page.evaluate("!a.state.isDragging && !guide.ctx.visible('#marquee') && guide.ctx.selected().length===10")
    editor=page.frame_locator('.document-pane:not([hidden])')
    for tool in ('move','rotate','scale'):
        editor.locator('#tool-'+tool).click()
        if tool!='scale':
            editor.locator('#'+tool+'-increment').fill('2')
        page.keyboard.press('Escape')
        assert editor.locator('#tool-'+tool).get_attribute('aria-pressed') == 'true'
        page.keyboard.press('Escape')
        assert editor.locator('#tool-'+tool).get_attribute('aria-pressed') == 'true'
        editor.locator('#tool-select').click()


def test_large_grids_survive_blob_storage_failure(tutorial_page):
    page = tutorial_page
    page.evaluate("""() => {
        const read = Response.prototype.blob;
        Response.prototype.blob = function() {
            if (this.url.includes('/api/tutorial/assets/')) throw new TypeError('Failed to fetch');
            return read.call(this);
        };
    }""")
    page.evaluate("void guide.start('planar.axis')")
    page.locator('[data-vg=start]').click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='planar.axis'")
    assert page.evaluate("guide.ctx.app.volumetricDatasets().length") == 1
    _open_exercise(page, 'cdd.calculate')
    assert page.evaluate("guide.ctx.app.volumetricDatasets().map(f=>f.name)") == [
        "CO on Cu", "Cu slab", "CO molecule"]
    assert not page.locator('[data-vg-retry]').count()


def test_camera_button_then_middle_drag_alone_shows_outline(tutorial_page):
    page = tutorial_page
    _open_exercise(page, 'export.camera-view')
    frame = page.frame_locator('.document-pane:not([hidden])')
    camera = frame.locator('#btn-render-area-from-view')
    camera.click()
    page.wait_for_function("guide.ctx.app.cameraViewActive")
    pose = page.evaluate("[guide.ctx.app.state.exportPreviewCamera,guide.ctx.app.renderer.camera.zoom]")
    x, y = page.evaluate("""() => {
        const pane = guide.ctx.frame.getBoundingClientRect();
        const view = guide.ctx.app.renderer.domElement.getBoundingClientRect();
        return [pane.x + view.x + view.width * .38, pane.y + view.y + view.height * .38];
    }""")
    page.mouse.move(x,y)
    page.mouse.down(button='middle')
    page.mouse.move(x+56,y+25,steps=6)
    # Inspect during the gesture, before a mouseup or any subsequent UI refresh.
    assert page.evaluate("guide.ctx.app.renderer.renderAreaGizmoGroup.visible")
    page.mouse.up(button='middle')
    assert page.evaluate("[guide.ctx.app.state.exportPreviewCamera,guide.ctx.app.renderer.camera.zoom]") == pose
    camera.click()
    page.wait_for_function("guide.ctx.app.cameraViewActive && !guide.ctx.app.renderer.renderAreaGizmoGroup.visible")


@pytest.mark.parametrize('width,height', [(1366,850),(2352,1300)])
def test_lammps_jump_close_reopen_and_next(tutorial_page,width,height):
    page = tutorial_page
    page.set_viewport_size(dict(width=width,height=height))
    _open_exercise(page, "lammps.types")
    editor = page.frame_locator(".document-pane:not([hidden])")
    assert page.locator("#lm-settings").count() == 0
    dialog = editor.locator("#lm-settings")
    assert dialog.is_visible()
    assert dialog.evaluate("d => parseFloat(getComputedStyle(d).borderRadius)") >= 8
    assert not page.locator("[data-vg-retry]").count()
    page.wait_for_function("""() => guide.ctx.doc.activeElement?.getAttribute('aria-label')==='Type 2 label'""",timeout=2500)
    for control in ("lm-cancel-x", "lm-cancel"):
        editor.locator("#"+control).click(timeout=5000)
        dialog.wait_for(state="detached", timeout=3000)
        page.locator("[data-vg-fix]").click(timeout=4000)
        dialog.wait_for(state="visible")
        assert not page.locator("[data-vg-retry]").count()
    for count, (number, label) in enumerate([(2, "O_light"), (3, "O_heavy")], start=1):
        field = editor.locator(f'[aria-label="Type {number} label"]')
        field.click(timeout=4000)
        assert field.evaluate('el => el.matches(":focus")')
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.type(label, delay=40)
        assert field.input_value() == label
        assert field.evaluate('el => el.matches(":focus")')
        page.wait_for_function("n => guide.card.querySelectorAll('.vg-checklist [data-complete]').length===n",arg=count)
        assert page.evaluate("guide.stepId()==='lammps.types' && !guide.stepDone")
    assert editor.locator('[aria-label="Type 3 mass"]').input_value() == "500"
    editor.locator('#lm-apply').click(timeout=5000)
    dialog.wait_for(state="detached",timeout=5000)
    page.wait_for_function("guide.stepDone", timeout=6000)
    assert page.evaluate("""() => {
        const a=guide.ctx.app.state.atoms;
        return a.labels.filter(x=>x==='O_light').length===48 &&
            a.labels.filter((x,i)=>x==='O_heavy' && a.masses[i]===500).length===16;
    }""")
    page.locator("[data-vg=next]").click()
    page.wait_for_function("guide.stepId()==='lammps.partial' && guide.state==='step'",timeout=8000)
    assert not page.locator('[data-vg-retry]').count()
    assert page.evaluate("guide.ctx.app.state.atoms.metadata.lammps_attachment")== "system.data"

def _assert_plot_clear(page, selector):
    page.wait_for_function("""selector => {
        const card=guide.card.getBoundingClientRect(), frame=guide.ctx.frame.getBoundingClientRect();
        const plot=guide.ctx.$(selector).getBoundingClientRect();
        return plot.width>0 && (card.right<=plot.x+frame.x || card.bottom<=plot.y+frame.y ||
            card.left>=plot.right+frame.x || card.top>=plot.bottom+frame.y);
    }""", arg=selector, timeout=4000)


def test_local_order_drag_and_dock(tutorial_page):
    page = tutorial_page
    _open_exercise(page, "crystallinity.inspect")
    editor = page.frame_locator(".document-pane:not([hidden])")
    window = editor.locator("#lc-floating")
    assert window.is_visible()
    _assert_plot_clear(page, "#lc-floating")
    plot = window.locator("#lc-plot")
    hist = window.locator("#lc-hist")
    assert hist.is_visible()
    assert page.evaluate("guide.ctx.app.crystallinity.series.length") == 41
    requests = []
    page.on('request', lambda req: requests.append(req.url) if '/analysis/crystallinity/' in req.url else None)
    box = plot.bounding_box()
    y = box["y"]+box["height"]/2
    def move(i):
        page.mouse.move(box["x"]+39+(box["width"]-54)*i/40, y, steps=5)
        page.wait_for_function("""i=>guide.ctx.app.crystallinity.current?.frame===i &&
            guide.ctx.$('#lc-plot').getAttribute('aria-valuenow')===String(i+1) &&
            Number(guide.ctx.$('#frame-slider').value)===i""", arg=i, timeout=5000)
    before = hist.evaluate("c=>c.toDataURL()")
    page.mouse.move(box["x"]+39,y)
    page.mouse.down()
    for i in (10, 25, 40, 20):
        move(i)
    page.mouse.up()
    assert before != hist.evaluate("c=>c.toDataURL()")
    _assert_plot_clear(page, '#lc-floating')
    window.locator('#lc-dock').click()
    assert window.is_hidden()
    assert editor.locator('#lc-panel #lc-hist').is_visible()
    editor.locator('#lc-plot').press("Home")
    page.wait_for_function("guide.ctx.app.crystallinity.current.frame===0", timeout=5000)
    editor.locator('#lc-float').click()
    assert window.is_visible()
    plot.press("End")
    page.wait_for_function("guide.ctx.app.crystallinity.current.frame===40", timeout=5000)
    plot.press("Home")
    page.wait_for_function("guide.ctx.app.crystallinity.current.frame===0", timeout=5000)
    editor.locator("#btn-play").click()
    page.wait_for_function("guide.ctx.app.crystallinity.current.frame>=2", timeout=7000)
    editor.locator("#btn-play").click()
    page.wait_for_function("""() => !guide.ctx.app.state.trajectoryTimer &&
        guide.ctx.app.crystallinity.current.frame+1===Number(guide.ctx.$('#lc-plot').getAttribute('aria-valuenow'))""")
    assert not requests
    editor.locator('#lc-clear').click()
    assert window.is_hidden()
    assert page.evaluate("!guide.ctx.app.renderer.crystallinityColors")
