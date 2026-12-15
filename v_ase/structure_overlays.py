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


UNIT = [1, 1, 1]


def repetitions(values, pbc, count, cell):
    if not isinstance(values, list) or len(values) != 3 or any(type(n) is not int or n < 1 for n in values):
        raise ValueError("Enter three positive integer repeat counts.")
    if values == UNIT:
        return values
    for axis, n in enumerate(values):
        if n > 1 and (not pbc[axis] or not np.any(cell[axis])):
            raise ValueError(f"Axis {'abc'[axis]} needs a nonzero periodic cell vector.")
    if values[0] * values[1] * values[2] * count > 200_000:
        raise ValueError("Reduce the repeat counts to display at most 200,000 atoms.")
    return values


def row_repeats(row):
    data = row["atoms"]
    return repetitions(row["display"].get("supercell", UNIT), data["pbc"], len(data["positions"]), data["cell"])


def repeated(atoms, reps, *, centered=False):
    """Use the host's constraint-aware repetition and the renderer's image order."""
    from .server import repeat_atoms_as_supercell
    repetitions(reps, atoms.pbc, len(atoms), atoms.cell.array)
    if reps == UNIT:
        return atoms
    result = repeat_atoms_as_supercell(atoms, reps)
    if centered:
        shift = -((np.array(reps) - 1) // 2) @ atoms.cell.array
        result.translate(shift)
        result.set_celldisp(atoms.get_celldisp() + shift.reshape(atoms.get_celldisp().shape))
        # A fixed point or plane must follow the translated copy of its basis.
        for c in result.constraints:
            if getattr(c, "_type", None) == "point":
                c.origin += shift
            elif getattr(c, "_type", None) == "plane":
                a, b, c0, d = c.plane
                c.plane = (a, b, c0, d - np.dot([a, b, c0], shift))
    return result


def materialize(row):
    from .project import _json_copy
    reps = row_repeats(row)
    if reps == UNIT:
        raise ValueError("Choose at least one repeat count greater than one.")
    atoms = repeated(structure(row), reps, centered=True)
    n = len(row["atoms"]["positions"])
    copies = len(atoms) // n
    data = atoms_to_json(atoms)
    if row["atoms"].get("label_appearance"):
        data["label_appearance"] = row["atoms"]["label_appearance"] * copies
    old = row["atoms"]["metadata"]
    if "atom_radius_factors" in old:
        if len(old["atom_radius_factors"]) != n:
            raise ValueError("Invalid radius data for guest atoms.")
        data["metadata"]["atom_radius_factors"] = old["atom_radius_factors"] * copies
    if old.get("atom_color_scale"):
        scale = dict(old["atom_color_scale"])
        for key in ("colors", "values"):
            if isinstance(scale.get(key), list):
                scale[key] = scale[key] * copies
        data["metadata"]["atom_color_scale"] = scale
    display = dict(row["display"], supercell=UNIT.copy())
    for key in ("atomRadiusScales", "atomColors", "atomOpacities", "atomMaterials", "atomBondStyles"):
        mapping = display.get(key)
        if isinstance(mapping, dict):
            display[key] = {str(int(k) + j*n): value for k, value in mapping.items()
                            if k.isdigit() and int(k) < n for j in range(copies)}
    if "manualBondPairs" in display:
        display["manualBondPairs"] = [[a+j*n, b+j*n] for j in range(copies)
                                      for a, b in display["manualBondPairs"]]
    if isinstance(display.get("atomColorScaleIndices"), list):
        display["atomColorScaleIndices"] = [i+j*n for j in range(copies) for i in display["atomColorScaleIndices"]]
    if display.get("hiddenAtomReferences"):
        first = (np.array(reps) - 1) // 2
        hidden = []
        for ref in display["hiddenAtomReferences"]:
            match = re.fullmatch(r"atom:(\d+)|replica:(\d+):(-?\d+),(-?\d+),(-?\d+)", ref)
            if match:
                offset = [int(x or 0) for x in match.groups()[2:]] + first
                if np.all(offset >= 0) and np.all(offset < reps):
                    idx = int(match[1] or match[2]) + n * np.ravel_multi_index(offset, reps)
                    hidden.append(f"atom:{idx}")
        display["hiddenAtomReferences"] = hidden
    return dict(row, display=display, atoms=data,
                arrays={k: atoms.arrays[k].tolist() for k in row.get("arrays", {}) if k in atoms.arrays},
                ase_constraints=_json_copy([c.todict() for c in atoms.constraints]))


def read_source(path, name):
    from .project import VaseProject, normalize_visual_settings, read_project_document
    from .io import read_structure_frames
    filename = Path(name)
    if filename.suffix.lower() in (".vase", ".htm", ".html"):
        return read_project_document(path)
    fmt = {".traj": "traj", ".xyz": "extxyz", ".extxyz": "extxyz",
           ".cif": "cif", ".vasp": "vasp", ".poscar": "vasp", ".contcar": "vasp"}.get(filename.suffix.lower())
    if filename.name.upper() in ("POSCAR", "CONTCAR"):
        fmt = "vasp"
    if not fmt:
        raise ValueError("Choose a project, editable HTML, XYZ, TRAJ, CIF, POSCAR or CONTCAR.")
    try:
        frames = read_structure_frames(path, "0", fmt)
    except Exception as exc:
        raise ValueError(f"Cannot read {filename.name} as {fmt}.") from exc
    if not frames:
        raise ValueError("No structure found.")
    return VaseProject([frames[0]], normalize_visual_settings({"display": {"showCell": True}}), 0, {})


def _validate_display(display):
    pairs = display.get("manualBondPairs", [])
    if not isinstance(pairs, list) or any(
        not isinstance(pair, list) or len(pair) != 2
        or any(type(i) is not int or i < 0 for i in pair) for pair in pairs
    ):
        raise ValueError("Invalid overlay bond pairs.")
    if not isinstance(display.get("hiddenAtomReferences", []), list) or not all(
            isinstance(key, str) for key in display.get("hiddenAtomReferences", [])):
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
                row_repeats(row)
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
    for row in rows:
        row_repeats(row)
    warnings = ["The host camera, Sun, lighting and background apply to every structure.",
                "Right-click Unit cell to change guest repeats. Placement offsets are for display only."]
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
    if "supercell" in payload:
        updated = dict(row, display={**row["display"], "supercell": payload["supercell"]})
        row_repeats(updated)
        if payload.get("materialize") is True:
            updated = materialize(updated)
    elif "offset" in payload:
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


def match_row(session, payload):
    rows = current(session)
    key = payload.get("overlay_id")
    if key is None and len(rows) <= 1:
        return rows[0] if rows else None
    for row in rows:
        if row["id"] == key:
            return row
    raise ValueError("Select one overlay on the current frame for cell matching.")


def match_repeats(session, payload):
    basis = payload.get("cell_basis", "displayed")
    if basis not in ("original", "displayed"):
        raise ValueError("Choose original unit cells or displayed supercells.")
    row = match_row(session, payload)
    if basis == "original":
        return UNIT, UNIT
    return payload.get("host_repeats", UNIT), row_repeats(row) if row else UNIT


def match_guest(session, payload):
    row = match_row(session, payload)
    if row is None:
        return session.commensurate_guest_atoms
    return repeated(structure(row), match_repeats(session, payload)[1], centered=True)


def match_host(session, payload, atoms=None):
    if atoms is None:
        atoms = session.working_atoms
    if payload.get("mode") != "host-guest":
        return atoms
    return repeated(atoms, match_repeats(session, payload)[0], centered=True)


def consume(rows, key):
    """Keep unrelated guests and promote children without moving them."""
    removed = next(row for row in rows if row["id"] == key)
    return [dict(row, parent=removed.get("parent"),
                 offset=xyz(np.add(row["offset"], removed["offset"])))
            if row.get("parent") == key else row for row in rows if row["id"] != key]


def reindex(session, index, *, insert=False):
    frames = session.structure_overlays
    old = str(session.current_frame)
    session.structure_overlays = {
        str(int(k) + (1 if insert else -1) * (int(k) >= index)): rows
        for k, rows in frames.items() if insert or int(k) != index
    }
    if insert and old in frames:
        session.structure_overlays[str(index)] = frames[old]
