"""Cycles progress protocol and export-only device settings."""

import asyncio
import io
import json
import sys
from threading import Event

from ase import Atoms
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from v_ase import cycles_render as cycles
from v_ase.viewer import find_free_port, view


def test_cpu_threads_respect_process_limits_and_small_hosts(monkeypatch):
    monkeypatch.delenv("V_ASE_RENDER_THREADS", raising=False)
    monkeypatch.delattr(cycles.os, "sched_getaffinity", raising=False)
    for limit, expected in [(1, 1), (2, 1), (10, 4), (32, 4)]:
        monkeypatch.setattr(cycles.os, "process_cpu_count", lambda: limit, raising=False)
        assert cycles.cpu_threads() == expected
    monkeypatch.setattr(cycles.os, "sched_getaffinity", lambda pid: {1, 2, 3, 4}, raising=False)
    assert cycles.cpu_threads() == 2
    monkeypatch.setenv("SLURM_CPUS_PER_TASK", "3")
    assert cycles.cpu_budget(32) == 3
    monkeypatch.setenv("V_ASE_RENDER_THREADS", "1")
    assert cycles.cpu_budget(32) == 1
    assert cycles.cpu_threads() == 1


def test_render_progress_uses_engine_percent_and_handles_tile_restarts():
    data = b"message\n\rProgress 00.00   Sample 0/64    \rProgress 51.56   Sample 33/64 "
    event = cycles._cycles_progress(data, 64)
    assert event["samples"] == 33 and event["total"] == 64
    assert abs(event["ratio"] - 0.5156) < 1e-8
    assert cycles._cycles_progress(data + b"\rProgress 55.00   Sample 1/64", 64) == {
        "phase": "trace-samples", "ratio": .55}
    assert cycles._cycles_progress(b"Progress 00.00   Loading render kernels", 32)["phase"] == "trace-kernels"
    assert cycles._cycles_progress(b"warning 44.50 secret.log", 32) is None


def test_cycles_cancellation_reaps_the_render_process(monkeypatch):
    launch = asyncio.create_subprocess_exec
    processes = []
    events = []

    async def start(*args, **kwargs):
        assert args[args.index("--threads") + 1] == "7"
        assert "--quiet" not in args
        child = await launch(sys.executable, "-u", "-c",
                             "import time; print('Progress 25.00   Sample 8/32'); time.sleep(30)",
                             **kwargs)
        processes.append(child)
        return child

    async def run():
        started = asyncio.Event()

        def progress(**event):
            events.append(event)
            if event.get("samples") == 8:
                started.set()

        task = asyncio.create_task(cycles._run_cycles(
            "cycles", "CPU", b"<scene/>", 256, 256, 32, 15, progress=progress))
        try:
            await asyncio.wait_for(started.wait(), 8)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled()
        assert len(processes) == 1 and processes[0].returncode is not None
        assert events[0]["threads"] == 7 and events[-1]["ratio"] == .25

    monkeypatch.setattr(cycles, "cpu_threads", lambda: 7)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    asyncio.run(run())


def test_progress_reader_closes_worker_and_reports_unavailable(monkeypatch):
    stopped = Event()

    async def fake_render(payload, disconnected, progress):
        if payload.get("missing"):
            raise cycles.CyclesUnavailable("Engine unavailable")
        progress(phase="trace-start", device="CPU", threads=4)
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def run():
        stream = cycles.stream_render({})
        assert json.loads(await stream.__anext__())["threads"] == 4
        await stream.aclose()
        assert stopped.is_set()
        events = [json.loads(value) async for value in cycles.stream_render({"missing": True})]
        assert events == [{"phase": "error", "detail": "Engine unavailable"}]

    monkeypatch.setattr(cycles, "render_scene", fake_render)
    asyncio.run(run())


def test_cycles_cpu_progress_cancel_and_retry_from_modeling(monkeypatch, tmp_path):
    stopped = Event()
    calls = []

    async def fake_render(payload, disconnected, progress):
        calls.append(payload["device"])
        samples = payload["samples"]
        progress(phase="trace-start", device="CPU", threads=7)
        progress(phase="trace-samples", device="CPU", ratio=.25, samples=samples // 4, total=samples)
        if len(calls) == 1:
            try:
                await asyncio.sleep(20)
            finally:
                stopped.set()
        png = io.BytesIO()
        Image.new("RGBA", (payload["width"], payload["height"]), "blue").save(png, "PNG")
        return png.getvalue(), "CPU"

    monkeypatch.setattr(cycles, "render_scene", fake_render)
    editor = view(Atoms("Cu", positions=[[0., 0., 0.]]), notebook=True, block=False,
                  open_browser=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1360, "height": 860}, accept_downloads=True)
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                await app.ready;
                app.chooseSaveDestination = async () => ({handle:null, browserDownload:true});
                app.showExportImageModal();
            }""")
            expect(page.locator("#export-device")).to_be_hidden()
            page.select_option("#export-render-mode", "cycles")
            page.select_option("#export-device", "cpu")
            page.fill("#export-path-samples", "128")
            page.click("#modal-export-image")
            expect(page.locator("#busy-title")).to_contain_text("CPU · 7 threads")
            expect(page.locator("#busy-message")).to_contain_text("32 / 128")
            assert 6 < int(page.locator("#busy-progress-percent").inner_text().strip("%")) < 90
            page.keyboard.press("Escape")
            expect(page.locator("#modal-export-image")).to_be_enabled()
            assert stopped.wait(5)
            expect(page.locator("#export-device")).to_have_value("cpu")
            with page.expect_download() as saved:
                page.click("#modal-export-image")
            saved.value.save_as(tmp_path / "result.png")
            expect(page.locator("#busy-overlay")).to_be_hidden()
            assert calls == ["cpu", "cpu"]
            assert page.evaluate("window.__ASE_APP__.state.display.lightingMode") == "modeling"
            assert page.evaluate("window.__ASE_APP__.currentImageExportProfile().options.exportDevice") == "cpu"
            with Image.open(tmp_path / "result.png") as image:
                assert image.size == (1920, 1080)
            browser.close()
    finally:
        editor.close()


def test_bundled_engine_requires_local_activation(monkeypatch, tmp_path):
    import pytest
    engine = tmp_path / "bundled" / "cycles"
    engine.parent.mkdir()
    engine.touch()
    addon = tmp_path / "renderers"
    addon.mkdir()
    monkeypatch.delenv('V_ASE_CYCLES_EXECUTABLE', raising=False)
    monkeypatch.setenv("V_ASE_CYCLES_ADDON_DIR", str(addon))
    monkeypatch.setenv("V_ASE_BUNDLED_CYCLES", str(engine))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cycles.shutil, "which", lambda _: None)
    monkeypatch.setattr(cycles.sys, 'platform', 'linux')
    with pytest.raises(cycles.CyclesUnavailable):
        cycles.cycles_executable()
    (addon / 'bundled-enabled').write_text("1")
    assert cycles.cycles_executable() == str(engine.resolve())
    assert list(addon.iterdir()) == [addon / 'bundled-enabled']


def test_bundled_cycles_first_choice_keeps_both_menus_in_sync():
    """First activation can finish while the right-hand selector still has focus."""
    editor = view(Atoms("Cu"), notebook=True, block=False, open_browser=False,
                  port=find_free_port(), close_on_disconnect=False)
    installed = False

    def activate(accepted):
        nonlocal installed
        installed = accepted
        return installed

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1360, "height": 860})
            page.expose_function("activateCycles", activate)
            page.route("**/api/render/cycles", lambda r: r.fulfill(json={"installed": installed}))
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                await app.ready;
                window.attempts = 0;
                app.cyclesAddonAvailable = async () => 'bundled';
                app.installCyclesAddon = () => window.activateCycles(++window.attempts === 3);
                app.renderer.renderPathTraced = () => new Promise(() => {});
                await app.refreshCyclesAvailability();
            }""")
            page.locator("#lighting-mode").select_option("cycles", force=True)
            page.wait_for_function("attempts === 1 && !window.__ASE_APP__.installingCycles")
            expect(page.locator("#lighting-mode")).to_have_value("modeling")
            expect(page.locator("#renderer-lighting-mode")).to_have_value("modeling")
            page.evaluate("window.__ASE_APP__.showExportImageModal()")
            mode = page.locator("#export-render-mode")
            original = mode.input_value()
            mode.select_option("cycles")
            page.wait_for_function("attempts === 2 && !window.__ASE_APP__.installingCycles")
            expect(mode).to_have_value(original)
            expect(page.locator("#modal-export-image")).to_be_enabled()
            page.evaluate("window.__ASE_APP__.closeModal()")
            page.locator("#editor-render").click()
            picker = page.locator("#renderer-lighting-mode")
            picker.focus()
            picker.select_option("cycles")
            page.wait_for_function("attempts === 3 && !window.__ASE_APP__.installingCycles")
            assert installed and page.evaluate("window.__ASE_APP__.state.display.lightingMode === 'cycles'")
            expect(picker).to_have_value("cycles")
            expect(page.locator("#lighting-mode")).to_have_value("cycles")
            browser.close()
    finally:
        editor.close()


def test_cycles_display_converts_linear_rgb_without_changing_coverage():
    from v_ase.render_batch import cycles_display_rgba
    from PIL import Image
    image = Image.new('RGBA', (1, 1), (0, 46, 255, 127))
    assert cycles_display_rgba(image).getpixel((0, 0)) == (0, 118, 255, 127)
