"""MCP behavior across locale, folder permissions and stored ASE results."""
import asyncio
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator
from ase.calculators.singlepoint import SinglePointCalculator
from ase.io import write

from v_ase import chatgpt, mcp_server, registry_relax, relax, server
from v_ase.ai import ai_handshake, ai_skill_path
from v_ase.ai_tools import FunctionTools
from v_ase.cli import build_parser
from v_ase.io import read_structure_frames
from v_ase.session import EditorSession, copy_atoms_with_calc

URL = "http://127.0.0.1:9999/api/ai/command/session/test"


def test_rdf_phrase_and_interpreter():
    with FunctionTools(URL) as tools:
        for query in ("radial distribution", "RDF"):
            found = tools.call("vase_search_tools", {"query": query})["tools"]
            assert "vase_calculate_rdf" in {entry["name"] for entry in found}
    mcp = ai_handshake("http://127.0.0.1:9999/?session_id=test")["typed_tools"]["mcp"]
    assert mcp["command"] == sys.executable
    assert mcp["args"][-7:] == ["-X", "utf8", "-m", "v_ase.cli", "mcp", "--connect", URL]


@pytest.mark.parametrize("codec", ["cp949", "cp1252"])
def test_all_skill_resources_are_utf8(monkeypatch, codec):
    mcp = pytest.importorskip("mcp")
    skill = Path(ai_skill_path())
    files = [skill, *sorted((skill.parent / "references").glob("*.md"))]
    expected = {p.name: p.read_text(encoding="utf-8") for p in files}
    read = Path.read_text

    def windows_default(path, encoding=None, **kwargs):
        return read(path, encoding=encoding or codec, **kwargs)

    async def check():
        with FunctionTools(URL) as tools:
            async with mcp.Client(mcp_server.create_mcp_server(tools)) as client:
                resources = (await client.list_resources()).resources
                found = {}
                for resource in resources:
                    if str(resource.uri).startswith("vase://skill"):
                        result = await client.read_resource(resource.uri)
                        found[resource.name] = result.contents[0].text
                assert found == expected

    monkeypatch.setattr(Path, "read_text", windows_default)
    asyncio.run(check())


def test_owned_gui_enables_utf8_for_korean_poscar(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    poscar = tmp_path / "POSCAR"
    poscar.write_text("한글 제목\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n1\nDirect\n0 0 0\n", encoding="utf-8")
    original = subprocess.run
    seen = []

    def capture(command, **kwargs):
        seen.append(command)
        assert kwargs["encoding"] == "utf-8"
        raise OSError("captured")

    args = build_parser().parse_args(["mcp", "--no-browser", "--file", str(poscar)])
    with monkeypatch.context() as ctx:
        ctx.setattr(subprocess, "Popen", capture)
        with pytest.raises(SystemExit, match="captured"):
            mcp_server.run_mcp_command(args)
    command, = seen
    script = ("import sys; from v_ase.io import read_structure_frames; "
              "assert sys.flags.utf8_mode and len(read_structure_frames(sys.argv[1])[0]) == 1")
    original([*command[:command.index("-m")], "-c", script, str(poscar)], check=True)


def test_artifacts_retry_actual_write_but_respect_explicit_directory(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    payload = {"filename": "figure.png", "dataUrl": "data:image/png;base64,YWJj"}
    with FunctionTools(URL) as tools:
        first = tools._save_artifact(payload)["artifact"]
        blocked = tools.artifact_dir
        original = Path.open

        def restricted(path, mode="r", *args, **kwargs):
            if path.parent == blocked and "x" in mode:
                raise PermissionError("ACL")
            return original(path, mode, *args, **kwargs)

        monkeypatch.setattr(Path, "open", restricted)
        second = tools._save_artifact(payload)["artifact"]
        assert Path(second["path"]).parent == home / "v_ase-artifacts"
        for saved in (first, second):
            assert tools.read_artifact(saved["uri"])[1] == b"abc"
        with FunctionTools(URL, artifact_dir=blocked) as explicit:
            with pytest.raises(PermissionError):
                explicit._save_artifact(payload)


class Unavailable(Calculator):
    implemented_properties = ["energy", "forces"]

    def calculate(self, *args, **kwargs):
        raise RuntimeError("test calculator unavailable")


@pytest.mark.parametrize("registry", [False, True])
@pytest.mark.parametrize("stored", [False, True])
def test_relaxation_reports_outcome_and_preserves_baseline(tmp_path, monkeypatch, registry, stored):
    atoms = Atoms("Cu2", positions=[[0, 0, 0], [1.7, 0, 0]], cell=[10] * 3)
    if stored:
        atoms.calc = SinglePointCalculator(atoms, energy=7., forces=np.zeros((2, 3)))
        path = tmp_path / "stored.extxyz"
        write(path, atoms)
        atoms = read_structure_frames(path)[0]
    else:
        atoms.calc = Unavailable()
    session = EditorSession("test", atoms, copy_atoms_with_calc(atoms))
    events = []
    monkeypatch.setattr(relax.ws_manager, "broadcast_sync", lambda event, *_: events.append(event))
    # Run the real optimizer synchronously to make the completion race deterministic.
    monkeypatch.setattr(relax.threading.Thread, "start", lambda worker: worker.run())
    if registry:
        registry_relax.start_registry_relaxation_mode(session, [1], translation_space="cartesian")
        registry_relax.run_registry_relaxation(session, {})
    else:
        asyncio.run(relax.start_relaxation(session, {}))
    key = "registry_relaxation" if registry else "relaxation"
    state = server.session_atoms_to_json(session)["metadata"][key]
    assert events[-1]["type"].endswith("relax_finished")
    assert state["status"] == events[-1]["status"]
    if stored:
        assert state["status"] == "converged" and "repulsion" in state["warning"]
        assert session.working_atoms.get_distance(0, 1) > 1.8
        assert session.original_atoms.get_potential_energy() == 7.
    else:
        assert state["status"] == "error"
        assert "test calculator unavailable" in state["message"] == events[-1]["message"]
    if registry:
        registry_relax.cancel_registry_relaxation_mode(session)
    else:
        asyncio.run(relax.exit_relaxation(session, keep=False))
    np.testing.assert_array_equal(session.working_atoms.positions, atoms.positions)
    if stored:
        assert session.working_atoms.get_potential_energy() == 7.


def test_relocatable_windows_launcher(tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    exe = scripts / "v_ase.exe"
    stub = b"MZ" + "<launcher_dir>\\".encode("utf-16le")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("__main__.py", "print('test')")
    exe.write_bytes(stub + b'#!"D:\\build dir\\python.exe"\n' + data.getvalue())
    module = Path(__file__).resolve().parents[1] / "desktop/scripts/prepare_runtime.py"
    relocate = runpy.run_path(str(module))["relocate_windows_scripts"]
    relocate(tmp_path)
    relocate(tmp_path)
    assert exe.read_bytes() == stub + b"#!<launcher_dir>\\..\\python.exe\n" + data.getvalue()


def test_runtime_lock_excludes_second_launcher(tmp_path):
    with chatgpt._run_lock(tmp_path):
        with pytest.raises(ValueError, match="already running"), chatgpt._run_lock(tmp_path):
            pytest.fail("second runtime acquired the lock")
    with chatgpt._run_lock(tmp_path):
        pass


def test_desktop_folder_requires_human_selection(tmp_path, monkeypatch):
    folder = tmp_path / "한글"
    folder.mkdir()
    poscar = folder / "POSCAR"
    poscar.touch()
    choice = tmp_path / "choice.json"
    monkeypatch.setenv("V_ASE_FOLDER_FILE", str(choice))
    session = SimpleNamespace(config={"launch_directory": str(tmp_path)})
    with pytest.raises(server.HTTPException, match="Choose AI files"):
        server._session_launch_directory(session)
    choice.write_text(json.dumps(str(folder), ensure_ascii=False), encoding="utf-8")
    assert server._resolve_launch_path(session, "POSCAR", require_file=True) == poscar.resolve()
    with pytest.raises(server.HTTPException):
        server._resolve_launch_path(session, "../choice.json")
    choice.unlink()
    with pytest.raises(server.HTTPException):
        server._session_launch_directory(session)


def test_direct_poscar_read_with_korean_windows_default(tmp_path, monkeypatch):
    import builtins

    path = tmp_path / "POSCAR"
    path.write_text("한글 제목\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n1\nDirect\n0 0 0\n", encoding="utf-8")
    original = builtins.open

    def cp949(file, mode="r", *args, **kwargs):
        if str(file) == str(path) and "b" not in mode and not kwargs.get("encoding") and len(args) < 2:
            kwargs["encoding"] = "cp949"
        return original(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", cp949)
    monkeypatch.setattr(io, "open", cp949)
    assert read_structure_frames(path)[0].get_chemical_symbols() == ["Cu"]
