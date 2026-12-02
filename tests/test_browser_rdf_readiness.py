import pytest
from ase import Atoms
from playwright.sync_api import sync_playwright

from v_ase.viewer import find_free_port, view


def test_rdf_capture_waits_for_frame_and_reports_failed_draw():
    frames = [Atoms("H2", positions=[[0, 0, 0], [r, 0, 0]]) for r in (1., 2.)]
    editor = view(frames, notebook=True, viz_only=False, open_browser=False, block=False,
                  port=find_free_port(), close_on_disconnect=False, initial_frame=0)
    try:
        with sync_playwright() as browser_runtime:
            browser = browser_runtime.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                document.getElementById('rdf-cutoff').value = 3;
                document.getElementById('rdf-bins').value = 30;
                await app.calculateRdf({quiet: true});
                document.getElementById('btn-analysis-float').click();
                app.clearRdfFrameCache();
                const original = app.api.fetchRdf.bind(app.api);
                const gate = new Promise(resolve => { window.resumeRdf = resolve; });
                app.api.fetchRdf = async (...args) => { await gate; return original(...args); };
                await app.loadFrame(1);
            }""")
            page.wait_for_function("window.__ASE_APP__.aiSceneReadiness().pending.includes('calculateRdf')")
            state = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const plot = app.analysisPlotElement('rdf');
                window.pendingPng = app.aiRender({width: 640, height: 480, options: {includeGraph: true}})
                    .then(value => { window.pngFinished = true; return value.bytes; });
                window.pendingHtml = app.renderHtmlCompositionPreview()
                    .then(value => { window.htmlFinished = true; return value.contract.rdfGraph; });
                const plain = await app.aiRender({width: 640, height: 480, options: {includeGraph: false}});
                return {readiness: app.aiSceneReadiness(), visible: plot.style.visibility,
                    pngFinished: Boolean(window.pngFinished), htmlFinished: Boolean(window.htmlFinished),
                    plain: plain.bytes};
            }""")
            assert not state["readiness"]["ready"] and state["readiness"]["frame"] == 1
            assert "rdf" in state["readiness"]["stale"]
            assert state["visible"] == "hidden"
            assert state["plain"] > 0 and not state["pngFinished"] and not state["htmlFinished"]
            page.evaluate("window.resumeRdf()")
            png_bytes, chart = page.evaluate("Promise.all([window.pendingPng, window.pendingHtml])")
            assert png_bytes > 0 and chart["frame"] == 1
            trace = chart["chart"]["data"][0]
            assert trace["x"][trace["y"].index(max(trace["y"]))] == pytest.approx(2.05)

            failure = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const original = window.Plotly.react;
                window.Plotly.react = async () => { throw new Error('synthetic Plotly failure'); };
                try {
                    app.renderer.updatePositions([[0, 0, 0], [1.5, 0, 0]]);
                    app.scheduleActiveStructureAnalysisRefresh('Frame geometry changed.', 0);
                    const state = await app.aiWaitForScene();
                    return {state, visible: app.analysisPlotElement('rdf').style.visibility};
                } finally { window.Plotly.react = original; }
            }""")
            assert not failure["state"]["ready"] and failure["visible"] == "hidden"
            assert any("synthetic Plotly failure" in item["message"] for item in failure["state"]["errors"])
            page.evaluate("window.__ASE_APP__.calculateRdf({quiet: true})")
            assert page.evaluate("window.__ASE_APP__.currentRdfPlot()")
            bins = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                app.applyDesignSettings({display: {...app.state.display, rdfBins: 60}});
                const state = await app.aiWaitForScene();
                return state.ready ? app.state.rdfResult.bins : null;
            }""")
            assert bins == 60
            browser.close()
    finally:
        editor.close()
