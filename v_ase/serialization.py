from functools import lru_cache

import numpy as np
from ase.data import chemical_symbols as ase_chemical_symbols, covalent_radii, vdw_radii
from ase.data.colors import jmol_colors
from ase.constraints import FixAtoms, FixCartesian, FixedLine, FixedPlane, FixScaled, Hookean
from v_ase.atom_scalars import atom_force_unit, atom_force_vectors
from v_ase.io import ATOM_LABEL_ARRAY, atom_labels
from v_ase.results import cached_calculator_results, stored_result_info

try:
    from ase.gui.defaults import defaults as ase_gui_defaults
except Exception:
    ase_gui_defaults = {}

ASE_GUI_RADIUS_SCALE = float(ase_gui_defaults.get("radii_scale", 0.89))


def _constraint_indices(constraint, natoms):
    if not hasattr(constraint, "index"):
        return []
    index = constraint.index
    if isinstance(index, slice):
        return [int(i) for i in np.arange(natoms)[index]]
    return [int(i) for i in np.atleast_1d(index)]


def _as_float_list(values):
    return [float(v) for v in np.asarray(values, dtype=float).tolist()]


def _nonzero_vector(values, fallback):
    vector = np.asarray(values, dtype=float)
    if vector.shape == (3,) and np.linalg.norm(vector) > 1e-12:
        return vector
    return np.asarray(fallback, dtype=float)


def _fix_scaled_visual_constraint(atoms, constraint):
    """Convert ASE FixScaled masks into Cartesian line/plane display guides.

    FixScaled constrains fractional coordinates. If one fractional coordinate
    is fixed, motion is allowed in the plane spanned by the two remaining cell
    vectors. If two are fixed, motion is allowed along the remaining cell
    vector. If all three are fixed, the atom is visually fixed.
    """
    mask = np.asarray(constraint.mask, dtype=bool)
    if mask.shape != (3,):
        return "fixed", None
    allowed = [axis for axis, fixed in enumerate(mask) if not fixed]
    if len(allowed) == 3:
        return None, None
    if len(allowed) == 0:
        return "fixed", None

    cell = np.asarray(atoms.cell.array, dtype=float)
    fallback_axes = np.eye(3)
    cell_vectors = [
        _nonzero_vector(cell[axis] if cell.shape == (3, 3) else fallback_axes[axis], fallback_axes[axis])
        for axis in range(3)
    ]

    if len(allowed) == 1:
        return "line", _as_float_list(cell_vectors[allowed[0]])

    normal = np.cross(cell_vectors[allowed[0]], cell_vectors[allowed[1]])
    if np.linalg.norm(normal) <= 1e-12:
        fixed_axes = [axis for axis, fixed in enumerate(mask) if fixed]
        normal = fallback_axes[fixed_axes[0]] if fixed_axes else fallback_axes[2]
    return "plane", _as_float_list(normal)


def _ase_gui_jmol_hex(atomic_number):
    number = int(atomic_number)
    if number >= len(jmol_colors):
        return "#CCCCCC"
    rgb = jmol_colors[number]
    channels = [max(0, min(255, int(float(value) * 255))) for value in rgb]
    return "#{:02X}{:02X}{:02X}".format(*channels)


def _ase_gui_radius(atomic_number):
    return float(covalent_radii[int(atomic_number)] * ASE_GUI_RADIUS_SCALE)


def _per_atom_values(atoms, getter, fallback):
    try:
        values = getter()
        if values is not None and len(values) == len(atoms):
            return np.asarray(values).tolist()
    except Exception:
        pass
    return fallback


@lru_cache(maxsize=1)
def _element_visual_defaults():
    colors = {}
    radii = {}
    for number, symbol in enumerate(ase_chemical_symbols):
        if number <= 0 or not symbol:
            continue
        colors[symbol] = _ase_gui_jmol_hex(number)
        radii[symbol] = _ase_gui_radius(number)
    return colors, radii


def molecule_id_payload(atoms):
    """JSON-safe positive molecule grouping; zero is an unassigned site."""
    for key in ("mol", "molecule_id", "molecule_ids", "molid", "mol-id"):
        values = atoms.arrays.get(key)
        if values is None:
            continue
        values = np.asarray(values)
        if (values.shape == (len(atoms),) and values.dtype.kind in "iu"
                and np.all(values >= 0) and np.all(values <= 2**53 - 1)):
            return {"molecule_ids": values.tolist(), "molecule_id_source": key}

    return {}


LABEL_APPEARANCE_ARRAY = "vase_use_label_appearance"


def atoms_to_json(atoms):
    """
    Rich serialization of ASE Atoms for professional visualization.
    """
    atomic_numbers = atoms.get_atomic_numbers()
    chemical_symbols = atoms.get_chemical_symbols()
    display_symbols = atom_labels(atoms) if ATOM_LABEL_ARRAY in atoms.arrays else chemical_symbols.copy()
    # Per-element values are looked up once per element, not once per atom:
    # on 200k atoms the per-atom calls were most of the serialization time.
    numbers = atomic_numbers.tolist()
    elements = set(numbers)
    color_of = {number: _ase_gui_jmol_hex(number) for number in elements}
    radius_of = {number: _ase_gui_radius(number) for number in elements}
    bond_radius_of = {number: float(covalent_radii[number]) for number in elements}
    vdw_of = {
        number: None if not np.isfinite(float(vdw_radii[number])) else float(vdw_radii[number])
        for number in elements
    }
    base_colors = [color_of[number] for number in numbers]
    radii = [radius_of[number] for number in numbers]
    cached_element_colors, cached_element_radii = _element_visual_defaults()
    element_colors = dict(cached_element_colors)
    element_radii = dict(cached_element_radii)
    data = {
        "labels": display_symbols,
        # Kept for compatibility with the pre-0.0.78 browser payload.
        "symbols": display_symbols,
        "atom_types": display_symbols,
        "chemical_symbols": chemical_symbols,
        "atomic_numbers": numbers,
        "masses": atoms.get_masses().astype(float, copy=False).tolist(),
        "positions": atoms.positions.tolist(),
        "cell": atoms.get_cell().tolist(),
        "cell_origin": np.asarray(atoms.get_celldisp(), dtype=float).reshape(3).tolist(),
        "pbc": atoms.get_pbc().tolist(),
        "tags": atoms.get_tags().tolist(),
        "charges": _per_atom_values(atoms, atoms.get_initial_charges, [0.0] * len(atoms)),
        "magmoms": _per_atom_values(atoms, atoms.get_initial_magnetic_moments, [0.0] * len(atoms)),
        "forces": [None] * len(atoms),
        "visual": {
            "color_source": "ase.gui.view.View.colors using ase.data.colors.jmol_colors",
            "radius_source": "ase.gui.images.Images.get_radii: ase.data.covalent_radii * 0.89",
            "colors": base_colors,
            "base_colors": base_colors,
            "element_colors": element_colors,
            "element_radii": element_radii,
            "radii": radii,
            "covalent_radii": radii.copy(),
            "bond_radii": [bond_radius_of[number] for number in numbers],
            "vdw_radii": [vdw_of[number] for number in numbers],
            "radius_scale": ASE_GUI_RADIUS_SCALE,
        },
        "constraints": {
            "fixed_indices": [],
            "fixed_cartesian": {},
            "fixed_line": {},
            "fixed_plane": {},
            "hookean": [],
        },
        "metadata": {
            "natoms": len(atoms),
            "units": atoms.info.get("v_ase_position_unit", "angstrom"),
            "has_calculator": atoms.calc is not None,
            "calculator": atoms.calc.__class__.__name__ if atoms.calc else None,
        }
    }

    if "lammps_units" in atoms.info:
        if "masses" not in atoms.arrays:
            data["masses"] = []
            data["metadata"]["simulation_mass_missing"] = True
        data["metadata"]["lammps_units"] = atoms.info["lammps_units"]
        if "masses" not in atoms.arrays:
            data["masses"] = [None]*len(atoms)
        if atoms.info.get("lammps_dump"):
            data["metadata"].update(lammps_dump=True,
                lammps_unknown=bool(np.any(atoms.numbers==0)),
                lammps_unwrapped=bool(atoms.info.get("lammps_unwrapped")),
                lammps_attachment=atoms.info.get("lammps_settings",{}).get("filename"))
            data["lammps_types"] = [str(k) for k in atoms.arrays.get("lammps_type",[])]
    data.update(molecule_id_payload(atoms))
    appearance = atoms.arrays.get(LABEL_APPEARANCE_ARRAY)
    if appearance is not None and appearance.shape == (len(atoms),):
        data["label_appearance"] = appearance.astype(bool).tolist()

    # Extract constraints
    for c in atoms.constraints:
        indices = _constraint_indices(c, len(atoms))
            
        if isinstance(c, FixAtoms):
            data["constraints"]["fixed_indices"].extend([int(i) for i in indices])
        elif isinstance(c, FixCartesian):
            for idx in indices:
                data["constraints"]["fixed_cartesian"][str(idx)] = [bool(v) for v in c.mask.tolist()]
        elif isinstance(c, FixedLine):
            for idx in indices:
                data["constraints"]["fixed_line"][str(idx)] = _as_float_list(c.dir)
        elif isinstance(c, FixedPlane):
            for idx in indices:
                normal = getattr(c, "plane_normal", getattr(c, "dir", None))
                data["constraints"]["fixed_plane"][str(idx)] = _as_float_list(normal)
        elif isinstance(c, FixScaled):
            kind, vector = _fix_scaled_visual_constraint(atoms, c)
            if kind == "fixed":
                data["constraints"]["fixed_indices"].extend([int(i) for i in indices])
            elif kind == "line":
                for idx in indices:
                    data["constraints"]["fixed_line"][str(idx)] = vector
            elif kind == "plane":
                for idx in indices:
                    data["constraints"]["fixed_plane"][str(idx)] = vector
        elif isinstance(c, Hookean):
            item = {
                "spring": float(c.spring),
                "threshold": None if c.threshold is None else float(c.threshold),
                "kind": getattr(c, "_type", "unknown"),
            }
            if c._type == "two atoms":
                item["indices"] = [int(i) for i in c.indices]
            elif c._type == "point":
                item["index"] = int(c.index)
                item["origin"] = _as_float_list(c.origin)
            elif c._type == "plane":
                item["index"] = int(c.index)
                item["plane"] = _as_float_list(c.plane)
            data["constraints"]["hookean"].append(item)

    data["constraints"]["fixed_indices"] = list(set(data["constraints"]["fixed_indices"]))
    
    results = cached_calculator_results(atoms)
    energy = results.get("energy", stored_result_info(atoms, "energy"))
    if np.isscalar(energy) and isinstance(energy, (int, float, np.number)) and np.isrealobj(energy):
        if np.isfinite(energy):
            data["metadata"]["energy"] = float(energy)
    forces = atom_force_vectors(atoms, calculator_results=results)
    if forces is not None:
        data["metadata"]["force_units"] = atom_force_unit(atoms)
        data["metadata"]["force_convention"] = "raw"
        finite = np.isfinite(forces)
        data["forces"] = forces.tolist() if finite.all() else np.where(finite, forces, None).tolist()

    return data
