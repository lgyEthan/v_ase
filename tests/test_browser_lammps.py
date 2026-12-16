from pathlib import Path
from ase import Atoms
from playwright.sync_api import expect, sync_playwright
from v_ase.viewer import view, find_free_port
from tests.ui_navigation import open_editor_route


ROOT = Path(__file__).resolve().parents[1]


def test_lammps_attach_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path))
    W = tmp_path
    editor = view(
        [Atoms("He", positions=[[0, 0, 0]])],
        notebook=False,
        open_browser=False,
        block=False,
        port=find_free_port(),
        close_on_disconnect=False,
        viz_only=True,
        document_name="before.traj",
    )
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True)
            page = b.new_page(viewport={"width": 1440, "height": 920})
            page.set_default_timeout(20000)
            page.goto(editor.url)
            page.locator('.vg-launch [data-l="later"]').click()
            f = page.locator("iframe").first.element_handle().content_frame()
            f.wait_for_function("window.__ASE_APP__?.workspaceRecoveryAcknowledged")
            f.evaluate("window.v_aseI18n.apply('en')")

            assert not f.locator("#btn-lammps").is_visible()
            assert not f.locator("#lm-notice").is_visible()

            def drop(*names):
                f.evaluate(
                    """names=>{let dt=new DataTransfer(); for(let [name,text] of names)dt.items.add(new File([text],name));const c=document.querySelector('canvas');for(let e of ['dragenter','dragover','drop']) c.dispatchEvent(new DragEvent(e,{cancelable:true,bubbles:true,dataTransfer:dt}));}""",
                    [
                        (n, (ROOT / "v_ase/data/tutorial" / n).read_text())
                        for n in names
                    ],
                )

            try:
                drop("sample.lammpstrj", "system.data")
                f.wait_for_selector("#open-batch-confirm")
                assert (
                    f.locator("[name=open-batch-mode]:checked").input_value()
                    == "lammps"
                )
                f.click("#open-batch-confirm")
                f.wait_for_selector("#lm-open")
                expect(f.locator("#lm-pair")).to_have_text("system.data")
                f.click("#open-file-cancel")
                drop("sample.lammpstrj")
                f.wait_for_selector("#lm-open")
                f.click("#open-file-confirm")
                page.wait_for_function('document.querySelectorAll("iframe").length===2')
                f = page.locator("iframe").last.element_handle().content_frame()
                f.wait_for_selector("#btn-lammps")
                f.wait_for_selector("#lm-notice")
                notice = f.locator("#lm-notice")
                expect(notice).to_contain_text("Elements and unit style")
                for width in (1100, 1440):
                    page.set_viewport_size({"width": width, "height": 920})
                    for text in ("LAMMPS settings…", "Dismiss"):
                        button = notice.get_by_text(text)
                        button.click(trial=True, timeout=3000)
                    page.screenshot(path=str(W / f"notice-{width}.png"))
                notice.get_by_text("Dismiss").click()
                f.evaluate("window.__ASE_APP__.loadFrame(5)")
                expect(notice).not_to_be_visible()
                expect(f.locator("#btn-lammps")).to_be_visible()
                f.click("#btn-lammps")
                f.wait_for_selector("#lm-apply:enabled")
                f.select_option("#lm-units", "nano")
                f.click("#lm-cancel")
                assert f.evaluate("window.__ASE_APP__.state.atoms.metadata.lammps_units") == "unknown"
                open_editor_route(f, "rdf")
                f.select_option("#rdf-lm-unit", "metal")
                f.click("#rdf-lm-apply")
                f.wait_for_function(
                    "window.__ASE_APP__.state.atoms.metadata.lammps_units==='metal'"
                )
                f.evaluate("""() => {
                    const a=window.__ASE_APP__;
                    a.state.selected.add(3);
                    a.updateSelectionVisuals();
                    a.renderer.camera.zoom*=1.2;
                    a.renderer.camera.updateProjectionMatrix();
                }""")

                def context():
                    return f.evaluate("""() => {
                        const a=window.__ASE_APP__, c=a.renderer.camera;
                        return {zoom:c.zoom, eye:c.position.toArray(), pose:c.quaternion.toArray(),
                            selection:[...a.state.selected], frame:a.timelineFrameIndex(a.primaryTimelineSource()),
                            count:a.state.atoms.metadata.frame_count, positions:a.state.atoms.positions};
                    }""")

                previous = context()
                assert previous["frame"] == 5 and previous["count"] == 11
                assert previous["selection"] == [3]
                drop("system.data")
                f.wait_for_selector("#open-file-confirm")
                assert (
                    f.locator("[name=open-file-mode]:checked").input_value() == "lammps"
                )
                f.click("#open-file-confirm")
                f.wait_for_selector("#lm-apply:enabled")
                f.get_by_label("Type 2 label").fill("O_surface")
                f.get_by_label("Type 3 label").fill("O_heavy")
                f.click("#lm-apply")
                f.wait_for_function(
                    "window.__ASE_APP__.state.atoms.symbols.includes('O_heavy')"
                )
                assert context() == previous
                f.evaluate("window.__ASE_APP__.performUndo()")
                assert not f.evaluate(
                    "window.__ASE_APP__.state.atoms.symbols.includes('O_heavy')"
                )
                f.evaluate("window.__ASE_APP__.performRedo()")
                f.wait_for_function(
                    "window.__ASE_APP__.state.atoms.symbols.includes('O_heavy')"
                )
                f.select_option("#rdf-group", "type")
                f.select_option("#rdf-scope", "all")
                f.select_option("#rdf-norm", "lammps")
                f.fill("#rdf-cutoff", "5.79")
                f.fill("#rdf-bins", "58")
                f.check("#rdf-cn")
                f.click("#btn-rdf-calculate")
                f.wait_for_function(
                    "document.querySelector('#rdf-cn-result').textContent.includes('total')"
                )
            except Exception:
                page.screenshot(path=str(W / "failed.png"))
                raise
            finally:
                b.close()
    finally:
        editor.close()
