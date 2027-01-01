"""Numerically validated structural analysis routines."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field, replace
import io
from itertools import combinations_with_replacement
from typing import Any, Iterable, Sequence

import numpy as np
from ase import Atoms

from .io import atom_labels, set_atom_labels
from .label_pairs import legacy_pair_candidates, pair_key, pair_key_labels
from .neighbors import neighbour_list


MAX_RDF_BINS = 5000
DEFAULT_RDF_BINS = 200


@dataclass(frozen=True)
class RdfResult:
    radius: np.ndarray
    total: np.ndarray
    partial: dict[str, np.ndarray]
    requested_cutoff: float
    cutoff: float
    safe_cutoff: float
    bins: int
    pair_mode: str
    warnings: tuple[str, ...]
    periodic_image_extent: tuple[int, int, int]
    periodic_image_span: tuple[int, int, int]
    analysis_kind: str
    title: str
    y_label: str
    normalization: str
    frame_index: int = 0

    group_by: str = "label"
    convention: str = "density"
    length_unit: str = "Å"
    frame_count: int = 1
    coordination: dict[str, np.ndarray] = field(default_factory=dict)

    partial_counts: dict[str, int] = field(default_factory=dict)
    coordination_counts: dict[str, int] = field(default_factory=dict)

    def payload(self) -> dict[str, Any]:
        return {
            "schema": "v_ase.rdf.v1",
            "radius": self.radius.tolist(),
            "group_by": self.group_by, "convention": self.convention,
            "length_unit": self.length_unit, "frame_count": self.frame_count,
            "partial_counts": self.partial_counts,
            "coordination_counts": self.coordination_counts,
            "coordination": {k:v.tolist() for k,v in self.coordination.items()},
            "total": self.total.tolist(),
            "partial": {
                key: values.tolist()
                for key, values in self.partial.items()
            },
            "requested_cutoff": self.requested_cutoff,
            "cutoff": self.cutoff,
            "unique_mic_cutoff": self.safe_cutoff,
            # Retained for v_ase.rdf.v1 clients released before 0.1.2.
            "safe_cutoff": self.safe_cutoff,
            "bins": self.bins,
            "pair_mode": self.pair_mode,
            "warnings": list(self.warnings),
            "periodic_image_extent": list(self.periodic_image_extent),
            "periodic_image_span": list(self.periodic_image_span),
            "analysis_kind": self.analysis_kind,
            "title": self.title,
            "y_label": self.y_label,
            "normalization": self.normalization,
            "frame_index": self.frame_index,
        }


def _cell_face_heights(cell: np.ndarray) -> np.ndarray:
    volume = abs(float(np.linalg.det(cell)))
    heights = np.empty(3, dtype=float)
    for axis in range(3):
        other = [index for index in range(3) if index != axis]
        area = float(np.linalg.norm(np.cross(cell[other[0]], cell[other[1]])))
        if area <= 1e-14:
            raise ValueError("RDF requires a non-degenerate three-dimensional cell.")
        heights[axis] = volume / area
    return heights


def safe_rdf_cutoff(atoms: Atoms) -> float:
    """Return the unique-MIC reference radius for an arbitrary triclinic cell.

    This remains the automatic cutoff when none is supplied. Explicit larger
    cutoffs are valid: :func:`calculate_rdf` counts every required periodic
    image instead of reducing the requested radius.
    """

    if len(atoms) < 1:
        raise ValueError("RDF requires at least one atom.")
    if not np.all(np.isfinite(atoms.positions)):
        raise ValueError("RDF requires finite atomic positions.")
    pbc = np.asarray(atoms.pbc, dtype=bool)
    if not np.any(pbc):
        if len(atoms) < 2:
            raise ValueError("A finite-system pair-distribution function requires at least two atoms.")
        span = np.ptp(np.asarray(atoms.positions, dtype=float), axis=0)
        cutoff = float(np.linalg.norm(span))
        return max(cutoff, 1e-8)
    cell = np.asarray(atoms.cell.array, dtype=float)
    if not np.all(pbc):
        vectors = cell[pbc]
        if not np.all(np.isfinite(cell)) or np.linalg.matrix_rank(vectors, tol=1e-12) != len(vectors):
            raise ValueError("Periodic pair distributions require independent, finite periodic cell vectors.")
        reciprocal = np.linalg.pinv(vectors)
        return 0.5 / float(np.linalg.norm(reciprocal, axis=0).max())
    if not np.all(np.isfinite(cell)) or abs(float(np.linalg.det(cell))) <= 1e-12:
        raise ValueError("RDF requires a finite three-dimensional unit cell.")
    return 0.5 * float(np.min(_cell_face_heights(cell)))


def _selected_label_pairs(
    labels: np.ndarray,
    pair_mode: str,
    active_pairs: Iterable[Any] | None,
) -> tuple[str, list[str], dict[str, int], set[tuple[str, str]]]:
    mode = str(pair_mode or "active").lower()
    if mode not in {"active", "selected", "all", "none"}:
        raise ValueError("RDF pair mode must be active, selected, all, or none.")
    selected_pairs = parse_pair_keys(active_pairs, labels=set(labels.tolist())) if mode in {"active", "selected"} else set()
    # Total-only requests do not depend on labels. Avoid counting every label
    # and iterating their quadratic pair combinations when no partial is wanted.
    if mode != "all" and not selected_pairs:
        return mode, [], {}, set()
    counts = dict(Counter(labels.tolist()))
    ordered_labels = list(counts)
    if mode == "all":
        selected_pairs = {
            _canonical_pair(left, right)
            for left, right in combinations_with_replacement(ordered_labels, 2)
        }
    return mode, ordered_labels, counts, selected_pairs


def _missing_pairs(selected, counts, warnings, cn_counts=None):
    """Keep explicit requests visible even when their labels never coexist."""
    missing = {}
    for left, right in sorted(selected):
        if left in counts and right in counts:
            continue
        key = pair_key(left, right)
        missing[key] = 0
        warnings.append(f"{key}: missing label in frame, no partial sample.")
        if cn_counts is not None:
            cn_counts[key] = 0
            if left != right:
                cn_counts["reverse " + key] = 0
    return missing


def _pair_histograms(labels, ordered, selected, i, j, distances, edges):
    """Bin ordered neighbours or finite unordered pairs exactly once.

    Only requested pairs get rows. Integer codes keep even very long label
    strings out of the neighbour arrays. Preserve first-seen label order.
    """
    bins = len(edges) - 1
    order = {label: index for index, label in enumerate(ordered)}
    pairs = sorted(
        (min(order[a], order[b]), max(order[a], order[b]))
        for a, b in selected if a in order and b in order
    )
    if not pairs or len(ordered) == 1:
        total = np.histogram(distances, bins=edges)[0].astype(float)
        partial = {(ordered[0], ordered[0]): total} if pairs else {}
        return total, partial

    codes = np.fromiter(map(order.__getitem__, labels.tolist()), dtype=np.intp, count=len(labels))
    stride = len(ordered)
    keys = np.array([a * stride + b for a, b in pairs], dtype=np.intp)
    # A compact lookup suits ordinary element sets. Sparse selections of
    # many unique labels must not require a square table.
    lookup = None
    if stride <= 256:
        lookup = np.zeros((stride, stride), dtype=np.intp)
        rows, cols = np.divmod(keys, stride)
        lookup[rows, cols] = lookup[cols, rows] = np.arange(1, len(keys) + 1)
    counts = np.zeros((len(keys) + 1, bins), dtype=np.int64)
    block = 131072
    for start in range(0, len(distances), block):
        sl = slice(start, start + block)
        left, right = codes[i[sl]], codes[j[sl]]
        if lookup is not None:
            groups = lookup[left, right]
        else:
            encoded = np.minimum(left, right) * stride + np.maximum(left, right)
            slot = np.searchsorted(keys, encoded, side="right")
            groups = np.where(keys[slot - 1] == encoded, slot, 0)
        # Distances have already been clipped at the inclusive cutoff.
        # Internal edges belong to the bin on their right, as in np.histogram.
        radial = np.searchsorted(edges[1:-1], distances[sl], side="right")
        if counts.size <= block * 4:
            counts += np.bincount(groups * bins + radial, minlength=counts.size).reshape(counts.shape)
        else:
            np.add.at(counts, (groups, radial), 1)
    # Row zero is the unrequested population. It contributes to the total.
    total = counts.sum(axis=0).astype(float)
    partial = {(ordered[a], ordered[b]): row for (a, b), row in zip(pairs, counts[1:])}
    return total, partial


def _finite_pair_distribution(
    atoms: Atoms,
    *,
    requested: float,
    safe_cutoff: float,
    bins: int,
    pair_mode: str,
    active_pairs: Iterable[Any] | None,
    frame_index: int,
) -> RdfResult:
    """Return a boundary-unbiased probability density for a finite structure."""
    natoms = len(atoms)
    if natoms < 2:
        raise ValueError("A finite-system pair-distribution function requires at least two atoms.")
    edges = np.linspace(0.0, requested, bins + 1, dtype=float)
    radius = 0.5 * (edges[:-1] + edges[1:])
    widths = np.diff(edges)
    labels = np.asarray(atom_labels(atoms), dtype=str)
    mode, ordered_labels, counts, selected_pairs = _selected_label_pairs(
        labels,
        pair_mode,
        active_pairs,
    )
    # The native search is strict. Permit only floating point roundoff
    # relative to the cutoff itself, independent of the coordinate origin.
    cutoff_tolerance = 64.0 * np.spacing(requested)
    search_cutoff = requested + cutoff_tolerance
    indices_i, indices_j, distances = neighbour_list(
        "ijd",
        atoms,
        search_cutoff,
        self_interaction=False,
    )
    unordered = (
        (indices_i < indices_j)
        & (distances <= requested + cutoff_tolerance)
    )
    indices_i = np.asarray(indices_i[unordered], dtype=int)
    indices_j = np.asarray(indices_j[unordered], dtype=int)
    distances = np.minimum(
        np.asarray(distances[unordered], dtype=float),
        requested,
    )
    total_histogram, partial_histograms = _pair_histograms(
        labels, ordered_labels, selected_pairs, indices_i, indices_j, distances, edges
    )

    total_population = float(natoms * (natoms - 1) // 2)
    total = np.divide(
        total_histogram,
        total_population * widths,
        out=np.zeros_like(total_histogram),
        where=widths > 0,
    )
    partial: dict[str, np.ndarray] = {}
    warnings = []
    partial_counts = _missing_pairs(selected_pairs, counts, warnings)
    for (left, right), histogram in partial_histograms.items():
        key = pair_key(left, right)
        population = (
            counts[left] * (counts[left] - 1) / 2
            if left == right
            else counts[left] * counts[right]
        )
        partial_counts[key] = int(population > 0)
        if not population:
            warnings.append(f"{key}: undefined finite pair distribution (zero pair population).")
            continue
        normalization = float(population) * widths
        partial[key] = np.divide(
            histogram,
            normalization,
            out=np.zeros_like(histogram, dtype=float),
            where=normalization > 0,
        )

    return RdfResult(
        radius=radius,
        total=total,
        partial=partial,
        partial_counts=partial_counts,
        requested_cutoff=requested,
        cutoff=requested,
        safe_cutoff=safe_cutoff,
        bins=bins,
        pair_mode=mode,
        warnings=tuple(warnings),
        periodic_image_extent=(0, 0, 0),
        periodic_image_span=(1, 1, 1),
        analysis_kind="pair-distribution",
        title="Pair-distribution function",
        y_label="Pair probability / Å⁻¹",
        normalization="finite unordered-pair probability density; integral is one at full cutoff",
        frame_index=int(frame_index),
    )


def _canonical_pair(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left <= right else (right, left)


def parse_pair_keys(values: Iterable[Any] | None, *, labels=None) -> set[tuple[str, str]]:
    parsed: set[tuple[str, str]] = set()
    for value in values or []:
        if isinstance(value, str):
            pair = pair_key_labels(value, labels=labels)
            if pair is None and len(legacy_pair_candidates(value, "|", labels)) > 1:
                raise ValueError(f"Ambiguous RDF pair key {value!r}; supply the labels as a two-item array.")
        elif isinstance(value, Sequence) and len(value) == 2:
            pair = _canonical_pair(str(value[0]), str(value[1]))
        else:
            continue
        if pair and all(pair):
            parsed.add(pair)
    return parsed


def calculate_rdf(
    atoms: Atoms,
    *,
    cutoff: float | None = None,
    bins: int = DEFAULT_RDF_BINS,
    pair_mode: str = "active",
    active_pairs: Iterable[Any] | None = None,
    frame_index: int = 0,
    use_pbc: bool = True,
    group_by: str = "label",
    convention: str = "density",
    coordination: bool = False,
    reduced: bool = False,
) -> RdfResult:
    """Compute the instantaneous distance distribution for the chosen boundaries.

    Bulk g(r) uses simulation-cell number density. Partial PBC uses the radial
    neighbor count per atom, and finite structures use unordered-pair probability.
    """
    if reduced and atoms.info.get("lammps_units") != "lj":
        raise ValueError("Reduced RDF requires explicit lj units.")
    if not reduced and atoms.info.get("v_ase_position_unit", "A") not in {"A", "angstrom", "Å"}:
        raise ValueError("Pair distributions require coordinates in Å. Choose LAMMPS settings, or reduced RDF for lj.")
    if convention not in ("density","lammps") or group_by not in ("label","element","type"):
        raise ValueError("Unknown RDF grouping or normalization.")
    if group_by != "label":
        groups = atoms.get_chemical_symbols() if group_by=="element" else atoms.arrays.get("lammps_type")
        if groups is None:
            raise ValueError("Atom type grouping requires the original type column.")
        atoms = atoms.copy()
        set_atom_labels(atoms, groups)
    if not isinstance(use_pbc, (bool, np.bool_)):
        raise ValueError("Use PBC must be true or false.")
    if not use_pbc and atoms.pbc.any():
        atoms = atoms.copy()
        atoms.pbc = False
    safe_cutoff = safe_rdf_cutoff(atoms)
    requested = float(cutoff) if cutoff is not None else safe_cutoff
    if not np.isfinite(requested) or requested <= 0:
        raise ValueError("RDF cutoff must be a positive finite distance.")
    try:
        clean_bins = int(bins)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("RDF bins must be an integer.") from exc
    if isinstance(bins, (bool, np.bool_)) or clean_bins != bins:
        raise ValueError("RDF bins must be an integer.")
    if clean_bins < 8 or clean_bins > MAX_RDF_BINS:
        raise ValueError(f"RDF bins must be between 8 and {MAX_RDF_BINS}.")

    warnings: list[str] = []
    effective = requested

    pbc = np.asarray(atoms.pbc, dtype=bool)
    if not np.any(pbc):
        if coordination or reduced or convention!="density":
            raise ValueError("Use periodic boundaries for coordination, reduced or LAMMPS RDF.")
        return replace(_finite_pair_distribution(
            atoms,
            requested=requested,
            safe_cutoff=safe_cutoff,
            bins=clean_bins,
            pair_mode=pair_mode,
            active_pairs=active_pairs,
            frame_index=frame_index,
        ), group_by=group_by)

    # The neighbor search enumerates shifts along the declared periodic axes.
    # With self_interaction=False it removes only the zero-shift i == j pair,
    # while retaining physically distinct copies of the same basis atom.
    cutoff_tolerance = 64.0 * np.spacing(effective)
    # Total-only RDF needs distances and image shifts, never atom indices.
    # Resolve explicit pair requests once (active_pairs may be an iterator).
    labels = (np.empty(0, dtype=str) if str(pair_mode).lower() == "none"
              else np.asarray(atom_labels(atoms), dtype=str))
    mode, ordered_labels, counts, selected_pairs = _selected_label_pairs(
        labels, pair_mode, active_pairs
    )
    *indices, shifts, distances = neighbour_list(
        "ijSd" if selected_pairs else "Sd",
        atoms,
        effective + cutoff_tolerance,
        self_interaction=False,
    )
    inside = distances <= effective + cutoff_tolerance
    if not inside.all():
        indices = [index[inside] for index in indices]
        shifts, distances = shifts[inside], distances[inside]
    if np.any(distances > effective):
        distances = np.minimum(distances, effective)
    if len(shifts):
        periodic_image_extent_array = np.max(np.abs(shifts), axis=0).astype(int)
    else:
        periodic_image_extent_array = np.zeros(3, dtype=int)
    periodic_image_extent = tuple(
        int(value) for value in periodic_image_extent_array
    )
    periodic_image_span = tuple(
        2 * int(value) + 1 for value in periodic_image_extent_array
    )
    edges = np.linspace(0.0, effective, clean_bins + 1, dtype=float)
    radius = 0.5 * (edges[:-1] + edges[1:])
    natoms = len(atoms)
    bulk = bool(np.all(pbc))
    correction = int(convention=="lammps")
    if correction and natoms < 2:
        raise ValueError("LAMMPS total RDF needs at least two atoms per frame.")
    if (correction or reduced) and not bulk:
        raise ValueError("LAMMPS and reduced RDF need three periodic axes.")
    if bulk:
        # Largest circular gap on each reciprocal normal. A large gap is
        # a warning about the reference density, never an inferred slab volume.
        frac = atoms.get_scaled_positions(wrap=True)
        heights = 1 / np.linalg.norm(np.linalg.inv(atoms.cell.array), axis=0)
        planes = np.sort(frac, axis=0)
        gaps = np.diff(np.vstack((planes, planes[0] + 1)), axis=0).max(axis=0)
        if np.any((gaps > .3) & (gaps * heights > 5.)):
            warnings.append("Large periodic gap. Bulk g(r) uses the entire cell volume including "
                            "vacuum. Compare coordination numbers or choose physical periodic axes.")
        shell_volume = (4.0 * np.pi / 3.0) * (edges[1:] ** 3 - edges[:-1] ** 3)
        cell_volume = abs(float(np.linalg.det(atoms.cell.array)))
        shell_factor = shell_volume / cell_volume
        total_normalization = float(natoms * (natoms-correction)) * shell_factor
    else:
        # Integrating the total gives the mean coordination inside the cutoff.
        # Use the same denominator for each partial so their sum is the total.
        total_normalization = natoms * np.diff(edges)

    indices_i, indices_j = indices if selected_pairs else (None, None)
    total_histogram, partial_histograms = _pair_histograms(
        labels, ordered_labels, selected_pairs, indices_i, indices_j, distances, edges
    )
    total = np.divide(
        total_histogram,
        total_normalization,
        out=np.zeros_like(total_histogram),
        where=total_normalization > 0,
    )

    partial: dict[str, np.ndarray] = {}
    missing_cn = {}
    partial_counts = _missing_pairs(selected_pairs, counts, warnings, missing_cn if coordination else None)
    cn = {"total":np.cumsum(total_histogram)/natoms} if coordination else {}
    for (left, right), histogram in partial_histograms.items():
        if left == right:
            pair_population = float(counts[left] * (counts[left] - correction))
        else:
            pair_population = float(2 * counts[left] * counts[right])
        if coordination:
            cumul = np.cumsum(histogram)
            first,second=sorted((left,right))
            cn[pair_key(left,right)] = cumul / (counts[first]*(1 if first==second else 2))
            if left!=right:
                cn["reverse "+pair_key(left,right)] = cumul / (2*counts[second])
        # CN has its own denominator (number of centers). A singleton
        # has defined coordination even though g_AA has no reference pairs.
        key = pair_key(left, right)
        partial_counts[key] = int(pair_population > 0)
        if not partial_counts[key]:
            warnings.append(f"{key}: undefined LAMMPS partial RDF (zero pair population).")
            continue
        normalization = pair_population * shell_factor if bulk else total_normalization
        partial[pair_key(left, right)] = np.divide(
            histogram,
            normalization,
            out=np.zeros_like(histogram, dtype=float),
            where=normalization > 0,
        )

    return RdfResult(
        radius=radius,
        total=total,
        partial=partial,
        partial_counts=partial_counts, coordination_counts={**dict.fromkeys(cn, 1), **missing_cn},
        requested_cutoff=requested,
        cutoff=effective,
        safe_cutoff=safe_cutoff,
        bins=clean_bins,
        pair_mode=mode,
        warnings=tuple(warnings),
        periodic_image_extent=periodic_image_extent,
        periodic_image_span=periodic_image_span,
        analysis_kind="radial-distribution" if bulk else "periodic-pair-distribution",
        title="Radial distribution function" if bulk else "Periodic pair distribution",
        y_label="g(r)" if bulk else "Neighbors per atom / Å",
        group_by=group_by, convention=convention, length_unit="σ" if reduced else "Å", coordination=cn,
        normalization=("LAMMPS finite-count normalization" if correction else
                       "bulk number-density normalized radial distribution" if bulk
                       else "periodic-image neighbor count per atom per angstrom"),
        frame_index=int(frame_index),
    )


def trajectory_rdf(frames, indices, **kwargs):
    """Equal frame weights, exact per-frame shell volume and populations."""
    indices=range(len(frames)) if indices is None else indices
    if not len(indices):
        raise ValueError("Choose at least one frame.")
    if kwargs.get("cutoff") is None:
        kwargs["cutoff"]=min(safe_rdf_cutoff(frames[i]) for i in indices)
    partial_counts, cn_counts = Counter(), Counter()
    if kwargs.get("active_pairs") is not None:
        kwargs["active_pairs"] = tuple(kwargs["active_pairs"])
    warnings = set()
    out = None
    for i in indices:
        r = calculate_rdf(frames[i], frame_index=i, **kwargs)
        warnings.update(r.warnings)
        if out is None:
            out = replace(r, total=np.zeros_like(r.total), partial={}, coordination={},
                          frame_count=len(indices))
        if (r.analysis_kind != out.analysis_kind or r.length_unit != out.length_unit
                or not np.array_equal(r.radius, out.radius)):
            raise ValueError("Average only frames with the same boundary model and radial grid.")
        out.total[:] += r.total
        partial_counts.update(r.partial_counts)
        cn_counts.update(r.coordination_counts)
        for curves, sums in ((r.partial, out.partial), (r.coordination, out.coordination)):
            for key, curve in curves.items():
                if key not in sums:
                    sums[key] = np.zeros_like(curve)
                sums[key] += curve
    out.total[:] /= len(indices)
    for name, curves, counts in (("RDF", out.partial, partial_counts),
                                 ("CN", out.coordination, cn_counts)):
        for key, count in counts.items():
            if count:
                curves[key] /= count
            if count != len(indices):
                warnings.add(f"{name} {key}: {count}/{len(indices)} valid frames.")
    return replace(out, warnings=tuple(sorted(warnings)), partial_counts=dict(partial_counts),
                   coordination_counts=dict(cn_counts))


def rdf_csv(result: RdfResult) -> bytes:
    """Serialize the plotted RDF columns without locale-dependent formatting."""

    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    partial_names = list(result.partial)
    total_column = {
        "pair-distribution": "total_pair_probability_per_angstrom",
        "periodic-pair-distribution": "total_neighbors_per_atom_per_angstrom",
    }.get(result.analysis_kind, "total_g_r")
    fields=["r_over_sigma" if result.length_unit=="σ" else "r_angstrom", total_column,*partial_names]
    if result.coordination:
        fields.extend(["r_outer", *("CN "+key for key in result.coordination)])
    # Preserve the established CSV for fixed populations. When the sample
    # differs, include even zero counts for curves omitted as undefined.
    counts = {}
    if any(n != result.frame_count for n in (*result.partial_counts.values(),
                                              *result.coordination_counts.values())):
        counts = {"frames total": result.frame_count}
        counts.update({f"frames {k}": n for k, n in result.partial_counts.items()})
        counts.update({f"frames CN {k}": n for k, n in result.coordination_counts.items()})
        fields.extend(counts)
    writer.writerow(fields)
    for row_index, radius in enumerate(result.radius):
        writer.writerow(
            [
                f"{float(radius):.12g}",
                f"{float(result.total[row_index]):.12g}",
                *[
                    f"{float(result.partial[name][row_index]):.12g}"
                    for name in partial_names
                ],
                *([f"{(row_index+1)*result.cutoff/result.bins:.12g}",*[f"{v[row_index]:.12g}" for v in result.coordination.values()]] if result.coordination else []),
                *counts.values(),
            ]
        )
    return stream.getvalue().encode("utf-8")
