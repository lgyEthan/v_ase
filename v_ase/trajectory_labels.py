"""Validate index-based appearance changes against effective trajectory labels."""

import numpy as np

from .io import atom_labels
from .project import project_frame_identity_labels


PARTICLE_ID_ARRAY_NAMES = ("lammps_id", "atom_id", "atom_ids", "particle_id", "ids", "id")


def _unique_ids(atoms, name):
    values = atoms.arrays.get(name)
    if values is None or values.ndim != 1 or len(values) != len(atoms):
        return None
    # Particle identifiers are scalar integer or string values. Reject
    # ambiguous, duplicate, and nonfinite IDs before treating them as identity.
    if values.dtype.kind == "f":
        if not np.all(np.isfinite(values) & (np.abs(values) <= (1 << 53) - 1) & (np.floor(values) == values)):
            return None
        values = values.astype(np.int64)
    elif values.dtype.kind not in "iuUS":
        return None
    identifiers = values.tolist()
    return identifiers if all(identifier != "" and identifier != b"" for identifier in identifiers) and (
        len(set(identifiers)) == len(identifiers)
    ) else None


def common_particle_ids(current, reference):
    for name in PARTICLE_ID_ARRAY_NAMES:
        left, right = _unique_ids(current, name), _unique_ids(reference, name)
        if left is not None and right is not None:
            return name, left, right
    return None, None, None


def verified_particle_ids(current, reference):
    """Use declared identities or fail if the frames cannot substantiate them."""
    name, current_ids, reference_ids = common_particle_ids(current, reference)
    if name is None and any(
        key in atoms.arrays for atoms in (current, reference) for key in PARTICLE_ID_ARRAY_NAMES
    ):
        raise ValueError("Frames declare particle IDs but have no common unique ID array.")
    # Different ID namespaces can have different values, but every shared
    # namespace must imply the same partial one-to-one correspondence.
    def correspondence(left, right):
        index = {value: i for i, value in enumerate(right)}
        return [index.get(value) for value in left]

    for key in PARTICLE_ID_ARRAY_NAMES:
        if key == name or key not in current.arrays or key not in reference.arrays:
            continue
        left, right = _unique_ids(current, key), _unique_ids(reference, key)
        if left is None or right is None:
            raise ValueError(f"Invalid particle IDs in {key}.")
        if correspondence(left, right) != correspondence(current_ids, reference_ids):
            raise ValueError(f"Conflicting particle IDs in {name} and {key}.")
    return name, current_ids, reference_ids


def effective_labels(frames, overrides=None):
    overrides_by_frame = project_frame_identity_labels(frames, {"viewIdentityOverrides": overrides})
    return [atom_labels(atoms) if saved is None else saved
            for atoms, saved in zip(frames, overrides_by_frame)]


def appearance_scope_reason(reference, reference_labels, frames_and_labels, indices, reference_index):
    composition = np.sort(reference.numbers)
    if not indices:
        return "Select atoms to check trajectory scope."
    for number, (atoms, frame_labels) in enumerate(frames_and_labels, 1):
        pair = f"Frames {reference_index + 1} and {number} have"
        if len(atoms) != len(reference):
            return f"{pair} different atom counts."
        if not np.array_equal(np.sort(atoms.numbers), composition):
            return f"{pair} different element compositions."
        if not np.array_equal(atoms.numbers[indices], reference.numbers[indices]):
            return f"{pair} different elements at the selected indices."
        for key in PARTICLE_ID_ARRAY_NAMES:
            left, right = reference.arrays.get(key), atoms.arrays.get(key)
            if left is None and right is None:
                continue
            if (_unique_ids(reference, key) is None or _unique_ids(atoms, key) is None
                    or not np.array_equal(left[indices], right[indices])):
                return f"{pair} different atom IDs at the selected indices."
        if any(frame_labels[i] != reference_labels[i] for i in indices):
            return f"{pair} different labels at the selected indices."
    return None
