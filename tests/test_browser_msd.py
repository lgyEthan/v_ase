"""Run the live Displacements route. No remote data or local user settings needed."""

from ase import Atoms
from playwright.sync_api import expect, sync_playwright
from tests.ui_navigation import open_editor_route
from v_ase.io import set_atom_labels
from v_ase.viewer import find_free_port, view


def test_msd_cohorts_timing_bounds_and_cursor(tmp_path, monkeypatch):
    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path / "config"))
    frames = []
    for i in range(41):
        atom = Atoms("Li2O", positions=[[i**0.5, 0, 0], [0, 3, 0], [0, 0, 5]])
        set_atom_labels(atom, ["Li1", "Li2", "O"])
        frames.append(atom)
    editor = view(
        frames,
        notebook=False,
        open_browser=False,
        block=False,
        port=find_free_port(),
        close_on_disconnect=False,
        viz_only=True,
        document_name="msd.traj",
    )
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True)
            page = b.new_page(viewport={"width": 1370, "height": 850})
            page.set_default_timeout(9000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(editor.url)
            page.locator('.vg-launch [data-l="later"]').click()
            pane = page.locator("iframe").first
            pane.wait_for()
            f = pane.element_handle().content_frame()
            f.wait_for_function("window.__ASE_APP__?.workspaceRecoveryAcknowledged")
            f.evaluate("window.v_aseI18n.apply('en')")
            open_editor_route(f, "displacement")

            def field(name):
                return f.locator("#msd-" + name)

            def ready():
                expect(field("csv")).to_be_enabled()

            def value(name, val):
                field(name).fill(val)
                field(name).press("Tab")

            field("origins").select_option("first")
            field("axes").select_option("x")
            field("open").click()
            ready()
            expect(field("cohort")).to_contain_text("3 atoms")
            expect(field("range")).to_be_hidden()
            expect(field("result")).to_be_hidden()
            expect(field("enable-fit")).not_to_be_checked()
            field("enable-fit").check()
            ready()
            expect(field("start")).to_have_value("1")
            expect(field("end")).to_have_value("41")
            value("start", "2")
            value("end", "20")
            ready()
            expect(field("result")).to_contain_text("D unavailable")
            value("dt", "20")
            ready()
            expect(field("result")).to_contain_text("8.3333e-4")
            field("scope").select_option("label")
            field("label").select_option("Li1")
            ready()
            expect(field("result")).to_contain_text("2.5000e-3")
            field("scope").select_option("indices")
            value("indices", "0-1")
            ready()
            expect(field("result")).to_contain_text("1.2500e-3")
            value("indices", "0,0")
            expect(field("csv")).to_be_disabled()
            expect(field("status")).to_contain_text("more than once")
            value("indices", "0")
            ready()
            expect(field("result")).to_contain_text("2.5000e-3")
            f.evaluate("() => {window.__ASE_APP__.state.selected = [0,1];}")
            field("scope").select_option("selection")
            ready()
            expect(field("result")).to_contain_text("1.2500e-3")
            graph = field("plot").locator("canvas")
            graph.press("End")
            expect(graph).to_have_attribute("aria-valuenow", "41")
            graph.press("ArrowLeft")
            expect(graph).to_have_attribute("aria-valuenow", "40")
            expect(field("start")).to_have_value("2")
            expect(field("end")).to_have_value("20")
            value("end", "3")
            expect(field("status")).to_contain_text("at least three")
            expect(field("csv")).to_be_disabled()
            value("end", "21")
            ready()
            field("clear").click()
            ready()
            expect(field("start")).to_have_value("1")
            expect(field("end")).to_have_value("41")
            field("enable-fit").uncheck()
            ready()
            expect(field("result")).to_be_hidden()
            expect(field("plot")).to_be_visible()
            field("close").click()
            expect(field("plot")).to_be_hidden()
            assert not errors, errors
            b.close()
    finally:
        editor.close()
