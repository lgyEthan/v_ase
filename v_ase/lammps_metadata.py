"""Validated, reversible metadata for native LAMMPS dumps. Never execute input."""

from collections import Counter
from copy import copy
from pathlib import Path
import math
import re
import numpy as np
from ase.data import atomic_numbers, atomic_masses, chemical_symbols
from ase.units import fs
from .io import (
    _lammps_dump_units,
    _guess_symbol_from_mass,
    _parse_lammps_data_atom,
    atom_labels,
    set_atom_labels,
    record_stored_result_state,
    FastLammpsDumpTrajectory,
)

STYLES = {"atomic": 5, "charge": 6, "molecular": 6, "bond": 6, "angle": 6, "full": 7}
PROPS = {"types", "masses", "charges", "molecules", "bonds"}


def _number(value):
    x = float(value)
    if not math.isfinite(x):
        raise ValueError("LAMMPS values must be finite.")
    return x


def _key(value):
    value = int(value)
    if not 0 < value < 2**63:
        raise ValueError("Expected a positive 64-bit LAMMPS identifier.")
    return str(value)


def parse_data(text, atom_style=None):
    """Read only literal data sections. Six fields alone do not identify the style."""
    sections = {k: [] for k in ("Atoms", "Masses", "Bonds", "Atom Type Labels", "Velocities")}
    origin = [0.0] * 3
    current = header = count = None
    for line in text.splitlines()[1:]:
        line, _, note = line.partition("#")
        line = line.strip()
        if not line:
            continue
        fields = line.split()
        if len(fields) == 4 and fields[2] in ("xlo", "ylo", "zlo"):
            origin["xyz".index(fields[2][0])] = _number(fields[0])
        if len(fields) == 5 and fields[-2:] == ["abc", "origin"]:
            origin = list(map(_number, fields[:3]))
        if re.fullmatch(r"[0-9]+\s+atoms", line):
            count = int(line.split()[0])
        elif re.match(r"^[a-zA-Z]", line):
            current = line
            if current == "Atoms" and note.strip():
                header = note.split()[0]
        elif current in sections:
            sections[current].append((line.split(), note.strip()))
    entries = sections["Atoms"]
    if not entries or len(entries) != count:
        raise ValueError("LAMMPS data needs an atom count and one Atoms row per ID.")
    style = atom_style if atom_style and atom_style != "auto" else header
    if not style:
        width = len(entries[0][0])
        style = {5: "atomic", 8: "atomic", 7: "full", 10: "full"}.get(width)
        if width in (6, 9) and any(not re.fullmatch(r"\d+", t[2]) for t, _ in entries):
            style = "charge"
    if style not in STYLES:
        raise ValueError(
            "Choose Atom style explicitly. Six columns can be charge or molecular."
        )
    types, inverse, masses, comments, rows, bonds = {}, {}, {}, {}, {}, []
    for fields, _ in sections["Atom Type Labels"]:
        ident, label = fields
        key = _key(ident)
        if key in types or label in inverse:
            raise ValueError("Duplicate Atom Type Labels.")
        types[key], inverse[label] = label, key

    def type_key(k):
        return inverse[k] if k in inverse else _key(k)

    for fields, comment in sections["Masses"]:
        ident, mass = fields
        key = type_key(ident)
        if key in masses or _number(mass) <= 0:
            raise ValueError("Duplicate or non-positive type mass.")
        masses[key] = float(mass)
        if comment in atomic_numbers:
            comments[key] = comment
    for fields, _ in entries:
        if len(fields) not in (STYLES[style], STYLES[style] + 3):
            raise ValueError(f"Row width does not match atom style {style}.")
        row = _parse_lammps_data_atom(
            fields, "molecular" if style in ("angle", "bond") else style
        )
        key = _key(row["id"])
        if key in rows:
            raise ValueError(f"Duplicate LAMMPS atom ID {key}.")
        rows[key] = [type_key(row["type"]), row["charge"], row["mol"]]
        if row["charge"] is not None:
            _number(row["charge"])
    seen = set()
    for fields, _ in sections["Bonds"]:
        bond_id, kind, a, b = fields
        a, b = _key(a), _key(b)
        if a not in rows or b not in rows or a == b or bond_id in seen:
            raise ValueError("Invalid bond ID or endpoint in LAMMPS data.")
        seen.add(bond_id)
        bonds.append([kind, a, b])
    velocities = {}
    for fields, _ in sections["Velocities"]:
        key = _key(fields[0])
        if key not in rows or key in velocities or len(fields) != 4:
            raise ValueError("Invalid or duplicate velocity row in LAMMPS data.")
        velocities[key] = list(map(_number, fields[1:]))
    if velocities and velocities.keys() != rows.keys():
        raise ValueError("Velocities must cover every LAMMPS atom ID.")
    return dict(
        origin=origin, velocities=velocities,
        style=style,
        rows=rows,
        labels=types,
        comments=comments,
        masses=masses,
        bonds=bonds,
    )


def parse_input(text):
    """Extract literal declarations for a small allowlist of many-body potentials."""
    result = {}
    for line in text.splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        cmd, *args = fields
        if (
            cmd in result
            or any(c in "".join(fields) for c in "$&;'\"")
            or cmd in ("include", "variable", "shell", "if", "jump", "python", "clear")
        ):
            raise ValueError(
                "Nonliteral or repeated input. Specify units and mappings manually."
            )
        if cmd in ("units", "atom_style", "read_data", "pair_style") and len(args) == 1:
            result[cmd] = args[0]
        elif (
            cmd == "pair_coeff"
            and args[:2] == ["*", "*"]
            and result.get("pair_style")
            in ("tersoff", "sw", "eam/alloy", "eam/fs", "meam/c", "reaxff")
        ):
            if (
                result["pair_style"] == "meam/c"
                or len(args) < 4
                or any(a not in atomic_numbers for a in args[3:])
            ):
                raise ValueError(
                    "Uncertain potential mapping. Assign elements manually."
                )
            result[cmd] = {str(i + 1): a for i, a in enumerate(args[3:])}
        elif cmd not in (
            "dimension",
            "boundary",
            "timestep",
            "neighbor",
            "neigh_modify",
            "thermo",
            "run",
        ):
            raise ValueError(
                f"Unsupported input directive {cmd}. Use literal declarations only."
            )
    _lammps_dump_units(result.get("units"))
    if "atom_style" in result and result["atom_style"] not in STYLES:
        raise ValueError("Unsupported atom style. Choose manually.")
    return result


def _array(a, key, values):
    a.set_array(key, None)
    if values is not None:
        a.set_array(key, np.asarray(values))


def _derived(a, u):
    tags = dict(a.info.get("v_ase_array_units", {}))
    if "lammps_time" in a.info:
        a.info.pop("time_fs", None)
        if u.known:
            a.info["time_fs"] = a.info["lammps_time"] * u.factor("time") / fs
    for k in ("vx", "vy", "vz", "energy", "ke", "pe"):
        if k in a.arrays:
            tags[k] = (
                ("Å/fs" if k.startswith("v") else "eV") if u.known else u.native_unit
            )
    for k, name in (("masses", "amu"), ("forces", "eV/A"), ("initial_charges", "e")):
        if k in a.arrays:
            tags[k] = name if u.known else u.native_unit
        else:
            tags.pop(k, None)
    if all("v" + k in a.arrays for k in "xyz"):
        if u.known and "masses" in a.arrays:
            a.set_velocities(np.column_stack([a.arrays["v" + k] for k in "xyz"]) / fs)
        else:
            a.set_array("momenta", None)
    a.info["v_ase_array_units"] = tags
    a.info["lammps_units"] = u.style or "unknown"
    a.info["v_ase_position_unit"] = "A" if u.known else u.native_unit


def scalar_factor(name, u):
    if not u.known:
        return 1.0
    if name in ("vx", "vy", "vz"):
        return u.factor("velocity") * fs
    return u.factor("energy") if name in ("energy", "ke", "pe") else 1.0


def annotate_dump(a, columns, u, elapsed, header):
    # Fast frames inherit the template's metadata, but TIME is per frame.
    a.info.pop("lammps_time", None)
    a.info.pop("time_fs", None)
    a.info.update(lammps_dump=True, lammps_header=header, lammps_columns=columns)
    a.info["lammps_unwrapped"] = any(all(k + suffix in columns for k in "xyz")
                                     for suffix in ("u", "su"))
    if elapsed is not None:
        a.info["lammps_time"] = _number(elapsed)
    for k in ("vx", "vy", "vz", "energy", "ke", "pe"):
        if k in columns:
            _array(a, k, a.arrays[k] * scalar_factor(k, u))
    _derived(a, u)


def _choice(k, data, mass, u, explicit=None, script=None):
    evidence = []
    if explicit and explicit != "X" and explicit in atomic_numbers:
        evidence.append(("element", explicit))
    for source, val in [
        ("type_label", data.get("labels", {}).get(k)),
        ("mass_comment", data.get("comments", {}).get(k)),
        ("potential", (script or {}).get(k)),
    ]:
        if val in atomic_numbers and val != "X":
            evidence.append((source, val))
    if not evidence and u.known and mass is not None:
        guess = _guess_symbol_from_mass(mass, reject_ambiguous=True)
        if guess:
            evidence.append(("mass_inferred", guess))
    return (evidence or [("unknown", "X")])[0], evidence


def standalone(a, data, style):
    u = _lammps_dump_units(style)
    ids = a.arrays.get("id", a.arrays.get("lammps_id"))
    ids = list(map(str, ids)) if ids is not None else sorted(data["rows"], key=int)
    if set(ids) != set(data["rows"]):
        raise ValueError("Data reader changed atom IDs.")
    keys = [data["rows"][i][0] for i in ids]
    _array(a, "lammps_id", np.asarray(ids, dtype=np.int64))
    _array(a, "lammps_type", np.asarray(keys, dtype=np.int64))
    set_atom_labels(a, keys)
    m = [data["masses"].get(k) for k in keys]
    if all(x is not None for x in m):
        a.set_masses(np.asarray(m) * u.factor("mass"))
    else:
        a.set_array("masses", None)
    choices = [
        _choice(k, data, None if v is None else v * u.factor("mass"), u)[0]
        for k, v in zip(keys, m)
    ]
    a.set_chemical_symbols([s for _, s in choices])
    _array(a, "lammps_element_source", [v for v, _ in choices])
    if "initial_charges" in a.arrays:
        a.set_initial_charges(
            np.array([data["rows"][i][1] or 0 for i in ids]) * u.factor("charge")
        )
    f = u.factor("distance")
    a.positions[:] *= f
    a.set_cell(a.cell.array * f)
    a.set_celldisp(np.asarray(data["origin"]) * f)
    # ASE has already used its default metal style. Rebuild from the original
    # rows after resolving units and masses, including file-native velocities.
    a.set_array("momenta", None)
    if data["velocities"]:
        native = np.array([data["velocities"][i] for i in ids])
        for axis, values in zip("xyz", native.T):
            _array(a, "v" + axis, values * scalar_factor("v" + axis, u))
    _derived(a, u)


def types_of(a):
    return [
        str(k)
        for k in a.arrays.get(
            "lammps_type", a.arrays.get("lammps_element", ["X"] * len(a))
        )
    ]


def _rescale(a, old, new):
    # Record native values once. If a user edits an array, refresh only that baseline.
    if old == new:
        return

    def scale(name, values, q):
        before, after = old.factor(q), new.factor(q)
        if q == "velocity":
            before *= fs if old.known else 1
            after *= fs if new.known else 1
        key = "lammps_native_" + name
        internal = name in ("cell", "origin")
        native = (a.info if internal else a.arrays).get(key)
        if native is None or not np.array_equal(np.asarray(native) * before, values):
            native = np.asarray(values) / before
            if internal:
                a.info[key] = native.tolist()
            else:
                _array(a, key, native)
        return np.asarray(native) * after

    a.positions[:] = scale("positions", a.positions, "distance")
    a.set_cell(scale("cell", a.cell.array, "distance"))
    a.set_celldisp(scale("origin", np.asarray(a.get_celldisp()).reshape(3), "distance"))
    for key, q in (
        ("forces", "force"),
        ("initial_charges", "charge"),
        ("masses", "mass"),
        ("vx", "velocity"),
        ("vy", "velocity"),
        ("vz", "velocity"),
        ("energy", "energy"),
        ("pe", "energy"),
        ("ke", "energy"),
    ):
        if key in a.arrays:
            _array(a, key, scale(key, a.arrays[key], q))


def apply_plan(frame, plan):
    """Pure frame transform. A virtual source holds a single plan for all frames."""
    a = frame.copy()
    old = _lammps_dump_units(a.info.get("lammps_units"))
    u = _lammps_dump_units(plan["units"])
    from .results import stored_results_current
    # Unit conversion alone preserves the validity of a fresh imported result.
    if old != u and stored_results_current(frame):
        a.info.pop("v_ase_stored_result_state", None)
    _rescale(a, old, u)
    data = plan.get("data") or {}
    props = set(plan["properties"])
    columns = a.info["lammps_columns"]
    ids = [str(i) for i in a.arrays.get("lammps_id", [])]
    if plan.get("replace"):
        for name, column in [
            ("initial_charges", "q"),
            ("masses", "mass"),
            ("mol", "mol"),
            ("lammps_type", "type"),
        ]:
            if column not in columns:
                a.set_array(name, None)
        a.info.pop("lammps_static_bonds", None)
    rows = data.get("rows", {})
    if rows and plan["matched"]:
        if "types" in props and "type" not in columns:
            _array(
                a, "lammps_type", np.array([rows[i][0] for i in ids], dtype=np.int64)
            )
        for prop, name, column, idx in [
            ("charges", "initial_charges", "q", 1),
            ("molecules", "mol", "mol", 2),
        ]:
            if prop in props and column not in columns:
                values = [rows[i][idx] for i in ids]
                if any(v is None for v in values):
                    raise ValueError(f"Data lacks {prop}.")
                _array(
                    a,
                    name,
                    (
                        np.array(values) * u.factor("charge")
                        if idx == 1
                        else np.array(values, dtype=np.int64)
                    ),
                )
        if "bonds" in props:
            a.info["lammps_static_bonds"] = data["bonds"]
    keys = types_of(a)
    labels = atom_labels(a)
    original = a.arrays.get("lammps_element", [None] * len(a))
    default = a.arrays.get("masses")
    symbols, sources, masses = [], [], []
    for j, k in enumerate(keys):
        row = plan["mapping"].get(k, {})
        if "label" in row:
            labels[j] = row["label"]
        m = None if default is None else float(default[j])
        if "masses" in props and "mass" not in columns and k in data.get("masses", {}):
            m = data["masses"][k] * u.factor("mass")
        if "native_mass" in row:
            m = row["native_mass"] * u.factor("mass")
        if (
            "mass" in columns
            and "native_mass" in row
            and "lammps_original_mass" not in a.arrays
        ):
            _array(a, "lammps_original_mass", default / u.factor("mass"))
        if "native_mass" not in row and "lammps_original_mass" in a.arrays:
            m = a.arrays["lammps_original_mass"][j] * u.factor("mass")
        (source, symbol), _ = _choice(
            k,
            data if "types" in props else {},
            m,
            u,
            original[j],
            plan.get("potential"),
        )
        if "element" in row:
            source, symbol = "user", row["element"]
        if row.get("reset"):
            if not u.known or symbol == "X":
                raise ValueError("ASE mass needs a known element and physical units.")
            m = float(atomic_masses[atomic_numbers[symbol]])
        masses.append(m)
        sources.append(source)
        symbols.append(symbol)
    if all(m is not None for m in masses):
        a.set_masses(masses)
    elif any(m is not None for m in masses):
        raise ValueError(
            "Complete the mass table for every type or deselect Atomic masses."
        )
    else:
        a.set_array("masses", None)
    a.set_chemical_symbols(symbols)
    set_atom_labels(a, labels)
    _array(a, "lammps_element_source", sources)
    a.info["lammps_settings"] = {
        k: v for k, v in plan.items() if k not in ("data", "matched", "replace")
    }
    _derived(a, u)
    record_stored_result_state(a)
    return a


def _input_frames(session):
    for i in range(session.frame_count):
        if i == session.current_frame:
            yield session.working_atoms
        elif session.trajectory_source is not None:
            yield session.trajectory_source.read_atoms(i)
        else:
            yield session.trajectory_frames[i]


def configure(session, request, *, commit=False):
    """Preview and commit run the same validation under the session lock."""
    a = session.working_atoms
    if not a.info.get("lammps_dump"):
        raise ValueError("Open a LAMMPS dump first.")
    if session.is_relaxing or session.atom_addition is not None:
        raise ValueError("Finish the active calculation or placement first.")
    previous = a.info.get("lammps_settings", {})
    script = parse_input(request.get("input") or "")
    source = session.trajectory_source
    if source is not None and not isinstance(source, FastLammpsDumpTrajectory):
        raise ValueError("Switch to Edit mode for this indexed source.")
    detach = bool(request.get("detach"))
    style = request.get("atom_style")
    if style in ("auto", None):
        style = script.get("atom_style")
    if detach:
        data = {}
    elif request.get("data"):
        data = parse_data(request["data"], style)
    else:
        data = getattr(source, "metadata_plan", None) or {}
        data = data.get("data") or previous.get("attachment") or {}
    attachment = bool(request.get("data")) or detach
    units = request.get("units", a.info.get("lammps_units"))
    header = a.info.get("lammps_header")
    if units == "auto":
        units = header
    if units in (None, "unknown") and script.get("units"):
        units = script["units"]
    u = _lammps_dump_units(units)
    old = _lammps_dump_units(a.info["lammps_units"])
    props = set(
        request.get(
            "properties",
            (
                previous.get("properties", ["types", "masses"])
                if not attachment
                else ["types", "masses"]
            ),
        )
    )
    if not props <= PROPS:
        raise ValueError("Unknown metadata property.")
    mapping = {k: dict(v) for k, v in previous.get("mapping", {}).items()}
    for k, row in request.get("mapping", {}).items():
        item = mapping.setdefault(str(k), {})
        if "element" in row:
            if row["element"] in ("", None):
                item.pop("element", None)
            elif row["element"] in atomic_numbers:
                item["element"] = row["element"]
            else:
                raise ValueError("Choose an element symbol or X.")
        if "label" in row:
            label = str(row["label"]).strip()
            if not 0 < len(label) <= 100 or any(ord(x) < 32 for x in label):
                raise ValueError("Enter a non-empty label of at most 100 characters.")
            item["label"] = label
        if row.get("reset") or "mass" in row:
            item.pop("native_mass", None)
            item.pop("reset", None)
            if row.get("reset"):
                item["reset"] = True
            elif row["mass"] is not None:
                val = _number(row["mass"])
                if val <= 0:
                    raise ValueError("Simulation masses must be positive.")
                item["native_mass"] = val / u.factor("mass")
    rows = data.get("rows", {})
    by_type = set(x[0] for x in rows.values())
    matched = bool(rows)
    dynamic = False
    reference = None
    conflicts = set()
    problems = set()
    counts = Counter(types_of(a))
    samples = {}
    potential = script.get("pair_coeff", previous.get("potential", {}))
    if script.get("units") and script["units"] != u.style:
        conflicts.add("Input and selected unit styles differ.")
    if header and header != u.style:
        conflicts.add(f"File declares {header}. Confirm the override.")
    # Scan at most one frame at a time. For preview without a data file, a
    # virtual source already enforces a fixed identity when decoding each frame.
    frames = [a] if source is not None and not rows else _input_frames(session)
    for frame in frames:
        if (
            not frame.info.get("lammps_dump")
            or frame.info["lammps_units"] != a.info["lammps_units"]
        ):
            raise ValueError(
                "Mixed readers or units. Split the trajectory before changing metadata."
            )
        ids = list(map(str, frame.arrays.get("lammps_id", [])))
        if ids and (len(set(ids)) != len(frame) or min(map(int, ids)) <= 0):
            raise ValueError("Duplicate or invalid atom IDs.")
        keys = types_of(frame)
        if rows:
            if not ids:
                matched = False
                problems.add("No dump IDs. Only matching types can be used.")
                if "type" not in frame.info["lammps_columns"]:
                    raise ValueError("No IDs or types to match.")
            elif len(ids) != len(rows) or set(ids) != rows.keys():
                matched = False
                problems.add(
                    "Atom counts or ID sets differ. Per-atom properties are blocked."
                )
            elif "type" not in frame.info["lammps_columns"]:
                keys = [rows[i][0] for i in ids]
                if frame is a:
                    counts = Counter(keys)
            elif any(rows[i][0] != k for i, k in zip(ids, keys)):
                matched = False
                problems.add(
                    "Atom types differ at matching IDs. Only type-level properties can be used."
                )
            missing = set(keys) - by_type - set(data["masses"]) - set(data["labels"])
            if missing:
                problems.add("Missing data types: " + ", ".join(sorted(missing)))
        identity = dict(zip(ids or range(len(frame)), keys))
        if reference is None:
            reference = identity
        elif reference != identity:
            dynamic = True
            matched = False
            problems.add(
                "IDs or types change across frames. Static per-atom properties are blocked."
            )
        labels = atom_labels(frame)
        el = frame.arrays.get("lammps_element")
        mm = frame.arrays.get("masses")
        for j, k in enumerate(keys):
            rec = samples.setdefault(
                k, dict(elements=set(), masses=set(), label=labels[j])
            )
            if el is not None:
                rec["elements"].add(str(el[j]))
            if (
                mm is not None
                and "mass" in frame.info["lammps_columns"]
                and len(rec["masses"]) < 2
            ):
                rec["masses"].add(float(mm[j]) / old.factor("mass") * u.factor("mass"))
    if (
        rows
        and not matched
        and not all("type" in x.info["lammps_columns"] for x in [a])
    ):
        raise ValueError("Without matching IDs, a dump type column is required.")
    if rows and not matched and props & {"charges", "molecules", "bonds"} and commit:
        raise ValueError("ID/type mismatch. Only type-level mapping is safe.")
    if set(mapping) - samples.keys() and commit:
        raise ValueError("Mapping refers to missing atom types.")
    table = []
    for k, sample in samples.items():
        values = sample["masses"]
        m = data.get("masses", {}).get(k) if "masses" in props else None
        if m is not None:
            m *= u.factor("mass")
        if (
            values
            and m is not None
            and any(not np.isclose(m, v, rtol=1e-5, atol=0) for v in values)
        ):
            conflicts.add(f"Type {k}: dump mass takes precedence over data.")
        if values:
            m = min(values)
        row = mapping.get(k, {})
        if "native_mass" in row:
            m = row["native_mass"] * u.factor("mass")
        (src, element), evidence = _choice(
            k,
            data if "types" in props else {},
            m,
            u,
            next(iter(sorted(sample["elements"])), None),
            potential,
        )
        if len({v for _, v in evidence} | sample["elements"]) > 1:
            conflicts.add(
                f"Type {k}: conflicting element assignments. Check the mapping."
            )
        if "element" in row:
            src, element = "user", row["element"]
        ref = float(atomic_masses[atomic_numbers[element]]) if element != "X" else None
        if row.pop("reset", False):
            if not u.known or ref is None:
                raise ValueError("ASE mass needs a known element and physical units.")
            row["native_mass"] = ref / u.factor("mass")
            m = ref
        table.append(
            dict(
                type=k,
                count=counts[k],
                element=element,
                label=row.get("label", sample["label"]),
                mass=m,
                reference=ref,
                source=src,
                variable=len(values) > 1,
                custom=bool(
                    u.known
                    and ref
                    and m is not None
                    and abs(m - ref) > max(0.005, ref * 0.001)
                ),
            )
        )
    if problems:
        conflicts.update(problems)
    plan = dict(
        units=u.style or "unknown",
        data=data,
        properties=sorted(props),
        mapping=mapping,
        potential=potential,
        matched=matched,
        replace=True,
        filename=(
            (
                Path(request.get("name") or "data").name
                if request.get("data")
                else previous.get("filename")
            )
            if data
            else None
        ),
    )
    if data:
        plan["attachment"] = data
    out = dict(
        table=table,
        units=plan["units"],
        header=header,
        frames=session.frame_count,
        atoms=len(a),
        data_atoms=len(rows),
        name=plan["filename"],
        style=data.get("style", style or "auto"),
        matched=matched,
        has_ids="lammps_id" in a.arrays,
        dynamic=dynamic,
        warnings=sorted(conflicts),
        charges=any(r[1] is not None for r in rows.values()),
        molecules=any(r[2] is not None for r in rows.values()),
        bonds=len(data.get("bonds", [])),
        properties=plan["properties"],
        physical=u.known,
        elements={
            s: float(atomic_masses[i]) for i, s in enumerate(chemical_symbols) if i
        },
        revision=session.collaboration_revision,
    )
    if not commit:
        return out
    if conflicts and not request.get("confirm"):
        raise ValueError("Review the warnings and confirm before applying.")
    if source is not None:
        new = copy(source)
        if not hasattr(source, "native_cells"):
            new.native_cells = source.cells / source.units.factor("distance")
            new.native_origins = (
                None
                if source.origins is None
                else source.origins / source.units.factor("distance")
            )
        new.cells = new.native_cells * u.factor("distance")
        new.origins = (
            None
            if new.native_origins is None
            else new.native_origins * u.factor("distance")
        )
        new.units = u
        new.metadata_plan = plan
        new.template_atoms = None
        new.build_template()
        updated = new.read_atoms(session.current_frame)

    else:
        updated_frames = [apply_plan(f, plan) for f in _input_frames(session)]
        updated = updated_frames[session.current_frame].copy()
    session.push_history(include_trajectory=True, appearance_only=True)
    if source is not None:
        session.trajectory_source = new
    else:
        session.trajectory_frames = updated_frames
    session.working_atoms = updated
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    return out
