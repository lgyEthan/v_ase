"""Guards for the large-structure speed fixes in 0.6.3.

Timings are not asserted (they depend on the machine); these tests keep the
code on the fast paths and check the fast paths give the same results.
"""

import json
import re
from pathlib import Path

from ase.build import bulk, molecule
from fastapi.testclient import TestClient

from v_ase.serialization import atoms_to_json
from v_ase.server import app
from v_ase.session import EditorSession, sessions

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "v_ase" / "static"


def test_structure_routes_use_the_direct_json_writer():
    # A response_model makes FastAPI write JSON with Pydantic instead of
    # walking every value through jsonable_encoder (seconds at 100k atoms).
    wanted = {
        "/api/atoms/{session_id}",
        "/api/file/load/{session_id}",
        "/api/file/load-path/{session_id}",
    }
    found = {route.path: route for route in app.routes if getattr(route, "path", None) in wanted}
    assert set(found) == wanted
    for path, route in found.items():
        assert route.response_model is not None, path


def test_atoms_response_matches_the_session_payload():
    atoms = bulk("Cu", "fcc", a=3.6) * (4, 4, 4)
    atoms.set_initial_charges([0.1] * len(atoms))
    session = EditorSession("speed-json-test", atoms.copy(), atoms.copy())
    sessions[session.session_id] = session
    try:
        response = TestClient(app).get(f"/api/atoms/{session.session_id}")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        body = response.json()
        assert len(body["positions"]) == len(atoms)
        assert body["visual"]["colors"] == body["visual"]["base_colors"]
        assert body["charges"] == [0.1] * len(atoms)
    finally:
        sessions.pop(session.session_id, None)


def test_per_element_lookups_keep_per_atom_values():
    atoms = molecule("CH3CH2OH")
    data = atoms_to_json(atoms)
    visual = data["visual"]
    numbers = data["atomic_numbers"]
    for key in ("colors", "base_colors", "radii", "covalent_radii", "bond_radii", "vdw_radii"):
        assert len(visual[key]) == len(numbers), key
    by_number = {}
    for index, number in enumerate(numbers):
        values = tuple(visual[key][index] for key in ("colors", "radii", "bond_radii", "vdw_radii"))
        assert by_number.setdefault(number, values) == values
    assert visual["radii"] is not visual["covalent_radii"]
    assert json.loads(json.dumps(data)) == data


def test_selection_panel_checks_the_selection_once_per_update():
    # Select all on 10k atoms took ~8 s when the radius readout re-read the
    # whole selection for every atom.
    editor = (STATIC / "selected_appearance.js").read_text(encoding="utf-8")
    assert re.search(r"valueForRadius\(index, \{ checked = false \} = \{\}\)", editor)
    assert "context.indexSet ||= new Set(context.indices)" in editor
    main = (STATIC / "main.js").read_text(encoding="utf-8")
    assert "valueForRadius(index, { checked: true })" in main


def test_hidden_atom_set_is_reused_between_per_atom_checks():
    # Building a new Set per atom made Select all on 200k atoms take ~3 s.
    main = (STATIC / "main.js").read_text(encoding="utf-8")
    body = main.split("    hiddenAtomReferenceSet() {", 1)[1].split("\n    }\n", 1)[0]
    assert "this.hiddenReferenceCache" in body
    assert "cache?.list === list" in body
    renderer = (STATIC / "renderer.js").read_text(encoding="utf-8")
    visible = renderer.split("    atomReferenceVisible(index, cellOffset = null) {", 1)[1].split("\n    }\n", 1)[0]
    assert "if (!hidden.size) return true;" in visible


def test_bond_rebuild_shares_appearances_and_skips_needless_image_searches():
    renderer = (STATIC / "renderer.js").read_text(encoding="utf-8")
    assert renderer.count("this.withBondAppearanceMemo(") >= 2
    assert "computeBondAppearance(left, right, endpointIndex)" in renderer
    distance = renderer.split("    bondDistanceSquared(", 1)[1].split("\n    }\n", 1)[0]
    assert "this.minimumImageSafeRadiusSquared(cache)" in distance
    assert "(spacing / 2) ** 2 * (1 - 1e-9)" in renderer


def test_water_detection_uses_numeric_bins_and_skips_distant_images():
    # 200k-atom water took ~8 s, mostly string bin keys and 27 images per O.
    water = (STATIC / "water_geometry.js").read_text(encoding="utf-8")
    assert "const binKey=(x,y,z)=>" in water
    assert ".join(',')" not in water.split("export function detectWater", 1)[1].split("\n}\n", 1)[0]
    assert "f[d]+n< -margin[d]||f[d]+n>=1+margin[d]" in water
