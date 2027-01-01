"""Lazy discovery and extraction of numeric per-atom scalar fields."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from urllib.parse import quote, unquote

import numpy as np
from ase.outputs import all_outputs
from ase.units import fs

from .results import cached_calculator_results, stored_result_array


_EXCLUDED_ARRAYS = {"numbers", "positions", "forces", "v_ase_atom_type"}
_EXCLUDED_RESULTS = {"forces"}
_STANDARD_PROPERTY_ARRAYS = {
    "numbers",
    "positions",
    "tags",
    "masses",
    "initial_charges",
    "initial_magmoms",
    "v_ase_atom_type",
}
_VECTOR_LABELS = ("x", "y", "z")
_VOIGT_LABELS = ("xx", "yy", "zz", "yz", "xz", "xy")
_VOIGT_NORM_SCALE = np.sqrt([1, 1, 1, 2, 2, 2])


@dataclass(frozen=True)
class AtomScalarField:
    id: str
    label: str
    group: str
    source: str
    name: str
    reduction: str
    component: int | None = None
    unit: str = ""

    def payload(self) -> dict:
        return asdict(self)


def _encoded_field_id(source: str, name: str, reduction: str, component: int | None = None) -> str:
    parts = [source, quote(str(name), safe=""), reduction]
    if component is not None:
        parts.append(str(int(component)))
    return "::".join(parts)


def _field_unit(name: str, source: str, atoms) -> str:
    normalized = str(name).strip().lower()
    if source == "position":
        return atoms.info.get("v_ase_position_unit", "A")
    units = atoms.info.get("v_ase_array_units", {})
    if source in {"array", "force"} and isinstance(units, Mapping) and normalized in units:
        return str(units[normalized])
    if normalized in {"forces", "force"}:
        return "eV/A"
    if normalized in {"charges", "charge", "initial_charges"}:
        return "e"
    if normalized in {
        "magmoms",
        "magmom",
        "magnetic_moments",
        "initial_magmoms",
    }:
        return "mu_B"
    if normalized == "energies":
        return "eV"
    if normalized == "stresses":
        return "eV/A^3"
    if normalized == "momenta":
        return "amu A/fs"
    if normalized in {"masses", "mass"}:
        return "amu"
    return ""


def _numeric_per_atom_array(value, natoms: int) -> np.ndarray | None:
    try:
        array = np.asarray(value)
    except Exception:
        return None
    if array.ndim < 1 or array.shape[0] != natoms:
        return None
    if array.dtype.kind not in "biuf":
        return None
    return array


def _calculator_results(atoms) -> Mapping:
    results = cached_calculator_results(atoms)
    # ASE describes which leading dimensions count atoms. Global vectors and
    # tensors can accidentally have the same length as a small structure.
    # Unknown custom result names retain the existing per-atom shape discovery.
    return {
        name: value
        for name, value in results.items()
        if name not in all_outputs or all_outputs[name].shapespec[:1] == ("natoms",)
    }


def atom_force_vectors(atoms, *, calculator_results=None) -> np.ndarray | None:
    """Return raw stored Cartesian per-atom forces without applying constraints."""
    array = _numeric_per_atom_array(stored_result_array(atoms, "forces"), len(atoms))
    if array is None or array.shape != (len(atoms), 3):
        if calculator_results is None:
            calculator_results = cached_calculator_results(atoms)
        array = _numeric_per_atom_array(calculator_results.get("forces"), len(atoms))
    if array is not None and array.shape == (len(atoms), 3):
        return np.asarray(array, dtype=np.float64)
    return None


def atom_force_unit(atoms) -> str:
    values = stored_result_array(atoms, "forces")
    if values is not None and np.shape(values) == (len(atoms), 3):
        return _field_unit("forces", "force", atoms)
    return "eV/A"


def _json_property_value(value):
    """Convert one atom's stored value to a JSON-safe value without loss of shape."""

    if isinstance(value, np.ndarray):
        return [_json_property_value(item) for item in value]
    if isinstance(value, np.generic):
        return _json_property_value(value.item())
    if isinstance(value, (list, tuple)):
        return [_json_property_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_property_value(item) for key, item in value.items()}
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, complex):
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        return value
    return str(value)


def _atom_property_entry(atoms, source: str, name: str, value, *, unit: str = "") -> dict:
    array = np.asarray(value)
    return {
        "source": source,
        "name": str(name),
        "value": _json_property_value(value),
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "unit": unit or _field_unit(name, source, atoms),
    }


def atom_property_snapshot(atoms, atom_index: int) -> list[dict]:
    """Return every available stored property for one atom.

    The snapshot includes ASE's standard per-atom attributes, arbitrary
    ``Atoms.arrays``, and already stored calculator results. It deliberately
    never calls a calculator, which keeps a one-atom inspection cheap and
    side-effect free even for attached external calculators.
    """

    natoms = len(atoms)
    index = int(atom_index)
    if index < 0 or index >= natoms:
        raise IndexError(f"Atom index {index} is out of range for {natoms} atoms.")

    # ASE Atom reads just this row, including default masses and vector spins.
    atom = atoms[index]
    standard = [
        _atom_property_entry(atoms, "ase", "atomic_number", atoms.numbers[index]),
        *([] if "lammps_units" in atoms.info and not atoms.has("masses") else [
            _atom_property_entry(atoms, "ase", "mass", atom.mass, unit=_field_unit("masses", "array", atoms))
        ]),
        _atom_property_entry(atoms, "ase", "tag", atom.tag),
        _atom_property_entry(atoms, "ase", "initial_charge", atom.charge, unit=_field_unit("initial_charges", "array", atoms)),
        _atom_property_entry(
            atoms,
            "ase",
            "initial_magmom",
            atom.magmom,
            unit="mu_B",
        ),
    ]

    arrays = []
    for name in sorted(atoms.arrays, key=str.casefold):
        if str(name) in _STANDARD_PROPERTY_ARRAYS:
            continue
        values = stored_result_array(atoms, name)
        try:
            array = np.asarray(values)
        except Exception:
            continue
        if array.ndim < 1 or array.shape[0] != natoms:
            continue
        value = array[index]
        if name == "momenta":
            value = value * fs
        arrays.append(_atom_property_entry(atoms, "array", str(name), value))

    results = []
    calculator_results = _calculator_results(atoms)
    for name in sorted(calculator_results, key=str.casefold):
        values = calculator_results[name]
        try:
            array = np.asarray(values)
        except Exception:
            continue
        if array.ndim < 1 or array.shape[0] != natoms:
            continue
        results.append(_atom_property_entry(atoms, "calculator", str(name), array[index]))

    return standard + arrays + results


def _array_field_descriptors(atoms, source: str, name: str, value, natoms: int) -> list[AtomScalarField]:
    array = _numeric_per_atom_array(value, natoms)
    if array is None:
        return []
    width = int(np.prod(array.shape[1:]))
    if width <= 0:
        return []

    group = "ASE arrays" if source == "array" else "Calculator results"
    unit = _field_unit(name, source, atoms)
    if width == 1:
        return [
            AtomScalarField(
                id=_encoded_field_id(source, name, "scalar"),
                label=f"{name}",
                group=group,
                source=source,
                name=str(name),
                reduction="scalar",
                unit=unit,
            )
        ]

    fields = [
        AtomScalarField(
            id=_encoded_field_id(source, name, "norm"),
            label=f"{name} |norm|",
            group=group,
            source=source,
            name=str(name),
            reduction="norm",
            unit=unit,
        )
    ]
    if width <= 9:
        for component in range(width):
            labels = _VOIGT_LABELS if name == "stresses" and width == 6 else _VECTOR_LABELS if width == 3 else None
            suffix = labels[component] if labels else str(component)
            fields.append(
                AtomScalarField(
                    id=_encoded_field_id(source, name, "component", component),
                    label=f"{name} [{suffix}]",
                    group=group,
                    source=source,
                    name=str(name),
                    reduction="component",
                    component=component,
                    unit=unit,
                )
            )
    return fields


def atom_scalar_catalog(atoms) -> list[dict]:
    """Return colorable per-atom fields without evaluating a calculator."""
    position_unit = _field_unit("positions", "position", atoms)
    fields = [
        AtomScalarField("position:x", "x coordinate", "Position", "position", "positions", "component", 0, position_unit),
        AtomScalarField("position:y", "y coordinate", "Position", "position", "positions", "component", 1, position_unit),
        AtomScalarField("position:z", "z coordinate", "Position", "position", "positions", "component", 2, position_unit),
        AtomScalarField("index", "Atom index", "Identity", "index", "index", "scalar"),
    ]
    if atom_force_vectors(atoms) is not None:
        fields.append(
            AtomScalarField("force:norm", "Force |norm|", "Calculator results", "force", "forces", "norm", None, atom_force_unit(atoms))
        )

    natoms = len(atoms)
    for name in sorted(atoms.arrays, key=str.casefold):
        if str(name) in _EXCLUDED_ARRAYS:
            continue
        fields.extend(_array_field_descriptors(atoms, "array", str(name), stored_result_array(atoms, name), natoms))
    calculator_results = _calculator_results(atoms)
    for name in sorted(calculator_results, key=str.casefold):
        if str(name) in _EXCLUDED_RESULTS:
            continue
        fields.extend(
            _array_field_descriptors(atoms, "result", str(name), calculator_results[name], natoms)
        )
    return [field.payload() for field in fields]


def _parse_encoded_field(field_id: str) -> tuple[str, str, str, int | None]:
    parts = str(field_id).split("::")
    if len(parts) not in {3, 4} or parts[0] not in {"array", "result"}:
        raise ValueError(f"Unknown per-atom scalar field: {field_id}")
    component = None
    if len(parts) == 4:
        try:
            component = int(parts[3])
        except ValueError as exc:
            raise ValueError(f"Invalid component in per-atom scalar field: {field_id}") from exc
    return parts[0], unquote(parts[1]), parts[2], component


def atom_scalar_values(atoms, field_id: str) -> np.ndarray:
    """Extract one scalar per atom without triggering calculator evaluation."""
    natoms = len(atoms)
    if field_id == "index":
        return np.arange(natoms, dtype=np.float64)
    if field_id in {"position:x", "position:y", "position:z"}:
        component = {"position:x": 0, "position:y": 1, "position:z": 2}[field_id]
        return np.asarray(atoms.positions[:, component], dtype=np.float64)
    if field_id == "force:norm":
        array = atom_force_vectors(atoms)
        if array is None:
            raise ValueError("Force values are not available for this frame.")
        return np.linalg.norm(array, axis=1)

    source, name, reduction, component = _parse_encoded_field(field_id)
    values = stored_result_array(atoms, name) if source == "array" else _calculator_results(atoms).get(name)
    array = _numeric_per_atom_array(values, natoms)
    if array is None:
        raise ValueError(f"Per-atom field '{name}' is not available for this frame.")
    flattened = np.asarray(array, dtype=np.float64).reshape(natoms, int(np.prod(array.shape[1:])))
    if source == "array" and name == "momenta":
        flattened = flattened * fs
    if reduction == "scalar":
        if flattened.shape[1] != 1:
            raise ValueError(f"Per-atom field '{name}' is not scalar.")
        result = flattened[:, 0]
    elif reduction == "norm":
        if name == "stresses" and flattened.shape[1] == 6:
            # Off-diagonal terms occur twice in the full symmetric tensor.
            flattened = flattened * _VOIGT_NORM_SCALE
        result = np.linalg.norm(flattened, axis=1)
    elif reduction == "component":
        if component is None or component < 0 or component >= flattened.shape[1]:
            raise ValueError(f"Component is out of range for per-atom field '{name}'.")
        result = flattened[:, component]
    else:
        raise ValueError(f"Unknown reduction '{reduction}' for per-atom field '{name}'.")
    return np.asarray(result, dtype=np.float64)
