"""Input helpers for structure files that ASE cannot parse directly."""

from __future__ import annotations

import gzip
import mmap
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote

import numpy as np
from ase import Atoms
from ase.calculators.lammps.unitconvert import UNITSETS, convert
from ase.data import atomic_masses, atomic_numbers, chemical_symbols
from ase.io import read
from ase.io.extxyz import key_val_str_to_dict
from ase.io.formats import filetype, open_with_compression, string2index
from ase.io.lammpsdata import read_lammps_data
from ase.io.trajectory import Trajectory

from .results import record_stored_result_state

ATOM_LABEL_ARRAY = "v_ase_atom_type"
# Compatibility name for code written against v_ase <= 0.0.77.
ATOM_TYPE_ARRAY = ATOM_LABEL_ARRAY

INPUT_FORMAT_ALIASES = {
    "cif": "cif",
    "poscar": "vasp",
    "contcar": "vasp",
    "vasp": "vasp",
    "xdatcar": "vasp-xdatcar",
    "vasp-xdatcar": "vasp-xdatcar",
    "vasp_xdatcar": "vasp-xdatcar",
    "vasprun": "vasp-xml",
    "vasprun.xml": "vasp-xml",
    "vasp-xml": "vasp-xml",
    "vasp_xml": "vasp-xml",
    "lammpstrj": "lammps-dump-text",
    "lammpsdump": "lammps-dump-text",
    "lammps-dump": "lammps-dump-text",
    "lammps_dump": "lammps-dump-text",
    "lammps-dump-text": "lammps-dump-text",
    "lammps_dump_text": "lammps-dump-text",
    "traj": "traj",
    "trajectory": "traj",
    "xyz": "xyz",
    "extxyz": "extxyz",
    "extendedxyz": "extxyz",
    "data": "lammps-data",
    "lammps-data": "lammps-data",
    "lammps_data": "lammps-data",
    "vase": "vase-project",
    "vase-project": "vase-project",
    "html": "vase-html-project",
    "vase-html": "vase-html-project",
    "vase-html-project": "vase-html-project",
    "chg": "vasp-density",
    "chgcar": "vasp-density",
    "parchg": "vasp-partial-density",
    "locpot": "vasp-potential",
    "elfcar": "vasp-elf",
    "cube": "cube",
    "cub": "cube",
    "gaussian-cube": "cube",
    "xsf": "xsf",
    "qe-cube": "cube",
    "qe-xsf": "xsf",
}


def lammps_units_from_format(fmt: str | None) -> str | None:
    """Decode an explicit LAMMPS reader choice such as lammpstrj:real."""
    reader, separator, style = str(fmt or "").strip().lower().partition(":")
    if (separator and INPUT_FORMAT_ALIASES.get(reader) == "lammps-dump-text"
            and (style in UNITSETS or style == "lj")):
        return style
    return None


def resolve_input_format(fmt: str | None) -> str | None:
    """Resolve user-facing format aliases to ASE reader names."""
    if not fmt:
        return None
    if lammps_units_from_format(fmt) is not None:
        return "lammps-dump-text"
    key = fmt.strip().lower()
    return INPUT_FORMAT_ALIASES.get(key, fmt)


def infer_input_format(
    filename: str | Path | None,
    explicit_format: str | None = None,
) -> str | None:
    """Resolve one reader hint from an explicit choice or the original filename.

    Browser uploads are stored under temporary filenames, so every entry point
    must inspect the user-visible filename before reading the temporary file.
    """
    if explicit_format and explicit_format.strip().lower() != "auto":
        # The quantity alias "vasp-density" loses the CHG vs CHGCAR
        # structure layout, especially after an upload has been renamed.
        if explicit_format.strip().lower() in {"chg", "chgcar", "vasp-chg"}:
            return explicit_format.strip().lower()
        if lammps_units_from_format(explicit_format) is not None:
            return explicit_format.strip()
        return resolve_input_format(explicit_format)
    if filename is None:
        return None

    basename = Path(filename).name.casefold()
    if basename.endswith((".lammpstrj.gz", ".dump.gz")):
        return "lammps-dump-text"
    if basename.endswith('.cif'):
        return 'cif'

    def matches_stem(stem: str) -> bool:
        return basename == stem or basename.startswith(
            (f"{stem}.", f"{stem}_", f"{stem}-")
        )

    if matches_stem("poscar") or matches_stem("contcar"):
        return "vasp"
    if matches_stem("xdatcar"):
        return "vasp-xdatcar"
    if basename == "vasprun.xml":
        return "vasp-xml"
    if matches_stem("chgcar") or matches_stem("chg"):
        return "vasp-density"
    if matches_stem("locpot"):
        return "vasp-potential"
    if matches_stem("parchg"):
        return "vasp-partial-density"
    if matches_stem("elfcar"):
        return "vasp-elf"
    return None


_LAMMPS_INTRINSIC_COLUMNS = {
    "id", "type", "mol", "q", "mass", "element",
    "x", "y", "z", "xu", "yu", "zu", "xs", "ys", "zs",
    "xsu", "ysu", "zsu", "fx", "fy", "fz",
}
_LAMMPS_RESERVED_ARRAYS = {
    "positions", "numbers", "forces", "lammps_id", "lammps_type", "lammps_element",
    "lammps_element_source", "masses", "initial_charges", ATOM_LABEL_ARRAY,
}


@dataclass(frozen=True)
class _LammpsDumpUnits:
    style: str | None = None

    @property
    def known(self):
        return self.style in UNITSETS

    @property
    def native_unit(self):
        return "dimensionless (lj)" if self.style == "lj" else "file-native"

    def factor(self, quantity):
        if quantity == "velocity" and self.style == "electron":
            # LAMMPS integrates v in Bohr/fs. ASE's velocity table uses a
            # different time scale. The timestep and distance entries agree.
            return self.factor("distance") / self.factor("time")
        if quantity == "mass" and self.style in ("real", "metal", "electron"):
            return 1.0
        return convert(1.0, quantity, self.style, "ASE") if self.known else 1.0

    def annotate(self, atoms, custom_columns):
        atoms.info["lammps_units"] = self.style or "unknown"
        atoms.info["v_ase_position_unit"] = "A" if self.known else self.native_unit
        standard_units = {"forces": "eV/A", "initial_charges": "e", "masses": "amu"}
        atoms.info["v_ase_array_units"] = {
            **{name: self.native_unit for name in custom_columns},
            **{name: unit if self.known else self.native_unit
               for name, unit in standard_units.items() if name in atoms.arrays},
        }


def _lammps_dump_units(style):
    style = str(style or "").strip().lower()
    if style and style not in {*UNITSETS, "lj", "unknown"}:
        raise ValueError(f"Unsupported LAMMPS unit style: {style}")
    return _LammpsDumpUnits(None if style in ("", "unknown") else style)


def _lammps_chemistry(raw_types, elements, masses, units):
    labels = []
    symbols = []
    provenance = []
    mass_symbols = {}
    display_labels = {}
    mass_factor = units.factor("mass")
    for raw_type, element, mass in zip(raw_types, elements, masses):
        type_label = str(raw_type) if raw_type is not None else element or "X"
        if type_label not in display_labels:
            display_labels[type_label] = display_label_for_atom_type(type_label)
        labels.append(display_labels[type_label])
        if element is not None:
            symbol = element if element in atomic_numbers else "X"
            source = "element" if symbol == element else "unrecognized_element"
        elif mass is not None and units.known:
            mass = float(mass) * mass_factor
            if mass not in mass_symbols:
                mass_symbols[mass] = _guess_symbol_from_mass(mass, reject_ambiguous=True)
            symbol = mass_symbols[mass] or "X"
            source = "mass_inferred" if symbol != "X" else "ambiguous_mass"
        else:
            symbol, source = "X", "unknown"
        symbols.append(symbol)
        provenance.append(source)
    return labels, symbols, provenance


def _lammps_custom_array_name(column):
    return f"lammps_{column}" if column in _LAMMPS_RESERVED_ARRAYS else column


@dataclass
class _LammpsNumericFrame:
    values: np.ndarray
    integers: dict[int, np.ndarray]
    elements: np.ndarray | None = None


class _IndexedSource:
    """Reject obsolete offsets before a replacement file can enter a document."""

    def _version(self):
        try:
            st = Path(self.path).stat()
        except OSError as exc:
            raise ValueError("Trajectory source unavailable. Reopen the file.") from exc
        return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

    def __post_init__(self):
        self._indexed_version = self._version()

    def check_source(self):
        if self._version() != self._indexed_version:
            raise ValueError("Trajectory source changed on disk. Reopen it before continuing.")


@dataclass
class FastLammpsDumpTrajectory(_IndexedSource):
    """Offset-indexed LAMMPS dump reader for large viz-only trajectories."""

    path: str
    natoms: int
    columns: list[str]
    atom_offsets: list[int]
    timesteps: list[int]
    cells: np.ndarray
    pbc: np.ndarray
    position_columns: tuple[int, int, int]
    origins: np.ndarray | None = None
    atom_end_offsets: list[int] | None = None
    scaled_positions: bool = False
    template_atoms: Atoms | None = None
    id_column: int | None = None
    type_column: int | None = None
    mol_column: int | None = None
    charge_column: int | None = None
    force_columns: tuple[int, int, int] | None = None
    mass_column: int | None = None
    scalar_columns: dict[str, int] = field(default_factory=dict)
    element_column: int | None = None
    units: _LammpsDumpUnits = field(default_factory=_LammpsDumpUnits)
    _id_order: np.ndarray | None = field(default=None, repr=False)
    _ids_are_sorted: bool = True
    times: list[float | None] = field(default_factory=list)
    metadata_plan: dict | None = None
    declared_units: str | None = None

    @property
    def frame_count(self) -> int:
        return len(self.atom_offsets)

    def __len__(self) -> int:
        return self.frame_count

    def _read_raw_table(self, frame_index: int, *, dtype, check_rows=False):
        """Decode one frame without touching the on-demand identity map."""
        if frame_index < 0 or frame_index >= self.frame_count:
            raise IndexError(f"Frame index {frame_index} is out of range")
        self.check_source()
        with open(self.path, "rb", buffering=1024 * 1024) as handle:
            start = self.atom_offsets[frame_index]
            handle.seek(start)
            if self.atom_end_offsets and frame_index < len(self.atom_end_offsets):
                block = handle.read(self.atom_end_offsets[frame_index] - start)
            else:
                block = b"".join(handle.readline() for _ in range(self.natoms))
        self.check_source()
        elements = None
        if self.element_column is None:
            # A short row followed by a long row can pass the total-size
            # test and silently move coordinates across particle records.
            if check_rows or self.template_atoms is None:
                width = len(self.columns)
                if any(len(row.split()) != width for row in block.strip().splitlines()):
                    raise ValueError("LAMMPS dump row does not match its ATOMS columns.")
            values = np.fromstring(block, sep=" ", dtype=dtype)
        else:
            rows = [line.split() for line in block.splitlines() if line.strip()]
            if any(len(row) != len(self.columns) for row in rows):
                raise ValueError("LAMMPS dump row does not match its ATOMS columns.")
            elements = np.array([row[self.element_column].decode("utf-8") for row in rows])
            for row in rows:
                row[self.element_column] = b"0"
            values = np.asarray(rows, dtype=dtype).ravel()
        expected = self.natoms * len(self.columns)
        if values.size != expected:
            raise ValueError(
                f"Fast LAMMPS parser expected {expected} numeric values in frame {frame_index}, "
                f"got {values.size}."
            )
        return values.reshape(self.natoms, len(self.columns)), elements, block

    def _read_numeric_table(self, frame_index: int, *, dtype=np.float32) -> _LammpsNumericFrame:
        table, elements, block = self._read_raw_table(frame_index, dtype=dtype)
        # Float32 remains the display fast path. Identity must never pass through
        # a floating representation that can merge distinct integer tags.
        integer_columns = [column for column in (self.id_column, self.type_column, self.mol_column)
                           if column is not None]
        integers: dict[int, np.ndarray] = {}
        exact_limit = 2 ** (np.finfo(dtype).nmant + 1)
        for column in integer_columns:
            raw = table[:, column]
            if (np.all(np.isfinite(raw)) and np.all(np.abs(raw) < exact_limit)
                    and np.all(raw == np.trunc(raw))):
                integers[column] = raw.astype(np.int64)
            else:
                # Rare large-ID path parses the original tokens directly as int64.
                # No float64 round trip: IDs above 2**53 also remain exact.
                try:
                    tokens = [line.split()[column] for line in block.splitlines() if line.strip()]
                    integers[column] = np.asarray([int(token) for token in tokens], dtype=np.int64)
                except (ValueError, OverflowError, IndexError) as exc:
                    raise ValueError(f"LAMMPS {self.columns[column]} values must be int64 integers.") from exc
                if len(integers[column]) != self.natoms:
                    raise ValueError("LAMMPS integer columns have an inconsistent atom count.")
        if self.id_column is not None:
            ids = integers[self.id_column]
            if self._id_order is None:
                self._ids_are_sorted = bool(np.all(ids[:-1] < ids[1:]))
                if not self._ids_are_sorted:
                    order = np.argsort(ids, kind="stable")
                    table = table[order]
                    if elements is not None:
                        elements = elements[order]
                    integers = {column: data[order] for column, data in integers.items()}
                    ids = integers[self.id_column]
                if np.any(ids <= 0) or np.any(ids[:-1] == ids[1:]):
                    raise ValueError("LAMMPS dump atom ids must be positive and unique.")
                self._id_order = ids.copy()
            elif not np.array_equal(ids, self._id_order):
                order = np.argsort(ids, kind="stable")
                table = table[order]
                if elements is not None:
                    elements = elements[order]
                integers = {column: data[order] for column, data in integers.items()}
                ids = integers[self.id_column]
                if not np.array_equal(ids, self._id_order):
                    raise ValueError("LAMMPS dump atom ids changed between frames; virtual trajectory cannot preserve atom identity. Reopen in Edit mode.")
        if self.template_atoms is not None and self.type_column is not None:
            if not np.array_equal(integers[self.type_column], self.template_atoms.arrays["lammps_type"]):
                raise ValueError(
                    "LAMMPS atom types changed between frames; reopen in Edit mode "
                    "with the safe parser to preserve frame-dependent species."
                )
        if self.template_atoms is not None:
            if elements is not None and not np.array_equal(elements, self.template_atoms.arrays["lammps_element"]):
                raise ValueError("LAMMPS elements changed between frames; reopen in Edit mode.")
            if elements is None and self.mass_column is not None and (self.units.known or self.units.style is None):
                raw_masses = table[:, self.mass_column].astype(np.float64)
                masses = raw_masses * self.units.factor("mass")
                if not np.allclose(masses, self.template_atoms.get_masses(), atol=0, rtol=1e-7):
                    missing = [None] * self.natoms
                    types = integers[self.type_column] if self.type_column is not None else missing
                    _, symbols, sources = _lammps_chemistry(types, missing, raw_masses, self.units)
                    if (symbols != self.template_atoms.get_chemical_symbols()
                            or not np.array_equal(sources, self.template_atoms.arrays["lammps_element_source"])):
                        raise ValueError("LAMMPS mass-inferred elements changed between frames; reopen in Edit mode.")
        return _LammpsNumericFrame(table, integers, elements)

    def _positions_from_table(self, table: np.ndarray, frame_index: int, *, dtype=np.float32) -> np.ndarray:
        raw = table[:, self.position_columns].astype(dtype, copy=False)
        if self.scaled_positions:
            raw = raw @ self.cells[frame_index].astype(dtype, copy=False)
            if self.origins is not None:
                raw += self.origins[frame_index].astype(dtype, copy=False)
        else:
            raw *= self.units.factor("distance")
        if not np.all(np.isfinite(raw)):
            raise ValueError("LAMMPS atom positions must be finite.")
        return raw

    def read_positions(self, frame_index: int, *, dtype=np.float32) -> np.ndarray:
        # Parse at the requested precision, including scaled coordinates and
        # box offsets. Widening a display buffer later cannot recover low bits.
        table = self._read_numeric_table(frame_index, dtype=dtype).values
        return self._positions_from_table(table, frame_index, dtype=dtype)

    def read_scalar_values(self, frame_index: int, field_id: str) -> np.ndarray | None:
        """Read one colorable scalar without constructing an ``Atoms`` object."""

        frame = self._read_numeric_table(frame_index, dtype=np.float64)
        table = frame.values
        if self.metadata_plan and field_id.startswith("array::"):
            return None
        if field_id in {"position:x", "position:y", "position:z"}:
            component = {"position:x": 0, "position:y": 1, "position:z": 2}[field_id]
            return self._positions_from_table(table, frame_index, dtype=np.float64)[:, component]
        if field_id == "force:norm" and self.force_columns is not None:
            return np.linalg.norm(table[:, self.force_columns] * self.units.factor("force"), axis=1)

        parts = str(field_id).split("::")
        if len(parts) < 3 or parts[0] != "array":
            return None
        name = unquote(parts[1])
        reduction = parts[2]
        component = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else None
        if name == "initial_charges" and self.charge_column is not None:
            values = table[:, self.charge_column] * self.units.factor("charge")
        elif name == "forces" and self.force_columns is not None:
            values = table[:, self.force_columns] * self.units.factor("force")
        elif name == "lammps_id" and self.id_column is not None:
            values = frame.integers[self.id_column]
        elif name == "lammps_type" and self.type_column is not None:
            values = frame.integers[self.type_column]
        elif name == "mol" and self.mol_column is not None:
            values = frame.integers[self.mol_column]
        elif name == "masses" and self.mass_column is not None:
            values = table[:, self.mass_column] * self.units.factor("mass")
        elif name in self.scalar_columns:
            from .lammps_metadata import scalar_factor
            values = table[:, self.scalar_columns[name]] * scalar_factor(name, self.units)
        else:
            return None

        flattened = np.asarray(values, dtype=np.float64).reshape(self.natoms, -1)
        if reduction == "scalar" and flattened.shape[1] == 1:
            return flattened[:, 0]
        if reduction == "norm":
            return np.linalg.norm(flattened, axis=1)
        if reduction == "component" and component is not None and 0 <= component < flattened.shape[1]:
            return flattened[:, component]
        return None

    def read_force_vectors(self, frame_index: int) -> np.ndarray | None:
        """Read Cartesian forces without constructing an ``Atoms`` object."""

        if self.force_columns is None:
            return None
        frame = self._read_numeric_table(frame_index, dtype=np.float64)
        return frame.values[:, self.force_columns] * self.units.factor("force")

    def read_atoms(self, frame_index: int) -> Atoms:
        if self.template_atoms is None:
            raise ValueError("Fast LAMMPS trajectory has no template Atoms object.")
        frame = self._read_numeric_table(frame_index, dtype=np.float64)
        atoms = self.template_atoms.copy()
        atoms.set_positions(
            self._positions_from_table(frame.values, frame_index, dtype=np.float64),
            apply_constraint=False,
        )
        atoms.set_cell(self.cells[frame_index])
        atoms.set_pbc(self.pbc[frame_index])
        if self.origins is not None:
            atoms.set_celldisp(self.origins[frame_index])
        atoms.info["timestep"] = int(self.timesteps[frame_index])
        self._apply_frame_arrays(atoms, frame)
        from .lammps_metadata import annotate_dump, apply_plan
        annotate_dump(atoms, self.columns, self.units, self.times[frame_index] if self.times else None, self.declared_units)
        if self.metadata_plan is not None:
            return apply_plan(atoms, self.metadata_plan)
        # Template results belong to its original geometry.
        record_stored_result_state(atoms)
        return atoms

    def _apply_frame_arrays(self, atoms: Atoms, frame: _LammpsNumericFrame) -> None:
        """Update every per-atom numeric field from one dump frame."""

        table = frame.values
        if self.id_column is not None:
            atoms.set_array("lammps_id", frame.integers[self.id_column])
        if self.type_column is not None:
            atoms.set_array("lammps_type", frame.integers[self.type_column])
        if self.mol_column is not None:
            atoms.set_array("mol", frame.integers[self.mol_column])
        if self.charge_column is not None:
            atoms.set_initial_charges(table[:, self.charge_column] * self.units.factor("charge"))
        if self.force_columns is not None:
            atoms.set_array("forces", table[:, self.force_columns] * self.units.factor("force"))
        if self.mass_column is not None:
            atoms.set_masses(table[:, self.mass_column] * self.units.factor("mass"))
        for name, column in self.scalar_columns.items():
            atoms.set_array(name, table[:, column].astype(float))

    def build_template(self, frame_index: int = 0) -> Atoms:
        frame = self._read_numeric_table(frame_index, dtype=np.float64)
        table = frame.values
        absent = [None] * self.natoms
        raw_types = frame.integers[self.type_column] if self.type_column is not None else absent
        elements = frame.elements if frame.elements is not None else absent
        masses = table[:, self.mass_column] if self.mass_column is not None else absent
        labels, symbols, provenance = _lammps_chemistry(raw_types, elements, masses, self.units)
        positions = self._positions_from_table(table, frame_index, dtype=np.float64)
        atoms = Atoms(symbols=symbols, positions=positions, cell=self.cells[frame_index], pbc=self.pbc[frame_index])
        if self.origins is not None:
            atoms.set_celldisp(self.origins[frame_index])
        atoms.info["timestep"] = int(self.timesteps[frame_index])
        set_atom_labels(atoms, labels)
        self._apply_frame_arrays(atoms, frame)
        atoms.set_array("lammps_element_source", np.asarray(provenance, dtype=str))
        if frame.elements is not None:
            atoms.set_array("lammps_element", frame.elements)
        self.units.annotate(atoms, self.scalar_columns)
        from .lammps_metadata import annotate_dump
        annotate_dump(atoms, self.columns, self.units, self.times[frame_index] if self.times else None, self.declared_units)
        # The template is used to construct other frames, whose results receive
        # independent provenance when read.
        self.template_atoms = atoms.copy()
        record_stored_result_state(atoms)
        return atoms


@dataclass
class FastLammpsDumpResult:
    atoms: Atoms
    trajectory: FastLammpsDumpTrajectory
    initial_frame: int = 0


@dataclass
class IndexedTrajectoryResult:
    """One immediately available frame plus an on-demand trajectory source."""

    atoms: Atoms
    trajectory: object
    initial_frame: int = 0


def _selected_trajectory_indices(
    index: str | int | slice | None,
    frame_count: int,
) -> list[int]:
    parsed = string2index(":") if index is None else string2index(index) if isinstance(index, str) else index
    available = range(frame_count)
    if isinstance(parsed, slice):
        return list(available[parsed])
    if isinstance(parsed, int):
        try:
            return [available[parsed]]
        except IndexError as exc:
            raise ValueError(f"Frame index {parsed} is out of range") from exc
    return list(available)


def _labels_for_species_blocks(species: list[str], counts: list[int]) -> list[str]:
    totals = Counter(species)
    occurrences: Counter[str] = Counter()
    labels: list[str] = []
    for symbol, count in zip(species, counts):
        occurrences[symbol] += 1
        label = f"{symbol}_{occurrences[symbol]}" if totals[symbol] > 1 else symbol
        labels.extend([label] * count)
    return labels


@dataclass
class IndexedXdatcarTrajectory(_IndexedSource):
    """Byte-offset XDATCAR reader that parses only the requested frame."""

    path: str
    natoms: int
    symbols: list[str]
    labels: list[str]
    coordinate_offsets: list[int]
    coordinate_end_offsets: list[int]
    cells: np.ndarray
    pbc: np.ndarray
    template_atoms: Atoms | None = None

    @property
    def frame_count(self) -> int:
        return len(self.coordinate_offsets)

    def __len__(self) -> int:
        return self.frame_count

    def read_positions(self, frame_index: int) -> np.ndarray:
        if frame_index < 0 or frame_index >= self.frame_count:
            raise IndexError(f"Frame index {frame_index} is out of range")
        start = self.coordinate_offsets[frame_index]
        end = self.coordinate_end_offsets[frame_index]
        self.check_source()
        with open(self.path, "rb", buffering=1024 * 1024) as handle:
            handle.seek(start)
            block = handle.read(end - start)
        self.check_source()
        scaled = np.fromstring(block, sep=" ", dtype=np.float64)
        expected = self.natoms * 3
        if scaled.size != expected:
            raise ValueError(
                f"XDATCAR frame {frame_index} contains {scaled.size} coordinate values; "
                f"expected {expected}."
            )
        return scaled.reshape(self.natoms, 3) @ self.cells[frame_index]

    def read_atoms(self, frame_index: int) -> Atoms:
        atoms = Atoms(
            symbols=self.symbols,
            positions=self.read_positions(frame_index),
            cell=self.cells[frame_index],
            pbc=self.pbc[frame_index],
        )
        set_atom_labels(atoms, self.labels)
        atoms.info["configuration"] = int(frame_index + 1)
        return atoms


@dataclass
class IndexedAseTrajectory(_IndexedSource):
    """Random-access wrapper around ASE's native ``.traj`` container."""

    path: str
    source_indices: list[int]
    natoms: int
    template_atoms: Atoms
    # Unknown cell evolution deliberately disables eager trajectory caches.
    cells: np.ndarray = field(default_factory=lambda: np.empty((0, 3, 3), dtype=float))
    pbc: np.ndarray = field(default_factory=lambda: np.empty((0, 3), dtype=bool))

    @property
    def frame_count(self) -> int:
        return len(self.source_indices)

    def __len__(self) -> int:
        return self.frame_count

    def read_atoms(self, frame_index: int) -> Atoms:
        if frame_index < 0 or frame_index >= self.frame_count:
            raise IndexError(f"Frame index {frame_index} is out of range")
        self.check_source()
        with Trajectory(self.path, mode="r") as trajectory:
            frame = trajectory[self.source_indices[frame_index]]
        self.check_source()
        return frame

    def read_positions(self, frame_index: int, *, dtype=np.float32) -> np.ndarray:
        return np.asarray(self.read_atoms(frame_index).positions, dtype=dtype)


def index_vasp_xdatcar(
    path: str | Path,
    index: str | int | slice | None = ":",
) -> IndexedXdatcarTrajectory:
    """Index XDATCAR frames without parsing every coordinate table."""

    source = Path(path)
    coordinate_offsets: list[int] = []
    coordinate_end_offsets: list[int] = []
    cells: list[np.ndarray] = []
    frame_symbols: list[str] | None = None
    frame_labels: list[str] | None = None
    natoms: int | None = None
    current_cell: np.ndarray | None = None

    with source.open("rb") as handle:
        while True:
            line = handle.readline()
            if not line:
                break
            if b"Direct configuration=" not in line:
                scale_line = handle.readline()
                if not scale_line:
                    break
                try:
                    scale_values = scale_line.split()
                    if len(scale_values) != 1:
                        raise ValueError(
                            "XDATCAR vector scaling requires the compatible reader."
                        )
                    scale = float(scale_values[0])
                    if scale <= 0:
                        raise ValueError(
                            "XDATCAR non-positive scaling requires the compatible reader."
                        )
                    cell = np.asarray(
                        [[float(value) for value in handle.readline().split()[:3]] for _ in range(3)],
                        dtype=float,
                    ) * scale
                    species = handle.readline().decode("utf-8", errors="replace").split()
                    counts = [int(value) for value in handle.readline().split()]
                except (TypeError, ValueError) as exc:
                    raise ValueError("XDATCAR header is incomplete or invalid.") from exc
                if cell.shape != (3, 3) or not species or len(species) != len(counts):
                    raise ValueError("XDATCAR species, counts, or cell header is invalid.")
                if any(symbol not in atomic_numbers for symbol in species):
                    raise ValueError("XDATCAR contains an unsupported chemical symbol.")
                expanded = [symbol for symbol, count in zip(species, counts) for _ in range(count)]
                labels = _labels_for_species_blocks(species, counts)
                if frame_symbols is None:
                    frame_symbols = expanded
                    frame_labels = labels
                    natoms = len(expanded)
                elif expanded != frame_symbols or labels != frame_labels:
                    raise ValueError(
                        "XDATCAR atom identities change between frames; use the compatible reader."
                    )
                current_cell = cell
                configuration_line = handle.readline()
                if b"Direct configuration=" not in configuration_line:
                    raise ValueError("XDATCAR frame is missing its Direct configuration marker.")
            elif natoms is None or current_cell is None:
                raise ValueError("XDATCAR starts with coordinates before a structure header.")

            start = handle.tell()
            for _ in range(int(natoms or 0)):
                if len(handle.readline().split()) != 3:
                    raise ValueError("XDATCAR requires three coordinates per atom row.")
            coordinate_offsets.append(start)
            coordinate_end_offsets.append(handle.tell())
            cells.append(np.asarray(current_cell, dtype=float).copy())

    if natoms is None or frame_symbols is None or frame_labels is None or not coordinate_offsets:
        raise ValueError("No frames found in XDATCAR.")
    selected = _selected_trajectory_indices(index, len(coordinate_offsets))
    if not selected:
        raise ValueError("The requested XDATCAR frame selection is empty.")
    trajectory = IndexedXdatcarTrajectory(
        path=str(source),
        natoms=natoms,
        symbols=frame_symbols,
        labels=frame_labels,
        coordinate_offsets=[coordinate_offsets[i] for i in selected],
        coordinate_end_offsets=[coordinate_end_offsets[i] for i in selected],
        cells=np.asarray([cells[i] for i in selected], dtype=float),
        pbc=np.ones((len(selected), 3), dtype=bool),
    )
    trajectory.template_atoms = trajectory.read_atoms(0)
    return trajectory


def read_indexed_trajectory(
    path: str | Path,
    index: str | int | slice | None = ":",
    fmt: str | None = None,
) -> IndexedTrajectoryResult | None:
    """Return an on-demand source for formats with reliable random access."""

    source = Path(path)
    resolved = infer_input_format(source, fmt)
    if resolved == "vasp-xdatcar":
        trajectory = index_vasp_xdatcar(source, index)
        # Preflight in bounded memory. Playback still uses the byte offsets.
        for i in range(trajectory.frame_count):
            validate_geometry(trajectory.read_atoms(i), i)
        return IndexedTrajectoryResult(
            atoms=trajectory.template_atoms.copy(),
            trajectory=trajectory,
        )
    if resolved == "traj" or (fmt is None and source.suffix.lower() == ".traj"):
        with Trajectory(str(source), mode="r") as reader:
            selected = _selected_trajectory_indices(index, len(reader))
            if not selected:
                raise ValueError("The requested ASE trajectory frame selection is empty.")
            template = reader[selected[0]]
            validate_geometry(template, selected[0])
            for i in selected[1:]:
                validate_geometry(reader[i], i)
        trajectory = IndexedAseTrajectory(
            path=str(source),
            source_indices=selected,
            natoms=len(template),
            template_atoms=template.copy(),
        )
        return IndexedTrajectoryResult(atoms=template, trajectory=trajectory)
    return None


def _integer_type_suffix(label: object) -> str | None:
    text = str(label).strip()
    if re.fullmatch(r"[+-]?\d+", text):
        return str(int(text))
    if isinstance(label, (float, np.floating)) and float(label).is_integer():
        return str(int(label))
    return None


def _guess_symbol_from_mass(mass: object | None, *, reject_ambiguous=False) -> str | None:
    if mass is None:
        return None
    try:
        value = float(mass)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(value) or value <= 0:
        return None
    candidates = []
    for number in range(1, len(chemical_symbols)):
        symbol = chemical_symbols[number]
        reference = float(atomic_masses[number])
        if not symbol or not np.isfinite(reference) or reference <= 0:
            continue
        candidates.append((abs(reference - value), symbol, reference))
    if not candidates:
        return None
    candidates.sort()
    delta, symbol, reference = candidates[0]
    tolerance = max(0.005, reference * 0.001) if reject_ambiguous else max(0.35, reference * 0.04)
    if delta > tolerance:
        return None
    if reject_ambiguous and candidates[1][0] - delta <= max(0.35, 0.005 * value):
        return None
    return symbol


def normalize_atom_type_label(label: object) -> str:
    text = str(label).strip()
    suffix = _integer_type_suffix(label)
    if suffix is not None:
        return suffix
    return text


def display_label_for_atom_type(label: object, mass: object | None = None) -> str:
    """Return a visible v_ase atom type label for raw file metadata."""
    suffix = _integer_type_suffix(label)
    if suffix is not None:
        return suffix
    return normalize_atom_type_label(label)


def base_symbol_for_atom_type(label: object, mass: object | None = None) -> str:
    """Return an ASE-valid symbol for a possibly custom atom type label."""
    text = normalize_atom_type_label(label)
    if text in atomic_numbers:
        return text
    prefix = text.split("_", 1)[0]
    if prefix in atomic_numbers:
        return prefix
    match = re.match(r"^([A-Z][a-z]?)", text)
    if match and match.group(1) in atomic_numbers:
        return match.group(1)
    return _guess_symbol_from_mass(mass) or "H"


def base_symbol_for_lammps_type(label: object, mass: object | None = None) -> str:
    """Type identifiers have no chemical meaning. Only pass masses known in u."""
    return _guess_symbol_from_mass(mass, reject_ambiguous=True) or "X"


def same_label_storage(first: Atoms, second: Atoms) -> bool:
    """Fast sufficient check for the same labels when elements already match."""
    left = first.arrays.get(ATOM_LABEL_ARRAY)
    right = second.arrays.get(ATOM_LABEL_ARRAY)
    if left is None or right is None:
        return left is right
    return left.dtype.kind == right.dtype.kind == "U" and np.array_equal(left, right)


def _normalize_labels(labels: Iterable[object]) -> list[str]:
    # Cache only text. Numeric 1.0 and the literal "1.0" have different label
    # semantics, and callers may supply a generator with heterogeneous values.
    known = {}
    result = []
    for label in labels:
        if isinstance(label, str):
            if label not in known:
                known[label] = normalize_atom_type_label(label)
            result.append(known[label])
        else:
            result.append(normalize_atom_type_label(label))
    return result


def atom_labels(atoms: Atoms) -> list[str]:
    """Return user-facing labels, distinct from ASE chemical symbols."""
    labels = atoms.arrays.get(ATOM_LABEL_ARRAY)
    if labels is None or len(labels) != len(atoms):
        return atoms.get_chemical_symbols()
    if labels.ndim == 1 and labels.dtype.kind == "U":
        return _normalize_labels(labels.tolist())
    return _normalize_labels(labels)


def set_atom_labels(atoms: Atoms, labels: Iterable[object]) -> None:
    """Store user-facing labels without changing ASE chemical symbols."""
    normalized = _normalize_labels(labels)
    # ASE updates an existing array in place and therefore preserves its old
    # fixed-width Unicode dtype. Recreate the array so longer renamed labels
    # are never silently truncated.
    atoms.set_array(ATOM_LABEL_ARRAY, None)
    atoms.set_array(ATOM_LABEL_ARRAY, np.asarray(normalized, dtype=str))


def _vasp_species_block_labels(path: Path, atoms: Atoms) -> list[str] | None:
    """Preserve repeated POSCAR species blocks as distinct display labels.

    ASE remains authoritative for the physical structure.  Labels are applied
    only after the explicit VASP 5/6 species header expands to the exact ASE
    chemical-symbol sequence, so no coordinates, elements, or constraints are
    inferred or reordered here.
    """
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            header = [handle.readline() for _ in range(7)]
    except OSError:
        return None
    if len(header) < 7 or any(line == "" for line in header):
        return None

    try:
        scale_values = [float(value) for value in header[1].split()]
        lattice_rows = [
            [float(value) for value in header[row].split()[:3]]
            for row in range(2, 5)
        ]
    except (TypeError, ValueError):
        return None
    if len(scale_values) not in {1, 3} or any(len(row) != 3 for row in lattice_rows):
        return None

    species = header[5].split()
    count_tokens = header[6].split()
    if not species or len(species) != len(count_tokens):
        return None
    if any(symbol not in atomic_numbers for symbol in species):
        return None
    try:
        counts = [int(value) for value in count_tokens]
    except ValueError:
        return None
    if any(count < 0 for count in counts) or sum(counts) != len(atoms):
        return None

    expanded_symbols = [
        symbol
        for symbol, count in zip(species, counts)
        for _ in range(count)
    ]
    if expanded_symbols != atoms.get_chemical_symbols():
        return None

    block_totals = Counter(species)
    if all(total == 1 for total in block_totals.values()):
        return None
    block_occurrences: Counter[str] = Counter()
    labels: list[str] = []
    for symbol, count in zip(species, counts):
        block_occurrences[symbol] += 1
        label = (
            f"{symbol}_{block_occurrences[symbol]}"
            if block_totals[symbol] > 1
            else symbol
        )
        labels.extend([label] * count)
    return labels


def _apply_vasp_species_block_labels(
    path: Path,
    frames: list[Atoms],
    resolved_format: str | None,
    requested_format: str | None,
) -> None:
    name = path.name.upper()
    is_vasp_structure = resolved_format in {"vasp", "vasp-xdatcar"} or (
        requested_format is None
        and (
            path.suffix.lower() == ".vasp"
            or name.startswith("POSCAR")
            or name.startswith("CONTCAR")
        )
    )
    if not is_vasp_structure:
        return
    for atoms in frames:
        labels = _vasp_species_block_labels(path, atoms)
        if labels is not None:
            set_atom_labels(atoms, labels)


# Compatibility aliases for code written against v_ase <= 0.0.77.
atom_type_labels = atom_labels
set_atom_type_labels = set_atom_labels


def _parse_properties(properties: str) -> list[tuple[str, str, int]]:
    tokens = properties.split(":")
    parsed = []
    i = 0
    while i + 2 < len(tokens):
        name = tokens[i]
        kind = tokens[i + 1]
        cols = int(tokens[i + 2])
        parsed.append((name, kind, cols))
        i += 3
    return parsed


def _convert_values(values: list[str], kind: str, cols: int):
    if kind == "R":
        converted = [float(v) for v in values]
    elif kind == "I":
        converted = [int(v) for v in values]
    elif kind == "L":
        converted = [v.lower() in {"t", "true", "1"} for v in values]
    else:
        converted = values
    return converted[0] if cols == 1 else converted


def _select_frames(frames: list[Atoms], index: str | int | slice | None) -> list[Atoms]:
    parsed = string2index(":") if index is None else string2index(index) if isinstance(index, str) else index
    if isinstance(parsed, slice):
        return frames[parsed]
    if isinstance(parsed, int):
        return [frames[parsed]]
    return frames


def _lammps_position(row: dict[str, str], cell: np.ndarray, origin: np.ndarray) -> list[float]:
    for suffix in ("u", "su", "", "s"):
        if all(k + suffix in row for k in "xyz"):
            vector = np.array([float(row[k + suffix]) for k in "xyz"])
            return (vector @ cell + origin if "s" in suffix else vector).tolist()
    raise ValueError("LAMMPS dump must contain x/y/z, xu/yu/zu, xs/ys/zs, or xsu/ysu/zsu columns.")


def _parse_lammps_box(bounds_header: str, lines: list[str]) -> tuple[np.ndarray, list[bool], np.ndarray]:
    """Decode orthogonal, restricted and general triclinic dump geometry."""
    tokens = bounds_header.split()[3:]
    boundary_tokens = [token for token in tokens if len(token) == 2 and all(c in "pfsm" for c in token)]
    if len(boundary_tokens) not in (0, 3):
        raise ValueError("LAMMPS BOX BOUNDS requires three boundary flag pairs.")
    # The documented general-triclinic header may omit boundary flags. Without
    # them periodicity is unknown: use finite boundaries rather than invent PBC.
    pbc = [token == "pp" for token in boundary_tokens] if boundary_tokens else [False] * 3
    data = np.asarray([[float(value) for value in line.split()] for line in lines], dtype=float)
    if data.ndim != 2 or data.shape[0] != 3 or not np.all(np.isfinite(data)):
        raise ValueError("LAMMPS BOX BOUNDS must contain three finite numeric rows.")
    if tokens[:2] == ["abc", "origin"]:
        if data.shape != (3, 4):
            raise ValueError("General triclinic BOX BOUNDS requires three vectors and an origin.")
        cell, origin = data[:, :3].copy(), data[:, 3].copy()
    else:
        restricted = all(name in tokens for name in ("xy", "xz", "yz"))
        if data.shape != (3, 3 if restricted else 2):
            raise ValueError("LAMMPS BOX BOUNDS columns do not match the box header.")
        lower, upper = data[:, 0].copy(), data[:, 1].copy()
        xy, xz, yz = data[:, 2] if restricted else np.zeros(3)
        # Remove the axis-aligned enclosing-box extension of tilted vectors.
        lower[0] -= min(0., xy, xz, xy + xz)
        upper[0] -= max(0., xy, xz, xy + xz)
        lower[1] -= min(0., yz)
        upper[1] -= max(0., yz)
        lengths = upper - lower
        if np.any(lengths <= 0):
            raise ValueError("LAMMPS box lengths must be positive after removing tilt bounds.")
        cell = np.array([[lengths[0], 0., 0.], [xy, lengths[1], 0.], [xz, yz, lengths[2]]])
        origin = lower
    if float(np.linalg.det(cell)) <= 0:
        raise ValueError("LAMMPS box vectors must form a right-handed nondegenerate cell.")
    return cell, pbc, origin


def _parse_lammps_box_bytes(bounds_header: bytes, lines: list[bytes]) -> tuple[np.ndarray, list[bool], np.ndarray]:
    return _parse_lammps_box(
        bounds_header.decode("utf-8", errors="replace"),
        [line.decode("utf-8", errors="replace") for line in lines],
    )


def _fast_lammps_position_columns(columns: list[str]) -> tuple[tuple[int, int, int], bool]:
    column_map = {name: idx for idx, name in enumerate(columns)}
    for names, scaled in (
        (("xu", "yu", "zu"), False),
        (("xsu", "ysu", "zsu"), True),
        (("x", "y", "z"), False),
        (("xs", "ys", "zs"), True),
    ):
        if all(name in column_map for name in names):
            return (column_map[names[0]], column_map[names[1]], column_map[names[2]]), scaled
    raise ValueError("LAMMPS dump must contain x/y/z, xu/yu/zu, xs/ys/zs, or xsu/ysu/zsu columns.")


def index_lammps_dump(path: str | Path, *, units: str | None = None) -> FastLammpsDumpTrajectory:
    """Build a compact frame-offset index for numeric LAMMPS text dumps."""
    path = Path(path)
    with path.open("rb") as probe:
        if probe.read(2) == b"\x1f\x8b":
            raise ValueError("Compressed LAMMPS dumps require the sequential reader.")
    if path.stat().st_size == 0:
        raise ValueError("No frames found in LAMMPS dump.")
    atom_offsets: list[int] = []
    atom_end_offsets: list[int] = []
    timesteps: list[int] = []
    cells: list[np.ndarray] = []
    origins: list[np.ndarray] = []
    pbc_values: list[list[bool]] = []
    columns: list[str] | None = None
    natoms: int | None = None
    unit_style = _lammps_dump_units(units)
    trajectory_units = None
    times = []
    elapsed = declared_units = None

    with path.open("rb") as handle:
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            size = len(mapped)

            def read_line(position: int) -> tuple[bytes, int]:
                if position >= size:
                    return b"", size
                end = mapped.find(b"\n", position)
                if end < 0:
                    return mapped[position:size].rstrip(b"\r"), size
                return mapped[position:end].rstrip(b"\r"), end + 1

            cursor = 0
            while cursor < size:
                line, cursor = read_line(cursor)
                if line == b"ITEM: TIME":
                    clock, cursor = read_line(cursor)
                    elapsed = float(clock)
                    continue
                if line == b"ITEM: UNITS":
                    style, cursor = read_line(cursor)
                    declared_units = style.decode("ascii").strip()
                    if units is None:
                        unit_style = _lammps_dump_units(style.decode("ascii"))
                    continue
                if line != b"ITEM: TIMESTEP":
                    continue
                if trajectory_units is None:
                    trajectory_units = unit_style
                elif trajectory_units != unit_style:
                    raise ValueError("Fast LAMMPS trajectories require a consistent unit style.")
                timestep_line, cursor = read_line(cursor)
                number_header, cursor = read_line(cursor)
                if number_header != b"ITEM: NUMBER OF ATOMS":
                    raise ValueError("LAMMPS dump is missing NUMBER OF ATOMS after TIMESTEP.")
                natoms_line, cursor = read_line(cursor)
                bounds_header, cursor = read_line(cursor)
                if not bounds_header.startswith(b"ITEM: BOX BOUNDS"):
                    raise ValueError("LAMMPS dump is missing BOX BOUNDS.")
                bounds_lines = []
                for _ in range(3):
                    bounds_line, cursor = read_line(cursor)
                    bounds_lines.append(bounds_line)
                atom_header, cursor = read_line(cursor)
                if not atom_header.startswith(b"ITEM: ATOMS"):
                    raise ValueError("LAMMPS dump is missing ATOMS columns.")

                timestep = int(timestep_line.strip())
                frame_natoms = int(natoms_line.strip())
                cell, pbc, origin = _parse_lammps_box_bytes(bounds_header, bounds_lines)
                frame_columns = [
                    token.decode("utf-8", errors="replace")
                    for token in atom_header.split()[2:]
                ]
                if natoms is None:
                    natoms = frame_natoms
                    columns = frame_columns
                    _fast_lammps_position_columns(columns)
                elif frame_natoms != natoms:
                    raise ValueError("Fast LAMMPS trajectory requires a constant atom count.")
                elif frame_columns != columns:
                    raise ValueError("Fast LAMMPS trajectory requires constant ATOMS columns.")

                atom_start = cursor
                next_marker = mapped.find(b"\nITEM:", atom_start - 1)
                atom_end = size if next_marker < 0 else next_marker + 1
                atom_offsets.append(atom_start)
                atom_end_offsets.append(atom_end)
                timesteps.append(timestep)
                times.append(elapsed)
                elapsed = None
                cells.append(cell * unit_style.factor("distance"))
                origins.append(origin * unit_style.factor("distance"))
                pbc_values.append(pbc)
                cursor = size if next_marker < 0 else next_marker + 1

    if natoms is None or columns is None or not atom_offsets:
        raise ValueError("No frames found in LAMMPS dump.")

    column_map = {name: idx for idx, name in enumerate(columns)}
    position_columns, scaled = _fast_lammps_position_columns(columns)
    force_columns = None
    if all(name in column_map for name in ("fx", "fy", "fz")):
        force_columns = (column_map["fx"], column_map["fy"], column_map["fz"])
    scalar_columns = {
        _lammps_custom_array_name(name): column
        for name, column in column_map.items()
        if name not in _LAMMPS_INTRINSIC_COLUMNS
    }
    return FastLammpsDumpTrajectory(
        path=str(path),
        natoms=natoms,
        columns=columns,
        atom_offsets=atom_offsets,
        timesteps=timesteps,
        cells=np.asarray(cells, dtype=float),
        pbc=np.asarray(pbc_values, dtype=bool),
        position_columns=position_columns,
        origins=np.asarray(origins, dtype=float),
        atom_end_offsets=atom_end_offsets,
        scaled_positions=scaled,
        id_column=column_map.get("id"),
        type_column=column_map.get("type"),
        mol_column=column_map.get("mol"),
        charge_column=column_map.get("q"),
        force_columns=force_columns,
        mass_column=column_map.get("mass"),
        scalar_columns=scalar_columns,
        element_column=column_map.get("element"),
        units=trajectory_units,
        times=times, declared_units=declared_units,
    )


def read_fast_lammps_dump(path: str | Path, index: str | int | slice | None = ":", *, units: str | None = None) -> FastLammpsDumpResult:
    """Read a large numeric LAMMPS dump as a first-frame Atoms plus virtual trajectory."""
    trajectory = index_lammps_dump(path, units=units)
    selected = _selected_trajectory_indices(index, trajectory.frame_count)
    if not selected:
        raise ValueError("Empty LAMMPS frame selection.")
    if selected != list(range(trajectory.frame_count)):
        for name in ("atom_offsets", "atom_end_offsets", "timesteps", "times", "cells", "pbc", "origins"):
            values = getattr(trajectory, name)
            if values is not None and len(values):
                setattr(trajectory, name, values[selected] if isinstance(values, np.ndarray)
                        else [values[i] for i in selected])
    trajectory.source_indices = selected
    initial_frame = 0
    template = trajectory.build_template(0)
    validate_geometry(template, 0)
    for i in range(1, trajectory.frame_count):
        # Validate geometry independently of ID/type checks during frame access.
        table, _, _ = trajectory._read_raw_table(i, dtype=np.float64, check_rows=True)
        trajectory._positions_from_table(table, i, dtype=np.float64)
        if not np.isfinite(trajectory.cells[i]).all() or (
                trajectory.origins is not None and not np.isfinite(trajectory.origins[i]).all()):
            raise ValueError(f"Frame {i + 1}: cell and origin must be finite.")
    atoms = template.copy() if initial_frame == 0 else trajectory.read_atoms(initial_frame)
    return FastLammpsDumpResult(atoms=atoms, trajectory=trajectory, initial_frame=initial_frame)


def read_custom_lammps_dump(path: str | Path, index: str | int | slice | None = ":", *, units: str | None = None) -> list[Atoms]:
    """Read LAMMPS text dumps while preserving integer atom types as v_ase labels."""
    frames: list[Atoms] = []
    with Path(path).open("rb") as probe:
        compressed = probe.read(2) == b"\x1f\x8b"
    with (gzip.open if compressed else open)(path, "rt", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    unit_style = _lammps_dump_units(units)
    elapsed = declared_units = None
    cursor = 0
    while cursor < len(lines):
        if lines[cursor].strip() == "ITEM: TIME":
            if cursor + 1 >= len(lines):
                raise ValueError("LAMMPS dump is missing its TIME value.")
            elapsed = float(lines[cursor + 1])
            cursor += 2
            continue
        if lines[cursor].strip() == "ITEM: UNITS":
            if cursor + 1 == len(lines):
                raise ValueError("LAMMPS dump is missing its declared unit style.")
            declared_units = lines[cursor + 1].strip()
            if units is None:
                unit_style = _lammps_dump_units(lines[cursor + 1])
            cursor += 2
            continue
        if not lines[cursor].startswith("ITEM: TIMESTEP"):
            cursor += 1
            continue
        cursor += 1
        if cursor + 2 >= len(lines):
            raise ValueError("Truncated LAMMPS frame header.")
        timestep = int(lines[cursor].strip())
        cursor += 1
        if cursor >= len(lines) or not lines[cursor].startswith("ITEM: NUMBER OF ATOMS"):
            raise ValueError("LAMMPS dump is missing NUMBER OF ATOMS after TIMESTEP.")
        cursor += 1
        natoms = int(lines[cursor].strip())
        cursor += 1
        if cursor >= len(lines) or not lines[cursor].startswith("ITEM: BOX BOUNDS"):
            raise ValueError("LAMMPS dump is missing BOX BOUNDS.")
        bounds_header = lines[cursor]
        cursor += 1
        cell, pbc, origin = _parse_lammps_box(bounds_header, lines[cursor:cursor + 3])
        cursor += 3
        if cursor >= len(lines) or not lines[cursor].startswith("ITEM: ATOMS"):
            raise ValueError("LAMMPS dump is missing ATOMS columns.")
        columns = lines[cursor].split()[2:]
        cursor += 1

        if cursor + natoms > len(lines):
            raise ValueError("LAMMPS dump ended before all atom rows were read.")
        rows = []
        for _ in range(natoms):
            values = lines[cursor].split()
            cursor += 1
            if len(values) != len(columns):
                raise ValueError("LAMMPS dump row does not match its ATOMS columns.")
            rows.append(dict(zip(columns, values)))
        if "id" in columns:
            rows.sort(key=lambda row: int(row["id"]))
            ids = np.asarray([int(row["id"]) for row in rows], dtype=np.int64)
            if np.any(ids <= 0) or np.any(ids[:-1] == ids[1:]):
                raise ValueError("LAMMPS dump atom ids must be positive and unique.")

        raw_types = [row.get("type") for row in rows]
        elements = [row.get("element") for row in rows]
        masses = [row.get("mass") for row in rows]
        labels, symbols, provenance = _lammps_chemistry(raw_types, elements, masses, unit_style)
        distance = unit_style.factor("distance")
        positions = np.asarray([_lammps_position(row, cell, origin) for row in rows], dtype=float)
        if not np.isfinite(positions * distance).all():
            raise ValueError("LAMMPS atom positions must be finite.")
        atoms = Atoms(symbols=symbols, positions=positions.reshape(-1, 3) * distance,
                      cell=cell * distance, pbc=pbc, celldisp=origin * distance)
        atoms.info["timestep"] = timestep
        set_atom_labels(atoms, labels)
        atoms.set_array("lammps_element_source", np.asarray(provenance, dtype=str))
        if "element" in columns:
            atoms.set_array("lammps_element", np.asarray(elements, dtype=str))
        if "type" in columns:
            dtype = np.int64 if all(re.fullmatch(r"[+-]?\d+", value) for value in raw_types) else str
            atoms.set_array("lammps_type", np.asarray(raw_types, dtype=dtype))
        if "mass" in columns:
            atoms.set_masses(np.asarray(masses, dtype=float) * unit_style.factor("mass"))
        if "id" in columns:
            atoms.set_array("lammps_id", ids)
        if "mol" in columns:
            atoms.set_array("mol", np.asarray([int(row["mol"]) for row in rows], dtype=np.int64))
        if "q" in columns:
            atoms.set_initial_charges(np.asarray([float(row["q"]) for row in rows]) * unit_style.factor("charge"))
        if all(key in columns for key in ("fx", "fy", "fz")):
            force = np.asarray([[row["fx"], row["fy"], row["fz"]] for row in rows], dtype=float)
            atoms.set_array("forces", force.reshape(-1, 3) * unit_style.factor("force"))
        custom_columns = []
        for column in columns:
            if column in _LAMMPS_INTRINSIC_COLUMNS:
                continue
            name = _lammps_custom_array_name(column)
            values = np.asarray([row[column] for row in rows])
            try:
                values = values.astype(float)
            except ValueError:
                pass
            atoms.set_array(name, values)
            custom_columns.append(name)
        unit_style.annotate(atoms, custom_columns)
        from .lammps_metadata import annotate_dump
        annotate_dump(atoms, columns, unit_style, elapsed, declared_units)
        elapsed = None
        record_stored_result_state(atoms)
        frames.append(atoms)
    if not frames:
        raise ValueError("No frames found in LAMMPS dump.")
    return _select_frames(frames, index)


def _read_lammps_data_with_style(path: Path, atom_style: str | None) -> Atoms:
    with path.open("r", encoding="utf-8") as handle:
        return read_lammps_data(handle, atom_style=atom_style, sort_by_id=True)


_LAMMPS_DATA_SECTIONS = {
    "masses",
    "atoms",
    "velocities",
    "bonds",
    "angles",
    "dihedrals",
    "impropers",
    "pair coeffs",
    "bond coeffs",
    "angle coeffs",
    "dihedral coeffs",
    "improper coeffs",
}


def _lammps_section_name(line: str) -> str | None:
    head = line.split("#", 1)[0].strip().lower()
    return head if head in _LAMMPS_DATA_SECTIONS else None


def _lammps_data_atom_style(line: str) -> str | None:
    if "#" not in line:
        return None
    style = line.split("#", 1)[1].strip().split()
    return style[0].lower() if style else None


def _is_integer_token(value: str) -> bool:
    return re.fullmatch(r"[+-]?\d+", value.strip()) is not None


def _parse_lammps_data_atom(tokens: list[str], atom_style: str | None) -> dict[str, object]:
    style = (atom_style or "").lower()
    if style == "atomic":
        atom_id, raw_type, xyz = tokens[0], tokens[1], tokens[2:5]
        mol = charge = None
    elif style == "charge":
        atom_id, raw_type, charge, xyz = tokens[0], tokens[1], tokens[2], tokens[3:6]
        mol = None
    elif style == "molecular":
        atom_id, mol, raw_type, xyz = tokens[0], tokens[1], tokens[2], tokens[3:6]
        charge = None
    elif style == "full":
        atom_id, mol, raw_type, charge, xyz = tokens[0], tokens[1], tokens[2], tokens[3], tokens[4:7]
    elif len(tokens) >= 7:
        atom_id = tokens[0]
        if _is_integer_token(tokens[2]) and not _is_integer_token(tokens[3]):
            mol, raw_type, charge, xyz = tokens[1], tokens[2], tokens[3], tokens[4:7]
        elif _is_integer_token(tokens[2]):
            mol, raw_type, charge, xyz = tokens[1], tokens[2], None, tokens[3:6]
        else:
            mol, raw_type, charge, xyz = None, tokens[1], tokens[2], tokens[3:6]
    elif len(tokens) >= 6:
        atom_id = tokens[0]
        if _is_integer_token(tokens[2]):
            mol, raw_type, charge, xyz = tokens[1], tokens[2], None, tokens[3:6]
        else:
            mol, raw_type, charge, xyz = None, tokens[1], tokens[2], tokens[3:6]
    elif len(tokens) >= 5:
        atom_id, raw_type, xyz = tokens[0], tokens[1], tokens[2:5]
        mol = charge = None
    else:
        raise ValueError(f"LAMMPS data atom row has too few fields: {' '.join(tokens)}")
    if len(xyz) < 3:
        raise ValueError(f"LAMMPS data atom row is missing coordinates: {' '.join(tokens)}")
    return {
        "id": int(atom_id),
        "type": raw_type,
        "mol": int(mol) if mol is not None else None,
        "charge": float(charge) if charge is not None else None,
        "position": [float(xyz[0]), float(xyz[1]), float(xyz[2])],
    }


def _read_lammps_data_minimal(path: Path) -> Atoms:
    lines = path.read_text(encoding="utf-8").splitlines()
    bounds: dict[str, tuple[float, float]] = {}
    tilts = [0.0, 0.0, 0.0]
    masses_by_type: dict[str, float] = {}
    atom_rows: list[dict[str, object]] = []
    atom_style: str | None = None

    cursor = 0
    while cursor < len(lines):
        stripped = lines[cursor].strip()
        clean = stripped.split("#", 1)[0].strip()
        tokens = clean.split()
        if len(tokens) >= 4 and tokens[2:4] in (["xlo", "xhi"], ["ylo", "yhi"], ["zlo", "zhi"]):
            bounds[tokens[2][0]] = (float(tokens[0]), float(tokens[1]))
        elif len(tokens) >= 6 and tokens[3:6] == ["xy", "xz", "yz"]:
            tilts = [float(tokens[0]), float(tokens[1]), float(tokens[2])]

        section = _lammps_section_name(stripped)
        if section == "masses":
            cursor += 1
            while cursor < len(lines) and _lammps_section_name(lines[cursor]) is None:
                mass_tokens = lines[cursor].split("#", 1)[0].split()
                if len(mass_tokens) >= 2:
                    masses_by_type[str(int(float(mass_tokens[0])))] = float(mass_tokens[1])
                cursor += 1
            continue
        if section == "atoms":
            atom_style = _lammps_data_atom_style(stripped)
            cursor += 1
            while cursor < len(lines) and _lammps_section_name(lines[cursor]) is None:
                atom_tokens = lines[cursor].split("#", 1)[0].split()
                if atom_tokens:
                    atom_rows.append(_parse_lammps_data_atom(atom_tokens, atom_style))
                cursor += 1
            continue
        cursor += 1

    if not atom_rows:
        raise ValueError("LAMMPS data file does not contain an Atoms section.")

    missing_bounds = [axis for axis in ("x", "y", "z") if axis not in bounds]
    if missing_bounds:
        raise ValueError(f"LAMMPS data file is missing box bounds for: {', '.join(missing_bounds)}")

    atom_rows.sort(key=lambda row: int(row["id"]))
    xy, xz, yz = tilts
    lx = bounds["x"][1] - bounds["x"][0]
    ly = bounds["y"][1] - bounds["y"][0]
    lz = bounds["z"][1] - bounds["z"][0]
    cell = np.asarray([[lx, 0.0, 0.0], [xy, ly, 0.0], [xz, yz, lz]], dtype=float)

    raw_types = [str(row["type"]) for row in atom_rows]
    masses = [masses_by_type.get(str(int(float(raw_type)))) if _integer_type_suffix(raw_type) is not None else None
              for raw_type in raw_types]
    labels = [display_label_for_atom_type(raw_type, mass) for raw_type, mass in zip(raw_types, masses)]
    symbols = [base_symbol_for_lammps_type(label, mass) for label, mass in zip(labels, masses)]
    positions = np.asarray([row["position"] for row in atom_rows], dtype=float)
    atoms = Atoms(symbols=symbols, positions=positions, cell=cell, pbc=[True, True, True])
    set_atom_labels(atoms, labels)
    atoms.set_array("lammps_id", np.asarray([row["id"] for row in atom_rows], dtype=int))
    atoms.set_array("type", np.asarray([int(float(raw_type)) if _integer_type_suffix(raw_type) is not None else raw_type
                                        for raw_type in raw_types]))
    if any(mass is not None for mass in masses):
        atoms.set_masses([
            float(mass) if mass is not None else atomic_masses[atomic_numbers[symbol]]
            for mass, symbol in zip(masses, symbols)
        ])
    if any(row["mol"] is not None for row in atom_rows):
        atoms.set_array("mol", np.asarray([row["mol"] or 0 for row in atom_rows], dtype=int))
    if any(row["charge"] is not None for row in atom_rows):
        atoms.set_initial_charges(np.asarray([row["charge"] or 0.0 for row in atom_rows], dtype=float))
    return atoms


def read_custom_lammps_data(
    path: str | Path,
    index: str | int | slice | None = ":",
    atom_style: str | None = None,
    units: str | None = None,
) -> list[Atoms]:
    """Read LAMMPS data files while keeping LAMMPS type ids as display labels.

    Chemical elements require explicit provenance or a physical mass.
    """
    from .lammps_metadata import parse_data, standalone
    path = Path(path)
    meta = parse_data(path.read_text(encoding="utf-8"), atom_style)
    atom_style = meta["style"]
    styles = [atom_style] if atom_style else [None, "full", "atomic", "charge", "molecular"]
    last_error: Exception | None = None
    atoms: Atoms | None = None
    for style in styles:
        try:
            atoms = _read_lammps_data_with_style(path, style)
            break
        except Exception as exc:  # pragma: no cover - exercised through fallback success cases
            last_error = exc
    if atoms is None:
        try:
            atoms = _read_lammps_data_minimal(path)
        except Exception:
            if last_error is not None:
                raise last_error
            raise

    standalone(atoms, meta, units)
    return _select_frames([atoms], index)


def _xyz_frame_sizes(path: Path) -> list[int]:
    """Check record boundaries independently of ASE's stop-at-blank behavior."""
    sizes = []
    with open_with_compression(str(path), "rt") as handle:
        line = handle.readline()
        while line:
            if not line.strip():
                if any(rest.strip() for rest in handle):
                    raise ValueError("Unexpected content after a blank XYZ frame boundary.")
                break
            if not line.strip().isdecimal():
                raise ValueError("Expected an XYZ atom count.")
            count = int(line)
            if not handle.readline():
                raise ValueError("Truncated XYZ frame header.")
            for _ in range(count):
                if not handle.readline().strip():
                    raise ValueError("Missing XYZ atom record.")
            sizes.append(count)
            line = handle.readline()
            # ASE's optional per-frame periodic vectors follow the atom rows.
            for n in range(1, 4):
                if not line.strip() or line.split()[0] != f"VEC{n}":
                    break
                if len(line.split()) != 4:
                    raise ValueError("Invalid XYZ lattice vector.")
                line = handle.readline()
    return sizes


def read_custom_extxyz(path: str | Path, index: str | int | slice | None = ":") -> list[Atoms]:
    """Read extended XYZ files with non-ASE atom type labels such as H_type5."""
    frames: list[Atoms] = []
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        while True:
            first = handle.readline()
            if not first:
                break
            if not first.strip():
                continue
            natoms = int(first.strip())
            comment = handle.readline()
            if not comment:
                raise ValueError("Truncated XYZ frame header.")
            info = key_val_str_to_dict(comment.strip())
            properties = _parse_properties(info.get("Properties", "species:S:1:pos:R:3"))
            rows = [handle.readline().split() for _ in range(natoms)]
            width = sum(cols for _, _, cols in properties)
            if any(len(row) < width for row in rows):
                raise ValueError("Truncated XYZ atom record.")

            columns: dict[str, list[object]] = {name: [] for name, _, _ in properties}
            for row in rows:
                cursor = 0
                for name, kind, cols in properties:
                    raw_values = row[cursor:cursor + cols]
                    cursor += cols
                    columns[name].append(_convert_values(raw_values, kind, cols))

            positions = columns.get("pos", columns.get("positions"))
            raw_labels = (
                columns.get("species")
                or columns.get("symbols")
                or columns.get("atom_type")
                or columns.get("type")
                or columns.get("element")
                or []
            )
            if not raw_labels and positions is not None:
                raw_labels = ["H"] * len(positions)
            raw_masses = columns.get("mass") or columns.get("masses") or []
            masses = raw_masses if len(raw_masses) == len(raw_labels) else [None] * len(raw_labels)
            labels = [display_label_for_atom_type(value, mass) for value, mass in zip(raw_labels, masses)]
            symbols = [base_symbol_for_atom_type(label, mass) for label, mass in zip(labels, masses)]
            atoms = Atoms(symbols=symbols, positions=np.asarray(positions, dtype=float))
            if labels:
                set_atom_labels(atoms, labels)

            lattice = info.get("Lattice")
            if lattice is not None:
                atoms.set_cell(np.asarray(lattice, dtype=float).reshape(3, 3).T)
                atoms.set_pbc(info.get("pbc", [True, True, True]))
            elif "pbc" in info:
                atoms.set_pbc(info["pbc"])

            for key, value in info.items():
                if key not in {"Properties", "Lattice", "pbc"}:
                    atoms.info[key] = value

            for name, values in columns.items():
                if name in {"species", "symbols", "atom_type", "type", "element", "pos", "positions"}:
                    continue
                array = np.asarray(values)
                if name in {"force", "forces"}:
                    atoms.set_array("forces", np.asarray(values, dtype=float))
                elif name in {"mass", "masses"}:
                    atoms.set_masses(np.asarray(values, dtype=float))
                elif name in {"charge", "charges"}:
                    atoms.set_initial_charges(np.asarray(values, dtype=float))
                elif name in {"magmom", "magmoms"}:
                    atoms.set_initial_magnetic_moments(np.asarray(values, dtype=float))
                elif name in {"tag", "tags"}:
                    atoms.set_tags(np.asarray(values, dtype=int))
                else:
                    atoms.set_array(name, array)
            record_stored_result_state(atoms)
            frames.append(atoms)
    return _select_frames(frames, index)


def read_cif_frames(path, index=":"):
    """Keep an explicitly supplied CIF symmetry table authoritative.

    ASE's database does not recognize every expanded H-M spelling (for example
    C 1 c 1). When lookup fails, the file's complete operation table can still
    expand the supplied sites without guessing a group or changing the cell.
    """
    from ase.io.cif import CIFBlock, parse_cif
    from ase.spacegroup.spacegroup import SpacegroupNotFoundError

    frames = []
    for block in parse_cif(str(path)):
        if not block.has_structure():
            continue
        from ase.neighborlist import neighbor_list
        # Check the asymmetric unit too. ASE can merge adjacent sites during
        # symmetry expansion, even if both had unit occupancy.
        raw_sites = block.get_unsymmetrized_structure()
        if len(raw_sites) > 1 and len(neighbor_list("i", raw_sites, 0.01)):
            raise ValueError("CIF asymmetric sites closer than 0.01 Å. Check duplicate sites and occupancy.")
        symbol = block._get_spacegroup_name()
        operations = block._get_sitesym()
        try:
            atoms = block.get_atoms()
        except SpacegroupNotFoundError:
            if not operations:
                raise
            # P1 is only an ASE construction seed. The explicit operation list
            # replaces its rotations/translations; do not report P1 as the
            # crystal's space group in the resulting scientific metadata.
            tags = dict(block.items())
            for key in ('_symmetry_space_group_name_h-m', '_space_group_name_h-m_alt',
                        '_space_group_name_h-m', '_space_group_it_number',
                        '_symmetry_int_tables_number', '_space_group_it_coordinate_system_code',
                        '_symmetry_space_group_setting', '_space_group_crystal_system',
                        '_symmetry_cell_setting'):
                tags.pop(key, None)
            tags['_space_group_it_number'] = 1
            atoms = CIFBlock(block.name, tags).get_atoms()
            atoms.info.pop('spacegroup', None)
            atoms.info['cif_symmetry_source'] = 'explicit-operations'
            atoms.info['cif_symmetry_operations'] = list(operations)
            if symbol:
                atoms.info['cif_spacegroup_symbol'] = symbol
        occupancies = atoms.info.get("occupancy", {})
        if any(len(site) != 1 or not np.isclose(next(iter(site.values())), 1, atol=1e-8, rtol=0)
               for site in occupancies.values()):
            raise ValueError("CIF contains partial or mixed occupancy. Supply an explicit ordered "
                             "model before analysis. A representative element would change the composition.")
        if len(atoms) > 1 and len(neighbor_list("i", atoms, 0.01)):
            raise ValueError("CIF sites closer than 0.01 Å. Check symmetry, coordinate rounding and occupancy.")
        labels = block.get('_atom_site_label')
        kinds = atoms.arrays.get('spacegroup_kinds')
        if labels is not None and kinds is not None:
            atoms.set_array('cif_site_label', np.asarray([str(labels[k]) for k in kinds]))
        frames.append(atoms)
    if not frames:
        raise ValueError('CIF contains no atomic structure with coordinates.')
    return _select_frames(frames, index)


def validate_geometry(atoms: Atoms, frame: int) -> None:
    """Check geometry before publishing any frame, including nonperiodic molecules."""
    for name, values in (("positions", atoms.positions), ("cell", atoms.cell.array),
                         ("cell origin", atoms.get_celldisp())):
        if not np.isfinite(values).all():
            raise ValueError(f"Frame {frame + 1}: {name} must be finite.")


def read_structure_frames(
    path: str | Path,
    index: str | int | slice | None = ":",
    fmt: str | None = None,
    *,
    lammps_units: str | None = None,
) -> list[Atoms]:
    """Validate after format fallback, so a failed check cannot trigger another reader."""
    source = Path(path)
    hint = infer_input_format(source, fmt)
    sizes = None
    if source.is_file() and (hint or filetype(str(source))) in {"xyz", "extxyz"}:
        sizes = _xyz_frame_sizes(source)
    frames = _read_structure_frames(path, index, fmt, lammps_units=lammps_units)
    if not frames:
        raise ValueError("The requested frame selection is empty.")
    if sizes is not None and [len(frame) for frame in frames] != _select_frames(sizes, index):
        raise ValueError("XYZ reader did not return all requested records.")
    for i, atoms in enumerate(frames):
        validate_geometry(atoms, i)
    return frames


def _read_structure_frames(
    path: str | Path,
    index: str | int | slice | None = ":",
    fmt: str | None = None,
    *,
    lammps_units: str | None = None,
) -> list[Atoms]:
    """Read one or more frames through the canonical v_ase input pipeline."""
    source = Path(path)
    resolved_format = resolve_input_format(infer_input_format(source, fmt))
    suffix = source.suffix.lower()
    if resolved_format == 'cif' or (fmt is None and suffix == '.cif'):
        return read_cif_frames(source, index)

    if resolved_format == "lammps-dump-text" or (
        fmt is None and suffix in {".lammpstrj", ".dump"}
    ):
        return read_custom_lammps_dump(
            source, index, units=lammps_units if lammps_units is not None else lammps_units_from_format(fmt),
        )
    if resolved_format == "lammps-data" or (fmt is None and suffix == ".data"):
        return read_custom_lammps_data(source, index, units=lammps_units)

    read_kwargs = {"index": ":" if index is None else index}
    if resolved_format:
        read_kwargs["format"] = resolved_format

    custom_extxyz_allowed = (
        resolved_format in {None, "extxyz", "xyz"}
        and suffix in {".xyz", ".extxyz"}
    )

    def needs_custom_extxyz(frames: list[Atoms]) -> bool:
        if not custom_extxyz_allowed:
            return False
        return any(
            "atom_type" in atoms.arrays
            and any(symbol == "X" for symbol in atoms.get_chemical_symbols())
            for atoms in frames
        )

    try:
        loaded = read(source, **read_kwargs)
    except UnicodeDecodeError:
        # ASE opens text paths in the process locale. Retry UTF-8 titles when
        # a non-UTF-8 Python host calls this reader directly.
        if custom_extxyz_allowed:
            return read_custom_extxyz(source, index)
        if resolved_format != "vasp" and not (resolved_format is None and suffix == ".vasp"):
            raise
        if suffix in {".gz", ".bz2", ".xz"}:
            raise
        with source.open("r", encoding="utf-8-sig") as stream:
            loaded = read(stream, format="vasp", index=read_kwargs["index"])
    except (KeyError, TypeError, ValueError):
        if not custom_extxyz_allowed:
            raise
        return read_custom_extxyz(source, index)

    frames = loaded if isinstance(loaded, list) else [loaded]
    if needs_custom_extxyz(frames):
        return read_custom_extxyz(source, index)
    _apply_vasp_species_block_labels(source, frames, resolved_format, fmt)
    return frames
