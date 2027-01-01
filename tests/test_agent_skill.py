"""Validation for the installable, vendor-neutral v_ase agent skill."""

from __future__ import annotations

import asyncio
import json
import re
import tomllib
from pathlib import Path

from ase.io import read

from v_ase import __version__
from v_ase.ai import ai_skill_path
from v_ase.ai_discovery import GUIDE_TOPICS
from v_ase.server import ai_control_schema, ai_schema_payload, ai_skill


ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = (
    ROOT
    / "v_ase"
    / "skills"
    / "visualizing-atomic-structures-with-v-ase"
)
SKILL = SKILL_ROOT / "SKILL.md"
REFERENCES = SKILL_ROOT / "references"


def _frontmatter(text: str) -> tuple[str, str]:
    match = re.match(r"^---\n(?P<header>.*?)\n---\n", text, re.DOTALL)
    assert match, "SKILL.md must start with YAML frontmatter"
    header = match.group("header")
    name = re.search(r"^name:\s*(.+)$", header, re.MULTILINE)
    description = re.search(r"^description:\s*(.+)$", header, re.MULTILINE)
    assert name and description
    return name.group(1).strip(), description.group(1).strip()


def _documented_skill_text() -> str:
    return "\n".join([
        SKILL.read_text(encoding="utf-8"),
        *[
            path.read_text(encoding="utf-8")
            for path in sorted(REFERENCES.glob("*.md"))
        ],
    ])


def _javascript_array_values(source: str, variable: str) -> set[str]:
    match = re.search(
        rf"const\s+{re.escape(variable)}\s*=\s*\[(?P<body>.*?)\]",
        source,
        re.DOTALL,
    )
    assert match, f"Could not locate JavaScript array {variable}"
    return set(re.findall(r"'([^']+)'", match.group("body")))


def test_skill_metadata_follows_discovery_contract():
    text = SKILL.read_text(encoding="utf-8")
    name, description = _frontmatter(text)

    assert name == SKILL_ROOT.name
    assert 1 <= len(name) <= 64
    assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
    assert "anthropic" not in name and "claude" not in name
    assert 1 <= len(description) <= 1024
    assert "<" not in description and ">" not in description
    assert "MCP" in description
    assert "Use for " in description
    assert len(text.splitlines()) <= 500


def test_skill_uses_one_level_progressive_references():
    text = SKILL.read_text(encoding="utf-8")
    linked = re.findall(r"\]\((references/[^)]+\.md)\)", text)
    assert set(linked) == {f"references/{name}" for name in GUIDE_TOPICS.values() if name}
    assert len(linked) == len(set(linked))

    for relative in linked:
        assert relative.count("/") == 1
        path = SKILL_ROOT / relative
        assert path.is_file()
        reference = path.read_text(encoding="utf-8")
        if len(reference.splitlines()) > 100:
            assert "## Contents" in reference


def test_field_combination_name_cannot_overwrite_the_operation_selector():
    operation = ai_schema_payload()["operation_parameters"]["combine-volumetric"]
    assert "resultName" in operation["optional"]
    assert "name" not in operation["optional"]
    documented = _documented_skill_text()
    assert 'resultName: "charge-density difference"' in documented
    assert 'name: "charge-density difference"' not in documented


def test_documented_json_requests_have_no_duplicate_object_keys():
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            assert key not in result, f"Duplicate JSON key: {key}"
            result[key] = value
        return result
    for page in (ROOT / "docs").glob("*.md"):
        for source in re.findall(r"```json\n(.*?)\n```", page.read_text(), re.DOTALL):
            json.loads(source, object_pairs_hook=unique_object)


def test_skill_covers_every_live_operation_and_export():
    main_js = (ROOT / "v_ase/static/main.js").read_text(encoding="utf-8")
    documented = _documented_skill_text()
    schema = ai_schema_payload()
    operations = set(schema["operation_parameters"])
    exports = set(schema["export_parameters"])
    operation_dispatch = main_js.split(
        "async aiApplyOperation(operation)", 1
    )[1].split("async aiApply(command", 1)[0]
    export_dispatch = main_js.split(
        "async aiExport(request", 1
    )[1].split("async aiApplyCollaboratively", 1)[0]
    operation_handlers = set(re.findall(r"name === '([^']+)'", operation_dispatch))
    # Scene transactions are dispatched before the legacy per-operation path.
    apply_dispatch = main_js.split("async aiApply(command", 1)[1].split("async aiQuery", 1)[0]
    operation_handlers.update(re.findall(r"command\.operation\?\.name === '([^']+)'", apply_dispatch))
    export_handlers = set(re.findall(r"if \(format === '([^']+)'\)", export_dispatch))
    export_handlers.update(
        re.findall(r"else if \(format === '([^']+)'\)", export_dispatch)
    )

    assert operations
    assert exports
    app = (ROOT / "v_ase/static/ai_app.js").read_text(encoding="utf-8")
    handlers = app.split("const OPERATIONS={", 1)[1].split("\n};", 1)[0]
    app_operations = set(re.findall(r"^    async '([a-z-]+)'\(", handlers, re.MULTILINE))
    assert app_operations and not operation_handlers & app_operations
    assert operations == operation_handlers | app_operations
    assert exports == export_handlers
    assert operations == _javascript_array_values(main_js, "fallbackOperations") | app_operations
    assert exports == _javascript_array_values(main_js, "fallbackExports")
    assert "Object.keys(operationParameters)" in main_js
    assert "Object.keys(exportParameters)" in main_js
    for value in sorted(operations | exports):
        assert f"`{value}`" in documented, value


def test_ase_bulk_builder_schema_skill_and_capabilities_are_synchronized():
    schema = ai_schema_payload()
    operation = schema["operation_parameters"]["build-bulk"]
    documented = _documented_skill_text()
    main_js = (ROOT / "v_ase/static/main.js").read_text(encoding="utf-8")

    assert operation["required"] == ["formula"]
    assert {
        "crystalStructure", "cellMode", "a", "b", "c", "alpha",
        "covera", "u", "basis", "confirmReplace",
    } <= set(operation["optional"])
    assert "vase_bulk_catalog" in documented
    assert "vase_bulk_preview" in documented
    assert "confirmReplace:true" in documented
    assert "bulkBuilder:" in main_js
    assert "/api/build/bulk/catalog/" in main_js
    assert "/api/build/bulk/preview/" in main_js


def test_single_atom_property_inspection_is_documented_and_discoverable():
    documented = _documented_skill_text()
    main_js = (ROOT / "v_ase/static/main.js").read_text(encoding="utf-8")
    api_js = (ROOT / "v_ase/static/api.js").read_text(encoding="utf-8")
    server = (ROOT / "v_ase/server.py").read_text(encoding="utf-8")

    assert "capabilities().atomProperties.baseUrl" in documented
    assert "current frame" in documented
    assert "without\ncalling the calculator" in documented
    assert "atomProperties:" in main_js
    assert "pathTemplate: '/{atomIndex}?frame_index={frameIndex}'" in main_js
    assert "fetchAtomProperties" in api_js
    assert '@app.get("/api/analysis/atom-properties/{session_id}/{atom_index}")' in server


def test_skill_distinguishes_gui_label_inference_from_agent_element_identity():
    documented = _documented_skill_text()

    assert "entering a valid chemical symbol as an atom Label" in documented
    assert "matching Type (`O` selects oxygen" in documented
    assert "must still provide both `element` and `label` explicitly" in documented
    assert "`Cu O O` with counts" in documented
    assert "`O_1`, and `O_2`" in documented
    assert "different POTCARs, magnetic groups, or a core-hole target" in documented


def test_reference_figure_reproduction_contract_is_generic_and_discoverable():
    schema = ai_schema_payload()["operation_parameters"]
    documented = _documented_skill_text()
    renderer = (ROOT / "v_ase/static/renderer.js").read_text(encoding="utf-8")

    assert schema["set-visual-label"]["mode"] == "view"
    assert schema["set-visual-label"]["required"] == ["indices", "label"]
    assert "radiusAngstrom" in schema["style-atoms"]["optional"]
    assert schema["configure-bonds"]["required"] == ["pairs-or-indexPairs"]
    assert "pairs" in schema["configure-bonds"]["optional"]
    assert "clearEndpointOverrides" in schema["configure-bonds"]["optional"]
    assert "indexPairs" in schema["configure-bonds"]["optional"]
    assert {
        "displaySupercell", "centerMotif", "verticalReferences",
        "targetReferences", "fitIndices", "fitReferences", "padding",
        "preserveOrientation", "atomDisplayMode",
    } <= set(schema["compose-view"]["optional"])
    for phrase in (
        "periodic motif",
        "display replication, never a physical supercell edit",
        "index-only",
        "cellOffset",
        "final rendered radius in Angstrom",
        "show_bonds=false",
        "human acceptance decision",
        "preserveOrientation:true",
        'atomDisplayMode:"2d"',
        "clearEndpointOverrides:true",
        "indexPairs",
    ):
        assert phrase in documented
    assert "this.supercellAxisOffsets(repetitions[0])" in renderer
    assert "fitCameraToStructure(bounds = null, { target = null, margin = 1.12 } = {})" in renderer


def test_exact_index_pair_guidance_does_not_invent_visual_labels():
    skill = SKILL.read_text(encoding="utf-8")
    semantic_api = (REFERENCES / "semantic-api.md").read_text(encoding="utf-8")

    for documented in (skill, semantic_api):
        assert "exact `indexPairs`" in documented
        assert "preserves" in documented
    assert "Do not invent visual labels" in skill
    assert "Do not fabricate a label pair" in semantic_api


def test_focused_agent_schema_is_small_typed_and_progressively_disclosed():
    summary = ai_schema_payload({"scope": "summary"})
    operation = ai_schema_payload({"operation": "configure-bonds"})
    operations = ai_schema_payload({
        "operations": ["style-atoms", "configure-bonds", "compose-view"]
    })
    describe = ai_schema_payload({"method": "describe"})
    apply_method = ai_schema_payload({"method": "apply"})

    assert summary["scope"] == "summary"
    assert "control_schema" not in summary
    assert len(json.dumps(summary)) < 20000
    assert set(summary["describe_profiles"]) == {
        "summary", "structure", "appearance", "bonding",
        "render", "analysis", "full",
    }
    assert "cellOrigin" in summary["describe_profiles"]["summary"]["fields"]
    assert operation["scope"] == "operation"
    assert operation["name"] == "configure-bonds"
    assert operation["schema"]["properties"]["name"] == {
        "const": "configure-bonds"
    }
    assert "compose-view" not in json.dumps(operation)
    assert operations["scope"] == "operations"
    assert operations["names"] == [
        "style-atoms", "configure-bonds", "compose-view"
    ]
    assert [item["name"] for item in operations["operations"]] == operations["names"]
    assert describe["profiles"]["summary"]["default_for_cli"] is True
    assert apply_method["scope"] == "method"
    assert apply_method["name"] == "apply"
    assert apply_method["schema"]["additionalProperties"] is False
    assert len(json.dumps(apply_method)) < 20000


def test_readme_agent_media_uses_the_external_cli_bridge():
    capture = (ROOT / "scripts/capture_readme_screenshots.py").read_text(
        encoding="utf-8"
    )
    ai_edit = capture.split("def capture_ai_edit_media", 1)[1].split(
        "def capture_ai_collaboration_figure", 1
    )[0]
    collaboration = capture.split(
        "def capture_ai_collaboration_figure", 1
    )[1].split("def capture_relaxation_media", 1)[0]
    volumetric = capture.split("def capture_volumetric_media", 1)[1].split(
        "def capture_atom_colorscale_media", 1
    )[0]

    assert "run_external_ai_apply" in ai_edit
    assert "run_external_ai_apply" in collaboration
    assert "run_external_ai_apply" in volumetric
    assert "update-volumetric-planes" in volumetric
    assert "window.v_aseAI.apply" not in ai_edit
    assert "window.v_aseAI.apply" not in collaboration
    assert "window.v_aseAI.apply" not in volumetric
    assert "operation_label" in collaboration
    for required in (
        '"name": "delete-selection"',
        '"name": "set-identity"',
        '"name": "add-atom"',
        '"camera": {"axis": "+Z", "fit": "structure"}',
        "delete vacancy-site C",
        "set its 3 neighbors to N",
        "add Li at the exact requested site",
        "set camera +Z · screen up +Y",
    ):
        assert required in collaboration
    assert '"flow": flow' in collaboration
    assert 'if len(human_events) < 2' in collaboration
    assert 'return page.screenshot(type="png")' in collaboration
    assert 'child.locator("#app-viewport").screenshot' not in collaboration
    assert 'figure_page.set_content' not in collaboration


def test_add_session_collaboration_messages_cover_atoms_and_molecules():
    main_js = (ROOT / "v_ase/static/main.js").read_text(encoding="utf-8")

    assert "Atom or molecule insertion was staged." in main_js
    assert "Repulsive placement started." in main_js
    assert "Staged insertion content was committed." in main_js
    assert "Random atoms were staged." not in main_js


def test_skill_version_install_and_environment_contract_are_current():
    skill_text = SKILL.read_text(encoding="utf-8")
    cli_text = (REFERENCES / "cli-and-environments.md").read_text(encoding="utf-8")
    setup_text = (REFERENCES / "native-tools.md").read_text(encoding="utf-8")
    # Main source and published wheels can share a version string before the
    # next release. Parse actual install requirements so either channel cannot
    # silently be documented as the other.
    import shlex
    from packaging.requirements import Requirement

    requirements = []
    for line in cli_text.splitlines():
        if line.startswith("python -m pip install "):
            requirements.extend(
                Requirement(argument)
                for argument in shlex.split(line)[4:]
                if argument.startswith("v_ase-gui")
            )
    assert any(
        requirement.url == "git+https://github.com/lgyEthan/v_ase.git@main"
        and "mcp" in requirement.extras
        for requirement in requirements
    )
    assert any(
        requirement.url is None and not requirement.specifier and "mcp" in requirement.extras
        for requirement in requirements
    )
    assert f"This Skill describes v_ase {__version__}." in skill_text
    assert "python -m pip install '.[mcp]'" in cli_text
    assert "cli-and-environments.md#installation" in setup_text
    for required in (
        "v_ase gui STRUCTURE --cli",
        "v_ase gui STRUCTURE --interactive --cli",
        "persistent process",
        "do **not** wait",
        "from v_ase.visualize import view",
        "No API key",
        "HOST:/",
        "--stream-frames",
        "rhino3dm",
        "scikit-image",
        "Plotly",
        "CHGCAR",
        "qe-cube",
        "always prints the complete",
    ):
        assert required in _documented_skill_text()


def test_skill_and_live_schema_document_label_and_index_appearance_layers():
    documented = _documented_skill_text()
    live_schema = asyncio.run(ai_control_schema())["control_schema"]
    display_description = live_schema["properties"]["display"]["description"]

    assert "`labelOpacities`" in documented
    assert "`atomRadiusScales`" in documented
    assert "`atomColors`" in documented
    assert "`atomOpacities`" in documented
    assert "`atomBondStyles`" in documented
    assert "`selectedAppearanceAffectsBonds`" in documented
    assert "`thickness`" in documented
    assert "0..1" in documented
    assert "labelOpacities" in display_description
    assert "atomRadiusScales" in display_description
    assert "atomBondStyles" in display_description


def test_skill_distinguishes_temporary_add_atoms_overlay_from_ase_constraints():
    documented = _documented_skill_text()

    for required in (
        "semantic constraint summary",
        "describe().constraints.fixed_indices",
        "ASE constraints remain unchanged",
        "session.working_atoms.constraints",
        "does not change atom radii",
        "fixed-material surface",
    ):
        assert required in documented, required


def test_skill_explains_vendor_neutral_agent_handoff():
    documented = " ".join(_documented_skill_text().split())
    setup = (REFERENCES / "agent-setup.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    compatibility = (ROOT / "v_ase" / "skills_v_ase.md").read_text(encoding="utf-8")

    for required in (
        "Native Skill Loaders",
        "Claude Code",
        "GitHub Copilot",
        "ChatGPT desktop agents",
        "Gemini-based agents",
        "SKILL.md",
        "agent-setup.md",
        "semantic-api.md",
        "v_ase gui STRUCTURE --cli",
        "first stdout line as JSON",
        "window.v_aseAI",
        "command_url",
        "schema",
        "operation_parameters",
        "human_url",
        "events_url",
        "event_protocol",
        "event_delivery",
        "command_transport",
        "accepts_natural_language",
        "stdin_commands",
        "expectedRevision",
        "standalone `html` export",
    ):
        assert required in setup + readme + compatibility
    handoff_guide = " ".join((ROOT / "docs/ai-agents.md").read_text(encoding="utf-8").split())
    assert "CAD-ready" not in readme
    assert "--for-ai" not in setup + readme + compatibility
    # README is a short entry point; the linked guide owns the detailed contract.
    assert "https://v-ase.readthedocs.io/en/latest/agent-setup.html" in readme
    assert "external AI agent typed access" in handoff_guide
    assert "same live GUI" in handoff_guide
    assert "a later human edit becomes a new revision" in handoff_guide
    assert "There is no natural-language endpoint and no command loop on stdin." in setup
    assert "`viewportBackground` controls the interactive GUI only" in documented
    assert "terminate the persistent CLI process while the human GUI is still open" in documented


def test_skill_documents_bidirectional_same_document_collaboration():
    collaboration = (REFERENCES / "collaboration.md").read_text(encoding="utf-8")
    evaluation = (REFERENCES / "evaluation.md").read_text(encoding="utf-8")

    for required in (
        "same live document",
        "v_ase.collaboration.v1",
        "ndjson-after-handshake",
        "source",
        "changed_paths",
        "document_revision",
        "expectedRevision",
        "state.resync-required",
        "human_url",
        '"sessionId":"EVENT_SESSION_ID"',
        "stale-revision",
    ):
        assert required.lower() in (
            collaboration + evaluation
        ).lower(), required

    guide = (ROOT / "docs/ai-agents.md").read_text(encoding="utf-8")
    assert "readme_ai_collaboration.png" in guide

    assert "request_id" in collaboration
    assert "Scene snapshots expose `revision`" in collaboration
    assert "about:blank" in collaboration
    assert "visible New (+) control" in collaboration
    assert "rediscover the active document ID" in collaboration


def test_skill_documents_offline_html_handoff_contract():
    documented = _documented_skill_text()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for required in (
        '`html`',
        "view-only",
        "`document.documentElement.dataset.vAseMode === 'view-only'`",
        "embedded `.vase`",
        "file://",
        "zero network requests",
        "embedProject",
        "v_ase gui FILE.html",
    ):
        assert required in documented
    workflows = (REFERENCES / "workflows-and-examples.md").read_text(encoding="utf-8")
    assert 'embedProject: false' in workflows
    assert "`hasEmbeddedProject` is false" in workflows
    assert 'embedProject: true' in workflows
    assert "a nonzero `.vase` download" in workflows
    assert "Export HTML View" in readme
    assert "save-projects.html#html-view" in readme
    export_guide = (ROOT / "docs/save-projects.md").read_text(encoding="utf-8")
    assert "self-contained\noffline, view-only document" in export_guide


def test_skill_defines_auto_notebook_mode_and_revision_discovery():
    skill = SKILL.read_text(encoding="utf-8")
    environments = (REFERENCES / "cli-and-environments.md").read_text(encoding="utf-8")
    assert "%v_ase auto" in environments
    assert "restores automatic active-kernel" in (skill + environments)
    source = (ROOT / "v_ase" / "static" / "main.js").read_text(encoding="utf-8")
    assert "'expectedRevision', 'frame'" in source


def test_skill_trigger_evaluation_has_positive_and_negative_boundaries():
    evaluation = (REFERENCES / "evaluation.md").read_text(encoding="utf-8")
    assert evaluation.count("`[trigger]`") >= 10
    assert evaluation.count("`[no-trigger]`") >= 10
    for required in (
        "Structure and camera",
        "Selection and measurement",
        "Edit and constraints",
        "Periodic structure",
        "Constraints rendering",
        "Trajectory",
        "Volumetric and RDF analysis",
        "Exports",
        "Live collaboration and documents",
    ):
        assert required in evaluation

    for regression in (
        "byte-offset index pass",
        "Could not guess file type",
        "complete scene to 2D",
        "persistent Render Area",
        "deduplicated base index",
        "exactly identical coordinates",
        "workbench below",
    ):
        assert regression in evaluation


def test_skill_trajectory_workflow_names_a_real_multiframe_fixture():
    relative = Path("examples/readme_scene_assets/crowded_c60_relaxation.traj")
    documented = _documented_skill_text()

    assert relative.as_posix() in documented
    frames = read(ROOT / relative, index=":")
    assert len(frames) == 42


def test_skill_has_explicit_safety_and_verify_loops():
    documented = _documented_skill_text()
    for required in (
        "Plan",
        "Validate",
        "Execute",
        "Verify",
        "Never delete atoms",
        "applyConstraints: true",
        "chemicalSymbols",
        "cellOffset",
        "Do not suppress an error",
        "do not report completion",
    ):
        assert required.lower() in documented.lower()
    assert 'pivot: "active"' in documented
    assert "last explicit index" in documented


def test_runtime_and_distribution_point_to_canonical_skill():
    installed = Path(ai_skill_path())
    assert installed.name == "SKILL.md"
    assert installed.parent.name == SKILL_ROOT.name
    assert installed.read_text(encoding="utf-8").startswith("---\n")

    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = config["tool"]["setuptools"]["package-data"]["v_ase"]
    assert "skills/visualizing-atomic-structures-with-v-ase/SKILL.md" in package_data
    assert "skills/visualizing-atomic-structures-with-v-ase/references/*.md" in package_data
    assert "skills/visualizing-atomic-structures-with-v-ase/agents/*.yaml" in package_data


def test_agent_endpoints_serve_the_canonical_skill_and_schema():
    response = asyncio.run(ai_skill())
    assert response.media_type.startswith("text/markdown")
    assert response.body.decode("utf-8") == SKILL.read_text(encoding="utf-8")

    schema = asyncio.run(ai_control_schema())
    assert schema["control_schema"]["$id"].endswith(
        "/skills/visualizing-atomic-structures-with-v-ase/SKILL.md"
    )
    assert schema["protocol"] == "v_ase.ai.v1"
    assert schema["command_transport"] == "http-json-bridge"
    assert schema["command_endpoint"]["workspace"].endswith("/{workspace_id}")
    assert schema["command_endpoint"]["document"].endswith("/{session_id}")
    assert "schema" in schema["command_endpoint"]["methods"]
    assert "vector" in schema["operation_parameters"]["move-selection"]["required"]
    assert schema["operation_parameters"]["set-unit-cell"]["required"] == ["cell"]
    assert schema["operation_parameters"]["scale-selection"]["required"] == [
        "factor",
        "selection-or-indices",
    ]
    assert schema["operation_parameters"]["set-constraints"]["notes"].startswith(
        "kind is fixed_line or fixed_plane"
    )
    scatter_atoms = schema["operation_parameters"]["scatter-atoms"]
    assert {"regions", "regionMic", "constrainToDomain"}.issubset(
        scatter_atoms["optional"]
    )
    assert "Allow union" in scatter_atoms["notes"]
    assert "appends" in scatter_atoms["notes"]
    assert "immutable host" in scatter_atoms["notes"]
    scatter_molecules = schema["operation_parameters"]["scatter-molecules"]
    assert {"quantityMode", "targetDensityGcm3"}.issubset(
        scatter_molecules["optional"]
    )
    update_regions = schema["operation_parameters"]["update-add-atoms-region"]
    assert {
        "regions", "regionId", "regionName", "regionMic", "constrainToDomain"
    }.issubset(
        update_regions["optional"]
    )
    scale_regions = schema["operation_parameters"]["scale-add-atoms-regions"]
    assert scale_regions["required"] == [
        "regionIds",
        "factor",
        "active-add-atoms-session",
    ]
    assert schema["operation_parameters"]["exit-relaxation-mode"]["optional"] == [
        "keep"
    ]
    assert schema["operation_parameters"]["clear-relaxation-trajectory"][
        "optional"
    ] == ["retain"]
    assert schema["operation_parameters"]["start-relaxation"]["required"] == [
        "attached-calculator-or-active-add-atoms-session"
    ]
    assert "same calculator" in (
        schema["operation_parameters"]["start-relaxation"]["notes"]
    )
    documented = _documented_skill_text()
    assert "**+ Add atoms > Build with ASE**" in documented
    assert "placement_count" in documented
    assert "later `scatter-atoms` or `scatter-molecules` calls append" in documented
    assert "Use the common `start-relaxation` operation" in documented
    assert schema["operation_parameters"]["delete-selection"]["mode"] == "view-or-edit"
    render_area = schema["control_schema"]["properties"]["renderArea"]
    assert render_area["additionalProperties"] is False
    assert {"enabled", "followViewport", "fromCurrentView", "camera"}.issubset(
        render_area["properties"]
    )
    assert "embedProject" in schema["export_parameters"]["html"]["optional"]
    assert schema["operation_parameters"]["load-volumetric"]["required"] == ["path"]
    assert "precision" in schema["operation_parameters"]["load-volumetric"]["optional"]
    assert schema["operation_parameters"]["show-volumetric"]["required"] == [
        "datasetId",
        "level",
    ]
    assert {
        "smearingSigma",
        "smoothingIterations",
    }.issubset(schema["operation_parameters"]["show-volumetric"]["optional"])
    operation_object = schema["control_schema"]["properties"]["operation"]["oneOf"][1]

    def operation_schema(name: str) -> dict:
        return next(
            item["then"]
            for item in operation_object["allOf"]
            if item["if"]["properties"]["name"].get("const") == name
        )

    colorscale_schema = operation_schema("set-atom-colorscale")
    color_notes = schema["operation_parameters"]["set-atom-colorscale"]["notes"]
    assert "freez" in color_notes.lower()
    assert "follows the live GUI selection" not in color_notes
    assert "indices" in schema["operation_parameters"]["set-atom-colorscale"][
        "optional"
    ]
    assert colorscale_schema["properties"]["indices"] == {
        "type": "array",
        "items": {"type": "integer", "minimum": 0},
        "uniqueItems": True,
    }

    relax_added_schema = operation_schema("relax-added-atoms")
    assert "hkl" not in relax_added_schema["properties"]
    assert {
        "calculator", "cutoffMode", "cutoffDistance", "cutoffScale"
    }.issubset(relax_added_schema["properties"])
    assert {
        "calculator", "cutoffMode", "cutoffDistance", "cutoffScale"
    }.issubset(schema["operation_parameters"]["relax-added-atoms"]["optional"])

    registry_map_schema = operation_schema("calculate-registry-map")
    assert "space" not in registry_map_schema["properties"]
    assert "maxDisplacement" not in registry_map_schema["properties"]
    registry_start_schema = operation_schema("start-registry-relaxation")
    assert registry_start_schema["properties"]["space"]["enum"] == [
        "plane",
        "cartesian",
        "3d",
    ]
    assert registry_start_schema["properties"]["maxDisplacement"][
        "exclusiveMinimum"
    ] == 0

    scatter_atoms_schema = operation_schema("scatter-atoms")
    atoms_regions = scatter_atoms_schema["properties"]["regions"]
    assert atoms_regions["maxItems"] == 32
    assert atoms_regions["items"]["required"] == ["id", "role", "bounds"]
    assert atoms_regions["items"]["properties"]["role"]["enum"] == [
        "allow",
        "reject",
    ]
    for operation in ["scatter-atoms", "scatter-molecules", "update-add-atoms-region"]:
        item = operation_schema(operation)["properties"]["regions"]["items"]["properties"]
        assert item["basis"] == {"enum": ["cartesian", "fractional"], "default": "cartesian"}
    assert atoms_regions["items"]["properties"]["bounds"]["minItems"] == 6
    assert atoms_regions["items"]["properties"]["bounds"]["maxItems"] == 6
    scatter_molecules_schema = operation_schema("scatter-molecules")
    assert scatter_molecules_schema["properties"]["quantityMode"]["enum"] == [
        "count",
        "density",
    ]
    assert scatter_molecules_schema["properties"]["targetDensityGcm3"] == {
        "type": "number",
        "exclusiveMinimum": 0,
        "maximum": 100,
    }
    update_regions_schema = operation_schema("update-add-atoms-region")
    assert update_regions_schema["properties"]["regions"]["maxItems"] == 32
    assert update_regions_schema["properties"]["regions"]["items"]["properties"][
        "role"
    ]["enum"] == ["allow", "reject"]
    assert update_regions_schema["properties"]["regionMic"] == {"type": "boolean"}
    assert update_regions_schema["properties"]["constrainToDomain"] == {
        "type": "boolean"
    }
    relax_added_schema = next(
        item["then"]
        for item in operation_object["allOf"]
        if (
            item["if"]["properties"]["name"].get("const")
            == "relax-added-atoms"
        )
    )
    assert relax_added_schema["properties"]["allowEscape"] == {"type": "boolean"}
    assert relax_added_schema["properties"]["constrainToDomain"] == {
        "type": "boolean"
    }
    assert relax_added_schema["properties"]["device"]["enum"] == ["cpu", "cuda"]
    assert relax_added_schema["properties"]["cpuThreads"] == {
        "type": "integer",
        "minimum": 1,
    }
    clear_relaxation_schema = operation_schema("clear-relaxation-trajectory")
    assert clear_relaxation_schema["properties"]["retain"]["enum"] == [
        "displayed",
        "final",
        "initial",
    ]
    show_schema = next(
        item["then"]
        for item in operation_object["allOf"]
        if (
            item["if"]["properties"]["name"].get("const")
            == "show-volumetric"
        )
    )
    show_properties = show_schema["properties"]
    assert show_schema["required"] == ["datasetId", "level"]
    assert show_properties["surfaceMode"]["enum"] == ["single", "signed"]
    assert show_properties["stepSize"]["enum"] == [1, 2, 4]
    assert show_properties["smearingSigma"] == {
        "type": "number",
        "minimum": 0,
        "maximum": 8,
    }
    assert show_properties["smoothingIterations"] == {
        "type": "integer",
        "minimum": 0,
        "maximum": 30,
    }
    assert show_properties["opacity"] == {
        "type": "number",
        "minimum": 0.05,
        "maximum": 1,
    }
    assert show_properties["positiveColor"]["pattern"] == "^#[0-9A-Fa-f]{6}$"
    assert schema["operation_parameters"]["add-volumetric-plane"]["required"] == [
        "datasetId",
        "hkl",
    ]
    assert {
        "offsetAngstrom",
        "resolution",
        "colormap",
        "autoRange",
        "vmin",
        "vmax",
        "opacity",
    }.issubset(schema["operation_parameters"]["add-volumetric-plane"]["optional"])
    assert schema["operation_parameters"]["update-volumetric-planes"]["required"] == [
        "planeIds"
    ]
    assert schema["operation_parameters"]["remove-volumetric-planes"]["required"] == [
        "planeIds"
    ]
    assert schema["operation_parameters"]["combine-volumetric"]["required"] == [
        "datasetIds",
        "coefficients",
    ]
    assert "precision" in schema["operation_parameters"]["combine-volumetric"]["optional"]
    assert {
        "cutoff",
        "bins",
        "pairMode",
        "activePairs",
    }.issubset(schema["operation_parameters"]["calculate-rdf"]["optional"])
    assert "selected" in schema["operation_parameters"]["calculate-rdf"]["notes"]
    assert schema["operation_parameters"]["rotate-to-commensurate"]["required"] == [
        "angleDeg",
        "selection-or-indices",
    ]
    assert {
        "maxAreaRatio",
        "strainTolerance",
        "maxAngleDifferenceDeg",
        "showAtoms",
    }.issubset(
        schema["operation_parameters"]["rotate-to-commensurate"]["optional"]
    )
    assert schema["operation_parameters"]["apply-commensurate-cell"]["mode"] == "edit"
    assert schema["operation_parameters"]["load-commensurate-guest"]["required"] == [
        "path"
    ]
    assert {
        "strainTarget",
        "strainTolerance",
        "maxAreaRatio",
        "angleDeg",
        "gap",
        "showAtoms",
    }.issubset(
        schema["operation_parameters"]["load-commensurate-guest"]["optional"]
    )
    assert {
        "mode",
        "strainTarget",
        "strainTolerance",
        "maxAreaRatio",
        "angleDeg",
        "gap",
        "showAtoms",
        "snap",
    }.issubset(
        schema["operation_parameters"]["calculate-commensurate"]["optional"]
    )
    assert schema["operation_parameters"]["calculate-registry-map"]["required"] == [
        "selection-or-indices"
    ]
    assert schema["operation_parameters"]["calculate-registry-map"]["optional"] == [
        "indices",
        "metric",
        "gridX",
        "gridY",
        "pairCutoffs",
        "hkl",
    ]
    assert schema["operation_parameters"]["start-registry-relaxation"]["optional"] == [
        "indices",
        "hkl",
        "space",
        "maxDisplacement",
    ]
    assert schema["operation_parameters"]["set-registry-translation"]["required"] == [
        "active-registry-relaxation",
        "coordinates",
    ]
    assert schema["operation_parameters"]["set-interface-theme"] == {
        "mode": "view-or-edit",
        "required": ["theme"],
        "optional": ["palette"],
        "notes": schema["operation_parameters"]["set-interface-theme"]["notes"],
    }
    assert schema["operation_parameters"]["set-personal-visual-default"]["mode"] == (
        "view-or-edit"
    )
    assert schema["operation_parameters"]["restore-app-visual-defaults"]["required"] == [
        "confirm"
    ]
    operation_names = operation_object["properties"]["name"]["enum"]
    assert {
        "set-interface-theme",
        "set-personal-visual-default",
        "restore-app-visual-defaults",
        "center-selection-at-origin",
        "add-volumetric-plane",
        "update-volumetric-planes",
        "remove-volumetric-planes",
    }.issubset(operation_names)
    restore_schema = next(
        item["then"]
        for item in operation_object["allOf"]
        if (
            item["if"]["properties"]["name"].get("const")
            == "restore-app-visual-defaults"
        )
    )
    assert restore_schema["required"] == ["confirm"]
    assert restore_schema["properties"]["confirm"] == {"const": True}
    assert schema["export_parameters"]["rdf-csv"]["optional"] == [
        "cutoff",
        "bins",
        "pairMode",
        "activePairs",
        "usePbc", "convention", "includeCoordination", "groupBy", "frames", "start", "end", "stride",
    ]
    assert "maxAreaRatio" in schema["export_parameters"]["commensurate-csv"]["optional"]
    assert schema["export_parameters"]["registry-csv"]["optional"] == [
        "indices",
        "metric",
        "gridX",
        "gridY",
        "pairCutoffs",
        "hkl",
    ]
    frontend = (ROOT / "v_ase/static/main.js").read_text(encoding="utf-8")
    assert "hkl: request.hkl" in frontend
    assert "unsupported top-level field(s)" in frontend
    assert schema["accepts_natural_language"] is False
    assert schema["stdin_commands"] is False
    assert schema["collaboration"]["protocol"] == "v_ase.collaboration.v1"
    assert schema["collaboration"]["delivery"] == "ndjson-after-handshake"
    assert (
        schema["control_schema"]["properties"]["expectedRevision"]["minimum"]
        == 0
    )


def test_skill_documents_volumetric_and_rdf_end_to_end_contracts():
    documented = _documented_skill_text()
    for required in (
        "`load-volumetric`",
        "`show-volumetric`",
        "`combine-volumetric`",
        "`remove-volumetric`",
        "`calculate-rdf`",
        "`rdf-csv`",
        '`pairMode:"selected"`',
        "analysis.volumetricDatasets",
        "identical dimensions, cell, origin, PBC",
        "`periodicImageSpan`",
        "fixed `2 x 2 x 2`",
        "FP32",
        "FP64",
        "smearingSigma",
        "smoothingIterations",
        "display copy",
        "cell-boundary vertices",
        "analysis.volumetricSurface",
        "partialSignedSurface",
        "2,000,000",
        "concentration-weighted",
        "fully periodic 3D",
        "`periodic-pair-distribution`",
        "`use_pbc=false`",
        "Dock graph below the viewport",
        "V_ASE_MAX_VOLUMETRIC_POINTS",
    ):
        assert required in documented, required


def test_skill_documents_commensurate_and_registry_end_to_end_contracts():
    documented = _documented_skill_text()
    normalized = " ".join(documented.split())
    for required in (
        "`load-commensurate-guest`",
        "`remove-commensurate-guest`",
        "`calculate-commensurate`",
        "`rotate-to-commensurate`",
        "`apply-commensurate-cell`",
        "`dismiss-commensurate-cell`",
        "`calculate-registry-map`",
        "`commensurate-csv`",
        "`registry-csv`",
        "maxAreaRatio",
        "default `maxAreaRatio` of 16",
        "Strain × atom count",
        "max principal strain",
        "mean absolute strain",
        "actual host-plus-guest atom count",
        "examples/commensurate_host_guest",
        "1..128",
        "global Z",
        "cells-only",
        "shared in-plane origin",
        "candidate validity",
        "adaptive parent-lattice boundary shell",
        'camera:{fit:"commensurate"}',
        "within_area_limit",
        "geometry scores, not energies",
        "mass-weighted COM",
        "space: \"cartesian\"",
        "per-axis",
        "icon-only CSV",
        "CellMatch",
        "Stradi",
    ):
        assert required in documented or required in normalized, required


def test_legacy_guide_is_a_resolving_compatibility_link():
    legacy = ROOT / "v_ase/skills_v_ase.md"
    text = legacy.read_text(encoding="utf-8")
    target = re.search(r"\]\((skills/[^)]+/SKILL\.md)\)", text)
    assert target
    assert (legacy.parent / target.group(1)).resolve() == SKILL.resolve()
    assert "Save Project" in text
    assert "Include interactive rendered view" in text
    assert "human HTML Project action" not in text


def test_water_guide_native_example_matches_its_named_tool():
    from jsonschema import Draft202012Validator
    from v_ase.ai_tools import tool_catalog

    guide = (REFERENCES / "water-surface.md").read_text()
    blocks = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", guide, re.S)]
    native = next(block for block in blocks if "expected_document_id" in block)
    Draft202012Validator(tool_catalog()["vase_set_display"].input_schema).validate(native)
    assert native["display"]["water_surface"]["smoothing"] == 2.0
    assert native["display"]["water_interpolation"] == 1
    assert "vase_apply_scene.patch.display" in guide


def test_commensurate_rotation_schema_matches_the_global_z_runtime_contract():
    from jsonschema import Draft202012Validator
    from v_ase.ai_tools import tool_catalog

    focused = Draft202012Validator(ai_schema_payload({"operation": "rotate-to-commensurate"})["schema"])
    native = Draft202012Validator(tool_catalog()["vase_rotate_to_commensurate"].input_schema)
    request = {"name": "rotate-to-commensurate", "angleDeg": 21.2, "indices": [0, 1]}
    guards = {"expected_document_id": "example", "expected_revision": 0}
    for axis in ("Z", "z"):
        focused.validate({**request, "axis": axis})
        native.validate({"angle_deg": 21.2, "indices": [0, 1], "axis": axis, **guards})
    focused.validate(request)
    for axis in ([0, 0, 1], "X", "Y", "ALL"):
        assert not focused.is_valid({**request, "axis": axis})
        assert not native.is_valid({"angle_deg": 21.2, "indices": [0, 1], "axis": axis, **guards})


def test_apply_capability_index_lists_every_control_schema_key():
    text = (ROOT / 'v_ase/static/main.js').read_text()
    declared = re.search(r"\bapply: \[(.*?)\]", text, re.DOTALL).group(1)
    assert set(re.findall(r"'([^']+)'", declared)) == set(ai_schema_payload()['control_schema']['properties'])
