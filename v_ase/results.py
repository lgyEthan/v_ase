"""Stored scientific results and their association with an ASE structure."""

from collections.abc import Mapping
import hashlib

import numpy as np
from ase.calculators.calculator import compare_atoms


RESULT_ARRAYS = frozenset({
    "forces", "energies", "stresses", "stress", "born_effective_charges",
})
RESULT_INFO = frozenset({
    "energy", "potential_energy", "energy_eV", "potential_energy_eV",
    "total_energy", "free_energy", "delta_energy", "delta_energy_eV",
    "relative_energy", "relative_energy_eV", "path_length_A", "forces", "stress",
})
_RESULT_STATE = "v_ase_stored_result_state"


def result_state(atoms):
    """Fingerprint the exact structural inputs to stored results."""
    digest = hashlib.sha256()
    for value, dtype in (
        (atoms.numbers, "<i8"),
        (atoms.positions, "<f8"),
        (atoms.cell.array, "<f8"),
        (atoms.pbc, "u1"),
        (np.asarray(atoms.get_celldisp()).reshape(3), "<f8"),
        (atoms.arrays.get("initial_charges"), "<f8"),
        (atoms.arrays.get("initial_magmoms"), "<f8"),
    ):
        if value is None:
            digest.update(b"-")
            continue
        array = np.asarray(value, dtype=dtype, order="C")
        digest.update(str(array.shape).encode("ascii"))
        digest.update(memoryview(array.reshape(-1)).cast("B"))
    return digest.hexdigest()


def record_stored_result_state(atoms):
    """Record the state of imported arrays and metadata before structural edits."""
    if _RESULT_STATE not in atoms.info and (
        RESULT_ARRAYS.intersection(atoms.arrays) or RESULT_INFO.intersection(atoms.info)
    ):
        atoms.info[_RESULT_STATE] = result_state(atoms)


def stored_results_current(atoms):
    state = atoms.info.get(_RESULT_STATE)
    return state is None or state == result_state(atoms)


def stored_result_array(atoms, name):
    if name in atoms.arrays and (name not in RESULT_ARRAYS or stored_results_current(atoms)):
        return atoms.arrays[name]
    return None


def stored_result_info(atoms, name):
    if name in atoms.info and (name not in RESULT_INFO or stored_results_current(atoms)):
        return atoms.info[name]
    return None


def discard_stored_results(atoms):
    """Remove imported observables from a derived structure, preserving other data."""
    for name in RESULT_ARRAYS:
        atoms.arrays.pop(name, None)
    for name in RESULT_INFO:
        atoms.info.pop(name, None)
    atoms.info.pop(_RESULT_STATE, None)


def reindex_stored_results(source, reordered, order):
    """Keep stored results associated with a pure permutation of atom rows."""
    if not stored_results_current(source):
        discard_stored_results(reordered)
        return
    # ASE reindexes its per-atom arrays. An imported force table in info
    # needs the same permutation before the reordered frame is fingerprinted.
    if "forces" in reordered.info:
        try:
            forces = np.asarray(reordered.info["forces"], dtype=float)
        except (TypeError, ValueError):
            forces = np.empty(0)
        if forces.shape == reordered.positions.shape:
            reordered.info["forces"] = forces[order]
        else:
            reordered.info.pop("forces")
    if _RESULT_STATE in source.info:
        reordered.info[_RESULT_STATE] = result_state(reordered)


def cached_calculator_results(atoms):
    """Read current ASE results without evaluating or resetting a calculator."""
    calculator = atoms.calc
    results = getattr(calculator, "results", None)
    check_state = getattr(calculator, "check_state", None)
    if not isinstance(results, Mapping) or not results or not callable(check_state):
        return {}
    if getattr(calculator, "atoms", None) is None:
        return {}
    try:
        if compare_atoms(calculator.atoms, atoms, tol=0.0) or check_state(atoms):
            return {}
        cached_origin = np.asarray(calculator.atoms.get_celldisp()).reshape(3)
        if not np.array_equal(cached_origin, np.asarray(atoms.get_celldisp()).reshape(3)):
            return {}
        return results
    except (AttributeError, TypeError, ValueError, NotImplementedError):
        return {}
