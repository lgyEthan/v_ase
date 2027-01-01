"""An AI works in v_ase while the person does something else on the same computer."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pytest
from ase import Atoms
from ase.build import fcc111

from v_ase import viewer
from v_ase.ai_tools import FunctionTools, ToolError
from v_ase.viewer import find_free_port, view

# What a browser does to a page that nobody sees: no frames, and slow timers.
UNSEEN = """
    Object.defineProperty(Document.prototype, 'hidden', {get: () => true});
    Object.defineProperty(Document.prototype, 'visibilityState', {get: () => 'hidden'});
    window.requestAnimationFrame = () => 1;
    const timer = window.setTimeout.bind(window);
    window.setTimeout = (run, ms, ...rest) => timer(run, Math.max(1000, ms || 0), ...rest);
"""


# A minimized window on Windows still counts as visible, but draws nothing.
UNDRAWN = "window.requestAnimationFrame = () => 1;"


@contextmanager
def live(tmp_path, monkeypatch, atoms, *, before=None):
    from playwright.sync_api import sync_playwright
    from v_ase.ai import ai_handshake

    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path / "config"))
    editor = view(atoms, block=False, open_browser=False, close_on_disconnect=False,
                  port=find_free_port(), viz_only=False)
    url = ai_handshake(editor.url)["command_url"]
    try:
        with sync_playwright() as pw, FunctionTools(url, artifact_dir=tmp_path / "artifacts") as tools:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(viewport=dict(width=1200, height=800))
            if before:
                context.add_init_script(before)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(editor.url)
            page.wait_for_function("document.querySelector('iframe')?.contentWindow.__ASE_APP__?.collaborationReady", polling=200)
            yield page.frames[1], tools, url
            assert not errors
            browser.close()
    finally:
        editor.close()


def guards(tools):
    now = tools.call("vase_describe", {})
    now = now.get("result", now)
    return {"expected_document_id": now["documentId"], "expected_revision": now["collaboration"]["revision"]}


def copper():
    # Four fcc atoms; one is off its site by far less than the tolerance of a face.
    atoms = Atoms("Cu4", scaled_positions=[[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0]], cell=[3.6] * 3, pbc=True)
    atoms.positions[0, 0] += 0.003
    return atoms


@pytest.mark.parametrize("before", [UNSEEN, UNDRAWN], ids=["unseen", "undrawn"])
def test_a_window_that_nobody_sees_carries_out_every_kind_of_command(tmp_path, monkeypatch, before):
    with live(tmp_path, monkeypatch, copper(), before=before) as (editor, tools, _):
        assert editor.evaluate("document.hidden") == (before is UNSEEN)
        started = time.monotonic()
        editor.evaluate("""() => window.v_aseBackground.run(async () => {
            for (let i = 0; i < 60; i++) await new Promise(done => requestAnimationFrame(done));
        })""")
        assert time.monotonic() - started < 4

        def run(name, **arguments):
            fields = tools.catalog[name].input_schema.get("properties", {})
            if "expected_revision" in fields:
                arguments.update(guards(tools))
            started = time.monotonic()
            answer = tools.call(name, arguments)
            assert time.monotonic() - started < 8, name
            return answer

        run("vase_configure_polyhedra", enabled=True, rules=[dict(
            id="Cu", centers=dict(elements=["Cu"]), ligands=dict(elements=["Cu"]), max_distance=2.8, opacity=0.45)])
        run("vase_move_selection", indices=[0], vector=[0.001, 0, 0])
        assert run("vase_render", width=240, height=180)["artifact"]["size"] > 1000
        run("vase_undo")
        run("vase_build_bulk", formula="Cu", crystal_structure="fcc", cell_mode="cubic", a=3.7, confirm_replace=True)
        run("vase_undo")
        assert editor.evaluate("window.__ASE_APP__.state.atoms.positions[0][0]") == pytest.approx(0.003)
        run("vase_start_relaxation")
        old = guards(tools)
        time.sleep(1)  # Every step raises the revision.
        tools.call("vase_exit_relaxation_mode", {**old, "expected_revision": max(0, old["expected_revision"] - 1)})
        with pytest.raises(ToolError, match="revision conflict"):
            tools.call("vase_move_selection", {**old, "expected_revision": 0, "indices": [0], "vector": [0, 0, 1]})
        assert run("vase_render", width=240, height=180)["artifact"]["size"] > 1000
        assert editor.evaluate("window.__ASE_APP__.state.isRelaxing") is not True


def test_a_command_out_of_time_says_whether_the_document_can_change(tmp_path, monkeypatch):
    atoms = fcc111("Cu", (2, 2, 2), vacuum=5)
    with live(tmp_path, monkeypatch, atoms) as (editor, _, url), \
            FunctionTools(url, artifact_dir=tmp_path / "a", timeout=2) as first, \
            FunctionTools(url, artifact_dir=tmp_path / "b", timeout=1) as second:
        height = lambda: editor.evaluate("window.__ASE_APP__.state.atoms.positions.map(p => p[2])")
        before, state = height(), guards(first)
        second.call("vase_describe", {})
        # The next edit takes seven seconds.
        editor.evaluate("""() => {
            const send = window.fetch.bind(window);
            window.fetch = async (url, options = {}) => {
                if (options.method === 'POST' && !String(url).includes('/api/ai/')) await new Promise(done => setTimeout(done, 7000));
                return send(url, options);
            };
        }""")
        with ThreadPoolExecutor(2) as pool:
            slow = pool.submit(first.call, "vase_move_selection", {**state, "indices": [0], "vector": [0, 0, 1]})
            time.sleep(0.4)
            queued = pool.submit(second.call, "vase_move_selection", {**state, "indices": [1], "vector": [0, 0, 1]})
            with pytest.raises(ToolError) as waiting:
                queued.result()
            with pytest.raises(ToolError) as running:
                slow.result()
        assert (waiting.value.code, waiting.value.outcome) == ("timeout", "not_applied")
        assert "changed nothing" in str(waiting.value)
        assert (running.value.code, running.value.outcome) == ("timeout", "unknown")
        assert "Describe the document" in str(running.value)

        # Describing waits for the slow edit. The one that was given up never runs.
        with FunctionTools(url, artifact_dir=tmp_path / "c", timeout=30) as later:
            revision = guards(later)["expected_revision"]
        assert revision > state["expected_revision"]
        assert np.subtract(height(), before) == pytest.approx([1] + [0] * (len(atoms) - 1))


def test_an_error_after_a_change_says_so(tmp_path, monkeypatch):
    with live(tmp_path, monkeypatch, fcc111("Cu", (2, 2, 2), vacuum=5)) as (editor, tools, _):
        # The atoms are moved, and then the answer to the AI cannot be put together.
        editor.evaluate("""() => {
            const app = window.__ASE_APP__, apply = app.aiApplyOperation.bind(app);
            app.aiApplyOperation = async (...values) => { await apply(...values); throw new Error('No picture'); };
        }""")
        with pytest.raises(ToolError) as error:
            tools.call("vase_move_selection", {**guards(tools), "indices": [0], "vector": [0, 0, 1]})
        assert error.value.outcome == "unknown"
        assert "did change" in str(error.value) and "Undo" in str(error.value)


def test_a_relaxation_that_cannot_start_leaves_nothing_behind(tmp_path, monkeypatch):
    with live(tmp_path, monkeypatch, Atoms()) as (editor, tools, _):
        with pytest.raises(ToolError, match="no atoms to relax") as empty:
            tools.call("vase_start_relaxation", guards(tools))
        assert empty.value.outcome == "not_applied"
        tools.call("vase_build_bulk", {**guards(tools), "formula": "Cu", "crystal_structure": "fcc", "cell_mode": "cubic",
                                       "a": 3.6, "confirm_replace": True})
        editor.evaluate("""() => {
            window.__ASE_APP__.api.relaxStart = async () => { throw new Error('No parameters for this element.'); };
        }""")
        with pytest.raises(ToolError, match="No parameters") as refused:
            tools.call("vase_start_relaxation", guards(tools))
        assert refused.value.outcome == "not_applied"
        assert not editor.evaluate("window.__ASE_APP__.state.relaxTrajectory.active")


def test_a_page_of_its_own_opens_behind_and_only_when_it_is_used(monkeypatch):
    commands = []

    class Done:
        returncode = 0

    monkeypatch.setattr(viewer.subprocess, "run", lambda command, **_: commands.append(command) or Done())
    monkeypatch.setattr(viewer.sys, "platform", "darwin")
    assert viewer.open_browser_behind("http://127.0.0.1:1/x")
    assert commands == [["/usr/bin/open", "-g", "http://127.0.0.1:1/x"]]

    monkeypatch.setattr(viewer.sys, "platform", "win32")
    monkeypatch.setattr(viewer.os, "startfile", lambda url, show_cmd: commands.append((url, show_cmd)), raising=False)
    assert viewer.open_browser_behind("http://127.0.0.1:1/x")
    assert commands[-1] == ("http://127.0.0.1:1/x", 7)  # minimized, not active

    shown = []
    from v_ase import ai_tools

    class Answer:
        ok = True

        def json(self):
            return {"result": {"tool_catalog_fingerprint": ai_tools.catalog_fingerprint()}}

    with FunctionTools("http://127.0.0.1:1/api/ai/command/workspace/x", show=shown.append) as tools:
        tools.call("vase_search_tools", {"query": "relaxation"})
        assert shown == []
        monkeypatch.setattr(tools.http, "post", lambda *_, **__: Answer())
        for _ in range(2):
            tools._verify_contract()
        assert shown == ["http://127.0.0.1:1/workspace?workspace_id=x"]


def test_faces_beyond_the_budget_are_still_drawn_in_order():
    import shutil
    from pathlib import Path
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for the pure geometry check.")
    source = """
        import {PolyhedraBSP} from './v_ase/static/polyhedra_bsp.js';
        const square=(z,key,bend=0)=>({key,points:[[0,0,z],[1,0,z+bend],[1,1,z],[0,1,z+bend]]});
        const many=Array.from({length:40},(_,i)=>square((i*7)%40,String(i)));
        const rough=new PolyhedraBSP(many,{maxTests:50});
        const heights=tree=>tree.ordered([0,0,100],[0,0,1]).map(p=>p.points[0][2]);
        // Two nearly flat faces, closer to each other than their own flatness, once cut each other forever.
        const flat=new PolyhedraBSP([square(0,'a',.002),square(.0005,'b',-.002),square(1,'c')]);
        console.log(JSON.stringify([heights(rough),heights(new PolyhedraBSP(many)),flat.fragmentCount,Boolean(flat.approximate)]));
    """
    done = subprocess.run([node, "--input-type=module", "-e", source], cwd=Path(__file__).parents[1], capture_output=True, text=True, check=True)
    rough, exact, fragments, approximate = json.loads(done.stdout)
    assert rough == exact == sorted(rough)
    assert fragments == 3 and approximate is False


def test_the_backend_of_a_crashed_desktop_app_ends(tmp_path):
    """Otherwise an AI goes on talking to a window that is gone."""
    script = (
        "import os, subprocess, sys\n"
        "backend = subprocess.Popen([sys.executable, '-m', 'v_ase.cli', 'gui', '--cli', '--no-browser'],\n"
        "    env={**os.environ, 'V_ASE_DESKTOP_PID': str(os.getpid())}, stdout=subprocess.PIPE, text=True)\n"
        "print(backend.stdout.readline().strip(), flush=True)\n"
        "sys.stdin.read()\n"
    )
    environment = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1]), "V_ASE_CONFIG_DIR": str(tmp_path)}
    app = subprocess.Popen([sys.executable, "-c", script], env=environment, stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    address = urlsplit(json.loads(app.stdout.readline())["command_url"])

    def answers():
        try:
            socket.create_connection((address.hostname, address.port), timeout=1).close()
            return True
        except OSError:
            return False

    time.sleep(1.5)
    assert answers()
    app.kill()
    app.wait()
    deadline = time.monotonic() + 10
    while answers() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not answers()
