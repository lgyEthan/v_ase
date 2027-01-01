"""A successful process exit cannot substitute for completed desktop checks."""
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("evidence", ["", "{", "{}", "wrong-version", "missing-pixels", "clipped-action",
                                     "missing-axis", "clipped-axis", "changed-camera",
                                     "missing-second-instance", "missing-open-isolation", "missing-tab-click",
                                     "wrong-architecture", "wrong-platform", "missing-planar", "truncated-planar", "complete"])
def test_packaged_runner_requires_complete_evidence(tmp_path, monkeypatch, evidence):
    root = Path(__file__).resolve().parents[1] / "desktop"
    executable = tmp_path / "v_ase.exe"
    executable.touch()
    output = tmp_path / "evidence"
    report = {
        "version": json.loads((root / "package.json").read_text())["version"],
        "platform": "win32", "architecture": "x64",
        "commands": 10, "geometryRoutes": 87, "oxygenPixels": 120, "planarSamples": 504,
        **dict.fromkeys(("nativeControlA", "verticalCutoffTab", "droppedFileGrant",
                        "detachedWindow", "detachedSave", "transferRollback",
                        "openNewWindow", "independentWindowClose", "nativeKeyInput",
                        "nativeSave", "scientificProject", "openNewTab",
                        "quitCancellation", "nodeIsolation", "lastDocumentLeavesEmptyTab",
                        "emptyLastWindowRequestsQuit", "multiFileOpen", "osOpenBatch", "realSecondInstance",
                        "unavailableFileIsolated", "cellAxisShortcuts", "nativeTabClicks", "documentNavigationShortcuts"), True),
    }
    report["visualParity"] = {
        "axisChecks": [{"mode": mode, "bluePixels": 10, "cameraPreserved": True}
                       for mode in ("2d", "3d")],
        "pixelChecks": [{"mode": mode, "outlinePixels": 250, "constraintPixels": 300}
                        for mode in ("2d", "3d")],
        "layoutChecks": [{"zoom": zoom, "scroll": ["inspector-content"],
                          "reachable": True, "relaxHost": True}
                         for zoom in (1, 1.25, 1.5)],
    }
    if evidence == "missing-planar":
        del report["planarSamples"]
    if evidence == "truncated-planar":
        report["planarSamples"] = 503
    if evidence == "missing-pixels":
        report["visualParity"]["pixelChecks"][1]["constraintPixels"] = 0
    if evidence == "clipped-action":
        report["visualParity"]["layoutChecks"][2]["reachable"] = False
    if evidence == "wrong-version":
        report["version"] = "0.0.0"
    if evidence == "missing-axis":
        report["visualParity"]["axisChecks"] = []
    if evidence == "clipped-axis":
        report["visualParity"]["axisChecks"][1]["bluePixels"] = 0
    if evidence == "changed-camera":
        report["visualParity"]["axisChecks"][0]["cameraPreserved"] = False
    if evidence == "missing-second-instance":
        report.pop("realSecondInstance")
    if evidence == "missing-open-isolation":
        report.pop("unavailableFileIsolated")
    if evidence == "missing-tab-click":
        report.pop("nativeTabClicks")
    if evidence == "wrong-architecture":
        report["architecture"] = "arm64"
    if evidence == "wrong-platform":
        report["platform"] = "darwin"
    contents = evidence if evidence in {"", "{", "{}"} else json.dumps(report)

    runtime_checks = []

    def process_exit_zero(command, **kwargs):
        if command[-1] == "--version":
            assert Path(command[0]) == tmp_path / "resources/python/Scripts/v_ase.exe"
            assert kwargs["check"] is True
            runtime_checks.append("launcher")
        elif Path(command[-1]).name in ("test_packaged_video.py", "test_runtime_analysis.py"):
            runtime_checks.append(Path(command[-1]).name)
            assert command[1:3] == ["-I", "-B"]
            assert Path(command[0]) == tmp_path / "resources/python/python.exe"
            assert kwargs["check"] is True
        else:
            assert command == [str(executable), "--smoke-test"]
            (output / "result.json").write_text(contents)
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    monkeypatch.setenv("V_ASE_SMOKE_DIR", str(output))
    monkeypatch.setattr("sys.argv", ["test_packaged.py", "--app", str(executable)])
    monkeypatch.setattr("platform.system", lambda: "Windows")
    monkeypatch.setattr("platform.machine", lambda: "AMD64")
    monkeypatch.setattr("subprocess.run", process_exit_zero)
    if evidence == "complete":
        runpy.run_path(str(root / "scripts/test_packaged.py"), run_name="__main__")
    else:
        with pytest.raises(SystemExit, match="evidence|required regression check|native selection/constraint|canvas Z shaft"):
            runpy.run_path(str(root / "scripts/test_packaged.py"), run_name="__main__")
    assert runtime_checks == ["launcher", "test_packaged_video.py", "test_runtime_analysis.py"]
