"""Volumetric data readers and isosurface generation for v_ase.

The module keeps scalar grids separate from ``ase.Atoms``.  This avoids
copying large arrays during ordinary atom edits, trajectory updates, and undo
history operations while retaining an ASE structure for scientific work.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import struct
import threading
from typing import Any, Iterable, Sequence
import uuid

import numpy as np
from ase import Atoms
from ase.io.cube import read_cube
from ase.io import vasp as ase_vasp
from ase.io.xsf import iread_xsf

from .io import validate_geometry


VOLUMETRIC_FORMAT_ALIASES = {
    "chg": "vasp-density",
    "vasp-chg": "vasp-density",
    "chgcar": "vasp-density",
    "parchg": "vasp-partial-density",
    "locpot": "vasp-potential",
    "elfcar": "vasp-elf",
    "vasp-density": "vasp-density",
    "vasp-potential": "vasp-potential",
    "vasp-partial-density": "vasp-partial-density",
    "vasp-elf": "vasp-elf",
    "cube": "cube",
    "cub": "cube",
    "gaussian-cube": "cube",
    "xsf": "xsf",
    "qe-cube": "cube",
    "qe-xsf": "xsf",
}

DEFAULT_MAX_GRID_POINTS = 128 * 1024 * 1024
MAX_ISOSURFACE_TRIANGLES = 2_000_000
MAX_VOLUMETRIC_SMEARING_SIGMA = 8.0
MAX_ISOSURFACE_SMOOTHING_ITERATIONS = 30
MAX_ISOSURFACE_CACHE_BYTES = 64 * 1024 * 1024
MAX_ISOSURFACE_CACHE_ITEMS = 4
ISOSURFACE_BINARY_MAGIC = b"VASEISO1"
VOLUMETRIC_HISTOGRAM_BINS = 256
MAX_VOLUMETRIC_PLANE_RESOLUTION = 1024
MAX_EXPORT_PLANE_RESOLUTION = 2048
PLANE_SAMPLE_BATCH_PIXELS = 196_608
MAX_VOLUMETRIC_PLANE_CACHE_BYTES = 48 * 1024 * 1024
MAX_VOLUMETRIC_PLANE_CACHE_ITEMS = 12
VOLUMETRIC_PLANE_BINARY_MAGIC = b"VASEPLN1"
# Cube and XSF writers commonly round cell vectors to six decimal places.
# This accepts that serialization noise without treating distinct cells as equal.
GRID_GEOMETRY_RTOL = 1e-6
GRID_GEOMETRY_ATOL = 1e-6
VOLUMETRIC_PRECISION_DTYPES = {
    "float32": np.dtype(np.float32),
    "float64": np.dtype(np.float64),
}
VOLUMETRIC_PRECISION_ALIASES = {
    "fp32": "float32",
    "float32": "float32",
    "single": "float32",
    "fp64": "float64",
    "float64": "float64",
    "double": "float64",
}


def normalize_volumetric_precision(value: Any = "float32") -> str:
    """Return the portable scalar-grid precision name."""

    key = str(value or "float32").strip().lower()
    try:
        return VOLUMETRIC_PRECISION_ALIASES[key]
    except KeyError as exc:
        raise ValueError(
            "Volumetric precision must be FP32 or FP64."
        ) from exc


def _max_grid_points() -> int:
    raw = os.environ.get(
        "V_ASE_MAX_VOLUMETRIC_POINTS",
        os.environ.get("V_ASE_MAX_VOLUME_POINTS", ""),
    )
    if not raw:
        return DEFAULT_MAX_GRID_POINTS
    try:
        return max(1_000_000, int(raw))
    except ValueError:
        return DEFAULT_MAX_GRID_POINTS


def _volumetric_pbc_from_format(fmt: str | None) -> tuple[bool, bool, bool] | None:
    reader, separator, axes = str(fmt or "").strip().lower().partition(":")
    if (separator and VOLUMETRIC_FORMAT_ALIASES.get(reader) in {"cube", "xsf"}
            and len(axes) == 3 and set(axes) <= {"p", "f"}):
        return (axes[0] == "p", axes[1] == "p", axes[2] == "p")
    return None


def resolve_volumetric_format(
    path: str | Path,
    fmt: str | None = None,
) -> str | None:
    """Return a canonical volumetric format or ``None`` for structure files."""

    if fmt:
        key = fmt.strip().lower()
        if _volumetric_pbc_from_format(key) is not None:
            key = key.partition(":")[0]
        canonical = VOLUMETRIC_FORMAT_ALIASES.get(key)
        if canonical:
            return canonical

    source = Path(path)
    basename = source.name.lower()
    def matches_vasp_stem(stem: str) -> bool:
        return basename == stem or basename.startswith((f"{stem}.", f"{stem}_", f"{stem}-"))

    if matches_vasp_stem("chgcar"):
        return "vasp-density"
    if matches_vasp_stem("chg"):
        return "vasp-density"
    if matches_vasp_stem("locpot"):
        return "vasp-potential"
    if matches_vasp_stem("parchg"):
        return "vasp-partial-density"
    if matches_vasp_stem("elfcar"):
        return "vasp-elf"
    if source.suffix.lower() in {".cube", ".cub"}:
        return "cube"
    if source.suffix.lower() == ".xsf":
        return "xsf"
    return None


def is_volumetric_file(path: str | Path, fmt: str | None = None) -> bool:
    return resolve_volumetric_format(path, fmt) is not None


def _finite_array(
    values: Any,
    *,
    name: str,
    precision: str,
) -> np.ndarray:
    source = np.asarray(values)
    if source.ndim != 3 or min(source.shape) < 2:
        raise ValueError(f"{name} must be a three-dimensional grid with at least two points per axis.")
    if source.size > _max_grid_points():
        raise ValueError(
            f"{name} contains {source.size:,} grid points, exceeding the configured "
            f"limit of {_max_grid_points():,}. Set V_ASE_MAX_VOLUMETRIC_POINTS only "
            "after confirming sufficient memory."
        )
    normalized_precision = normalize_volumetric_precision(precision)
    array = np.asarray(
        source,
        dtype=VOLUMETRIC_PRECISION_DTYPES[normalized_precision],
    )
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains NaN or infinite scalar values.")
    return array


def _cell_array(cell: Any) -> np.ndarray:
    array = np.asarray(cell, dtype=float)
    if array.shape != (3, 3) or not np.all(np.isfinite(array)):
        raise ValueError("Volumetric cell must be a finite 3 x 3 matrix.")
    if abs(float(np.linalg.det(array))) <= 1e-12:
        raise ValueError("Volumetric cell must have non-zero volume.")
    return array


def _scalar_histogram(
    values: np.ndarray,
    minimum: float,
    maximum: float,
    *,
    bins: int = VOLUMETRIC_HISTOGRAM_BINS,
    absolute: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute a bounded-memory histogram without flattening a large grid."""

    count = max(16, min(2048, int(bins)))
    if maximum <= minimum:
        width = max(1.0, abs(minimum)) * 1e-6
        edges = np.linspace(minimum - width, maximum + width, count + 1)
        histogram = np.zeros(count, dtype=np.uint64)
        histogram[count // 2] = int(values.size)
        return histogram, edges

    histogram = np.zeros(count, dtype=np.uint64)
    edges = np.linspace(minimum, maximum, count + 1, dtype=np.float64)
    # A z-slab keeps peak memory independent of the total number of voxels.
    slab_depth = max(1, min(values.shape[0], 16))
    for start in range(0, values.shape[0], slab_depth):
        stop = min(values.shape[0], start + slab_depth)
        samples = values[start:stop]
        if absolute:
            samples = np.abs(samples)
        slab_histogram, _ = np.histogram(samples, bins=edges)
        histogram += slab_histogram.astype(np.uint64, copy=False)
    return histogram, edges


@dataclass
class VolumetricData:
    """One scalar field sampled over a parallelepiped grid."""

    name: str
    values: np.ndarray
    cell: np.ndarray
    origin: np.ndarray = field(default_factory=lambda: np.zeros(3))
    pbc: np.ndarray = field(default_factory=lambda: np.ones(3, dtype=bool))
    quantity: str = "scalar_field"
    units: str = "file_native"
    source_format: str = "unknown"
    component: str = "total"
    endpoint_inclusive: bool = False
    atoms: Atoms | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    dataset_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    precision: str = "float32"
    _smearing_cache_sigma: float | None = field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )
    _smearing_cache_values: np.ndarray | None = field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )
    _smearing_cache_lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
        compare=False,
    )
    _minimum: float = field(default=0.0, init=False, repr=False, compare=False)
    _maximum: float = field(default=0.0, init=False, repr=False, compare=False)
    _mean: float = field(default=0.0, init=False, repr=False, compare=False)
    _integral: float = field(default=0.0, init=False, repr=False, compare=False)
    _histogram_counts: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=np.uint64),
        init=False,
        repr=False,
        compare=False,
    )
    _histogram_edges: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=np.float64),
        init=False,
        repr=False,
        compare=False,
    )
    _absolute_histogram_counts: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=np.uint64),
        init=False,
        repr=False,
        compare=False,
    )
    _absolute_histogram_edges: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=np.float64),
        init=False,
        repr=False,
        compare=False,
    )
    _isosurface_cache: OrderedDict[tuple[Any, ...], "IsosurfaceMesh"] = field(
        default_factory=OrderedDict,
        init=False,
        repr=False,
        compare=False,
    )
    _isosurface_cache_bytes: int = field(default=0, init=False, repr=False, compare=False)
    _isosurface_cache_lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
        compare=False,
    )
    _plane_cache: OrderedDict[tuple[Any, ...], "VolumetricPlaneSlice"] = field(
        default_factory=OrderedDict,
        init=False,
        repr=False,
        compare=False,
    )
    _plane_cache_bytes: int = field(default=0, init=False, repr=False, compare=False)
    _plane_cache_lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
        compare=False,
    )
    _cell_inverse: np.ndarray = field(
        default_factory=lambda: np.eye(3, dtype=float),
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        self.name = str(self.name or "Volumetric data").strip() or "Volumetric data"
        self.precision = normalize_volumetric_precision(self.precision)
        self.values = _finite_array(
            self.values,
            name=self.name,
            precision=self.precision,
        )
        self.cell = _cell_array(self.cell)
        self._cell_inverse = np.linalg.inv(self.cell)
        self.origin = np.asarray(self.origin, dtype=float)
        if self.origin.shape != (3,) or not np.all(np.isfinite(self.origin)):
            raise ValueError("Volumetric origin must contain three finite values.")
        self.pbc = np.asarray(self.pbc, dtype=bool)
        if self.pbc.ndim == 0:
            self.pbc = np.repeat(self.pbc, 3)
        if self.pbc.shape != (3,):
            raise ValueError("Volumetric PBC must contain three values.")
        self.quantity = str(self.quantity or "scalar_field")
        self.units = str(self.units or "file_native")
        self.source_format = str(self.source_format or "unknown")
        self.component = str(self.component or "total")
        self.dataset_id = str(self.dataset_id or uuid.uuid4())
        self.metadata = dict(self.metadata or {})
        if self.atoms is not None and not isinstance(self.atoms, Atoms):
            raise TypeError("Volumetric atoms must be an ase.Atoms object or None.")
        if self.atoms is not None:
            validate_geometry(self.atoms, _volumetric_frame_number(self.metadata.get("trajectory_frame")) or 0)
        self._minimum = float(np.min(self.values))
        self._maximum = float(np.max(self.values))
        self._mean = float(np.mean(self.values, dtype=np.float64))
        self._histogram_counts, self._histogram_edges = _scalar_histogram(
            self.values,
            self._minimum,
            self._maximum,
        )
        absolute_maximum = max(abs(self._minimum), abs(self._maximum))
        self._absolute_histogram_counts, self._absolute_histogram_edges = _scalar_histogram(
            self.values,
            0.0,
            absolute_maximum,
            absolute=True,
        )
        # Integrate in fractional coordinates, reducing one axis at a time.
        # A periodic closing plane is redundant; a finite endpoint is real
        # data and needs trapezoidal half weights at BOTH boundaries.
        integral_values = self.values
        for axis in (2, 1, 0):
            size = integral_values.shape[axis]
            if self.endpoint_inclusive:
                if self.pbc[axis]:
                    slices = [slice(None)] * integral_values.ndim
                    slices[axis] = slice(None, -1)
                    integral_values = np.mean(integral_values[tuple(slices)], axis=axis, dtype=np.float64)
                else:
                    summed = np.sum(integral_values, axis=axis, dtype=np.float64)
                    ends = (np.take(integral_values, 0, axis=axis).astype(np.float64)
                            + np.take(integral_values, -1, axis=axis)) * 0.5
                    integral_values = (summed - ends) / (size - 1)
            else:
                integral_values = np.mean(integral_values, axis=axis, dtype=np.float64)
        self._integral = float(integral_values * abs(np.linalg.det(self.cell)))

    @property
    def minimum(self) -> float:
        return self._minimum

    @property
    def maximum(self) -> float:
        return self._maximum

    @property
    def mean(self) -> float:
        return self._mean

    @property
    def integral(self) -> float:
        return self._integral

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.dataset_id,
            "name": self.name,
            "shape": [int(value) for value in self.values.shape],
            "cell": self.cell.tolist(),
            "origin": self.origin.tolist(),
            "pbc": self.pbc.tolist(),
            "quantity": self.quantity,
            "units": self.units,
            "source_format": self.source_format,
            "component": self.component,
            "combination_requires_confirmation": self.units.casefold() in UNVERIFIED_FIELD_UNITS or (
                self.quantity == "magnetization_density" and self.metadata.get("spin_basis") is None
            ),
            "endpoint_inclusive": bool(self.endpoint_inclusive),
            "precision": self.precision,
            "memory_bytes": int(self.values.nbytes),
            "minimum": self.minimum,
            "maximum": self.maximum,
            "mean": self.mean,
            "integral": self.integral,
            "histogram": {
                "counts": [int(value) for value in self._histogram_counts],
                "edges": [float(value) for value in self._histogram_edges],
                "sample_count": int(self.values.size),
                "maximum_count": int(np.max(self._histogram_counts, initial=0)),
            },
            "absolute_histogram": {
                "counts": [int(value) for value in self._absolute_histogram_counts],
                "edges": [float(value) for value in self._absolute_histogram_edges],
                "sample_count": int(self.values.size),
                "maximum_count": int(
                    np.max(self._absolute_histogram_counts, initial=0)
                ),
            },
            "metadata": json.loads(json.dumps(self.metadata, allow_nan=False, default=str)),
        }

    def detached_copy(self) -> "VolumetricData":
        return VolumetricData(
            name=self.name,
            values=self.values.copy(),
            cell=self.cell.copy(),
            origin=self.origin.copy(),
            pbc=self.pbc.copy(),
            quantity=self.quantity,
            units=self.units,
            source_format=self.source_format,
            component=self.component,
            endpoint_inclusive=self.endpoint_inclusive,
            precision=self.precision,
            atoms=self.atoms.copy() if self.atoms is not None else None,
            metadata=dict(self.metadata),
            dataset_id=self.dataset_id,
        )

    def replicated(self, repetitions: Sequence[int]) -> "VolumetricData":
        """Return an exact periodic repetition of this scalar field.

        Endpoint-exclusive grids tile directly. Endpoint-inclusive grids keep
        one closing plane after tiling the non-duplicated samples, preserving
        the source convention without introducing seams or double-counting.
        """

        if len(repetitions) != 3:
            raise ValueError("Volumetric repetitions must contain three integers.")
        try:
            requested_reps = np.asarray(repetitions, dtype=float)
        except (TypeError, ValueError) as exc:
            raise ValueError("Volumetric repetitions must be integers.") from exc
        if (
            requested_reps.shape != (3,)
            or not np.all(np.isfinite(requested_reps))
            or not np.all(requested_reps == np.floor(requested_reps))
        ):
            raise ValueError("Volumetric repetitions must be three finite integers.")
        reps = requested_reps.astype(int)
        if np.any(reps < 1):
            raise ValueError("Volumetric repetitions must be positive.")
        for axis, repetition in enumerate(reps):
            if repetition > 1 and not bool(self.pbc[axis]):
                raise ValueError(
                    f"Volumetric axis {axis + 1} cannot repeat because PBC is false."
                )

        source_shape = np.asarray(self.values.shape, dtype=np.int64)
        if self.endpoint_inclusive:
            output_shape = (source_shape - 1) * reps + 1
        else:
            output_shape = source_shape * reps
        output_points = int(np.prod(output_shape, dtype=np.int64))
        if output_points > _max_grid_points():
            raise ValueError(
                f"Repeated volumetric data would contain {output_points:,} grid "
                f"points, exceeding the configured limit of {_max_grid_points():,}."
            )

        values = self.values
        if self.endpoint_inclusive:
            for axis, repetition in enumerate(reps):
                if repetition == 1:
                    continue
                core = np.take(values, range(values.shape[axis] - 1), axis=axis)
                tile_reps = [1, 1, 1]
                tile_reps[axis] = int(repetition)
                values = np.tile(core, tile_reps)
                values = np.concatenate(
                    (values, np.take(values, [0], axis=axis)),
                    axis=axis,
                )
        else:
            values = np.tile(values, tuple(int(value) for value in reps))

        repeated_atoms = None
        if self.atoms is not None:
            repeated_atoms = self.atoms.repeat(tuple(int(value) for value in reps))
        metadata = dict(self.metadata)
        metadata["supercell_repetitions"] = [
            int(value) for value in reps
        ]
        return VolumetricData(
            name=self.name,
            values=values,
            cell=np.diag(reps) @ self.cell,
            origin=self.origin.copy(),
            pbc=self.pbc.copy(),
            quantity=self.quantity,
            units=self.units,
            source_format=self.source_format,
            component=self.component,
            endpoint_inclusive=self.endpoint_inclusive,
            precision=self.precision,
            atoms=repeated_atoms,
            metadata=metadata,
            dataset_id=self.dataset_id,
        )


@dataclass(frozen=True)
class IsosurfaceMesh:
    dataset_id: str
    name: str
    level: float
    vertices: np.ndarray
    faces: np.ndarray
    cell: np.ndarray
    origin: np.ndarray
    metadata: dict[str, Any]

    def binary(self) -> bytes:
        vertices = np.ascontiguousarray(self.vertices, dtype="<f4")
        faces = np.ascontiguousarray(self.faces, dtype="<u4")
        header = json.dumps(
            {
                "schema": "v_ase.isosurface.v1",
                "dataset_id": self.dataset_id,
                "name": self.name,
                "level": float(self.level),
                "vertex_count": int(len(vertices)),
                "face_count": int(len(faces)),
                "cell": np.asarray(self.cell, dtype=float).tolist(),
                "origin": np.asarray(self.origin, dtype=float).tolist(),
                "metadata": self.metadata,
            },
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        # Keep both typed-array sections 4-byte aligned so browsers can view
        # the response buffer directly instead of copying every mesh twice.
        header += b" " * ((-len(header)) % 4)
        return b"".join(
            (
                ISOSURFACE_BINARY_MAGIC,
                struct.pack("<I", len(header)),
                header,
                memoryview(vertices),
                memoryview(faces),
            )
        )


@dataclass(frozen=True)
class VolumetricPlaneSlice:
    """A scalar-field slice clipped to a crystallographic cell box."""

    dataset_id: str
    hkl: np.ndarray
    offset_angstrom: float
    repetitions: np.ndarray
    polygon_vertices: np.ndarray
    polygon_uv: np.ndarray
    normal: np.ndarray
    centroid: np.ndarray
    width: int
    height: int
    values: np.ndarray
    minimum: float
    maximum: float
    offset_minimum: float
    offset_maximum: float
    metadata: dict[str, Any]

    def binary(self) -> bytes:
        value_dtype = np.dtype("<f8" if self.values.dtype.itemsize == 8 else "<f4")
        values = np.ascontiguousarray(self.values, dtype=value_dtype)
        header = json.dumps(
            {
                "schema": "v_ase.volumetric_plane.v1",
                "dataset_id": self.dataset_id,
                "hkl": np.asarray(self.hkl, dtype=float).tolist(),
                "offset_angstrom": float(self.offset_angstrom),
                "offset_minimum": float(self.offset_minimum),
                "offset_maximum": float(self.offset_maximum),
                "repetitions": np.asarray(self.repetitions, dtype=int).tolist(),
                "polygon_vertices": np.asarray(
                    self.polygon_vertices,
                    dtype=float,
                ).tolist(),
                "polygon_uv": np.asarray(self.polygon_uv, dtype=float).tolist(),
                "normal": np.asarray(self.normal, dtype=float).tolist(),
                "centroid": np.asarray(self.centroid, dtype=float).tolist(),
                "value_dtype": value_dtype.name,
                "width": int(self.width),
                "height": int(self.height),
                "minimum": float(self.minimum),
                "maximum": float(self.maximum),
                "metadata": self.metadata,
            },
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        header += b" " * ((-12 - len(header)) % value_dtype.itemsize)
        return b"".join(
            (
                VOLUMETRIC_PLANE_BINARY_MAGIC,
                struct.pack("<I", len(header)),
                header,
                memoryview(values),
            )
        )


def _validated_plane_repetitions(value: Sequence[int] | None) -> np.ndarray:
    if value is None:
        return np.ones(3, dtype=int)
    try:
        numeric = np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("Plane repetitions must contain three integers.") from exc
    if (
        numeric.shape != (3,)
        or not np.all(np.isfinite(numeric))
        or not np.all(numeric == np.floor(numeric))
        or np.any(numeric < 1)
        or np.any(numeric > 128)
    ):
        raise ValueError("Plane repetitions must be three integers from 1 to 128.")
    return numeric.astype(int)


def _plane_geometry(
    dataset: VolumetricData,
    hkl: Sequence[float],
    offset_angstrom: float,
    repetitions: Sequence[int] | None,
) -> dict[str, np.ndarray | float]:
    """Intersect one reciprocal-space plane with a repeated cell box."""

    indices = np.asarray(hkl, dtype=float)
    if indices.shape != (3,) or not np.all(np.isfinite(indices)):
        raise ValueError("Plane (h k l) must contain three finite values.")
    if float(np.linalg.norm(indices)) <= 1e-12:
        raise ValueError("Plane (h k l) cannot be (0 0 0).")
    offset = float(offset_angstrom)
    if not np.isfinite(offset):
        raise ValueError("Plane offset must be finite.")
    reps = _validated_plane_repetitions(repetitions)
    if np.any((reps > 1) & ~dataset.pbc):
        raise ValueError("A plane can repeat only along periodic volumetric axes.")

    reciprocal_normal = dataset._cell_inverse @ indices
    reciprocal_length = float(np.linalg.norm(reciprocal_normal))
    if reciprocal_length <= 1e-12:
        raise ValueError("Plane (h k l) does not define a finite cell normal.")
    normal = reciprocal_normal / reciprocal_length

    corners_fractional = np.asarray(
        [
            [0, 0, 0],
            [reps[0], 0, 0],
            [0, reps[1], 0],
            [reps[0], reps[1], 0],
            [0, 0, reps[2]],
            [reps[0], 0, reps[2]],
            [0, reps[1], reps[2]],
            [reps[0], reps[1], reps[2]],
        ],
        dtype=float,
    )
    # Match the viewport image indices. Even counts have one extra
    # positive image. Keep the plane offset relative to the original grid.
    corners_fractional -= (reps - 1) // 2
    corners = dataset.origin + corners_fractional @ dataset.cell
    projections = (corners - dataset.origin) @ normal
    offset_minimum = float(np.min(projections))
    offset_maximum = float(np.max(projections))
    tolerance = max(1e-8, (offset_maximum - offset_minimum) * 1e-9)
    if offset < offset_minimum - tolerance or offset > offset_maximum + tolerance:
        raise ValueError(
            "Plane offset must lie between "
            f"{offset_minimum:.8g} and {offset_maximum:.8g} angstrom for the "
            "current cell box."
        )
    offset = min(offset_maximum, max(offset_minimum, offset))

    edge_indices = (
        (0, 1), (0, 2), (0, 4),
        (1, 3), (1, 5),
        (2, 3), (2, 6),
        (3, 7),
        (4, 5), (4, 6),
        (5, 7), (6, 7),
    )
    signed = projections - offset
    intersections: list[np.ndarray] = []
    for first, second in edge_indices:
        first_distance = float(signed[first])
        second_distance = float(signed[second])
        if abs(first_distance) <= tolerance:
            intersections.append(corners[first])
        if abs(second_distance) <= tolerance:
            intersections.append(corners[second])
        if first_distance * second_distance < -(tolerance * tolerance):
            ratio = first_distance / (first_distance - second_distance)
            intersections.append(corners[first] + ratio * (corners[second] - corners[first]))

    unique: list[np.ndarray] = []
    cartesian_tolerance = max(1e-7, float(np.max(np.linalg.norm(dataset.cell, axis=1))) * 1e-8)
    for point in intersections:
        if not any(float(np.linalg.norm(point - existing)) <= cartesian_tolerance for existing in unique):
            unique.append(np.asarray(point, dtype=float))
    if len(unique) < 3:
        raise ValueError("The requested plane touches the cell box without a finite visible area.")

    polygon = np.asarray(unique, dtype=float)
    centroid = np.mean(polygon, axis=0)
    # Keep the vertical coordinate aligned as closely as possible with +Z,
    # except for near-horizontal sections where +Y is the stable reference.
    vertical = np.array([0.0, 0.0, 1.0] if abs(normal[2]) < 0.95 else [0.0, 1.0, 0.0])
    basis_u = np.cross(vertical, normal)
    basis_u /= np.linalg.norm(basis_u)
    basis_v = np.cross(normal, basis_u)
    basis_v /= np.linalg.norm(basis_v)
    centered = polygon - centroid
    angles = np.arctan2(centered @ basis_v, centered @ basis_u)
    polygon = polygon[np.argsort(angles)]
    centered = polygon - centroid
    coordinates_u = centered @ basis_u
    coordinates_v = centered @ basis_v
    minimum_u, maximum_u = float(np.min(coordinates_u)), float(np.max(coordinates_u))
    minimum_v, maximum_v = float(np.min(coordinates_v)), float(np.max(coordinates_v))
    span_u = maximum_u - minimum_u
    span_v = maximum_v - minimum_v
    if span_u <= cartesian_tolerance or span_v <= cartesian_tolerance:
        raise ValueError("The requested plane has a numerically degenerate cell intersection.")
    polygon_uv = np.column_stack(
        (
            (coordinates_u - minimum_u) / span_u,
            (coordinates_v - minimum_v) / span_v,
        )
    )
    return {
        "hkl": indices,
        "offset": offset,
        "repetitions": reps,
        "normal": normal,
        "centroid": centroid,
        "polygon": polygon,
        "polygon_uv": polygon_uv,
        "basis_u": basis_u,
        "basis_v": basis_v,
        "minimum_u": minimum_u,
        "maximum_u": maximum_u,
        "minimum_v": minimum_v,
        "maximum_v": maximum_v,
        "offset_minimum": offset_minimum,
        "offset_maximum": offset_maximum,
    }


def _periodic_plane_window(
    geometry: dict[str, Any], dataset: VolumetricData, window_scale: float,
    window_bounds: Sequence[float] | None,
) -> None:
    """Expand the section rectangle; clip only at nonperiodic boundaries."""
    basis_u, basis_v = geometry["basis_u"], geometry["basis_v"]
    if window_bounds is None:
        for axis in ("u", "v"):
            low, high = f"minimum_{axis}", f"maximum_{axis}"
            trim = (geometry[high] - geometry[low]) * (window_scale - 1.0) / 2.0
            geometry[low] -= trim
            geometry[high] += trim
    else:
        bounds = np.asarray(window_bounds, dtype=float)
        cell_size = float(np.sum(np.linalg.norm(dataset.cell, axis=1)))
        if bounds.shape != (4,) or not np.all(np.isfinite(bounds)):
            raise ValueError("The periodic window needs four finite bounds in Angstrom.")
        spans = bounds[1::2] - bounds[::2]
        if np.any(spans <= 1e-9) or np.any(spans > 64 * cell_size) or np.any(np.abs(bounds) > 1e5 * cell_size):
            raise ValueError("Choose an ordered periodic window within the supported range.")
        displacement = geometry["centroid"] - dataset.origin
        relative = bounds - np.repeat([displacement @ basis_u, displacement @ basis_v], 2)
        keys = ("minimum_u", "maximum_u", "minimum_v", "maximum_v")
        geometry.update(zip(keys, relative, strict=True))
    u0, u1 = geometry["minimum_u"], geometry["maximum_u"]
    v0, v1 = geometry["minimum_v"], geometry["maximum_v"]
    polygon = np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.]])
    corner = geometry["centroid"] + u0 * basis_u + v0 * basis_v
    origin = (corner - dataset.origin) @ dataset._cell_inverse
    span_u = ((u1 - u0) * basis_u) @ dataset._cell_inverse
    span_v = ((v1 - v0) * basis_v) @ dataset._cell_inverse
    for axis in np.flatnonzero(~dataset.pbc):
        # Sutherland–Hodgman clipping in the plane basis. Only finite
        # lattice directions constrain the window, including skew cells.
        direction = np.array([span_u[axis], span_v[axis]])
        for side, boundary in ((1, 0.0), (-1, 1.0)):
            distances = side * (polygon @ direction + origin[axis] - boundary)
            distances[np.abs(distances) < 1e-12] = 0.0
            clipped = []
            for index, point in enumerate(polygon):
                previous = index - 1
                start, end = distances[previous], distances[index]
                if (start < 0 < end) or (end < 0 < start):
                    fraction = start / (start - end)
                    clipped.append(polygon[previous] + fraction * (point - polygon[previous]))
                if end >= 0:
                    clipped.append(point)
            polygon = np.asarray(clipped)
            if len(polygon) < 3:
                raise ValueError("The expanded section has no finite area inside the nonperiodic axes.")
    geometry["polygon_uv"] = polygon
    geometry["polygon"] = (
        corner + polygon[:, :1] * (u1 - u0) * basis_u
        + polygon[:, 1:] * (v1 - v0) * basis_v
    )


def generate_volumetric_plane(
    dataset: VolumetricData,
    hkl: Sequence[float],
    offset_angstrom: float,
    *,
    repetitions: Sequence[int] | None = None,
    resolution: int = 256,
    extent: str = "viewport",
    window_scale: float = 1.0,
    window_bounds: Sequence[float] | None = None,
    smearing_sigma: float = 0.0,
    for_export: bool = False,
) -> VolumetricPlaneSlice:
    """Sample the viewport cell section or a bounded window of a periodic plane."""

    try:
        numeric_resolution = int(resolution)
    except (TypeError, ValueError) as exc:
        raise ValueError("Plane resolution must be an integer.") from exc
    limit = MAX_EXPORT_PLANE_RESOLUTION if for_export else MAX_VOLUMETRIC_PLANE_RESOLUTION
    if not 16 <= numeric_resolution <= limit:
        raise ValueError(f"Plane resolution must be between 16 and {limit}.")
    smear_sigma = _validated_smearing_sigma(smearing_sigma)
    geometry = _plane_geometry(dataset, hkl, offset_angstrom, repetitions)
    if extent == "periodic":
        scale = float(window_scale)
        if not np.isfinite(scale) or not 1.0 <= scale <= 8.0:
            raise ValueError("Periodic section width must be between 1 and 8 times the displayed extent.")
        if not np.any(dataset.pbc):
            raise ValueError("Periodic extension requires at least one periodic grid axis.")
        _periodic_plane_window(geometry, dataset, scale, window_bounds)
    elif extent == "viewport":
        if window_bounds is not None:
            raise ValueError("Custom window bounds apply to periodic sections only.")
        scale = 1.0
    else:
        raise ValueError("Section extent must be viewport or periodic.")
    span_u = float(geometry["maximum_u"]) - float(geometry["minimum_u"])
    span_v = float(geometry["maximum_v"]) - float(geometry["minimum_v"])
    longest = max(span_u, span_v)
    width = max(2, int(round(numeric_resolution * span_u / longest)))
    height = max(2, int(round(numeric_resolution * span_v / longest)))
    cache_key = (
        tuple(np.round(np.asarray(geometry["hkl"], dtype=float), 10)),
        round(float(geometry["offset"]), 10),
        tuple(int(value) for value in np.asarray(geometry["repetitions"])),
        extent,
        scale,
        tuple(float(geometry[key]) for key in ("minimum_u", "maximum_u", "minimum_v", "maximum_v")),
        width,
        height,
        numeric_resolution,
        smear_sigma,
    )
    with dataset._plane_cache_lock:
        cached = dataset._plane_cache.get(cache_key)
        if cached is not None:
            dataset._plane_cache.move_to_end(cache_key)
            return cached

    samples_u = np.linspace(
        float(geometry["minimum_u"]),
        float(geometry["maximum_u"]),
        width,
        dtype=np.float64,
    )
    samples_v = np.linspace(
        float(geometry["minimum_v"]),
        float(geometry["maximum_v"]),
        height,
        dtype=np.float64,
    )
    inverse_cell = dataset._cell_inverse
    fractional_origin = (
        np.asarray(geometry["centroid"], dtype=np.float64) - dataset.origin
    ) @ inverse_cell
    fractional_u = np.asarray(geometry["basis_u"], dtype=np.float64) @ inverse_cell
    fractional_v = np.asarray(geometry["basis_v"], dtype=np.float64) @ inverse_cell
    shape = np.asarray(dataset.values.shape, dtype=float)
    try:
        from scipy.ndimage import map_coordinates
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Volumetric plane sampling requires SciPy. Install or repair v_ase "
            "with `python -m pip install -U v_ase-gui`."
        ) from exc
    values = _smear_scalar_grid(dataset, smear_sigma) if smear_sigma else dataset.values

    def to_grid(component: np.ndarray, axis: int) -> None:
        """Convert our private coordinate buffer in place, one axis at a time."""
        if dataset.pbc[axis]:
            np.remainder(component, 1.0, out=component)
        else:
            np.clip(component, 0.0, 1.0, out=component)
        if dataset.endpoint_inclusive:
            component *= max(1.0, shape[axis] - 1.0)
        else:
            component *= shape[axis]
            if not dataset.pbc[axis]:
                np.minimum(component, shape[axis] - 1.0, out=component)

    # Reuse one coordinate strip. Preserve the order of the floating point
    # operations used for vertex and raster samples.
    sampled = np.empty((height, width), dtype=values.dtype)
    batch_rows = min(height, max(1, PLANE_SAMPLE_BATCH_PIXELS // width))
    buffer = np.empty((3, batch_rows, width), dtype=np.float64)
    along_u = fractional_origin[:, None] + fractional_u[:, None] * samples_u
    for first in range(0, height, batch_rows):
        last = min(height, first + batch_rows)
        coordinates = buffer[:, :last - first]
        for axis in range(3):
            np.add(along_u[axis], samples_v[first:last, None] * fractional_v[axis],
                   out=coordinates[axis])
            to_grid(coordinates[axis], axis)
        # Only exclusive periodic axes need interpolation across the closing interval.
        map_coordinates(values, coordinates, output=sampled[first:last],
                        order=1, mode="grid-wrap", prefilter=False)

    del coordinates, buffer
    polygon_uv = np.asarray(geometry["polygon_uv"], dtype=np.float64)
    normalized_u = np.linspace(0.0, 1.0, width, dtype=np.float64)[None, :]
    normalized_v = np.linspace(0.0, 1.0, height, dtype=np.float64)[:, None]
    signed_area = 0.5 * float(np.sum(
        polygon_uv[:, 0] * np.roll(polygon_uv[:, 1], -1)
        - np.roll(polygon_uv[:, 0], -1) * polygon_uv[:, 1]
    ))
    orientation = 1.0 if signed_area >= 0 else -1.0
    # Each polygon edge restricts a row to an interval. Broadcast one
    # row at a time in bounded strips, including the existing UV tolerance.
    edges = list(zip(polygon_uv, np.roll(polygon_uv, -1, axis=0)))
    low, high = np.inf, -np.inf
    for first in range(0, height, batch_rows):
        last = min(height, first + batch_rows)
        visible = np.ones((last - first, width), dtype=bool)
        for start, end in edges:
            cross = (
                (end[0] - start[0]) * (normalized_v[first:last] - start[1])
                - (end[1] - start[1]) * (normalized_u - start[0])
            )
            visible &= cross >= -1e-7 if orientation > 0 else cross <= 1e-7
        if visible.any():
            strip = sampled[first:last]
            low = min(low, np.min(strip, where=visible, initial=np.inf))
            high = max(high, np.max(strip, where=visible, initial=-np.inf))
    if low > high:
        raise ValueError("The requested plane did not cover any raster samples.")

    vertex_fractional = (
        np.asarray(geometry["polygon"], dtype=float) - dataset.origin
    ) @ inverse_cell
    for axis in range(3):
        to_grid(vertex_fractional[:, axis], axis)
    vertex_values = map_coordinates(
        values,
        vertex_fractional.T,
        order=1,
        mode="grid-wrap",
        prefilter=False,
    )
    visible_minimum = min(float(low), float(np.min(vertex_values)))
    visible_maximum = max(float(high), float(np.max(vertex_values)))
    plane = VolumetricPlaneSlice(
        dataset_id=dataset.dataset_id,
        hkl=np.asarray(geometry["hkl"], dtype=float),
        offset_angstrom=float(geometry["offset"]),
        repetitions=np.asarray(geometry["repetitions"], dtype=int),
        polygon_vertices=np.asarray(geometry["polygon"], dtype=np.float64),
        polygon_uv=np.asarray(geometry["polygon_uv"], dtype=np.float32),
        normal=np.asarray(geometry["normal"], dtype=np.float64),
        centroid=np.asarray(geometry["centroid"], dtype=np.float64),
        width=width,
        height=height,
        values=sampled,
        minimum=visible_minimum,
        maximum=visible_maximum,
        offset_minimum=float(geometry["offset_minimum"]),
        offset_maximum=float(geometry["offset_maximum"]),
        metadata={
            "interpolation": "trilinear",
            "value_precision": dataset.precision,
            "centroid_angstrom": np.asarray(geometry["centroid"], dtype=float).tolist(),
            "basis_u": np.asarray(geometry["basis_u"], dtype=float).tolist(),
            "basis_v": np.asarray(geometry["basis_v"], dtype=float).tolist(),
            "bounds_uv_angstrom": [
                float(geometry[key])
                for key in ("minimum_u", "maximum_u", "minimum_v", "maximum_v")
            ],
            "extent": extent,
            "window_scale": scale,
            "requested_resolution": numeric_resolution,
            "smearing_sigma": smear_sigma,
            "source_shape": [int(value) for value in dataset.values.shape],
            "endpoint_inclusive": bool(dataset.endpoint_inclusive),
        },
    )
    if for_export:
        return plane
    plane_bytes = int(plane.values.nbytes)
    with dataset._plane_cache_lock:
        existing = dataset._plane_cache.get(cache_key)
        if existing is not None:
            dataset._plane_cache.move_to_end(cache_key)
            return existing
        dataset._plane_cache[cache_key] = plane
        dataset._plane_cache.move_to_end(cache_key)
        dataset._plane_cache_bytes += plane_bytes
        while (
            len(dataset._plane_cache) > MAX_VOLUMETRIC_PLANE_CACHE_ITEMS
            or (
                dataset._plane_cache_bytes > MAX_VOLUMETRIC_PLANE_CACHE_BYTES
                and len(dataset._plane_cache) > 1
            )
        ):
            _key, removed = dataset._plane_cache.popitem(last=False)
            dataset._plane_cache_bytes -= int(removed.values.nbytes)
    return plane


def _vasp_quantity(canonical_format: str) -> tuple[str, str, bool]:
    if canonical_format == "vasp-potential":
        return "electrostatic_potential", "eV", True
    if canonical_format == "vasp-partial-density":
        return "partial_charge_density", "1/angstrom^3", False
    if canonical_format == "vasp-elf":
        return "electron_localization", "dimensionless", True
    return "charge_density", "1/angstrom^3", False


def _vasp_grid_dimensions(tokens: Sequence[str]) -> tuple[int, int, int] | None:
    if len(tokens) != 3:
        return None
    try:
        dimensions = tuple(int(token) for token in tokens)
    except ValueError:
        return None
    if any(value < 2 for value in dimensions):
        return None
    return dimensions


def _read_vasp_scalar_block(
    handle,
    dimensions: tuple[int, int, int],
    *,
    divisor: float,
    precision: str,
) -> np.ndarray:
    point_count = int(np.prod(dimensions, dtype=np.int64))
    if point_count > _max_grid_points():
        raise ValueError(
            f"VASP scalar grid contains {point_count:,} points, exceeding the "
            f"configured limit of {_max_grid_points():,}."
        )
    nx, ny, nz = dimensions
    normalized_precision = normalize_volumetric_precision(precision)
    dtype = VOLUMETRIC_PRECISION_DTYPES[normalized_precision]
    flat = np.empty(point_count, dtype=dtype)
    offset = 0
    while offset < point_count:
        line = handle.readline()
        if not line:
            raise ValueError(
                "VASP scalar grid ended before all declared values were read."
            )
        # Count complete fields before conversion. np.fromstring can silently
        # stop at malformed text or interpret whitespace as data on older NumPy.
        fields = line.split()
        if not fields:
            continue
        end = offset + len(fields)
        if end > point_count:
            raise ValueError(
                "VASP scalar grid contains more values than its declared dimensions. "
                f"Expected {point_count:,}, found at least {end:,}."
            )
        try:
            flat[offset:end] = fields
        except ValueError as exc:
            raise ValueError(
                f"Invalid VASP scalar data at values {offset + 1:,}–{end:,}."
            ) from exc
        offset = end
    # VASP writes x as the innermost (fastest) index. The transpose is a
    # zero-copy view over the bounded scalar buffer.
    values = flat.reshape((nz, ny, nx)).transpose(2, 1, 0)
    if divisor != 1.0:
        values /= dtype.type(divisor)
    return values


def _vasp_component_details(
    quantity: str,
    component_index: int,
    component_count: int,
) -> tuple[str, str]:
    if component_count == 2 and quantity in {"electrostatic_potential", "electron_localization"}:
        return quantity, ("spin_up", "spin_down")[component_index]
    if quantity == "electrostatic_potential" and component_count == 4 and component_index:
        return "magnetic_potential", f"B{component_index}"
    if component_index == 0:
        return quantity, "total"
    if "density" in quantity:
        if component_count == 2:
            return "magnetization_density", "spin_difference"
        if component_count == 4:
            axis = "xyz"[component_index - 1]
            return "magnetization_density", f"magnetization_{axis}"
        return "magnetization_density", f"magnetization_{component_index}"
    return f"{quantity}_component", f"component_{component_index + 1}"


def _read_vasp_structure_configuration(handle) -> Atoms:
    """Read a POSCAR-style header without consuming the following grid.

    ASE 3.23 and 3.24 expose this operation through ``read_vasp``.  Newer ASE
    releases split the shared POSCAR/CHGCAR parser into
    ``read_vasp_configuration`` because their public ``read_vasp`` reader also
    checks for optional velocity records.  Resolve the capability at call time
    so importing v_ase never depends on that version-specific helper.
    """

    configuration_reader = getattr(
        ase_vasp,
        "read_vasp_configuration",
        None,
    )
    if configuration_reader is not None:
        return configuration_reader(handle)
    return ase_vasp.read_vasp(handle)


def _next_vasp_content_line(handle):
    while True:
        position = handle.tell()
        line = handle.readline()
        if not line or line.strip():
            return position, line


def _read_vasp_grids(
    path: Path,
    canonical_format: str,
    precision: str,
    source_name: str,
    *,
    reader: str = "",
) -> list[VolumetricData]:
    """Read VASP grids with ASE structure parsing and bounded scalar blocks.

    The scalar loop follows VASP's documented x-fastest ordering and the
    attached ``Chgcar`` design, while ASE remains authoritative for POSCAR
    scaling, species, Selective Dynamics, coordinates, cell, and constraints.
    This avoids the transient float64 copy made by the legacy all-in-memory
    reader for large grids.
    """

    quantity, units, intensive_values = _vasp_quantity(canonical_format)
    datasets: list[VolumetricData] = []
    frames: list[tuple[Atoms, list[np.ndarray]]] = []
    basename = source_name.lower()
    chg_filename = basename == "chg" or basename.startswith(("chg.", "chg_", "chg-"))
    single_configuration = not (reader in {"chg", "vasp-chg"} or (reader in {"", "vasp-density"} and chg_filename))
    with path.open("r", encoding="utf-8", errors="strict") as handle:
        while True:
            if frames:
                # CHG separates consecutive configurations with blank lines.
                # Rewind to the next nonblank header after checking for EOF.
                next_position, next_line = _next_vasp_content_line(handle)
                if not next_line:
                    break
                handle.seek(next_position)
            try:
                atoms = _read_vasp_structure_configuration(handle)
            except (AssertionError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"{source_name} has an unreadable VASP structure at frame {len(frames) + 1}."
                ) from exc

            dimensions_line = handle.readline()
            while dimensions_line and not dimensions_line.split():
                dimensions_line = handle.readline()
            dimensions = _vasp_grid_dimensions(dimensions_line.split())
            if dimensions is None:
                raise ValueError(
                    f"{source_name} does not contain valid VASP grid dimensions "
                    f"at frame {len(frames) + 1}."
                )
            divisor = 1.0 if intensive_values else float(atoms.get_volume())
            blocks = [
                _read_vasp_scalar_block(
                    handle,
                    dimensions,
                    divisor=divisor,
                    precision=precision,
                )
            ]

            if single_configuration:
                augmentation = False
                for line in handle:
                    fields = line.split()
                    if not fields:
                        continue
                    if _vasp_grid_dimensions(fields) == dimensions:
                        augmentation = False
                        blocks.append(
                            _read_vasp_scalar_block(
                                handle,
                                dimensions,
                                divisor=divisor,
                                precision=precision,
                            )
                        )
                    elif fields[0].lower() == "augmentation":
                        augmentation = True
                    elif canonical_format == "vasp-density" and not augmentation:
                        # Never scan through a second structure looking for
                        # matching dimensions and divide by the first volume.
                        raise ValueError("Unexpected data between CHGCAR grids. "
                                         "Choose chg for multiple configurations.")
                if canonical_format == "vasp-density" and len(blocks) not in (1, 2, 4):
                    raise ValueError("CHGCAR requires 1, 2 or 4 scalar blocks.")
                frames.append((atoms, blocks))
                break

            next_position, next_line = _next_vasp_content_line(handle)
            while _vasp_grid_dimensions(next_line.split()) == dimensions:
                if len(blocks) == 4:
                    raise ValueError("CHG has more than four scalar blocks for one structure.")
                blocks.append(
                    _read_vasp_scalar_block(
                        handle,
                        dimensions,
                        divisor=divisor,
                        precision=precision,
                    )
                )
                next_position, next_line = _next_vasp_content_line(handle)
            handle.seek(next_position)
            if len(blocks) not in (1, 2, 4) or (frames and len(blocks) != len(frames[0][1])):
                raise ValueError("CHG requires the same 1, 2 or 4 components for every frame.")
            frames.append((atoms, blocks))

    if not frames:
        raise ValueError(f"{path.name} contains no readable VASP scalar grid.")

    for frame_index, (atoms, blocks) in enumerate(frames):
        frame_suffix = f" frame {frame_index + 1}" if len(frames) > 1 else ""
        for component_index, values in enumerate(blocks):
            component_quantity, component = _vasp_component_details(
                quantity,
                component_index,
                len(blocks),
            )
            component_suffix = (
                ""
                if component == "total"
                else f" {component.replace('_', ' ')}"
            )
            datasets.append(
                VolumetricData(
                    name=f"{source_name}{frame_suffix}{component_suffix}",
                    values=values,
                    cell=atoms.cell.array,
                    origin=np.zeros(3),
                    pbc=atoms.pbc,
                    quantity=component_quantity,
                    units=units,
                    source_format=canonical_format,
                    component=component,
                    endpoint_inclusive=False,
                    precision=precision,
                    atoms=atoms.copy(),
                    metadata={
                        "source_file": source_name,
                        "source_frame": frame_index,
                        "trajectory_frame": frame_index if len(frames) > 1 else None,
                        "dft_code": "vasp",
                        "dft_output": canonical_format,
                        "source_units": units if intensive_values else "samples_times_cell_volume",
                        "unit_conversion_factor": 1.0 if intensive_values else 1.0 / float(atoms.get_volume()),
                        "grid_order": "x-fastest",
                        "scalar_values": (
                            f"bounded {normalize_volumetric_precision(precision)} "
                            "VASP grid parser with ASE "
                            "structure configuration"
                        ),
                    },
                )
            )
    return datasets


def _read_cube_grids(
    path: Path, precision: str, pbc: Sequence[bool] | None,
) -> list[VolumetricData]:
    with path.open("r", encoding="utf-8", errors="strict") as handle:
        handle.readline()
        castep = "castep2cube" in handle.readline()
        handle.readline()  # Atom count and origin.
        counts = [handle.readline().split() for _ in range(3)]
        if any(not count or int(count[0]) < 2 for count in counts):
            raise ValueError("Cube requires three positive grid counts of at least two. "
                             "Re-export signed grid counts using ASE-compatible Bohr geometry.")
        handle.seek(0)
        payload = read_cube(handle, read_data=True)
    atoms = payload["atoms"]
    pbc_source = "declared" if pbc is not None else "castep2cube" if castep else "assumed_nonperiodic"
    atoms.set_pbc(pbc if pbc is not None else castep)
    grids = np.asarray(payload.get("datas", [payload["data"]]))
    datasets = []
    for component_index, values in enumerate(grids):
        component = "total" if len(grids) == 1 else f"component_{component_index + 1}"
        datasets.append(
            VolumetricData(
                name=path.name if len(grids) == 1 else f"{path.name} {component}",
                values=values,
                cell=atoms.cell.array,
                origin=payload.get("origin", np.zeros(3)),
                pbc=atoms.pbc,
                quantity="scalar_field",
                units="file_native",
                source_format="cube",
                component=component,
                endpoint_inclusive=False,
                precision=precision,
                atoms=atoms.copy(),
                metadata={
                    "source_file": path.name,
                    "coordinate_units": "angstrom",
                    "scalar_units": "unspecified by Cube format",
                    "pbc_source": pbc_source,
                    "orbital_labels": list(payload.get("labels") or []),
                },
            )
        )
    return datasets


def _read_xsf_grids(path: Path, precision: str, pbc: Sequence[bool] | None) -> list[VolumetricData]:
    with path.open("r", encoding="utf-8", errors="strict") as handle:
        lines = (line.strip() for line in handle)
        records = (line.split("#", 1)[0].strip() for line in lines if line and not line.startswith("#"))
        datasets = []
        for header in records:
            if not header.startswith("BEGIN_DATAGRID_3D"):
                continue
            try:
                shape = tuple(map(int, next(records).split()))
                origin = [float(value) for value in next(records).split()]
                cell = [[float(value) for value in next(records).split()] for _ in range(3)]
            except StopIteration as exc:
                raise ValueError(f"{path.name} has an incomplete XSF DATAGRID_3D header.") from exc
            if len(shape) != 3 or min(shape) < 2:
                raise ValueError("An XSF DATAGRID_3D block requires three dimensions of at least two.")
            size = math.prod(shape)
            if size > _max_grid_points():
                raise ValueError(f"XSF data grid exceeds the {_max_grid_points():,}-point limit.")
            values = np.empty(size, dtype=VOLUMETRIC_PRECISION_DTYPES[precision])
            offset = 0
            complete = False
            for record in records:
                if record.startswith("END_DATAGRID_3D"):
                    complete = True
                    break
                # Parse all tokens, including at row wraps or plane boundaries.
                row = np.asarray(record.split(), dtype=values.dtype)
                stop = offset + row.size
                if stop > size:
                    raise ValueError(f"{path.name} contains too many samples in an XSF DATAGRID_3D block.")
                values[offset:stop] = row
                offset = stop
            if not complete or offset != size:
                raise ValueError(f"{path.name} has an incomplete XSF DATAGRID_3D block.")
            component = header[len("BEGIN_DATAGRID_3D"):].strip("_ \t")
            datasets.append((component, values.reshape(shape, order="F"), origin, cell))
    if not datasets:
        raise ValueError(f"{path.name} contains no XSF DATAGRID_3D block.")
    with path.open("r", encoding="utf-8", errors="strict") as handle:
        first = next((line.strip() for line in handle if line.strip() and not line.lstrip().startswith("#")), "")
        handle.seek(0)
        frames = [] if first.startswith("BEGIN_") else list(iread_xsf(handle, read_data=False))
    if pbc is not None:
        pbc_source = "declared"
    elif frames:
        pbc = frames[-1].pbc
        pbc_source = "xsf_structure"
    else:
        pbc = [False, False, False]
        pbc_source = "assumed_nonperiodic"
    result = []
    for index, (component, values, origin, cell) in enumerate(datasets, 1):
        name = path.name if len(datasets) == 1 else f"{path.name} {component or index}"
        atoms = frames[-1].copy() if frames else Atoms(cell=cell)
        atoms.set_pbc(pbc)
        result.append(VolumetricData(
            name=name,
            values=values,
            cell=cell,
            origin=origin,
            pbc=atoms.pbc,
            quantity="scalar_field",
            units="file_native",
            source_format="xsf",
            component=component or ("total" if len(datasets) == 1 else f"component_{index}"),
            endpoint_inclusive=True,
            precision=precision,
            atoms=atoms,
            metadata={
                "source_file": path.name,
                "coordinate_units": "angstrom",
                "scalar_units": "unspecified by XSF format",
                "source_grid_count": len(datasets),
                "pbc_source": pbc_source,
            },
        ))
    return result


def read_volumetric_file(
    path: str | Path,
    fmt: str | None = None,
    precision: str = "float32",
    *,
    pbc: Sequence[bool] | None = None,
    source_name: str | None = None,
) -> list[VolumetricData]:
    """Read VASP, Gaussian Cube, or XSF scalar grids.

    Quantum ESPRESSO's ``pp.x`` officially exports both XSF and Gaussian Cube,
    so those two adapters provide the code-independent path for QE and other
    electronic-structure programs.
    """

    source = Path(path)
    display_name = Path(source_name).name if source_name else source.name
    if pbc is None:
        pbc = _volumetric_pbc_from_format(fmt)
    normalized_precision = normalize_volumetric_precision(precision)
    canonical = resolve_volumetric_format(display_name, fmt)
    if canonical is None:
        raise ValueError(
            f"{source.name} is not a supported volumetric file. "
            "Use CHGCAR, CHG, LOCPOT, PARCHG, ELFCAR, XSF, or Cube."
        )
    if canonical.startswith("vasp-"):
        if pbc is not None:
            raise ValueError("PBC overrides apply to Cube and XSF fields.")
        return _read_vasp_grids(source, canonical, normalized_precision, display_name, reader=(fmt or "").strip().lower())
    if canonical == "cube":
        return _read_cube_grids(source, normalized_precision, pbc)
    if canonical == "xsf":
        return _read_xsf_grids(source, normalized_precision, pbc)
    raise ValueError(f"Unsupported volumetric format: {canonical}.")


def volumetric_structure(datasets: Sequence[VolumetricData]) -> Atoms:
    for dataset in datasets:
        if dataset.atoms is not None:
            return dataset.atoms.copy()
    if not datasets:
        raise ValueError("No volumetric datasets were loaded.")
    first = datasets[0]
    return Atoms(cell=first.cell, pbc=first.pbc)


def _volumetric_frame_number(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, str, np.integer, np.floating)
    ):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value) if value >= 0 else None
    try:
        numeric = float(value)
    except ValueError:
        return None
    return int(numeric) if numeric >= 0 and numeric.is_integer() else None


def volumetric_frame_assignments(metadata):
    """Resolve explicit trajectory bindings and legacy multi-frame sources."""
    source_frames = [_volumetric_frame_number(entry.get("source_frame")) for entry in metadata]
    source_files = [str(entry.get("source_file") or "") for entry in metadata]
    sources = {}
    for source_file, source_frame in zip(source_files, source_frames):
        if source_frame is not None:
            sources.setdefault(source_file, set()).add(source_frame)
    frames = []
    for entry, source_file, source_frame in zip(metadata, source_files, source_frames):
        if "trajectory_frame" in entry:
            frames.append(_volumetric_frame_number(entry["trajectory_frame"]))
        else:
            frames.append(source_frame if len(sources.get(source_file, ())) > 1 else None)
    return frames


def volumetric_structure_frames(datasets: Sequence[VolumetricData]) -> list[Atoms]:
    """Recover every configuration of a multi-configuration grid file."""
    source_frames = {}
    for dataset in datasets:
        index = _volumetric_frame_number(dataset.metadata.get("source_frame"))
        if index is not None and dataset.atoms is not None:
            source_frames.setdefault(index, dataset.atoms)
    if len(source_frames) <= 1:
        return [volumetric_structure(datasets)]
    return [source_frames[index].copy() for index in range(len(source_frames))]


UNVERIFIED_FIELD_UNITS = frozenset({"file_native", "unknown", "unspecified"})


def _known_spin_basis(dataset):
    basis = dataset.metadata.get("spin_basis")
    if basis is None:
        return None
    try:
        basis = np.asarray(basis, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("Spin basis must be a finite right-handed orthonormal frame.") from exc
    if (
        basis.shape != (3, 3)
        or not np.allclose(basis @ basis.T, np.eye(3), rtol=0, atol=1e-8)
        or not np.isclose(np.linalg.det(basis), 1, rtol=0, atol=1e-8)
    ):
        raise ValueError("Spin basis must be a finite right-handed orthonormal frame.")
    return basis


def combine_volumetric_datasets(
    datasets: Sequence[VolumetricData],
    coefficients: Sequence[float],
    *,
    name: str | None = None,
    precision: str | None = None,
    assume_compatible: bool = False,
    frame_assignments: Sequence[int | None] | None = None,
) -> VolumetricData:
    """Combine co-registered fields of a common, known or declared quantity."""

    if len(datasets) < 2:
        raise ValueError("At least two volumetric datasets are required.")
    if len(datasets) != len(coefficients):
        raise ValueError("Each volumetric dataset requires one coefficient.")
    reference = datasets[0]
    component = reference.metadata.get("source_component", reference.component)
    for dataset in datasets[1:]:
        if dataset.values.shape != reference.values.shape:
            raise ValueError("Volumetric combination grids must have identical dimensions.")
        if not np.allclose(
            dataset.cell,
            reference.cell,
            rtol=GRID_GEOMETRY_RTOL,
            atol=GRID_GEOMETRY_ATOL,
        ):
            raise ValueError("Volumetric combination grids must use the same unit cell.")
        if not np.allclose(
            dataset.origin,
            reference.origin,
            # Origin compatibility must not change under a common translation.
            rtol=0.0,
            atol=GRID_GEOMETRY_ATOL,
        ):
            raise ValueError("Volumetric combination grids must use the same origin.")
        if not np.array_equal(dataset.pbc, reference.pbc):
            raise ValueError("Volumetric combination grids must use the same PBC.")
        if dataset.endpoint_inclusive != reference.endpoint_inclusive:
            raise ValueError("Volumetric combination grids use incompatible endpoint conventions.")
        if dataset.metadata.get("potential_definition") != reference.metadata.get("potential_definition"):
            raise ValueError("Choose potentials with the same VASP potential definition.")
        if dataset.units != reference.units:
            raise ValueError("Volumetric combination grids must use the same scalar units.")
        if dataset.quantity != reference.quantity:
            raise ValueError("Volumetric combination grids must represent the same scalar quantity.")
        if dataset.metadata.get("source_component", dataset.component) != component:
            raise ValueError("Volumetric combination grids must represent the same field component.")
    unverified_units = reference.units.casefold() in UNVERIFIED_FIELD_UNITS
    if unverified_units and assume_compatible is not True:
        raise ValueError("The scalar units are unspecified. Confirm compatible quantities and units before combining these fields.")
    spin_metadata = {}
    if reference.quantity == "magnetization_density":
        bases = [_known_spin_basis(dataset) for dataset in datasets]
        known = [basis for basis in bases if basis is not None]
        if known and any(not np.allclose(known[0], basis, rtol=0, atol=1e-8) for basis in known[1:]):
            raise ValueError("Magnetization fields use different spin bases. Transform to a common basis before combining them.")
        if len(known) == len(bases):
            spin_metadata = {"spin_basis": known[0].tolist(), "spin_basis_compatibility": "matching_declared_bases"}
        elif assume_compatible is True:
            spin_metadata = {"spin_basis_compatibility": "user_declared"}
        else:
            raise ValueError("A magnetization spin basis is unspecified. Verify matching spin axes before combining these fields.")

    output_precision = normalize_volumetric_precision(
        precision
        or (
            "float64"
            if any(dataset.precision == "float64" for dataset in datasets)
            else "float32"
        )
    )
    output_dtype = VOLUMETRIC_PRECISION_DTYPES[output_precision]
    result = np.zeros(reference.values.shape, dtype=output_dtype)
    clean_coefficients = []
    for coefficient in coefficients:
        value = float(coefficient)
        if not np.isfinite(value):
            raise ValueError("Volumetric combination coefficients must be finite.")
        clean_coefficients.append(value)
    provenance = {}
    if reference.quantity == "charge_density":
        from .charge_density import density_provenance, frozen_geometry
        provenance.update(density_provenance(datasets))
        if sorted(clean_coefficients) == [-1., -1., 1.]:
            idx = clean_coefficients.index(1.)
            ordered = [datasets[idx], *(d for j, d in enumerate(datasets) if j != idx)]
            ids = {d.metadata.get("source_dataset_id") or d.dataset_id for d in ordered}
            if len(ids) != 3:
                raise ValueError("Choose three distinct density sources.")
            provenance["geometry_check"] = frozen_geometry(ordered)
    if frame_assignments is None:
        frame_assignments = volumetric_frame_assignments([dataset.metadata for dataset in datasets])
    bound_inputs = [
        (frame, dataset)
        for frame, value, dataset in zip(frame_assignments, clean_coefficients, datasets, strict=True)
        if value != 0 and frame is not None
    ]
    bound_frames = sorted({frame for frame, _ in bound_inputs})
    if len(bound_frames) > 1:
        numbers = ", ".join(str(frame + 1) for frame in bound_frames)
        raise ValueError(
            f"Selected fields belong to different trajectory frames ({numbers}). "
            "Combine fields bound to one reference frame, or import co-registered global fields."
        )
    frame_metadata = {"trajectory_frame": bound_frames[0]} if bound_frames else {}
    structure = next((dataset.atoms for _, dataset in bound_inputs if dataset.atoms is not None),
                     reference.atoms)
    # Accumulate each bounded slab in float64 before rounding once to the
    # requested storage dtype. Float32 accumulation loses small differences
    # between large fields even when that difference is representable.
    plane_size = int(np.prod(reference.values.shape[1:]))
    slab_depth = max(1, min(reference.values.shape[0], 1_048_576 // max(1, plane_size)))
    for start in range(0, reference.values.shape[0], slab_depth):
        stop = min(reference.values.shape[0], start + slab_depth)
        accumulator = np.zeros(result[start:stop].shape, dtype=np.float64)
        for value, dataset in zip(clean_coefficients, datasets):
            accumulator += np.asarray(dataset.values[start:stop], dtype=np.float64) * value
        result[start:stop] = accumulator
    difference = min(clean_coefficients) < 0 < max(clean_coefficients)
    density_difference = difference and reference.quantity == "charge_density" and not unverified_units
    default_name = ("Charge density difference" if density_difference
                    else "Field difference" if difference else "Field linear combination")
    return VolumetricData(
        name=name or default_name,
        values=result,
        cell=reference.cell.copy(),
        origin=reference.origin.copy(),
        pbc=reference.pbc.copy(),
        quantity="charge_density_difference" if density_difference else reference.quantity,
        units=reference.units,
        source_format="linear-combination",
        component="difference" if difference else "linear_combination",
        endpoint_inclusive=reference.endpoint_inclusive,
        precision=output_precision,
        atoms=structure.copy() if structure is not None else None,
        metadata={
            "sources": [dataset.dataset_id for dataset in datasets],
            "coefficients": clean_coefficients,
            "source_component": component,
            **spin_metadata,
            **provenance,
            "units_compatibility": "user_declared" if unverified_units else "matching_declared_units",
            "precision_policy": (
                "explicit" if precision is not None else "highest-input"
            ),
            **frame_metadata,
        },
    )


def _periodic_marching_grid(dataset: VolumetricData) -> tuple[np.ndarray, np.ndarray]:
    return _periodic_marching_grid_values(dataset, dataset.values)


def _periodic_marching_grid_values(
    dataset: VolumetricData,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    if dataset.endpoint_inclusive:
        denominator = np.maximum(np.asarray(values.shape, dtype=float) - 1.0, 1.0)
        return values, denominator

    denominator = np.asarray(values.shape, dtype=float)
    return _close_grid_axes(values, np.flatnonzero(dataset.pbc)), denominator


def _close_grid_axes(values, axes):
    """Copy the periodic faces, edges and corners into a single allocation."""
    if not len(axes):
        return values
    shape = list(values.shape)
    for axis in axes:
        shape[axis] += 1
    expanded = np.empty(shape, dtype=values.dtype)
    # Extend one axis at a time, including earlier closing planes but
    # never reading any of the still uninitialized planes.
    filled = [slice(0, n) for n in values.shape]
    expanded[tuple(filled)] = values
    for axis in axes:
        source, dest = filled.copy(), filled.copy()
        source[axis], dest[axis] = 0, -1
        expanded[tuple(dest)] = expanded[tuple(source)]
        filled[axis] = slice(None)
    return expanded


def _validated_smearing_sigma(value: Any) -> float:
    try:
        sigma = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Field smearing sigma must be a finite number.") from exc
    if not np.isfinite(sigma) or sigma < 0 or sigma > MAX_VOLUMETRIC_SMEARING_SIGMA:
        raise ValueError(
            "Field smearing sigma must be between 0 and "
            f"{MAX_VOLUMETRIC_SMEARING_SIGMA:g} grid points."
        )
    return sigma


def _validated_smoothing_iterations(value: Any) -> int:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Surface smoothing passes must be an integer.") from exc
    if (
        not np.isfinite(numeric)
        or numeric != np.floor(numeric)
        or numeric < 0
        or numeric > MAX_ISOSURFACE_SMOOTHING_ITERATIONS
    ):
        raise ValueError(
            "Surface smoothing passes must be an integer between 0 and "
            f"{MAX_ISOSURFACE_SMOOTHING_ITERATIONS}."
        )
    return int(numeric)


def _smear_scalar_grid(
    dataset: VolumetricData,
    sigma: float,
) -> np.ndarray:
    """Return an optionally Gaussian-smoothed display grid.

    The source array is never modified. Periodic axes use wrapped convolution.
    Endpoint-inclusive periodic grids are filtered without their redundant
    closing plane and have that plane restored afterwards.
    """

    smear_sigma = _validated_smearing_sigma(sigma)
    if smear_sigma == 0:
        with dataset._smearing_cache_lock:
            dataset._smearing_cache_sigma = None
            dataset._smearing_cache_values = None
        return dataset.values

    with dataset._smearing_cache_lock:
        if (
            dataset._smearing_cache_sigma == smear_sigma
            and dataset._smearing_cache_values is not None
        ):
            return dataset._smearing_cache_values

        try:
            from scipy.ndimage import gaussian_filter
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Volumetric field smearing requires SciPy. "
                "Install or repair v_ase with `python -m pip install -U v_ase-gui`."
            ) from exc

        # Release a prior full-grid cache before allocating the replacement.
        dataset._smearing_cache_sigma = None
        dataset._smearing_cache_values = None

        slices = [slice(None), slice(None), slice(None)]
        closing_axes: list[int] = []
        if dataset.endpoint_inclusive:
            for axis, periodic in enumerate(dataset.pbc):
                if periodic:
                    slices[axis] = slice(0, -1)
                    closing_axes.append(axis)

        core = dataset.values[tuple(slices)]
        modes = tuple("wrap" if periodic else "reflect" for periodic in dataset.pbc)
        smoothed = gaussian_filter(
            core,
            sigma=smear_sigma,
            mode=modes,
            output=dataset.values.dtype,
        )
        smoothed = _close_grid_axes(smoothed, closing_axes)
        smoothed = np.ascontiguousarray(smoothed, dtype=dataset.values.dtype)
        dataset._smearing_cache_sigma = smear_sigma
        dataset._smearing_cache_values = smoothed
        return smoothed


def _mesh_boundary_mask(
    vertices: np.ndarray,
    denominator: np.ndarray,
) -> np.ndarray:
    """Keep domain-edge vertices fixed so clipped and periodic seams stay closed."""

    boundary = np.zeros(len(vertices), dtype=bool)
    for axis in range(3):
        tolerance = max(1e-6, float(denominator[axis]) * 1e-6)
        boundary |= np.isclose(vertices[:, axis], 0.0, atol=tolerance)
        boundary |= np.isclose(
            vertices[:, axis],
            float(denominator[axis]),
            atol=tolerance,
        )
    return boundary


def _smooth_mesh_vertices(
    vertices: np.ndarray,
    faces: np.ndarray,
    *,
    iterations: int,
    fixed: np.ndarray | None = None,
) -> np.ndarray:
    """Apply shrinkage-reducing two-pass Laplacian mesh fairing."""

    passes = _validated_smoothing_iterations(iterations)
    source = np.asarray(vertices, dtype=np.float32)
    if passes == 0 or len(source) < 4 or not len(faces):
        return source.copy()

    try:
        from scipy.sparse import coo_matrix
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Isosurface mesh smoothing requires SciPy. "
            "Install or repair v_ase with `python -m pip install -U v_ase-gui`."
        ) from exc

    triangles = np.asarray(faces, dtype=np.uint32)
    # CSR coalesces shared edges in linear time. Count each neighbour once,
    # including boundary edges that occur in only one triangle.
    rows = triangles.ravel()
    columns = triangles[:, [1, 2, 0]].ravel()
    directed = coo_matrix(
        (np.ones(len(rows), dtype=np.float32), (rows, columns)),
        shape=(len(source), len(source)),
    ).tocsr()
    adjacency = directed + directed.T
    adjacency.data.fill(1)
    degree = np.asarray(adjacency.sum(axis=1), dtype=np.float32).reshape(-1)
    movable = degree > 0
    if fixed is not None:
        fixed_mask = np.asarray(fixed, dtype=bool)
        if fixed_mask.shape != (len(source),):
            raise ValueError("Isosurface fixed-vertex mask has an invalid shape.")
        movable &= ~fixed_mask

    result = source.copy()
    degree[~movable] = 1
    for _ in range(passes):
        for weight in (0.5, -0.53):
            average = adjacency @ result
            average /= degree[:, None]
            average -= result
            average[~movable] = 0
            result += weight * average
    return result


def generate_isosurface(
    dataset: VolumetricData,
    level: float,
    *,
    step_size: int = 1,
    smearing_sigma: float = 0.0,
    smoothing_iterations: int = 4,
    max_triangles: int = MAX_ISOSURFACE_TRIANGLES,
) -> IsosurfaceMesh:
    """Generate a cell-aware, optionally refined mesh for one scalar level."""

    try:
        from skimage.measure import marching_cubes
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Isosurface generation requires scikit-image. "
            "Install or repair v_ase with `python -m pip install -U v_ase-gui`."
        ) from exc

    iso_level = float(level)
    if not np.isfinite(iso_level):
        raise ValueError("Isosurface level must be finite.")
    smear_sigma = _validated_smearing_sigma(smearing_sigma)
    smoothing_passes = _validated_smoothing_iterations(smoothing_iterations)
    quality_step = max(1, min(8, int(step_size)))
    cache_key = (
        float(iso_level),
        quality_step,
        float(smear_sigma),
        smoothing_passes,
        int(max_triangles),
    )
    with dataset._isosurface_cache_lock:
        cached = dataset._isosurface_cache.get(cache_key)
        if cached is not None:
            dataset._isosurface_cache.move_to_end(cache_key)
            return cached
    display_values = _smear_scalar_grid(dataset, smear_sigma)
    if smear_sigma == 0:
        minimum, maximum = dataset.minimum, dataset.maximum
    else:
        minimum = float(np.min(display_values))
        maximum = float(np.max(display_values))
    if not minimum < iso_level < maximum:
        raise ValueError(
            "Isosurface level must lie strictly between "
            f"{minimum:.8g} and {maximum:.8g} after field smearing."
        )
    sample_indices = None
    if quality_step == 1:
        volume, denominator = _periodic_marching_grid_values(dataset, display_values)
        domain_maximum = np.asarray(volume.shape, dtype=float) - 1.0
    else:
        # Select coarse samples before expanding periodic faces. Only a
        # closing index outside the source wraps to zero; physical endpoint
        # samples on finite or endpoint-inclusive axes remain untouched.
        shape = np.array(display_values.shape)
        padded = shape if dataset.endpoint_inclusive else shape + dataset.pbc
        domain_maximum = padded.astype(float) - 1.0
        denominator = (np.maximum(domain_maximum, 1.0) if dataset.endpoint_inclusive
                       else shape.astype(float))
        # A raw marching-cubes stride omits the final cell interval when the
        # sample count is not divisible by the step. Keep every domain endpoint
        # and map the resulting nonuniform coarse grid back to source indices.
        sample_indices = [
            np.unique(np.append(np.arange(0, size, quality_step), size - 1))
            for size in padded
        ]
        source_indices = [indices % size for indices, size in zip(sample_indices, shape)]
        volume = display_values[np.ix_(*source_indices)]
    marching_level = iso_level
    span = max(float(maximum) - float(iso_level), float(iso_level) - float(minimum))
    if span < 1e-4 or span > 1e12:
        # Marching cubes also uses an absolute epsilon in edge interpolation.
        # A positive power of two preserves level crossings without rounding
        # the input mantissas. Bound FP64 scratch storage to one grid strip.
        scale = span if math.isfinite(span) else max(abs(float(minimum)), abs(float(maximum)))
        exponent = math.frexp(scale)[1]
        level = math.ldexp(float(iso_level), -exponent)
        centered = np.empty(volume.shape, dtype=np.float32)
        for i, strip in enumerate(volume):
            scaled = np.ldexp(strip, -exponent, dtype=np.float64)
            centered[i] = scaled - level
        volume = centered
        marching_level = 0.0
    elif volume.dtype == np.float64:
        # Marching cubes stores scalar values in FP32. Subtract the requested
        # level before that conversion so small FP64 variations atop a large
        # baseline remain resolvable. The ufunc uses bounded conversion buffers.
        centered = np.empty(volume.shape, dtype=np.float32)
        np.subtract(volume, iso_level, out=centered, dtype=np.float64)
        volume = centered
        marching_level = 0.0
    try:
        # Keep the same x-fastest cube orientation as VTK. The local axis
        # order selects the diagonal on non-planar polygons. skimage treats
        # the final array axis as x. Restore xyz and winding together.
        vertices, faces, _normals, _values = marching_cubes(
            volume.transpose(2, 1, 0),
            level=marching_level,
            step_size=1,
            allow_degenerate=False,
        )
        vertices = np.ascontiguousarray(vertices[:, ::-1])
        # Preserve Cartesian winding towards increasing field under both
        # the array-axis permutation and a possible lattice reflection.
        if np.linalg.det(dataset.cell) > 0:
            faces = np.ascontiguousarray(faces[:, ::-1])
    except (RuntimeError, ValueError) as exc:
        raise ValueError(f"Could not construct the requested isosurface: {exc}") from exc
    if len(faces) > max_triangles:
        raise ValueError(
            f"The isosurface contains {len(faces):,} triangles, exceeding the "
            f"{max_triangles:,} triangle safety limit. Increase the mesh step."
        )

    if sample_indices is not None:
        for axis, indices in enumerate(sample_indices):
            vertices[:, axis] = np.interp(
                vertices[:, axis], np.arange(len(indices)), indices,
            )
    fixed = _mesh_boundary_mask(vertices, domain_maximum)
    vertices = _smooth_mesh_vertices(
        vertices,
        faces,
        iterations=smoothing_passes,
        fixed=fixed,
    )
    fractional = vertices / np.asarray(denominator, dtype=np.float32)
    cartesian = np.asarray(dataset.origin, dtype=np.float32) + (
        fractional @ np.asarray(dataset.cell, dtype=np.float32)
    )
    if not np.isfinite(cartesian).all():
        raise ValueError("Isosurface coordinates exceed the finite display range.")
    mesh = IsosurfaceMesh(
        dataset_id=dataset.dataset_id,
        name=dataset.name,
        level=iso_level,
        vertices=np.asarray(cartesian, dtype=np.float32),
        faces=np.asarray(faces, dtype=np.uint32),
        cell=dataset.cell.copy(),
        origin=dataset.origin.copy(),
        metadata={
            "step_size": quality_step,
            "smearing_sigma": smear_sigma,
            "smoothing_iterations": smoothing_passes,
            "display_minimum": minimum,
            "display_maximum": maximum,
            "fixed_boundary_vertices": int(np.count_nonzero(fixed)),
            "periodic_seams": [
                bool(value and not dataset.endpoint_inclusive)
                for value in dataset.pbc
            ],
            "source_shape": [int(value) for value in dataset.values.shape],
        },
    )
    mesh_bytes = int(mesh.vertices.nbytes + mesh.faces.nbytes)
    with dataset._isosurface_cache_lock:
        if cache_key in dataset._isosurface_cache:
            return dataset._isosurface_cache[cache_key]
        dataset._isosurface_cache[cache_key] = mesh
        dataset._isosurface_cache.move_to_end(cache_key)
        dataset._isosurface_cache_bytes += mesh_bytes
        while (
            len(dataset._isosurface_cache) > MAX_ISOSURFACE_CACHE_ITEMS
            or (
                dataset._isosurface_cache_bytes > MAX_ISOSURFACE_CACHE_BYTES
                and len(dataset._isosurface_cache) > 1
            )
        ):
            _key, removed = dataset._isosurface_cache.popitem(last=False)
            dataset._isosurface_cache_bytes -= int(
                removed.vertices.nbytes + removed.faces.nbytes
            )
    return mesh


def dataset_by_id(
    datasets: Iterable[VolumetricData],
    dataset_id: str,
) -> VolumetricData:
    target = str(dataset_id)
    for dataset in datasets:
        if dataset.dataset_id == target:
            return dataset
    raise KeyError(f"Volumetric dataset {target!r} was not found.")
