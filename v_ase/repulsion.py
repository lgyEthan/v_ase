"""Optional-torch repulsion calculator used as v_ase's fallback calculator."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Sequence

import numpy as np
from ase import Atoms
from ase.cell import Cell
from ase.calculators.singlepoint import SinglePointCalculator
from ase.calculators.calculator import Calculator, all_changes
from ase.data import atomic_numbers, covalent_radii, vdw_radii

from .io import atom_labels
from .label_pairs import pair_key, pair_key_labels
from .neighbors import find_mic, primitive_neighbour_list

_EPS = 1e-12


def _cartesian_region_penalty(
    point: np.ndarray,
    *,
    region: Sequence[float | None],
    prohibited: bool,
    strength: float,
) -> tuple[float, np.ndarray]:
    energy = 0.0
    force = np.zeros(3, dtype=float)
    if prohibited:
        lower = np.asarray(region[::2], dtype=object)
        upper = np.asarray(region[1::2], dtype=object)
        bounded = np.asarray([
            lower[axis] is not None and upper[axis] is not None
            for axis in range(3)
        ], dtype=bool)
        if not np.any(bounded):
            return energy, force
        inside = all(
            not bounded[axis]
            or float(lower[axis]) < float(point[axis]) < float(upper[axis])
            for axis in range(3)
        )
        if not inside:
            return energy, force
        faces: list[tuple[float, int, float]] = []
        for axis in np.flatnonzero(bounded):
            faces.append((float(point[axis]) - float(lower[axis]), int(axis), -1.0))
            faces.append((float(upper[axis]) - float(point[axis]), int(axis), 1.0))
        distance, axis, direction = min(faces, key=lambda item: item[0])
        force[axis] = strength * distance * direction
        energy = 0.5 * strength * distance**2
        return energy, force

    for axis in range(3):
        coord = float(point[axis])
        lower = region[axis * 2]
        upper = region[axis * 2 + 1]
        if lower is None and upper is None:
            continue
        if not prohibited:
            if lower is not None and coord < float(lower):
                displacement = float(lower) - coord
                force[axis] += strength * displacement
                energy += 0.5 * strength * displacement**2
            if upper is not None and coord > float(upper):
                displacement = coord - float(upper)
                force[axis] -= strength * displacement
                energy += 0.5 * strength * displacement**2
    return energy, force


def _coincident_pair_vector(i: int, j: int) -> np.ndarray:
    """Return a stable unit vector for an exactly coincident atom pair.

    An overlap has no geometric gradient direction, but treating it as a zero
    force leaves scratch-built structures permanently stuck.  This index-based
    spherical sequence supplies a reproducible symmetry-breaking direction;
    the equal and opposite pair forces still conserve total momentum.
    """
    seed = ((int(i) + 1) * 73856093) ^ ((int(j) + 1) * 19349663)
    u = ((seed & 0xFFFF) + 0.5) / 65536.0
    v = (((seed >> 16) & 0xFFFF) + 0.5) / 65536.0
    z = 2.0 * u - 1.0
    radial = float(np.sqrt(max(0.0, 1.0 - z * z)))
    angle = 2.0 * np.pi * v
    return np.asarray([radial * np.cos(angle), radial * np.sin(angle), z], dtype=float)


@lru_cache(maxsize=1)
def optional_torch():
    try:
        import torch
    except Exception:
        return None
    return torch


def torch_available() -> bool:
    return optional_torch() is not None


def cuda_available() -> bool:
    torch = optional_torch()
    if torch is None:
        return False
    try:
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def cpu_thread_options() -> list[int]:
    count = os.cpu_count() or 1
    return list(range(1, max(1, count) + 1))


def default_cpu_threads() -> int:
    return min(4, max(1, os.cpu_count() or 1))


def _normalized_device(device: str | None) -> str:
    value = str(device or "cpu").strip().lower()
    return "cuda" if value.startswith("cuda") else "cpu"


def _valid_cpu_threads(value: Any | None) -> int:
    try:
        threads = int(value)
    except (TypeError, ValueError):
        threads = default_cpu_threads()
    max_threads = max(cpu_thread_options())
    return min(max(1, threads), max_threads)


def _valid_cutoff_scale(value: Any | None) -> float:
    try:
        scale = float(value)
    except (TypeError, ValueError):
        scale = 1.0
    if not np.isfinite(scale):
        scale = 1.0
    return min(3.0, max(0.05, scale))


def _valid_cutoff_mode(value: Any | None) -> str:
    normalized = str(value or "").strip().lower()
    if normalized == "absolute":
        return "absolute"
    # ``bonding`` was the public name before repulsion distances were
    # separated from visual bond cutoffs. Read it as the equivalent scaled
    # reference-distance mode so older projects remain reproducible.
    return "scaled"


def _valid_cutoff_basis(value: Any | None) -> str:
    return "vdw" if str(value or "").strip().lower().startswith("vdw") else "covalent"


def _valid_pair_cutoffs(value: Any | None) -> dict[str, float] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        return None
    normalized: dict[str, float] = {}
    for key, raw in value.items():
        try:
            cutoff = float(raw)
        except (TypeError, ValueError):
            continue
        if not np.isfinite(cutoff):
            continue
        normalized[str(key)] = min(100.0, max(0.0, cutoff))
    return normalized


def _valid_cutoff_distance(value: Any | None) -> float:
    try:
        distance = float(value)
    except (TypeError, ValueError):
        distance = 2.0
    if not np.isfinite(distance):
        distance = 2.0
    return min(100.0, max(0.01, distance))


def _valid_repulsion_strength(value: Any | None) -> float:
    try:
        strength = float(value)
    except (TypeError, ValueError):
        strength = 1.0
    if not np.isfinite(strength):
        strength = 1.0
    return min(1000.0, max(0.0, strength))


def portable_repulsion_config(source: "VAseRepulsionCalculator") -> dict[str, Any]:
    """Parameters written to a project and used for scientific identity."""
    return {
        "min_bondinfo": source.min_bondinfo,
        "region": list(source.region),
        "set_region_as_prohibited": source.set_region_as_prohibited,
        "k_boundary": source.k_boundary,
        "k_repulsion": source.k_repulsion,
        "cutoff_mode": source.cutoff_mode,
        "cutoff_basis": source.cutoff_basis,
        "cutoff_distance": (
            source.cutoff_distance
            if source._absolute_global_override
            else None
        ),
        "cutoff_scale": source.cutoff_scale,
        "max_force_norm": source.max_force_norm,
        "mic": source.mic,
        "work_on_relax_atoms_too": source.work_on_relax_atoms_too,
        "device": source.device_requested,
        "cpu_threads": source.cpu_threads,
        "backend": source.backend,
    }


def copy_calculator(calc):
    if isinstance(calc, VAseRepulsionCalculator):
        return VAseRepulsionCalculator(**portable_repulsion_config(calc))
    return calc


def is_vase_repulsion_calculator(calc) -> bool:
    return isinstance(calc, VAseRepulsionCalculator)


class VAseRepulsionCalculator(Calculator):
    """ASE calculator for soft pair repulsion and optional region penalties.

    Each label-pair entry is independent from bond visualization. In
    ``absolute`` mode the entry itself is the repulsion onset distance in
    Angstrom. In ``scaled`` mode it is a reference contact distance multiplied
    by ``cutoff_scale``. ASE covalent-radius sums are used when no explicit pair
    table is supplied; van der Waals sums can be requested with
    ``cutoff_basis='vdw'``. Both modes use
    ``0.5 * k_repulsion * (r_cut - r)**2`` below the threshold and exactly zero
    pair energy and force at or beyond it. The onset is not a hard minimum
    separation.

    Torch is used when available, including CUDA if requested; otherwise the
    same force expression is evaluated with NumPy.
    """

    implemented_properties = ["energy", "forces"]

    def __init__(
        self,
        min_bondinfo: dict[str, float] | float | str = "cov",
        region: list[float | None] | None = None,
        set_region_as_prohibited: bool = False,
        k_boundary: float = 1.0,
        k_repulsion: float = 1.0,
        cutoff_mode: str = "absolute",
        cutoff_basis: str = "covalent",
        cutoff_distance: float | None = None,
        cutoff_scale: float = 1.0,
        pair_cutoffs: dict[str, float] | None = None,
        max_force_norm: float | None = None,
        mic: bool = True,
        work_on_relax_atoms_too: bool = True,
        device: str = "cpu",
        cpu_threads: int | None = None,
        backend: str = "auto",
        **kwargs,
    ):
        super().__init__(**kwargs)
        normalized_pair_cutoffs = _valid_pair_cutoffs(pair_cutoffs)
        self.cutoff_basis = _valid_cutoff_basis(cutoff_basis)
        requested_minimums = (
            normalized_pair_cutoffs
            if normalized_pair_cutoffs is not None
            else min_bondinfo.lower() if isinstance(min_bondinfo, str) else min_bondinfo
        )
        if (
            normalized_pair_cutoffs is None
            and isinstance(requested_minimums, str)
            and requested_minimums.startswith("cov")
            and self.cutoff_basis == "vdw"
        ):
            requested_minimums = "vdw"
        self.min_bondinfo = requested_minimums
        if isinstance(requested_minimums, str):
            self.cutoff_basis = _valid_cutoff_basis(requested_minimums)
        self._absolute_global_override = (
            cutoff_distance is not None
            and not isinstance(requested_minimums, dict)
        )
        self.region = [None] * 6 if region is None else list(region)
        if len(self.region) != 6:
            raise ValueError("region must be a list of length 6")
        self.set_region_as_prohibited = bool(set_region_as_prohibited)
        self.k_boundary = float(k_boundary)
        self.k_repulsion = _valid_repulsion_strength(k_repulsion)
        self.cutoff_mode = _valid_cutoff_mode(cutoff_mode)
        self.cutoff_distance = _valid_cutoff_distance(cutoff_distance)
        self.cutoff_scale = _valid_cutoff_scale(cutoff_scale)
        self.max_force_norm = None if max_force_norm is None else float(max_force_norm)
        if self.max_force_norm is not None and (
            not np.isfinite(self.max_force_norm) or self.max_force_norm <= 0
        ):
            raise ValueError("max_force_norm must be positive and finite, or None.")
        self.mic = bool(mic)
        self.work_on_relax_atoms_too = bool(work_on_relax_atoms_too)
        self.device_requested = _normalized_device(device)
        self.cpu_threads = _valid_cpu_threads(cpu_threads)
        self.backend = str(backend or "auto").lower()
        self.backend_used = "numpy"
        self.device_used = "cpu"

    def configure(
        self,
        *,
        device: str | None = None,
        cpu_threads: int | None = None,
        cutoff_mode: str | None = None,
        cutoff_basis: str | None = None,
        cutoff_distance: float | None = None,
        cutoff_scale: float | None = None,
        pair_cutoffs: dict[str, float] | None = None,
        k_repulsion: float | None = None,
    ):
        if device is not None:
            self.device_requested = _normalized_device(device)
        if cpu_threads is not None:
            self.cpu_threads = _valid_cpu_threads(cpu_threads)
        if cutoff_mode is not None:
            self.cutoff_mode = _valid_cutoff_mode(cutoff_mode)
        if cutoff_basis is not None:
            self.cutoff_basis = _valid_cutoff_basis(cutoff_basis)
            if isinstance(self.min_bondinfo, str):
                self.min_bondinfo = "vdw" if self.cutoff_basis == "vdw" else "cov"
        if cutoff_distance is not None:
            self.cutoff_distance = _valid_cutoff_distance(cutoff_distance)
        if cutoff_scale is not None:
            self.cutoff_scale = _valid_cutoff_scale(cutoff_scale)
        normalized_pair_cutoffs = _valid_pair_cutoffs(pair_cutoffs)
        if normalized_pair_cutoffs is not None:
            self.min_bondinfo = normalized_pair_cutoffs
            self._absolute_global_override = False
        elif cutoff_distance is not None and not isinstance(self.min_bondinfo, dict):
            self._absolute_global_override = True
        if k_repulsion is not None:
            self.k_repulsion = _valid_repulsion_strength(k_repulsion)
        self.reset()

    def status(self) -> dict[str, Any]:
        return {
            "is_default_repulsion": True,
            "calculator": self.__class__.__name__,
            "backend": self.backend_used,
            "requested_device": self.device_requested,
            "effective_device": self.device_used,
            "cpu_threads": self.cpu_threads,
            "cpu_thread_options": cpu_thread_options(),
            "torch_available": torch_available(),
            "cuda_available": cuda_available(),
            "min_bondinfo": self.min_bondinfo,
            "cutoff_mode": self.cutoff_mode,
            "cutoff_basis": self.cutoff_basis,
            "cutoff_distance": self.cutoff_distance,
            "cutoff_scale": self.cutoff_scale,
            "pair_cutoffs": (
                dict(self.min_bondinfo)
                if isinstance(self.min_bondinfo, dict)
                else None
            ),
            "k_repulsion": self.k_repulsion,
            "max_force_norm": self.max_force_norm,
        }

    def _min_bondinfo_for_atoms(self, atoms: Atoms):
        if isinstance(self.min_bondinfo, str):
            mode = self.min_bondinfo.lower()
            syms = np.unique(atoms.get_chemical_symbols())
            values = {}
            for i, sym_i in enumerate(syms):
                for sym_j in syms[i:]:
                    if mode.startswith("vdw"):
                        threshold = vdw_radii[atomic_numbers[sym_i]] + vdw_radii[atomic_numbers[sym_j]]
                    elif mode.startswith("cov"):
                        threshold = covalent_radii[atomic_numbers[sym_i]] + covalent_radii[atomic_numbers[sym_j]]
                    else:
                        raise ValueError("min_bondinfo must be 'vdw', 'cov', a number, or a pair dictionary")
                    if np.isfinite(threshold):
                        values[f"{sym_i}-{sym_j}"] = float(threshold)
            return values
        return self.min_bondinfo

    def _threshold_for_pair(
        self,
        min_bondinfo,
        label_i: str,
        label_j: str,
        sym_i: str,
        sym_j: str,
        label_set: set[str],
    ) -> float | None:
        if isinstance(min_bondinfo, dict):
            labels = tuple(sorted((label_i, label_j)))
            value = None
            for separator in ("-", "|"):
                key = pair_key(label_i, label_j, separator)
                if key in min_bondinfo:
                    value = min_bondinfo[key]
                    break
                legacy_keys = (f"{label_i}{separator}{label_j}", f"{label_j}{separator}{label_i}")
                value = next(
                    (min_bondinfo[legacy] for legacy in legacy_keys
                     if legacy in min_bondinfo and pair_key_labels(legacy, separator, label_set) == labels),
                    None,
                )
                if value is not None:
                    break
            if value is None:
                value = min_bondinfo.get(f"{sym_i}-{sym_j}", min_bondinfo.get(f"{sym_j}-{sym_i}"))
            if value is None:
                return None
            # Pair dictionaries use zero to disable a pair in either mode.
            if float(value) <= 0:
                return None
            if self.cutoff_mode == "absolute":
                return self.cutoff_distance if self._absolute_global_override else float(value)
            return float(value) * self.cutoff_scale
        if self.cutoff_mode == "absolute":
            return self.cutoff_distance if self._absolute_global_override else float(min_bondinfo)
        return float(min_bondinfo) * self.cutoff_scale

    def _neighbor_pairs(self, atoms: Atoms, min_bondinfo):
        if len(atoms) == 0:
            return []

        symbols = np.asarray(atoms.get_chemical_symbols(), dtype=str)
        labels = np.asarray(atom_labels(atoms), dtype=str)
        label_set = set(labels)
        interaction_types = list(dict.fromkeys(zip(labels.tolist(), symbols.tolist())))
        type_ids_by_key = {
            key: index + 1
            for index, key in enumerate(interaction_types)
        }
        type_ids = np.fromiter(
            (type_ids_by_key[(label, symbol)] for label, symbol in zip(labels, symbols)),
            dtype=np.int32,
            count=len(atoms),
        )
        threshold_matrix = np.zeros(
            (len(interaction_types) + 1, len(interaction_types) + 1),
            dtype=float,
        )
        native_cutoffs: dict[tuple[int, int], float] = {}
        for left_index, (left_label, left_symbol) in enumerate(interaction_types, start=1):
            for right_index in range(left_index, len(interaction_types) + 1):
                right_label, right_symbol = interaction_types[right_index - 1]
                threshold = self._threshold_for_pair(
                    min_bondinfo,
                    left_label,
                    right_label,
                    left_symbol,
                    right_symbol,
                    label_set,
                )
                if threshold is None or not np.isfinite(threshold) or threshold <= 0:
                    continue
                clean_threshold = float(threshold)
                native_cutoffs[(left_index, right_index)] = clean_threshold
                threshold_matrix[left_index, right_index] = clean_threshold
                threshold_matrix[right_index, left_index] = clean_threshold
        if not native_cutoffs:
            return []

        pbc = np.asarray(atoms.pbc, dtype=bool) if self.mic else np.asarray([False, False, False])
        is_, js, vecs, dists = primitive_neighbour_list(
            "ijDd",
            pbc=pbc,
            cell=atoms.cell,
            positions=atoms.get_positions(),
            cutoff=native_cutoffs,
            numbers=type_ids,
            self_interaction=False,
            use_scaled_positions=False,
        )

        is_ = np.asarray(is_, dtype=int)
        js = np.asarray(js, dtype=int)
        vecs = np.asarray(vecs, dtype=float)
        dists = np.asarray(dists, dtype=float)
        thresholds = threshold_matrix[type_ids[is_], type_ids[js]]
        # Count one orientation of each periodic pair, including nonzero
        # images of the same basis atom. Omitting i == j made energy depend
        # on whether the identical crystal was supplied as a supercell.
        positive_image = np.zeros(len(vecs), dtype=bool)
        undecided = np.ones(len(vecs), dtype=bool)
        for axis in range(3):
            nonzero = np.abs(vecs[:, axis]) > _EPS
            positive_image |= undecided & nonzero & (vecs[:, axis] > 0)
            undecided &= ~nonzero
        unique = (is_ < js) | ((is_ == js) & positive_image)
        active = unique & (thresholds > 0) & (dists < thresholds)
        is_ = is_[active]
        js = js[active]
        vecs = vecs[active]
        dists = dists[active]
        thresholds = thresholds[active]

        pairs = []
        for i, j, vec, dist, threshold in zip(is_, js, vecs, dists, thresholds):
            if dist <= _EPS:
                vec = _coincident_pair_vector(int(i), int(j)) * _EPS
                dist = _EPS
            pairs.append((int(i), int(j), vec, float(dist), float(threshold)))

        # Some neighbor-list backends omit exact overlaps.  Hash wrapped
        # Cartesian positions first so only plausible coincidences require an
        # MIC check; scanning every missing pair made long placement runs
        # quadratic in Python even when no atoms overlapped.
        positions = np.asarray(atoms.get_positions(), dtype=float)
        if self.mic and np.any(pbc):
            periodic_cell = np.array(atoms.cell, dtype=float, copy=True)
            periodic_cell[~pbc] = 0.0
            hash_cell = np.asarray(Cell(periodic_cell).complete(), dtype=float)
            scaled = positions @ np.linalg.inv(hash_cell)
            for axis, periodic in enumerate(pbc):
                if periodic:
                    scaled[:, axis] -= np.floor(scaled[:, axis])
                    scaled[np.isclose(scaled[:, axis], 1.0, rtol=0, atol=1e-12), axis] = 0.0
            hash_positions = scaled @ hash_cell
        else:
            hash_positions = positions
        # Group in NumPy before entering Python: almost every optimizer step
        # has no coincidences, so neither a Python atom loop nor a pair set
        # is needed on that hot path.
        _, inverse_groups, group_counts = np.unique(
            np.round(hash_positions, decimals=12), axis=0,
            return_inverse=True, return_counts=True,
        )
        duplicate_indices = np.flatnonzero(group_counts[inverse_groups] > 1)
        if not len(duplicate_indices):
            return pairs
        # A nonzero image of a basis pair does not replace its coincident
        # image. Only an actual zero-distance entry suppresses this fallback.
        coincident = dists <= _EPS
        seen = set(zip(is_[coincident].tolist(), js[coincident].tolist()))
        buckets: dict[int, list[int]] = {}
        coincident_candidates: list[tuple[int, int, float, np.ndarray]] = []
        for index in duplicate_indices:
            key = int(inverse_groups[index])
            for other in buckets.get(key, []):
                i, j = (other, index) if other < index else (index, other)
                if (i, j) in seen:
                    continue
                threshold = self._threshold_for_pair(
                    min_bondinfo,
                    labels[i],
                    labels[j],
                    symbols[i],
                    symbols[j],
                    label_set,
                )
                if threshold is None or threshold <= 0:
                    continue
                coincident_candidates.append(
                    (i, j, float(threshold), positions[j] - positions[i])
                )
            buckets.setdefault(key, []).append(index)
        if coincident_candidates:
            candidate_vectors = np.asarray(
                [candidate[3] for candidate in coincident_candidates],
                dtype=float,
            )
            if self.mic and np.any(pbc):
                candidate_vectors, candidate_distances = find_mic(
                    candidate_vectors,
                    atoms.cell,
                    pbc=pbc,
                )
            else:
                candidate_distances = np.linalg.norm(candidate_vectors, axis=1)
            for (i, j, threshold, _), distance in zip(
                coincident_candidates,
                np.asarray(candidate_distances, dtype=float),
            ):
                if float(distance) <= _EPS:
                    unit = _coincident_pair_vector(i, j)
                    pairs.append((i, j, unit * _EPS, _EPS, threshold))
        return pairs

    def _boundary_energy_forces(self, atoms: Atoms):
        forces = np.zeros((len(atoms), 3), dtype=float)
        energy = 0.0
        if not any(value is not None for value in self.region):
            return energy, forces
        for i, (position, tag) in enumerate(zip(atoms.positions, atoms.get_tags())):
            if tag != 3 and not self.work_on_relax_atoms_too:
                continue
            atom_energy, atom_force = _cartesian_region_penalty(
                position, region=self.region,
                prohibited=self.set_region_as_prohibited, strength=self.k_boundary,
            )
            energy += atom_energy
            forces[i] += atom_force
        return energy, forces

    def _should_use_torch(self):
        torch = optional_torch()
        if torch is None or self.backend == "numpy":
            self.backend_used = "numpy"
            self.device_used = "cpu"
            return None, None
        device = "cuda" if self.device_requested == "cuda" and cuda_available() else "cpu"
        if device == "cpu":
            try:
                torch.set_num_threads(self.cpu_threads)
            except Exception:
                pass
        self.backend_used = "torch"
        self.device_used = device
        return torch, device

    def _pair_energy_forces_numpy(self, atoms: Atoms, pairs):
        tags = atoms.get_tags()
        forces = np.zeros((len(atoms), 3), dtype=float)
        is_ = np.fromiter((pair[0] for pair in pairs), dtype=np.int64, count=len(pairs))
        js = np.fromiter((pair[1] for pair in pairs), dtype=np.int64, count=len(pairs))
        vecs = np.asarray([pair[2] for pair in pairs], dtype=float)
        dists = np.fromiter((pair[3] for pair in pairs), dtype=float, count=len(pairs))
        thresholds = np.fromiter((pair[4] for pair in pairs), dtype=float, count=len(pairs))
        deltas = thresholds - dists
        energy = 0.5 * self.k_repulsion * float(deltas @ deltas)
        fvec = (
            self.k_repulsion * deltas / np.maximum(dists, _EPS)
        )[:, None] * vecs
        apply_i = (tags[is_] == 3) | bool(self.work_on_relax_atoms_too)
        apply_j = (tags[js] == 3) | bool(self.work_on_relax_atoms_too)
        if np.any(apply_i):
            np.add.at(forces, is_[apply_i], -fvec[apply_i])
        if np.any(apply_j):
            np.add.at(forces, js[apply_j], fvec[apply_j])
        return energy, forces

    def _pair_energy_forces_torch(self, atoms: Atoms, pairs, torch, device: str):
        tags_np = atoms.get_tags()
        is_np = np.asarray([p[0] for p in pairs], dtype=np.int64)
        js_np = np.asarray([p[1] for p in pairs], dtype=np.int64)
        vecs_np = np.asarray([p[2] for p in pairs], dtype=float)
        dists_np = np.asarray([p[3] for p in pairs], dtype=float)
        thresholds_np = np.asarray([p[4] for p in pairs], dtype=float)

        dt = torch.float64
        is_ = torch.as_tensor(is_np, dtype=torch.long, device=device)
        js = torch.as_tensor(js_np, dtype=torch.long, device=device)
        vecs = torch.as_tensor(vecs_np, dtype=dt, device=device)
        dists = torch.as_tensor(dists_np, dtype=dt, device=device).clamp_min(_EPS)
        thresholds = torch.as_tensor(thresholds_np, dtype=dt, device=device)
        deltas = thresholds - dists
        energy = 0.5 * self.k_repulsion * torch.sum(deltas**2)
        fvec = (self.k_repulsion * deltas / dists).unsqueeze(1) * vecs

        forces = torch.zeros((len(atoms), 3), dtype=dt, device=device)
        tags = torch.as_tensor(tags_np, dtype=torch.long, device=device)
        apply_i = (tags[is_] == 3) | bool(self.work_on_relax_atoms_too)
        apply_j = (tags[js] == 3) | bool(self.work_on_relax_atoms_too)
        if bool(torch.any(apply_i)):
            forces.index_add_(0, is_[apply_i], -fvec[apply_i])
        if bool(torch.any(apply_j)):
            forces.index_add_(0, js[apply_j], fvec[apply_j])
        return float(energy.detach().cpu().item()), forces.detach().cpu().numpy()

    def _limit_forces(self, atoms: Atoms, forces: np.ndarray) -> np.ndarray:
        if self.max_force_norm is None:
            return forces
        tags = atoms.get_tags()
        limited = np.array(forces, dtype=float, copy=True)
        active = np.ones(len(atoms), dtype=bool) if self.work_on_relax_atoms_too else tags == 3
        norms = np.linalg.norm(limited, axis=1)
        active &= norms > _EPS
        if np.any(active):
            scales = self.max_force_norm * np.tanh(
                norms[active] / self.max_force_norm
            ) / norms[active]
            limited[active] *= scales[:, None]
        return limited

    def check_state(self, atoms, tol=1e-15):
        changes = super().check_state(atoms, tol)
        if self.atoms is not None:
            if atom_labels(self.atoms) != atom_labels(atoms):
                changes.append("atom_labels")
            if not self.work_on_relax_atoms_too and not np.array_equal(
                self.atoms.get_tags(), atoms.get_tags(),
            ):
                changes.append("tags")
        return changes

    def calculate(self, atoms=None, properties=("energy", "forces"), system_changes=all_changes):
        Calculator.calculate(self, atoms, properties, system_changes)
        atoms = self.atoms
        energy, forces = self._boundary_energy_forces(atoms)
        min_bondinfo = self._min_bondinfo_for_atoms(atoms)
        pairs = self._neighbor_pairs(atoms, min_bondinfo)
        if pairs:
            torch, device = self._should_use_torch()
            if torch is None:
                pair_energy, pair_forces = self._pair_energy_forces_numpy(atoms, pairs)
            else:
                with torch.no_grad():
                    pair_energy, pair_forces = self._pair_energy_forces_torch(atoms, pairs, torch, device)
            energy += pair_energy
            forces += pair_forces
        else:
            self._should_use_torch()
        forces = self._limit_forces(atoms, forces)
        self.results = {"energy": float(energy), "forces": forces}


RepulsionCalculator = VAseRepulsionCalculator
DefaultRepulsionCalculator = VAseRepulsionCalculator
Conditioner = VAseRepulsionCalculator


def ensure_default_calculator(atoms: Atoms) -> Atoms:
    if atoms.calc is None:
        atoms.calc = VAseRepulsionCalculator()
    return atoms


def prepare_relaxation_calculator(atoms: Atoms) -> str | None:
    """Only an optimization copy may replace immutable imported results."""
    if isinstance(atoms.calc, SinglePointCalculator):
        atoms.calc = VAseRepulsionCalculator()
        return ("Stored results cannot be recomputed. Using built-in repulsion "
                "for overlap removal only, not physical equilibrium.")
    ensure_default_calculator(atoms)
    return None


def repulsion_metadata(calc) -> dict[str, Any]:
    if isinstance(calc, VAseRepulsionCalculator):
        return calc.status()
    return {
        "is_default_repulsion": False,
        "cpu_thread_options": cpu_thread_options(),
        "torch_available": torch_available(),
        "cuda_available": cuda_available(),
    }
