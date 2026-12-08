"""Frame-local display structures. Offsets never enter scientific coordinates."""
from __future__ import annotations

from pathlib import Path
import json
import re
import uuid

import numpy as np
from ase import Atoms
from ase.data import atomic_numbers
from ase.constraints import dict2constraint

from .atom_radius import atom_radius_factors_for_atoms, normalize_atom_radius_mapping
from .io import set_atom_labels
from .serialization import atoms_to_json

MAX_BYTES = 256 * 1024 * 1024


def _validate_display(display):
    pairs = display.get("manualBondPairs", [])
    if not isinstance(pairs, list) or any(
        not isinstance(pair, list) or len(pair) != 2
        or any(type(i) is not int or i < 0 for i in pair) for pair in pairs
    ):
        raise ValueError("Invalid overlay bond pairs.")
    if not isinstance(display.get("hiddenAtomReferences", []), list):
        raise ValueError("Invalid overlay atom visibility.")


def xyz(values):
    point = np.asarray(values, dtype=float)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected three finite Cartesian coordinates.")
    return point.tolist()


def structure(row):
    data = row["atoms"]
    species = data["chemical_symbols"]
    if (not isinstance(species, list) or not species
            or any(not isinstance(s, str) or s not in atomic_numbers for s in species)
            or not isinstance(data["symbols"], list) or len(data["symbols"]) != len(species)
            or any(not isinstance(s, str) or not s.strip() for s in data["symbols"])
            or not all(isinstance(data.get(field), dict) for field in ("metadata", "visual", "constraints"))
            or np.shape(data["cell"]) != (3, 3) or np.shape(data["positions"]) != (len(species), 3)
            or np.shape(data["pbc"]) != (3,) or not all(isinstance(p, bool) for p in data["pbc"])):
        raise ValueError("Invalid overlay geometry, labels or periodic boundaries.")
    atoms = Atoms(species, positions=data["positions"],
                  cell=data["cell"], pbc=data["pbc"], celldisp=xyz(data["cell_origin"]))
    if not len(atoms) or not np.isfinite(atoms.positions).all() or not np.isfinite(atoms.cell.array).all():
        raise ValueError("Overlay coordinates must be finite and nonempty.")
    for key in ("masses", "tags", "initial_charges", "initial_magmoms"):
        if key in row.get("arrays", {}):
            values = np.asarray(row["arrays"][key], dtype=int if key == "tags" else float)
            if not np.isfinite(values).all() or values.shape not in (
                    [(len(atoms),), (len(atoms), 3)] if key == "initial_magmoms" else [(len(atoms),)]):
                raise ValueError(f"Invalid overlay array: {key}.")
            atoms.set_array(key, values)
    atoms.set_constraint([dict2constraint(item) for item in row.get("ase_constraints", [])])
    set_atom_labels(atoms, data["symbols"])
    if data.get("metadata", {}).get("units") not in (None, "angstrom"):
        atoms.info["v_ase_position_unit"] = data["metadata"]["units"]
    return atoms


def encode(frames):
    raw = json.dumps(frames, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("The combined structure overlays exceed 256 MiB.")
    return raw


def decode(raw, count):
    from .project import normalize_visual_settings

    frames = json.loads(raw)
    if not isinstance(frames, dict):
        raise ValueError("Invalid overlay frame map.")
    try:
        for index, rows in frames.items():
            if not 0 <= int(index) < count or str(int(index)) != index or not isinstance(rows, list):
                raise ValueError("Invalid overlay frame.")
            seen = set()
            for row in rows:
                key = row["id"]
                if not re.fullmatch("[a-f0-9]{32}", key) or key in seen or (
                        row.get("parent") is not None and row["parent"] not in seen):
                    raise ValueError("Invalid overlay hierarchy.")
                seen.add(key)
                if not isinstance(row["name"], str) or not isinstance(row["display"], dict):
                    raise ValueError("Invalid overlay name or appearance.")
                if not isinstance(row.get("visible"), bool):
                    raise ValueError("Invalid overlay visibility.")
                row["offset"] = xyz(row["offset"])
                row["display"] = normalize_visual_settings({"display": row["display"]})["display"]
                _validate_display(row["display"])
                structure(row)
        encode(frames)
    except (IndexError, KeyError, TypeError, OverflowError, AssertionError, AttributeError) as error:
        raise ValueError("Invalid structure overlay data.") from error
    return frames


def import_rows(project, name):
    """Re-key the complete subtree, even when the same project is imported twice."""
    from .export import _html_atom_color_scale_frames
    from .project import _json_copy

    index = project.current_frame
    atoms = project.frames[index]
    if not len(atoms):
        raise ValueError("The saved frame has no atoms.")
    settings = project.settings
    display = dict(settings.get("display", settings))
    display.pop("structureOverlays", None)
    _validate_display(display)
    data = atoms_to_json(atoms)
    scale = _html_atom_color_scale_frames(project.frames, settings, [], index)[index]
    if scale:
        data["metadata"]["atom_color_scale"] = scale
    mapping = normalize_atom_radius_mapping(display.get("atomRadiusMapping"), strict=True)
    if mapping["enabled"]:
        data["metadata"]["atom_radius_factors"] = atom_radius_factors_for_atoms(atoms, mapping).tolist()
    root = uuid.uuid4().hex
    rows = [dict(id=root, parent=None, name=Path(name).name, atoms=data, display=display,
                 arrays={key: atoms.arrays[key].tolist() for key in
                         ("masses", "tags", "initial_charges", "initial_magmoms") if key in atoms.arrays},
                 ase_constraints=_json_copy([c.todict() for c in atoms.constraints]),
                 offset=[0., 0., 0.], visible=True)]
    keys = {None: root}
    for child in settings.get("structureOverlays", {}).get(str(index), []):
        key = keys[child["id"]] = uuid.uuid4().hex
        rows.append(dict(child, id=key, parent=keys[child.get("parent")]))
    warnings = ["The host camera, Sun, lighting and background apply to every structure.",
                "Repeat uses the host cell. Placement offsets do not affect analysis."]
    if any(item["display"].get("supercell", [1, 1, 1]) != [1, 1, 1] for item in rows):
        warnings.append("Each guest shows one unit cell. Its saved display repeats are omitted.")
    if len(project.frames) > 1:
        warnings.append(f"Only saved frame {index + 1} of {len(project.frames)} is imported.")
    if project.volumetric_datasets:
        warnings.append("Volumetric data, slices and isosurfaces stay in the source project.")
    if project.commensurate_guest_atoms is not None:
        warnings.append("The temporary lattice-matching guest is not a scene overlay and is omitted.")
    warnings.append("Graphs, measurements, vector layers, water and polyhedra are not imported.")
    return rows, warnings


def change(rows, payload):
    key = payload.get("id")
    row = next((item for item in rows if item["id"] == key), None)
    if row is None:
        raise ValueError("This overlay is no longer on the current frame.")
    if payload.get("remove") is True:
        removed = {key}
        for item in rows:
            if item.get("parent") in removed:
                removed.add(item["id"])
        return [item for item in rows if item["id"] not in removed]
    if "offset" in payload:
        updated = dict(row, offset=xyz(payload["offset"]))
    else:
        part, value = payload.get("part"), payload.get("visible")
        if not isinstance(value, bool) or part not in ("visible", "showAtoms", "showBonds", "showCell"):
            raise ValueError("Invalid overlay component.")
        updated = dict(row, visible=value) if part == "visible" else dict(
            row, display={**row["display"], part: value})
    return [updated if item is row else item for item in rows]


def current(session):
    return session.structure_overlays.get(str(session.current_frame), [])


def match_guest(session):
    rows = current(session)
    if len(rows) > 1:
        raise ValueError("Match periodic cells requires exactly one guest. Remove extra overlays first.")
    return structure(rows[0]) if rows else session.commensurate_guest_atoms


def reindex(session, index, *, insert=False):
    frames = session.structure_overlays
    old = str(session.current_frame)
    session.structure_overlays = {
        str(int(k) + (1 if insert else -1) * (int(k) >= index)): rows
        for k, rows in frames.items() if insert or int(k) != index
    }
    if insert and old in frames:
        session.structure_overlays[str(index)] = frames[old]
