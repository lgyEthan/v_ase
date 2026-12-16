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

    def payload(self) -> dict[str, Any]:
        return {
            "schema": "v_ase.rdf.v1",
            "radius": self.radius.tolist(),
            "group_by": self.group_by, "convention": self.convention,
            "length_unit": self.length_unit, "frame_count": self.frame_count,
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
    ordered_labels = list(dict.fromkeys(labels.tolist()))
    counts = {
        label: int(np.count_nonzero(labels == label))
        for label in ordered_labels
    }
    if mode == "all":
        selected_pairs = {
            _canonical_pair(left, right)
            for left, right in combinations_with_replacement(ordered_labels, 2)
        }
    return mode, ordered_labels, counts, selected_pairs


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
    total_histogram = np.histogram(distances, bins=edges)[0].astype(float)

    partial_histograms: dict[str, np.ndarray] = {}
    labels_i = labels[indices_i]
    labels_j = labels[indices_j]
    for left, right in combinations_with_replacement(ordered_labels, 2):
        if _canonical_pair(left, right) not in selected_pairs:
            continue
        if left == right:
            mask = (labels_i == left) & (labels_j == right)
        else:
            mask = (
                ((labels_i == left) & (labels_j == right))
                | ((labels_i == right) & (labels_j == left))
            )
        partial_histograms[pair_key(left, right)] = np.histogram(
            distances[mask],
            bins=edges,
        )[0].astype(float)

    total_population = float(natoms * (natoms - 1) // 2)
    total = np.divide(
        total_histogram,
        total_population * widths,
        out=np.zeros_like(total_histogram),
        where=widths > 0,
    )
    partial: dict[str, np.ndarray] = {}
    for left, right in combinations_with_replacement(ordered_labels, 2):
        key = pair_key(left, right)
        histogram = partial_histograms.get(key)
        if histogram is None:
            continue
        population = (
            counts[left] * (counts[left] - 1) / 2
            if left == right
            else counts[left] * counts[right]
        )
        normalization = float(population) * widths
        partial[key] = np.divide(
            histogram,
            normalization,
            out=np.zeros_like(histogram),
            where=normalization > 0,
        )

    return RdfResult(
        radius=radius,
        total=total,
        partial=partial,
        requested_cutoff=requested,
        cutoff=requested,
        safe_cutoff=safe_cutoff,
        bins=bins,
        pair_mode=mode,
        warnings=(),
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
    indices_i, indices_j, shifts, distances = neighbour_list(
        "ijSd",
        atoms,
        effective + cutoff_tolerance,
        self_interaction=False,
    )
    inside = distances <= effective + cutoff_tolerance
    indices_i, indices_j, shifts = indices_i[inside], indices_j[inside], shifts[inside]
    distances = np.minimum(distances[inside], effective)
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
    if (correction or reduced) and not bulk:
        raise ValueError("LAMMPS and reduced RDF need three periodic axes.")
    if bulk:
        shell_volume = (4.0 * np.pi / 3.0) * (edges[1:] ** 3 - edges[:-1] ** 3)
        cell_volume = abs(float(np.linalg.det(atoms.cell.array)))
        shell_factor = shell_volume / cell_volume
        total_normalization = float(natoms * (natoms-correction)) * shell_factor
    else:
        # Integrating the total gives the mean coordination inside the cutoff.
        # Use the same denominator for each partial so their sum is the total.
        total_normalization = natoms * np.diff(edges)

    total_histogram = np.histogram(distances, bins=edges)[0].astype(float)
    total = np.divide(
        total_histogram,
        total_normalization,
        out=np.zeros_like(total_histogram),
        where=total_normalization > 0,
    )

    # Let NumPy size the Unicode dtype from the actual labels. A fixed-width
    # dtype can silently merge distinct user labels that share a long prefix.
    labels = np.asarray(atom_labels(atoms), dtype=str)
    mode, ordered_labels, counts, selected_pairs = _selected_label_pairs(
        labels,
        pair_mode,
        active_pairs,
    )

    partial: dict[str, np.ndarray] = {}
    cn = {"total":np.cumsum(total_histogram)/natoms} if coordination else {}
    empty_labels = np.asarray([], dtype=labels.dtype)
    labels_i = labels[indices_i] if len(indices_i) else empty_labels
    labels_j = labels[indices_j] if len(indices_j) else empty_labels
    for left, right in combinations_with_replacement(ordered_labels, 2):
        canonical = _canonical_pair(left, right)
        if canonical not in selected_pairs:
            continue
        if left == right:
            mask = (labels_i == left) & (labels_j == right)
            pair_population = float(counts[left]*(counts[left]-correction))
        else:
            mask = (
                ((labels_i == left) & (labels_j == right))
                | ((labels_i == right) & (labels_j == left))
            )
            pair_population = float(2 * counts[left] * counts[right])
        histogram = np.histogram(distances[mask], bins=edges)[0].astype(float)
        if coordination:
            cumul = np.cumsum(histogram)
            first,second=sorted((left,right))
            cn[pair_key(left,right)] = cumul / (counts[first]*(1 if first==second else 2))
            if left!=right:
                cn["reverse "+pair_key(left,right)] = cumul / (2*counts[second])
        normalization = pair_population * shell_factor if bulk else total_normalization
        partial[pair_key(left, right)] = np.divide(
            histogram,
            normalization,
            out=np.zeros_like(histogram),
            where=normalization > 0,
        )

    return RdfResult(
        radius=radius,
        total=total,
        partial=partial,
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
    partial_counts=Counter()
    warnings=set()
    out=None
    for i in indices:
        r=calculate_rdf(frames[i],frame_index=i,**kwargs)
        warnings.update(r.warnings)
        if out is None:
            out=replace(r,total=np.zeros_like(r.total),partial={},coordination={},frame_count=len(indices))
        if r.analysis_kind!=out.analysis_kind or r.length_unit!=out.length_unit or not np.array_equal(r.radius,out.radius):
            raise ValueError("Average only frames with the same boundary model and radial grid.")
        out.total[:] += r.total
        for key,curve in r.partial.items():
            out.partial.setdefault(key,np.zeros_like(curve))[:] += curve
            partial_counts[key]+=1
        for key,curve in r.coordination.items():
            out.coordination.setdefault(key,np.zeros_like(curve))[:] += curve
    out.total[:] /=len(indices)
    for key,curve in out.partial.items():
        curve /=partial_counts[key]
        if partial_counts[key]!=len(indices):
            warnings.add(f"{key}: averaged over {partial_counts[key]} frames containing both groups.")
    for key,curve in out.coordination.items():
        curve /= len(indices) if key=="total" else partial_counts[key.removeprefix("reverse ")]
    return replace(out,warnings=tuple(sorted(warnings)))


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
            ]
        )
    return stream.getvalue().encode("utf-8")
