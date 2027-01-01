"""Capture the whole-window guide pictures that no other capture script covers.

These pictures show the version beside the v_ase logo, so retake them in every
release. Runs headless and never changes the input files.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

from ase import Atoms
from ase.io import read
from playwright.sync_api import sync_playwright

from capture_readme_screenshots import (
    ROOT, open_editor_route, open_scene, set_display,
)

ASSETS = ROOT / "docs/assets"
EXAMPLES = ASSETS / "examples"
APP = "window.__V_ASE_APP__"


def shot(page, name, *, keep_pointer=False):
    if not keep_pointer:
        page.mouse.move(3, 3)
    page.wait_for_timeout(700)
    page.screenshot(path=str(ASSETS / f"{name}.png"), animations="disabled")
    print(name, flush=True)


def interfaces(browser):
    """Graphene on WSe2 at 0 degrees and on WS2 at 30 degrees."""
    for host, area, match in (("WSe2", 16, "0° · 86 atoms"), ("WS2", 27, "30° · 150 atoms")):
        editor, page = open_scene(browser, read(EXAMPLES / f"{host}-host.extxyz"), show_bonds=True)
        try:
            page.set_viewport_size({"width": 1600, "height": 1040})
            set_display(page, {"showGrid": False, "showAxes": False, "atomRadiusScale": 0.55})
            open_editor_route(page, "build-match")
            page.check("#chk-commensurate-guide")
            page.set_input_files("#commensurate-guest-file", str(EXAMPLES / "graphene-guest.extxyz"))
            page.wait_for_function(f"{APP}.state.display.commensurateMode === 'host-guest'")
            for field, value in (("max-area", area), ("strain", 1.5)):
                page.fill(f"#commensurate-{field}", str(value))
                page.locator(f"#commensurate-{field}").blur()
            option = page.locator("#commensurate-candidate option", has_text=match)
            option.first.wait_for(state="attached", timeout=60000)
            page.select_option("#commensurate-candidate", option.first.get_attribute("value"))
            page.select_option("#commensurate-preview-mode", "matched")
            atoms = match.split(" · ")[1]
            page.wait_for_function(
                "text => document.querySelector('#commensurate-status').textContent.includes(text)",
                arg=atoms.replace(" atoms", " preview atoms"), timeout=60000)
            page.evaluate(f"{APP}.closeAnalysisDrawer()")
            page.locator('[data-camera-preset="top"]').first.click()
            page.wait_for_timeout(600)
            page.click("#btn-fit-commensurate-preview")
            page.evaluate("document.querySelector('#commensurate-candidate').scrollIntoView({block: 'start'})")
            page.evaluate("document.querySelector('#inspector-content').scrollTop -= 170")
            shot(page, f"{host}-match")
            page.click("#btn-apply-commensurate-cell")
            confirm = page.locator("#modal-confirm-action")
            page.wait_for_timeout(500)
            if confirm.is_visible():
                confirm.click()
            page.wait_for_function(f"n => {APP}.state.atoms.positions.length === n",
                                   arg=int(atoms.split()[0]), timeout=60000)
            page.locator('[data-camera-preset="front"]').first.click()
            page.wait_for_timeout(600)
            page.evaluate(f"""() => {{
                const r = {APP}.renderer;
                r.fitCameraToStructure();
                r.renderNow();
            }}""")
            shot(page, f"{host}-side")
        finally:
            page.close()
            editor.close()


def polyhedra(browser):
    editor, page = open_scene(browser, read(EXAMPLES / "TiO4N2.extxyz"), show_bonds=True, viz_only=True)
    try:
        page.set_viewport_size({"width": 1440, "height": 960})
        open_editor_route(page, "polyhedra")
        page.check("#poly-enabled")
        page.wait_for_function("document.querySelector('#poly-breakdown').textContent.includes('CN 6')")
        page.click("#poly-results > summary")
        page.wait_for_function("document.querySelector('#poly-measurements').textContent.includes('octahedron')")
        page.evaluate("document.querySelector('#inspector-content').scrollTop = 0")
        shot(page, "polyhedra-site")
    finally:
        page.close()
        editor.close()


def compass(browser):
    atoms = Atoms("CuOCu", positions=[[0.6, 0.6, 0.6], [2, 2, 0.8], [3.8, 1.4, 0.5]],
                  cell=[[4, 1, 1], [0, 5, 1], [0, 0, 5]], pbc=True)
    editor, page = open_scene(browser, [atoms, atoms.copy()], show_bonds=True)
    try:
        page.set_viewport_size({"width": 1440, "height": 950})
        open_editor_route(page, "cell-replication")
        page.locator("[data-lattice-compass]").wait_for()
        shot(page, "lattice-compass")
    finally:
        page.close()
        editor.close()


def workspace(editor_pages):
    """The LAMMPS notice and a frame's context menu, both in the tabbed workspace."""
    page = next(editor_pages)
    page.set_default_timeout(45000)
    page.set_viewport_size({"width": 1440, "height": 940})
    page.evaluate("void guide.start('open.copy')")
    page.wait_for_function("guide.state === 'step' && guide.stepId() === 'open.copy'")
    page.locator("[data-vg=min]").click()
    editor = page.frame_locator(".document-pane:not([hidden])")
    slider = editor.locator("#frame-slider").bounding_box()
    # Frame 4 of 8: the dots run from 7 px inside each end of the track.
    page.mouse.click(slider["x"] + 7 + (slider["width"] - 14) * 3 / 7,
                     slider["y"] + slider["height"] / 2, button="right")
    item = editor.locator("[data-command=copy-frame]")
    item.wait_for()
    assert "4" in item.inner_text(), item.inner_text()
    item.hover()
    shot(page, "surface-analysis/copy-frame", keep_pointer=True)


def lammps(browser):
    from v_ase.viewer import find_free_port, view
    editor = view([Atoms("He", positions=[[0, 0, 0]])], notebook=False, open_browser=False, block=False,
                  port=find_free_port(), close_on_disconnect=False, viz_only=True, document_name="before.traj")
    page = browser.new_page(viewport={"width": 1100, "height": 920})
    try:
        page.goto(editor.url)
        page.locator('.vg-launch [data-l="later"]').click()
        frame = page.locator("iframe").first.element_handle().content_frame()
        frame.wait_for_function("window.__ASE_APP__?.workspaceRecoveryAcknowledged")
        frame.locator("#structure-file").set_input_files(str(EXAMPLES / "lammpstrj/sample.lammpstrj"))
        frame.wait_for_selector("#open-file-confirm")
        frame.click("#open-file-confirm")
        page.wait_for_function('document.querySelectorAll("iframe").length === 2')
        frame = page.locator("iframe").last.element_handle().content_frame()
        frame.wait_for_selector("#lm-notice")
        frame.wait_for_function("window.__ASE_APP__?.collaborationReady")
        page.wait_for_timeout(1000)
        shot(page, "examples/lammpstrj/notice")
    finally:
        page.close()
        editor.close()


TASKS = {"interfaces": interfaces, "polyhedra": polyhedra, "compass": compass, "lammps": lammps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", default=[*TASKS, "copy-frame"])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as config:
        os.environ["V_ASE_CONFIG_DIR"] = config
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                for name, task in TASKS.items():
                    if name in args.tasks:
                        task(browser)
            finally:
                browser.close()
        if "copy-frame" in args.tasks:
            sys.path.insert(0, str(ROOT))
            from tests.test_tutorial import tutorial_page
            pages = tutorial_page.__wrapped__(None)
            try:
                workspace(pages)
            finally:
                pages.close()


if __name__ == "__main__":
    main()
