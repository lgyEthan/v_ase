"""Practice tools operate on the tutorial window and leave the main document alone."""
from pathlib import Path

import pytest
from ase import Atoms

from v_ase.ai import ai_handshake
from v_ase.ai_tools import FunctionTools, ToolError, tool_catalog
from v_ase.viewer import find_free_port, view


def test_practice_is_opt_in_and_cannot_recurse():
    catalog = tool_catalog()
    for name, spec in catalog.items():
        eligible = spec.method in {"apply", "query", "describe", "render", "export"}
        assert ("practice" in spec.input_schema["properties"]) == (
            eligible and name != "vase_start_tutorial"
        ), name
    assert "practice" not in catalog["vase_describe"].input_schema["required"]


def test_practice_guards_measurement_and_export(tmp_path, monkeypatch):
    from playwright.sync_api import sync_playwright

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path / "config"))
    editor = view(Atoms("Cu"), block=False, open_browser=False, close_on_disconnect=False,
                  port=find_free_port(), viz_only=False)
    connection = ai_handshake(editor.url)
    try:
        with sync_playwright() as pw, FunctionTools(
            connection["command_url"], artifact_dir=tmp_path / "exports"
        ) as tools:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(connection["human_url"])
            page.wait_for_function("document.querySelector('iframe')?.contentWindow.__ASE_APP__?.collaborationReady")

            def call(name, **args):
                return tools.call("vase_" + name, args)

            def guard(state):
                return dict(expected_document_id=state["documentId"],
                            expected_revision=state["collaboration"]["revision"])

            main = call("describe")
            with pytest.raises(ToolError, match="not open"):
                call("describe", practice=True)
            call("start_tutorial", lesson="measure", **guard(main))

            def press(name):
                controls = call("ui_snapshot", screen="tutorial")["controls"]
                button = next(item for item in controls if item["role"] == "button"
                              and item["name"].startswith(name))
                return call("ui_act", screen="tutorial", steps=[
                    {"action": "click", "ref": button["ref"]}
                ], **guard(main))

            press("Start")
            exercise = call("describe", practice=True)
            assert exercise["documentId"] != main["documentId"]
            with pytest.raises(ToolError):
                call("set_selection", practice=True, selection={"indices": [1]}, **guard(main))
            for count in (3, 4, 5):
                if count > 3:
                    press("Next")
                state = call("describe", practice=True)
                call("set_selection", practice=True, selection={
                    "indices": list(range(1, count + 1)), "intent": "measure"
                }, **guard(state))
                step = call("ui_snapshot", screen="tutorial")["tutorial"]["step"]
                assert step["task"] == "done" and step["number"] == count - 2
            with pytest.raises(ToolError, match="revision conflict"):
                call("set_selection", practice=True, selection={"indices": [1]}, **guard(exercise))
            measured = call("measure", practice=True, atoms=[1, 2, 3, 4, 5])["result"]
            assert [len(measured[key]) for key in ("distances", "angles", "torsions")] == [4, 3, 2]
            file = call("export_project", practice=True)["artifact"]
            assert Path(file["path"]).stat().st_size == file["size"] > 500
            call("ui_act", screen="tutorial-editor", steps=[
                {"action": "press", "keys": "Mod+Shift+S"}
            ], **guard(main))
            saved = call("ui_act", screen="tutorial-editor", save_path="practice.vase",
                         steps=[{"action": "click", "ref": "#html-export-confirm"}], **guard(main))
            assert saved["savedTo"] == "practice.vase"
            assert (tmp_path / "practice.vase").stat().st_size > 500
            after = call("describe")
            assert guard(after) == guard(main) and after["atomCount"] == 1
            browser.close()
    finally:
        editor.close()


def test_practice_export_only_notifies_tutorial_after_local_write(tmp_path, monkeypatch):
    from requests import Request, Response
    import json

    destination = tmp_path / "artifacts"
    destination.write_text("file, not a directory", encoding="utf-8")
    actions = []

    def post(url, **kwargs):
        body = kwargs["json"]
        actions.append(body["params"]["action"])
        if actions[-1] == "practice":
            result = dict(filename="sample.png", dataUrl="data:image/png;base64,YWJj",
                          practiceReceipt="test-output")
        else:
            assert body["params"]["token"] == "test-output"
            assert next(destination.glob("*.png")).read_bytes() == b"abc"
            result = {"tutorial": {"step": {"output": "sample.png", "task": "done"}}}
        response = Response()
        response.status_code = 200
        response._content = json.dumps({"result": result}).encode()
        response.request = Request("POST", url, json=body).prepare()
        return response

    with FunctionTools("http://127.0.0.1:9/api/ai/command/session/test",
                       artifact_dir=destination) as tools:
        monkeypatch.setattr(tools, "_verify_contract", lambda: None)
        monkeypatch.setattr(tools.http, "post", post)
        with pytest.raises(OSError):
            tools.call("vase_render", {"practice": True})
        assert actions == ["practice"]
        destination.unlink()
        result = tools.call("vase_render", {"practice": True})
        assert actions == ["practice", "practice", "practice-saved"]
        assert "practiceReceipt" not in result
        assert result["tutorial"]["step"]["task"] == "done"
