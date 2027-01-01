"""Inspect saved energies and match atom indices across a trajectory."""

from collections import deque
import re

import numpy as np
from ase.calculators.singlepoint import SinglePointCalculator
from ase.utils.forcecurve import fit_raw
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

from .atom_scalars import atom_force_vectors
from .cell_transform import _aligned_constraints
from .neighbors import find_mic
from .repulsion import is_vase_repulsion_calculator
from .trajectory_labels import PARTICLE_ID_ARRAY_NAMES, verified_particle_ids
from .results import cached_calculator_results, discard_stored_results, reindex_stored_results, stored_result_array, stored_result_info

MATCH_MODES = ("mic", "cartesian", "soap-translation")
PER_ATOM_RESULTS = {"forces", "charges", "magmoms", "energies", "stresses", "born_effective_charges"}


def trajectory_match_compatible(frames):
    if len(frames) < 2 or not len(frames[0]):
        return False
    first = frames[0].numbers
    composition = None
    for frame in frames[1:]:
        if np.array_equal(frame.numbers, first):
            continue
        if composition is None:
            composition = np.sort(first)
        if not np.array_equal(np.sort(frame.numbers), composition):
            return False
    return True


def _position_unit(frame):
    unit = frame.info.get("v_ase_position_unit") or "A"
    return "A" if unit in ("A", "angstrom", "Å") else unit


def _shared_position_unit(current, reference, operation):
    current_unit = _position_unit(current)
    reference_unit = _position_unit(reference)
    if current_unit != reference_unit:
        raise ValueError(
            f"{operation} requires matching coordinate units. "
            f"The current frame uses {current_unit} and the reference uses {reference_unit}."
        )
    return current_unit


def displacement_length_unit(current, reference):
    """Return the coordinate unit shared by a pair of displacement frames."""
    return _shared_position_unit(current, reference, "Displacement")


def displacement_correspondence(current, reference):
    """Return paired indices and the mapping used, shared by live and HTML views."""
    name, current_ids, reference_ids = verified_particle_ids(current, reference)
    if name is not None:
        lookup = {particle_id: index for index, particle_id in enumerate(reference_ids)}
        current_indices = [index for index, particle_id in enumerate(current_ids) if particle_id in lookup]
        reference_indices = [lookup[current_ids[index]] for index in current_indices]
        mapping = f"particle-id:{name}"
    elif len(current) == len(reference):
        current_indices = list(range(len(current)))
        reference_indices = current_indices.copy()
        mapping = "index"
    else:
        raise ValueError("Trajectory frames have different atom counts and no common unique particle-ID array.")
    if not current_indices:
        raise ValueError("No particles could be mapped between the selected frames.")
    if not np.array_equal(current.numbers[current_indices], reference.numbers[reference_indices]):
        raise ValueError("Matched displacement rows have different elements. Match atom identities before comparing frames.")
    return current_indices, reference_indices, mapping


def _matching_periodic_cell(reference, frame):
    periodic = reference.pbc
    return np.array_equal(frame.pbc, periodic) and np.allclose(
        frame.cell.array[periodic], reference.cell.array[periodic], rtol=0, atol=1e-8
    )


def _species_assignment(groups, costs, size):
    order = np.empty(size, dtype=int)
    for reference, other in groups:
        rows, columns = linear_sum_assignment(costs(reference, other))
        order[reference[rows]] = other[columns]
    return order


def _soap_vectors(descriptor, atoms):
    structure = atoms.copy()
    structure.cell = atoms.cell.complete()
    vectors = descriptor.create(structure)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.maximum(norms, 1e-15)


def _translation_seeds(reference, moving, descriptor, vectors, groups, mic):
    other = _soap_vectors(descriptor, moving)

    def descriptor_distance(indices, candidates):
        return cdist(vectors[indices], other[candidates], metric="sqeuclidean")

    order = _species_assignment(groups, descriptor_distance, len(reference))
    offsets = mic(reference.positions - moving.positions[order])
    yield offsets.mean(axis=0)
    confidence = np.linalg.norm(vectors - other[order], axis=1)
    for index in np.argsort(confidence, kind="stable")[:16]:
        yield offsets[index]
    # Equivalent local environments can admit several alignments. Include
    # alternative anchors on the rarest species before measuring geometry.
    rare, candidates = min(groups, key=lambda pair: len(pair[0]))
    for anchor in rare[:2]:
        distances = descriptor_distance([anchor], candidates)[0]
        for candidate in candidates[np.argsort(distances, kind="stable")[:16]]:
            yield mic(reference.positions[anchor] - moving.positions[candidate])


def match_trajectory_indices(frames, mode="mic"):
    """Reorder frames to frame 0, committing a rigid shift in SOAP mode."""
    if mode not in MATCH_MODES:
        raise ValueError("Choose minimum image, Cartesian, or SOAP + translation matching.")
    if not trajectory_match_compatible(frames):
        raise ValueError("Matching requires at least two frames with the same element counts.")
    reference = frames[0]
    species = sorted(set(reference.numbers))
    periodic = reference.pbc if mode != "cartesian" else np.zeros(3, dtype=bool)
    identified_orders = []
    for index, frame in enumerate(frames[1:], start=2):
        if _shared_position_unit(frame, reference, "Matching") != "A" and mode == "soap-translation":
            raise ValueError("SOAP matching requires positions in Å.")
        if mode != "cartesian" and not _matching_periodic_cell(reference, frame):
            raise ValueError(f"Frame {index} has different periodic cell vectors or axes. Use Cartesian matching.")
        name, reference_ids, frame_ids = verified_particle_ids(reference, frame)
        if name is None:
            identified_orders.append(None)
            continue
        frame_index = {particle_id: row for row, particle_id in enumerate(frame_ids)}
        if frame_index.keys() != set(reference_ids):
            raise ValueError(f"Frame {index} has a different set of particle IDs.")
        order = np.array([frame_index[particle_id] for particle_id in reference_ids])
        if not np.array_equal(reference.numbers, frame.numbers[order]):
            raise ValueError(f"Frame {index} has particle IDs with different elements.")
        identified_orders.append(order)

    def mic(vectors):
        if periodic.any():
            return find_mic(vectors, reference.cell, periodic)[0]
        return vectors

    descriptor = vectors = None
    if mode == "soap-translation":
        try:
            from dscribe.descriptors import SOAP
        except ImportError as exc:
            raise ValueError("SOAP matching requires DScribe. Install v_ase-gui[soap].") from exc
        descriptor = SOAP(species=species, periodic=True, r_cut=5, n_max=4, l_max=4, sigma=0.5)
        vectors = _soap_vectors(descriptor, reference)

    output = [reference]
    for frame, identity_order in zip(frames[1:], identified_orders, strict=True):
        groups = [(np.flatnonzero(reference.numbers == number), np.flatnonzero(frame.numbers == number))
                  for number in species]

        def assign(shift):
            if identity_order is not None:
                return identity_order

            def distances(indices, candidates):
                a = reference.positions[indices]
                b = frame.positions[candidates] + shift
                if periodic.any():
                    # Keep the assignment matrix, but bound the temporary xyz
                    # vectors when a frame contains many atoms of one species.
                    distances = np.empty((len(a), len(b)), dtype=float)
                    rows_per_batch = max(1, 8192 // len(b))
                    for start in range(0, len(a), rows_per_batch):
                        stop = min(start + rows_per_batch, len(a))
                        vectors = b[None, :, :] - a[start:stop, None, :]
                        _, lengths = find_mic(vectors.reshape(-1, 3), reference.cell, periodic)
                        distances[start:stop] = lengths.reshape(stop - start, len(b))
                else:
                    distances = cdist(a, b)
                return distances ** 2 if mode == "soap-translation" else distances
            return _species_assignment(groups, distances, len(reference))

        best_shift = np.zeros(3)
        order = assign(best_shift)
        if descriptor is not None:
            def mean_by_species(values):
                return np.mean([values[indices].mean(axis=0) for indices, _ in groups], axis=0)

            def score(residual):
                return mean_by_species(np.sum(residual ** 2, axis=1))

            best_distance = score(mic(reference.positions - frame.positions[order]))
            seen = set()
            if identity_order is None:
                seeds = _translation_seeds(reference, frame, descriptor, vectors, groups, mic)
            else:
                offsets = mic(reference.positions - frame.positions[identity_order])
                seeds = (mean_by_species(offsets), *offsets[:16])
            for shift in seeds:
                key = tuple(np.round(shift, decimals=7))
                if key in seen:
                    continue
                seen.add(key)
                for _ in range(3):
                    candidate = assign(shift)
                    residual = mic(reference.positions - frame.positions[candidate] - shift)
                    distance = score(residual)
                    if distance < best_distance * (1 - 1e-12):
                        order, best_distance, best_shift = candidate, distance, shift
                    adjustment = mean_by_species(residual)
                    if np.linalg.norm(adjustment) < 1e-8:
                        break
                    shift = shift + adjustment
        reordered = _reorder_atoms(frame, order)
        if np.linalg.norm(best_shift) > 1e-10:
            reordered = _translate_matched_frame(reordered, best_shift)
        if identity_order is None or np.linalg.norm(best_shift) > 1e-10:
            if reordered is frame:
                reordered = frame.copy()
                reordered.calc = frame.calc
            reordered.info["v_ase_geometric_match"] = True
        output.append(reordered)
    return output


def _translate_matched_frame(atoms, shift):
    translated = atoms.copy()
    translated.translate(shift)
    # Preserve constraints relative to the translated structure, including
    # absolute Hookean anchors. Reject unknown coordinate-sensitive constraints.
    constraints = _aligned_constraints(
        atoms, np.eye(3), np.broadcast_to(shift, atoms.positions.shape)
    )
    translated.set_constraint(constraints)
    # Imported observables can depend on an external field or absolute geometry.
    discard_stored_results(translated)
    return translated


def _reorder_atoms(atoms, order):
    if np.array_equal(order, np.arange(len(atoms))):
        return atoms
    reordered = atoms[order]
    if len(reordered.constraints) != len(atoms.constraints):
        raise ValueError("An atom constraint does not support index remapping. The trajectory was preserved.")
    reindex_stored_results(atoms, reordered, order)
    calculator = atoms.calc
    if isinstance(calculator, SinglePointCalculator):
        # Stale single-point values must stay stale after index matching.
        saved = cached_calculator_results(atoms)
        if not saved:
            return reordered
        results = {
            key: np.asarray(value)[order] if key in PER_ATOM_RESULTS else value
            for key, value in saved.items()
        }
        calculator = SinglePointCalculator(reordered, **results)
    reordered.calc = calculator
    return reordered


def _finite(value):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if np.isfinite(result) else None


def stored_frame_energy(atoms):
    """Read a stored value without evaluating a scientific calculator."""
    if isinstance(atoms.calc, SinglePointCalculator) and not cached_calculator_results(atoms):
        return None
    if not is_vase_repulsion_calculator(atoms.calc):
        value = _finite(cached_calculator_results(atoms).get("energy"))
        if value is not None:
            return value
    for key in ("energy", "potential_energy", "energy_eV", "potential_energy_eV"):
        value = _finite(stored_result_info(atoms, key))
        if value is not None:
            return value
    return None


def stored_relative_frame_energy(atoms):
    if isinstance(atoms.calc, SinglePointCalculator) and not cached_calculator_results(atoms):
        return None
    return _finite(stored_result_info(atoms, "delta_energy_eV"))


def trajectory_overlay_availability(frames):
    """Find available trajectory properties without building graph or vector arrays."""
    energy = forces = False
    for frame in frames:
        if not energy:
            energy = stored_frame_energy(frame) is not None or stored_relative_frame_energy(frame) is not None
        if not forces and len(frame):
            stale = isinstance(frame.calc, SinglePointCalculator) and frame.calc.check_state(frame)
            if not stale or "forces" in frame.arrays:
                vectors = atom_force_vectors(frame)
                forces = vectors is not None and bool(np.isfinite(vectors).all(axis=1).any())
        if energy and forces:
            break
    return {"energy": energy, "forces": forces}


def _fit_neb_band(frames, energies, relative_only, start, *, mic):
    """Fit a single saved band with ASE, using only cached energy and forces."""
    if len(frames) < 2:
        raise ValueError("An NEB band needs at least two images.")
    missing = next((index for index, value in enumerate(energies) if value is None), None)
    if missing is not None:
        raise ValueError(f"Frame {start + missing + 1} has no saved energy for the NEB fit.")

    reference = frames[0]
    periodic = np.asarray(reference.pbc)
    positions, saved_forces = [], []
    previous = None
    for index, frame in enumerate(frames, start + 1):
        if not np.array_equal(frame.numbers, reference.numbers):
            raise ValueError(f"Frame {index} has a different atom count or element order.")
        name, ids, reference_ids = verified_particle_ids(frame, reference)
        if name is not None and ids != reference_ids:
            raise ValueError(f"Frame {index} has a different particle ID order. Use Match atoms before fitting.")
        if mic and not _matching_periodic_cell(reference, frame):
            raise ValueError(f"Frame {index} has different periodic cell vectors.")
        if _position_unit(frame) != "A" or (
            frame.info.get("v_ase_array_units", {}).get("forces") not in (None, "eV/A")
        ):
            raise ValueError(f"Frame {index} needs positions in Å and saved forces in eV/Å for the NEB fit.")
        forces = None
        if not is_vase_repulsion_calculator(frame.calc):
            forces = cached_calculator_results(frame).get("forces")
        if forces is None:
            forces = stored_result_array(frame, "forces")
        try:
            forces = np.asarray(forces, dtype=float)
        except (TypeError, ValueError):
            forces = np.empty(0)
        if forces.shape != frame.positions.shape or not np.isfinite(forces).all():
            raise ValueError(f"Frame {index} has no valid saved per-atom forces for the NEB fit.")
        # ASE's path lengths can use MIC while its force tangents still use
        # stored Cartesian coordinates. Give both the same continuous band.
        # fit_raw consumes the saved results without applying constraints again.
        current = frame.positions
        if previous is None:
            positions.append(np.zeros_like(current))
        else:
            segment = current - previous
            if mic and periodic.any():
                segment = find_mic(segment, reference.cell, periodic)[0]
            positions.append(positions[-1] + segment)
        previous = current
        saved_forces.append(forces)

    try:
        with np.errstate(divide="raise", invalid="raise", over="raise"):
            fit = fit_raw(energies, saved_forces, positions)
    except (FloatingPointError, np.linalg.LinAlgError) as exc:
        raise ValueError("ASE could not fit this band. Check for overlapping or repeated images.") from exc
    if not np.isfinite(fit.fit_energies).all() or not np.isfinite(fit.fit_path).all():
        raise ValueError("ASE could not produce a finite energy curve for this band.")
    tangents = []
    for coordinates, tangent in fit.lines:
        half = float(coordinates[-1] - coordinates[0]) / 2
        if half <= 0 or not np.isfinite(tangent).all():
            raise ValueError("ASE could not produce finite force tangents for this band.")
        tangents.append({"halfWidth": half, "slope": float(tangent[-1] - tangent[0]) / (2 * half)})
    return {
        "start": start,
        "path": list(map(float, fit.path)),
        "fitPath": fit.fit_path.tolist(),
        "fitEnergies": fit.fit_energies.tolist(),
        "values": energies,
        "relativeOnly": relative_only,
        "tangents": tangents,
    }


def trajectory_energy_series(frames, *, neb_images=None, neb_mic=True):
    """Use a saved NEB path coordinate when present, otherwise frame number."""
    band = deque(maxlen=neb_images or None) if neb_images is not None else None
    values, path, relative = [], [], []
    for frame in frames:
        values.append(stored_frame_energy(frame))
        path.append(_finite(stored_result_info(frame, "path_length_A")))
        relative.append(stored_relative_frame_energy(frame))
        if band is not None:
            band.append(frame)
    has_path = (
        len(path) > 1 and all(value is not None for value in path)
        and path[-1] > path[0] and all(a <= b for a, b in zip(path, path[1:]))
    )
    relative_only = not any(value is not None for value in values)
    samples = relative if relative_only else values
    result = {
        "values": samples,
        "path": path if has_path else None,
        "relativeOnly": relative_only,
    }
    if band is not None:
        try:
            if neb_images and neb_images > len(values):
                raise ValueError(f"Only {len(values)} frames are loaded for this NEB band.")
            start = len(values) - len(band)
            result["neb"] = _fit_neb_band(band, samples[start:], relative_only, start, mic=neb_mic)
        except ValueError as exc:
            result["nebError"] = str(exc)
    return result


def normalize_energy_style(style):
    from jsonschema import Draft202012Validator

    from .ai_display_schema import ENERGY_GRAPH_EXTRA_STYLE

    if not isinstance(style, dict):
        raise ValueError("Energy graph style must be an object.")
    result = {}
    for key, fallback in (
        ("line", "#3068b3"), ("marker", "#c3472e"), ("background", "#ffffff"),
        ("fitColor", "#7e63c2"), ("tangentColor", "#368375"),
    ):
        color = style.get(key, fallback)
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError(f"Choose a valid color for {key}.")
        result[key] = color.lower()
    for key, fallback, low, high in (
        ("stroke", 1.75, .75, 5), ("markerSize", 5, 2, 16), ("fitWidth", 2, .5, 8),
        ("tangentWidth", 1, .5, 8), ("tangentScale", 1, .1, 4),
    ):
        value = _finite(style.get(key, fallback))
        if value is None or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}.")
        result[key] = value
    patterns = ("solid", "dash", "dot", "dash-dot")
    for key, choices in (
        ("reference", ("first", "absolute")), ("backgroundMode", ("theme", "color", "transparent")),
        ("dataMode", ("line", "line-markers", "markers", "hidden")),
        ("lineStyle", patterns), ("fitLineStyle", patterns),
        ("markerShape", ("circle", "square", "diamond")),
    ):
        value = style.get(key, choices[0])
        if value not in choices:
            raise ValueError(f"Choose one of the available settings for {key}.")
        result[key] = value
    for key in ("grid", "cursor"):
        result[key] = style.get(key, True) is not False
    extra = {key: style[key] for key in ENERGY_GRAPH_EXTRA_STYLE if key in style}
    error = next(Draft202012Validator({"properties": ENERGY_GRAPH_EXTRA_STYLE}).iter_errors(extra), None)
    if error is not None:
        raise ValueError(f"{error.path[0]}: {error.message}")
    result.update(extra)
    return result


def energy_neb_options(overlay):
    """Use the overlay's band length and distance mode for HTML export."""
    neb = overlay.get("neb") if isinstance(overlay, dict) else None
    if not isinstance(neb, dict) or not (neb.get("fit") is True or neb.get("tangents") is True):
        return {}
    images = neb.get("images")
    return {
        "neb_images": images if type(images) is int and images >= 2 else 0,
        "neb_mic": neb.get("mic") is not False,
    }


def interpolate_positions(band, *, mic, constraints):
    """Use the physical periodic subspace even for tilted slabs and wires."""
    from ase.mep.neb import interpolate

    a, b = band[0], band[-1]
    if mic and a.pbc.any():
        # Keep the supplied endpoints and apply constraints only to interiors.
        target = b.copy()
        target.positions[:] = a.positions + find_mic(b.positions - a.positions, a.cell, a.pbc)[0]
        band = [*band[:-1], target]
    interpolate(band, mic=False, apply_constraint=constraints)


def interpolated_segments(frames, start, end, images, *, mic=False, constraints=None):
    """Generate only the interior images of successive fixed-cell ASE bands."""
    if type(images) is not int or images < 3:
        raise ValueError("Use at least three images per interval, including both endpoints.")
    if not (type(start) is type(end) is int and 0 <= start < end < len(frames)):
        raise ValueError("Choose an increasing range of at least two source frames.")
    if type(mic) is not bool or (constraints is not None and type(constraints) is not bool):
        raise ValueError("Invalid minimum image or constraint option.")
    pairs = list(zip(frames[start:end], frames[start+1:end+1]))
    extra = images - 2
    if len(pairs)*extra > 10000 or sum(len(a) for a, _ in pairs)*extra > 2_000_000:
        raise ValueError("Too many new images for one edit. Reduce the interval or image count.")
    segments = []
    for i, (a, b) in enumerate(pairs, start=start+1):
        tag = f"Frames {i} and {i+1}"
        _shared_position_unit(a, b, tag)
        if not len(a) or not np.array_equal(a.numbers, b.numbers):
            raise ValueError(f"{tag} require the same ordered elements. Match atom indices first.")
        key, left, right = verified_particle_ids(a, b)
        if key and left != right:
            raise ValueError(f"{tag} have different particle IDs or order. Match indices first.")
        if not np.array_equal(a.pbc, b.pbc) or not np.allclose(a.cell, b.cell, rtol=0, atol=1e-8):
            raise ValueError(f"{tag} need identical cells and periodic axes for fixed-cell interpolation.")
        if mic and a.pbc.any() and np.linalg.matrix_rank(a.cell.array[a.pbc]) != a.pbc.sum():
            raise ValueError(f"{tag} need independent periodic vectors for minimum images.")
        if not np.isfinite(a.positions).all() or not np.isfinite(b.positions).all():
            raise ValueError(f"{tag} contain non-finite coordinates.")
        # Use the constraints of this pair's left endpoint, as in ASE NEB.
        band = [a] + [a.copy() for _ in range(extra)] + [b]
        try:
            interpolate_positions(band, mic=mic, constraints=constraints)
        except RuntimeError as exc:
            raise ValueError(f"{tag}: {exc}") from exc
        interior = band[1:-1]
        for frame in interior:
            if not np.isfinite(frame.positions).all():
                raise ValueError(f"{tag} produced a non-finite position.")
            discard_stored_results(frame)
            # Interpolation defines positions only. Retain chemical identity
            # and static labels, never frame-specific simulation observables.
            from .io import ATOM_LABEL_ARRAY
            identity = {"positions", "numbers", "masses", "tags", ATOM_LABEL_ARRAY,
                        *PARTICLE_ID_ARRAY_NAMES, "lammps_type", "lammps_element",
                        "lammps_element_source", "mol", "cif_site_label", "spacegroup_kinds"}
            for name in set(frame.arrays) - identity:
                frame.arrays.pop(name)
            for name in ("time", "Time", "step", "timestep", "temperature", "time_fs",
                         "time_ps", "time_ns", "lammps_time", "lammps_dump", "lammps_columns",
                         "lammps_unwrapped", "lammps_native_cell", "lammps_native_origin"):
                frame.info.pop(name, None)
            if "v_ase_array_units" in frame.info:
                frame.info["v_ase_array_units"] = {
                    k: v for k, v in frame.info["v_ase_array_units"].items() if k in identity
                }
            frame.info["v_ase_interpolated"] = True
        segments.append(interior)
    return segments
