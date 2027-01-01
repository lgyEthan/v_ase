"""Charge-density differences and profiles in physical units."""

from collections.abc import Sequence

import numpy as np

from .volumetric import VolumetricData, combine_volumetric_datasets


DENSITY_UNITS = "1/angstrom^3"


def density_provenance(datasets):
    """Reject a known change of code or electron definition in either UI."""
    provenance = {}
    for key, label in (("dft_code", "DFT codes"), ("density_definition", "electron-density definitions")):
        declared = [
            field.metadata.get(key) or (
                "vasp" if key == "dft_code" and field.source_format.startswith("vasp-") else None
            )
            for field in datasets
        ]
        known = {value for value in declared if value}
        if len(known) > 1:
            raise ValueError(f"The selected fields use different {label}. Choose matching reference densities.")
        if all(declared):
            provenance[key] = known.pop()
    return provenance


def frozen_geometry(datasets):
    """Check the disjoint union of fragment sites against the total, modulo PBC."""
    from .neighbors import find_mic
    total, a, b = (d.atoms for d in datasets)
    if any(atoms is None for atoms in (total, a, b)):
        return "unverified-missing-atoms"
    reference = datasets[0]
    numbers = np.r_[a.numbers, b.numbers]
    positions = np.vstack([a.positions, b.positions])
    if not np.array_equal(np.sort(total.numbers), np.sort(numbers)):
        raise ValueError("Frozen fragments must reproduce the total species and counts.")
    # Spatial search in fractional coordinates, then exact Cartesian MIC.
    from scipy.spatial import cKDTree
    inverse = np.linalg.inv(reference.cell)
    tol = 1e-5
    pbc = np.asarray(reference.pbc, bool)
    def fractional(x):
        f = x @ inverse
        f[:, pbc] %= 1.
        f[:, pbc] = np.where(f[:, pbc] >= 1., 0., f[:, pbc])
        return f
    tree = cKDTree(fractional(total.positions), boxsize=pbc.astype(float))
    candidates = tree.query_ball_point(fractional(positions), tol * np.linalg.norm(inverse))
    # Most sites have exactly one spatial candidate. Check their exact
    # Cartesian MIC in a batch. Preserve ambiguity checks for crowded sites.
    matched = np.empty(len(numbers), dtype=np.intp)
    single = np.fromiter((len(hits) == 1 for hits in candidates), dtype=bool)
    error = "Frozen fragment sites must match the total uniquely within 1e-5 Å."
    if single.any():
        indices = np.fromiter((hits[0] for hits in candidates if len(hits) == 1), dtype=np.intp)
        if not np.array_equal(total.numbers[indices], numbers[single]):
            raise ValueError(error)
        _, distances = find_mic(total.positions[indices] - positions[single], reference.cell, pbc)
        if not np.all(distances <= tol):
            raise ValueError(error)
        matched[single] = indices
    for i in np.flatnonzero(~single):
        matching = [j for j in candidates[i] if total.numbers[j] == numbers[i]]
        if matching:
            _, distances = find_mic(total.positions[matching] - positions[i], reference.cell, pbc)
            matching = [j for j, distance in zip(matching, distances) if distance <= tol]
        if len(matching) != 1:
            raise ValueError(error)
        matched[i] = matching[0]
    if len(np.unique(matched)) != len(matched):
        raise ValueError(error)
    return "verified"


def charge_density_difference(
    datasets: Sequence[VolumetricData],
    *,
    name: str | None = None,
    frame_assignments: Sequence[int | None] | None = None,
) -> VolumetricData:
    """Subtract two frozen-fragment electron densities from the combined system."""
    originals = {field.metadata.get("source_dataset_id") or field.dataset_id for field in datasets}
    if len(datasets) != 3 or len(originals) != 3:
        raise ValueError("Choose three distinct fields: total, fragment A and fragment B.")
    if any(
        field.quantity != "charge_density"
        or field.units != DENSITY_UNITS
        or field.component != "total"
        for field in datasets
    ):
        raise ValueError("All three fields must be total electron densities in e/Å³.")
    provenance = density_provenance(datasets)
    result = combine_volumetric_datasets(
        datasets, [1, -1, -1], name=name, precision="float64",
        frame_assignments=frame_assignments,
    )
    result.metadata.update(provenance)
    result.metadata["dft_output"] = ("frozen-fragment-difference"
        if result.metadata.get("geometry_check") == "verified" else "difference-geometry-unverified")
    result.metadata["expression"] = "total - fragment_a - fragment_b"
    return result


def planar_average(dataset: VolumetricData, axis: int) -> dict:
    """Average constant-fractional-coordinate planes and integrate along the normal."""
    if type(axis) is not int or axis not in (0, 1, 2):
        raise ValueError("Choose an a*, b*, or c* profile.")
    values = dataset.values
    for transverse in reversed(range(3)):
        if transverse == axis:
            continue
        n = values.shape[transverse]
        if dataset.endpoint_inclusive and n > 1:
            if dataset.pbc[transverse]:
                values = np.mean(
                    values[(slice(None),) * transverse + (slice(None, -1),)],
                    axis=transverse, dtype=np.float64,
                )
            else:
                summed = np.sum(values, axis=transverse, dtype=np.float64)
                ends = (np.take(values, 0, axis=transverse).astype(float)
                        + np.take(values, -1, axis=transverse)) / 2
                values = (summed - ends) / (n - 1)
        else:
            values = np.mean(values, axis=transverse, dtype=np.float64)

    reciprocal = np.linalg.inv(dataset.cell)[:, axis]
    height = 1.0 / float(np.linalg.norm(reciprocal))
    area = float(abs(np.linalg.det(dataset.cell))) / height
    count = len(values)
    step = height / (count - 1 if dataset.endpoint_inclusive and count > 1 else count)
    return {
        "axis": axis, "normal": (reciprocal * height).tolist(),
        "area_angstrom2": area, "height_angstrom": height,
        "distance_angstrom": (np.arange(count) * step).tolist(),
        "mean": values.tolist(), "units": dataset.units,
    }


def planar_density_profile(dataset: VolumetricData, axis: int) -> dict:
    """Integrate densities, including the last interval of a periodic grid."""
    if dataset.quantity not in {"charge_density", "charge_density_difference"} or dataset.units != DENSITY_UNITS:
        raise ValueError("Density profiles require an electron density in e/Å³.")
    profile = planar_average(dataset, axis)
    values = np.asarray(profile["mean"])
    area = profile["area_angstrom2"]
    height = profile["height_angstrom"]
    count = len(values)
    if count == 1:
        values = np.repeat(values, 2)
        distance = np.array([0.0, height])
    elif dataset.endpoint_inclusive:
        distance = np.linspace(0.0, height, count)
        if dataset.pbc[axis]:
            values = np.r_[values[:-1], values[0]]
    elif dataset.pbc[axis]:
        values = np.r_[values, values[0]]
        distance = np.linspace(0.0, height, count + 1)
    else:
        # The Cube header gives the actual location of the first sample.
        # A finite exclusive grid uses left-voxel quadrature, so keep its
        # nodes at k*h/N and close the last voxel with its own value.
        distance = np.linspace(0.0, height, count + 1)
        values = np.r_[values, values[-1]]
    linear_density = values * area
    left_voxels = not dataset.endpoint_inclusive and not dataset.pbc[axis]
    interval_density = linear_density[:-1] if left_voxels else (linear_density[:-1] + linear_density[1:]) * 0.5
    cumulative = np.r_[0.0, np.cumsum(np.diff(distance) * interval_density)]
    return {
        "quadrature": "left-voxel" if left_voxels else "trapezoidal",
        "axis": axis,
        "normal": profile["normal"], "height_angstrom": height,
        "area_angstrom2": area,
        "distance_angstrom": distance.tolist(),
        "mean_e_per_angstrom3": values.tolist(),
        "section_e_per_angstrom": linear_density.tolist(),
        "cumulative_electrons": cumulative.tolist(),
    }

def vacuum_intervals(dataset, profile, width=1.0, threshold=0.002):
    """Detect flat intervals outside the slab. Report unsmoothed energies."""
    if dataset.source_format != "vasp-potential" or dataset.quantity != "electrostatic_potential":
        raise ValueError("Vacuum levels require a LOCPOT scalar or spin potential.")
    if not (0 < width < np.inf and 0 < threshold < np.inf):
        raise ValueError("Choose a positive width and slope tolerance (eV/Å).")
    x = np.asarray(profile["distance_angstrom"])
    y = np.asarray(profile["mean"])
    if len(y) < 5:
        return []
    if not np.isfinite(y).all() or not np.all(np.diff(x) > 0):
        raise ValueError("Vacuum analysis requires a finite profile and increasing distances.")
    height = float(profile["height_angstrom"])
    axis = profile.get("axis", 2)
    if not getattr(dataset, "pbc", (True, True, True))[axis]:
        return []  # No periodically repeated slab along this normal.
    if getattr(dataset, "endpoint_inclusive", False):
        x, y = x[:-1], y[:-1]  # Do not count the periodic closing plane twice.
    if dataset.atoms is None or not len(dataset.atoms):
        return []
    positions = (dataset.atoms.positions - dataset.origin) @ profile["normal"]
    z = np.unique(np.mod(positions, height))
    gaps = np.diff(np.r_[z, z[0] + height])
    j = int(np.argmax(gaps))
    if np.count_nonzero(np.isclose(gaps, gaps[j], atol=1e-8, rtol=1e-10)) > 1:
        return []  # No uniquely identifiable vacuum gap.
    # Travel along +normal from the upper face through the vacuum to the
    # periodic copy of the lower face. Keep indices in the displayed grid.
    d = (x - z[j]) % height
    # Order samples round the circle starting at the slab, not the
    # arbitrary grid origin. This also tests the slope across the seam.
    order = np.argsort(d)
    order = order[(d[order] > 1e-10) & (d[order] < gaps[j] - 1e-10)]
    distance = d[order]
    valid = np.abs(np.diff(y[order])) < threshold * np.diff(distance)
    regions = []
    edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
    for start, end in edges.reshape(-1, 2):
        length = distance[end] - distance[start]
        if length + 1e-12 < width:
            continue
        samples = y[order[start:end + 1]]
        centre = (distance[start] + distance[end]) / 2
        side = "upper" if centre < gaps[j] / 2 else "lower"
        if (distance[start] < gaps[j] / 2 < distance[end]
                and abs(2 * centre - gaps[j]) <= 2 * np.diff(x).max()):
            side = "shared"
        first, last = int(order[start]), int(order[end])
        regions.append({"side": side, "start": first, "end": last, "wraps": first > last,
                        "width_angstrom": float(length), "sample_count": len(samples),
                        "mean_eV": float(samples.mean()), "span_eV": float(np.ptp(samples))})
    return sorted(regions, key=lambda r: r["start"])


def fit_section(dataset, positions):
    """Orthogonal least squares in Cartesian space, then reciprocal coordinates."""
    points = np.asarray(positions, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or len(points) < 3 or not np.isfinite(points).all():
        raise ValueError("Select at least three atoms with finite positions.")
    center = points.mean(axis=0)
    _, singular, vectors = np.linalg.svd(points - center, full_matrices=False)
    if singular[1] - singular[2] <= np.finfo(float).eps * max(points.shape) * singular[0]:
        raise ValueError("Choose non-collinear atoms that define a unique plane.")
    normal = vectors[-1]
    hkl = dataset.cell @ normal
    scale = hkl[np.argmax(np.abs(hkl))]
    return {"hkl": (hkl / scale).tolist(),
            "offset": float((center - dataset.origin) @ normal * np.sign(scale)),
            "rms": float(singular[-1] / np.sqrt(len(points)))}
