"""Planes stay chosen while atoms are picked, and their offset follows those atoms."""
import numpy as np
import pytest
from ase import Atoms
from playwright.sync_api import sync_playwright

from tests.test_tutorial import isolated_preferences, tutorial_page  # noqa: F401
from v_ase.viewer import find_free_port, view
from v_ase.volumetric import VolumetricData

POSITIONS = np.array([[1.0, 2.0, 2.0], [1.6, 6.0, 3.0], [3.1, 4.0, 6.0], [9.2, 2.0, 7.0]])
ROW = '#volume-plane-list [data-plane-id]'
POINT = """i => {
    const app = window.__ASE_APP__, canvas = app.renderer.renderer.domElement.getBoundingClientRect();
    const p = app.renderer.atomMeshByIndex.get(i).getWorldPosition(app.renderer.camera.position.clone()).project(app.renderer.camera);
    return [canvas.left + (p.x + 1) * canvas.width / 2, canvas.top + (1 - p.y) * canvas.height / 2];
}"""


@pytest.fixture
def field_page():
    # The last atom is unwrapped: x = 9.2 in an 8 Å cell.
    atoms = Atoms('H4', positions=POSITIONS, cell=[8, 8, 8], pbc=True)
    values = np.random.default_rng(4).random((8, 8, 8))
    field = VolumetricData(name='charge', values=values, cell=atoms.cell.array, pbc=atoms.pbc, quantity='density')
    editor = view(atoms, notebook=True, block=False, port=find_free_port(),
                  close_on_disconnect=False, volumetric_datasets=[field])
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 1400, 'height': 1000})
            page.goto(editor.url)
            page.wait_for_function('window.__ASE_APP__?.volumetricDatasets()?.length === 1')
            page.evaluate("""() => { const app = window.__ASE_APP__;
                app.state.display.showVolumetric = false; app.refreshVolumeLayers();
                app.openEditorRoute('volumetric'); }""")
            yield page
            browser.close()
    finally:
        editor.close()


def offset(page, row=0):
    return page.evaluate('i => window.__ASE_APP__.volumetricPlanes()[i].offsetAngstrom', row)


def pick(page, *indices):
    for n, index in enumerate(indices):
        x, y = page.evaluate(POINT, index)
        if n:
            page.keyboard.down('Shift')
        page.mouse.click(x, y)
        if n:
            page.keyboard.up('Shift')
    assert sorted(page.evaluate('window.__ASE_APP__.selectedAtomIndices()')) == sorted(indices)


def test_offset_is_fitted_to_atoms_picked_after_the_plane(field_page):
    page = field_page
    page.click('#btn-volume-plane-add')
    page.click('[data-density-plane-axis="0"]')
    page.click('#volume-plane-fit-offset')
    page.get_by_text('Select one or more atoms first.').wait_for()
    assert offset(page) == pytest.approx(4)
    for chosen in ([0], [0, 1], [0, 1, 2]):
        pick(page, *chosen)
        # The plane remains the one the panel edits, and G belongs to the atoms.
        assert page.locator(ROW).get_attribute('aria-selected') == 'true'
        assert page.evaluate('window.__ASE_APP__.state.selectedVolumetricPlanes.size') == 0
        page.click('#volume-plane-fit-offset')
        assert offset(page) == pytest.approx(POSITIONS[chosen, 0].mean(), abs=1e-6)
        assert page.evaluate('window.__ASE_APP__.volumetricPlanes()[0].hkl') == [1, 0, 0]
        assert float(page.locator('#volume-plane-offset').input_value()) == pytest.approx(POSITIONS[chosen, 0].mean(), abs=1e-6)
    fill = page.evaluate("parseFloat(document.getElementById('volume-plane-offset-slider').style.getPropertyValue('--range-fill'))")
    assert fill == pytest.approx(POSITIONS[:3, 0].mean() / 8 * 100, abs=.01)
    rms = POSITIONS[:3, 0].std()
    page.get_by_text(f'Offset fitted to 3 atoms · RMS distance {rms:.3g} Å').wait_for()
    page.wait_for_function("""want => { const app = window.__ASE_APP__, plane = app.volumetricPlanes()[0];
        return Math.abs(app.state.volumetricPlanePayloads.get(plane.id)?.header.offset_angstrom - want) < 1e-5; }""",
        arg=POSITIONS[:3, 0].mean())
    # The best plane of fixed direction: no other offset is closer.
    found = offset(page)
    cost = lambda d: ((POSITIONS[:3, 0] - d) ** 2).sum()
    assert cost(found) < min(cost(found - .01), cost(found + .01))


def test_offset_uses_the_equivalent_plane_for_atoms_outside_the_cell(field_page):
    page = field_page
    page.click('#btn-volume-plane-add')
    page.click('[data-density-plane-axis="0"]')
    page.evaluate('window.__ASE_APP__.applySelectionAction({references:[3]})')
    page.click('#volume-plane-fit-offset')
    assert offset(page) == pytest.approx(1.2, abs=1e-6)


def test_remove_follows_the_highlight_and_the_eye_only_hides(field_page):
    page = field_page
    for _ in range(3):
        page.click('#btn-volume-plane-add')
    rows = page.locator(ROW)
    names = lambda: page.evaluate('window.__ASE_APP__.volumetricPlanes().map(p => p.name)')
    lit = lambda: [r.get_attribute('aria-selected') == 'true' for r in rows.all()]
    assert names() == ['Plane 1', 'Plane 2', 'Plane 3'] and lit() == [False, False, True]
    eye = rows.nth(0).locator('.scene-visibility')
    eye.click()
    assert lit() == [False, False, True]
    assert page.evaluate('window.__ASE_APP__.volumetricPlanes().map(p => p.visible)') == [False, True, True]
    scene = page.evaluate("""() => { const app = window.__ASE_APP__;
        return document.querySelector(`[data-scene-visibility="plane:${app.volumetricPlanes()[0].id}"]`).checked; }""")
    assert scene is False
    rows.nth(1).click()
    assert lit() == [False, True, False]
    page.locator('#chk-volume-plane-visible').uncheck()
    assert not rows.nth(1).locator('input').is_checked()
    rows.nth(1).locator('.scene-visibility').click()
    assert page.locator('#chk-volume-plane-visible').is_checked()
    # Atoms picked afterwards do not change what Remove selected removes.
    pick(page, 0)
    assert lit() == [False, True, False] and page.locator('#btn-volume-plane-remove').is_enabled()
    page.click('#btn-volume-plane-remove')
    assert names() == ['Plane 1', 'Plane 3'] and lit() == [False, False]
    assert page.locator('#btn-volume-plane-remove').is_disabled()
    rows.nth(0).click()
    rows.nth(1).click(modifiers=['Shift'])
    assert lit() == [True, True]
    rows.nth(0).focus()
    page.keyboard.press('Enter')
    assert lit() == [True, False]


def test_empty_space_returns_from_atoms_to_the_plane_then_clears_it(field_page):
    page = field_page
    page.click('#btn-volume-plane-add')
    page.evaluate("window.__ASE_APP__.setVolumetricPlanesVisible(window.__ASE_APP__.volumetricPlanes(), false)")
    pick(page, 0)
    box = page.locator('#app-viewport canvas').first.bounding_box()
    empty = (box['x'] + box['width'] * .5, box['y'] + box['height'] - 25)
    page.mouse.click(*empty)
    assert page.evaluate('[window.__ASE_APP__.selectionCount(), window.__ASE_APP__.state.selectedVolumetricPlanes.size]') == [0, 1]
    page.wait_for_timeout(400)
    page.mouse.click(*empty)
    assert page.locator(ROW).get_attribute('aria-selected') == 'false'
    assert page.locator('#btn-volume-plane-remove').is_disabled()
    assert not page.locator('#volume-plane-editor').is_visible()


def test_ai_places_planes_through_atoms(field_page):
    result = field_page.evaluate("""async () => {
        const app = window.__ASE_APP__, datasetId = app.volumetricDatasets()[0].id, ai = window.v_aseAI;
        await ai.apply({operation:{name:'add-volumetric-plane', datasetId, hkl:[1,0,0], throughIndices:[0,1]}});
        const plane = app.volumetricPlanes()[0], added = plane.offsetAngstrom;
        await ai.apply({operation:{name:'update-volumetric-planes', planeIds:[plane.id], hkl:[0,1,0], throughIndices:[0,1,2]}});
        const updated = plane.offsetAngstrom, errors = [];
        for (const patch of [{throughIndices:[9]}, {throughIndices:[0], offsetAngstrom:1}]) {
            try { await ai.apply({operation:{name:'update-volumetric-planes', planeIds:[plane.id], ...patch}}); }
            catch (error) { errors.push(error.message); }
        }
        return {added, updated, after: plane.offsetAngstrom, errors: errors.length};
    }""")
    assert result['added'] == pytest.approx(1.3, abs=1e-6)
    assert result['updated'] == pytest.approx(4, abs=1e-4)
    assert result['after'] == result['updated'] and result['errors'] == 2


@pytest.mark.parametrize('width,height', [(1100, 672), (1366, 850), (1854, 1186), (2352, 1300)])
@pytest.mark.parametrize('step', ['create.single', 'measure.angle'])
def test_tutorial_card_leaves_the_toolbar_and_its_arrow_in_view(tutorial_page, width, height, step):  # noqa: F811
    page = tutorial_page
    page.set_viewport_size({'width': width, 'height': height})
    page.evaluate('id => {void guide.start(id)}', step)
    page.wait_for_function("id => guide.state === 'intro' || guide.state === 'step' && guide.stepId() === id", arg=step)
    if page.evaluate("guide.state === 'intro'"):
        page.locator('[data-vg=start]').click()
    page.wait_for_function("id => guide.state === 'step' && guide.stepId() === id", arg=step)
    page.wait_for_function("guide.resolve('#viewport-tools').length && !guide.arrow.hidden", timeout=15000)
    page.wait_for_timeout(500)
    card, bar, arrow, tool = page.evaluate("""() => {
        const box = r => [r.x, r.y, r.x + (r.w ?? r.width), r.y + (r.h ?? r.height)];
        return [box(guide.card.getBoundingClientRect()), box(guide.resolve('#viewport-tools')[0]),
            box(guide.arrow.getBoundingClientRect()), box(guide.resolve(guide.step.target, {primary:true})[0])];
    }""")
    apart = lambda a, b: a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
    assert apart(card, bar) and apart(card, arrow)
    assert arrow[0] >= tool[2] and abs((arrow[1] + arrow[3]) / 2 - (tool[1] + tool[3]) / 2) < 3
