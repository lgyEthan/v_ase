"""Exercise the shared cell controls and rendered annotations in Chromium."""
import numpy as np
import pytest
from ase import Atoms
from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright

from tests.ui_navigation import open_editor_route
from v_ase.viewer import find_free_port, view


def test_cell_annotations_and_camera_measurement(tmp_path):
    atoms = Atoms("CuOCu", positions=[[0.6, 0.6, 0.6], [2, 2, 0.8], [3.8, 1.4, 0.5]],
                  cell=[[4, 1, 1], [0, 5, 1], [0, 0, 5]], pbc=True)
    editor = view([atoms, atoms.copy()], notebook=True, open_browser=False, block=False,
                  port=find_free_port(), close_on_disconnect=False, viz_only=False, initial_frame=0)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 950})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            expect(page.locator("#camera-rotation-toggle")).to_have_attribute("aria-expanded", "true")
            camera = page.get_by_role("button", name="Camera view", exact=True)
            expect(camera).to_have_attribute("aria-pressed", "false")
            expect(camera).to_have_text("")
            expect(camera).to_have_attribute("title", "Enter camera view")
            expect(camera).to_have_css("background-color", "rgba(0, 0, 0, 0)")
            toolbar = page.locator("#viewport-camera-tools")
            assert toolbar.evaluate("""bar => {
                const rows = [...bar.querySelectorAll('button, select')].map(node => {
                    const rect = node.getBoundingClientRect();
                    return rect.top + rect.height / 2;
                });
                return Math.max(...rows) - Math.min(...rows) < 2;
            }""")
            expect(page.locator(".lattice-annotation-axis").first).to_be_attached()
            expect(page.locator("[data-lattice-compass]")).to_have_count(1)
            angle_arc = page.locator(".lattice-angle-arc")
            assert float(angle_arc.get_attribute("data-angle-degrees")) == pytest.approx(np.degrees(np.arctan2(np.sqrt(2), 4)))

            open_editor_route(page, "cell-replication")
            assert float(page.locator('[data-lattice-parameter="a"]').inner_text()) == pytest.approx(np.sqrt(18), rel=1e-5)
            page.screenshot(path=tmp_path / "cell-panel.png")
            page.locator('[data-panel="cell-replication"] [data-align-cell]').click()
            expect(page.locator("#modal-confirm-action")).to_have_text("Align cell")
            page.locator("#modal-cancel-confirm").click()
            open_editor_route(page, "appearance")
            page.select_option("#atom-index-label-mode", "index")
            expect(page.locator("#atom-index-numbering")).to_have_value("ase")
            expect(page.locator(".atom-index-annotation")).to_have_text(["0", "1", "2"])
            assert page.locator('.atom-index-annotation[data-atom-index="0"]').evaluate("""label => {
                const r = window.__ASE_APP__.renderer;
                const p = r.atomMeshByIndex.get(0).position.clone().project(r.camera);
                const {width, height} = r.containerSize();
                return Math.abs(+label.getAttribute('x') - (p.x + 1) * width / 2) < 0.1
                    && Math.abs(+label.getAttribute('y') - (1 - p.y) * height / 2) < 0.1;
            }""")
            page.select_option("#atom-index-label-mode", "symbol")
            expect(page.locator("#atom-index-numbering")).to_have_value("element")
            expect(page.locator(".atom-index-annotation")).to_have_text(["Cu 0", "O 0", "Cu 1"])
            page.select_option("#atom-index-numbering", "ase")
            expect(page.locator(".atom-index-annotation")).to_have_text(["Cu 0", "O 1", "Cu 2"])
            page.select_option("#atom-index-label-mode", "index")
            expect(page.locator("#atom-index-numbering")).to_have_value("ase")
            page.select_option("#atom-index-label-mode", "symbol")
            expect(page.locator("#atom-index-numbering")).to_have_value("element")
            page.evaluate("window.__ASE_APP__.applyDesignSettings({display: {atomIndexLabels: 'symbol', atomIndexNumbering: 'ase'}})")
            expect(page.locator(".atom-index-annotation")).to_have_text(["Cu 0", "O 1", "Cu 2"])
            page.check("#chk-atom-colorscale")
            page.select_option("#atom-colorscale-field", "index")
            page.wait_for_function("window.__ASE_APP__.renderer.atomColorScaleColors?.length === 3")

            camera.click()
            page.mouse.move(1, 1)
            expect(camera).to_have_attribute("aria-pressed", "true")
            expect(camera).to_have_text("")
            expect(camera).to_have_attribute("title", "Exit camera view")
            assert camera.evaluate("""button => {
                const style = getComputedStyle(button);
                const swatch = document.createElement('div');
                swatch.style.background = 'var(--ui-accent)';
                swatch.style.color = 'var(--ui-on-accent)';
                button.append(swatch);
                const theme = getComputedStyle(swatch);
                const matches = style.backgroundColor === theme.backgroundColor && style.color === theme.color;
                swatch.remove();
                return matches;
            }""")
            toolbar.screenshot(path=tmp_path / "camera-active.png")
            point = lambda index: page.evaluate("""index => {
                const app = window.__ASE_APP__, renderer = app.renderer;
                const rect = renderer.domElement.getBoundingClientRect();
                const p = renderer.atomMeshByIndex.get(index).position.clone().project(renderer.camera);
                return [rect.left + (p.x + 1) * rect.width / 2, rect.top + (1 - p.y) * rect.height / 2];
            }""", index)
            page.mouse.click(*point(0))
            expect(page.locator(".measure-atom-badge")).to_have_count(0)
            page.keyboard.down("Shift")
            page.mouse.click(*point(1))
            page.keyboard.up("Shift")
            expect(page.locator(".measure-connector")).to_have_count(1)
            with page.expect_download() as rendered:
                page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const options = app.currentImageExportProfile().options;
                const jpg = await app.renderOptimizedImage(700, 520, options, 'png');
                const link = document.createElement('a');
                link.href = URL.createObjectURL(jpg);
                link.download = 'measure.png';
                link.click();
                }""")
            rendered.value.save_as(tmp_path / "measure.png")
            with page.expect_download() as plain:
                page.evaluate("""async () => {
                    const app = window.__ASE_APP__;
                    const blob = await app.renderer.exportPNGBlob(700, 520, app.currentImageExportProfile().options);
                    const link = document.createElement('a');
                    link.download = 'plain.png';
                    link.href = URL.createObjectURL(blob);
                    link.click();
                }""")
            plain.value.save_as(tmp_path / "plain.png")
            with Image.open(tmp_path / "measure.png") as annotated, Image.open(tmp_path / "plain.png") as base:
                assert ImageChops.difference(annotated.convert('RGB'), base.convert('RGB')).getbbox()
            page.keyboard.down("Shift")
            page.mouse.click(*point(2))
            page.keyboard.up("Shift")
            expect(page.locator("#measurement-overlay")).to_have_attribute("data-measure-kind", "angle")
            page.mouse.click(*point(1))
            assert page.evaluate("window.__ASE_APP__.selectionEntries().map(ref => ref.index)") == [1]
            expect(page.locator(".measure-atom-badge")).to_have_count(0)
            page.locator("[data-camera-preset=front]").click()
            page.mouse.move(1, 1)
            expect(camera).to_have_attribute("aria-pressed", "false")
            expect(camera).to_have_attribute("title", "Enter camera view")
            expect(camera).to_have_css("background-color", "rgba(0, 0, 0, 0)")
            toolbar.screenshot(path=tmp_path / "camera-inactive.png")
            saved_camera = page.evaluate("window.__ASE_APP__.state.exportPreviewCamera")
            camera.click()
            expect(camera).to_have_attribute("aria-pressed", "true")
            stage = page.locator("#app-viewport").bounding_box()
            page.mouse.move(stage["x"] + stage["width"] * 0.75, stage["y"] + stage["height"] * 0.55)
            page.mouse.wheel(0, 180)
            expect(camera).to_have_attribute("aria-pressed", "false")
            assert page.evaluate("window.__ASE_APP__.state.exportPreviewCamera") == saved_camera
            page.locator("[data-camera-preset=front]").click()
            page.locator("#tool-measure").click()
            expect(page.locator("canvas[data-viewport-tool='measure']")).to_be_attached()
            assert "data:image/svg+xml" in page.locator("canvas[data-viewport-tool='measure']").evaluate(
                "canvas => getComputedStyle(canvas).cursor")
            # Retain the existing a1, then close the loop at the same ASE index.
            page.mouse.click(*point(0))
            page.mouse.click(*point(2))
            page.mouse.click(*point(1))
            expect(page.locator("[data-measure-value=distance]")).to_have_count(3)
            expect(page.locator("[data-measure-value=angle]")).to_have_count(2)
            expect(page.locator("[data-measure-value=torsion]")).to_have_count(1)
            expect(page.locator(".measure-atom-badge")).to_have_count(3)
            assert "Torsion a1–a2–a3–a1" in page.locator("#selected-measure").inner_text()
            page.screenshot(path=tmp_path / "measurement-path.png")
            page.mouse.click(*point(0))
            expect(page.locator("[data-measure-value=distance]")).to_have_count(4)
            expect(page.locator("[data-measure-value=angle]")).to_have_count(3)
            expect(page.locator("[data-measure-value=torsion]")).to_have_count(0)
            x, y = point(0)
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 40, y + 35, steps=10)
            expect(page.locator("#marquee")).to_be_hidden()
            page.mouse.up()
            expect(page.get_by_text("Use Select atoms to drag in the viewport.", exact=True)).to_be_visible()
            expect(page.locator("[data-measure-value=distance]")).to_have_count(4)
            page.keyboard.press("Escape")
            page.mouse.click(*point(0))
            page.keyboard.down("Shift")
            page.mouse.click(*point(2))
            page.mouse.click(*point(2))
            page.keyboard.up("Shift")
            assert page.evaluate("window.__ASE_APP__.selectionEntries().map(ref => ref.index)") == [0]
            open_editor_route(page, "view")
            page.select_option("#lattice-axes-mode", "off")
            expect(page.locator(".lattice-annotation-axis")).to_have_count(0)
            page.select_option("#lattice-axes-mode", "auto")
            angle = page.locator("#lattice-angle-action")
            angle.click(button="right")
            expect(page.get_by_role("menuitem", name="Align a with +X and ab with XY…")).to_be_visible()
            page.get_by_role("menuitem", name="Align a with +X and ab with XY…").click()
            page.locator("#modal-confirm-action").click()
            page.wait_for_function("Math.abs(window.__ASE_APP__.state.atoms.cell[0][1]) < 1e-12")
            expect(page.locator(".lattice-annotation-axis")).to_have_count(0)
            assert not errors
            browser.close()
    finally:
        editor.close()
