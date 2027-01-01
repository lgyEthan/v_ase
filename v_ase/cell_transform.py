"""Reorient ASE structures using the conventional lower-triangular cell."""

from __future__ import annotations

from copy import deepcopy
from math import hypot
from numbers import Integral

import numpy as np
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
from ase.constraints import (
    FixAtoms,
    FixBondLengths,
    FixCartesian,
    FixCom,
    FixLinearTriatomic,
    FixScaled,
    FixedLine,
    FixedPlane,
    Hookean,
)

from .repulsion import copy_calculator, is_vase_repulsion_calculator
from .results import discard_stored_results
from .session import copy_atoms_with_calc


def _canonical_basis(cell: np.ndarray, pbc: np.ndarray) -> tuple[np.ndarray, np.ndarray, bool]:
    a, b, c = cell
    length_a = hypot(*a)
    length_b = hypot(*b)
    if length_a == 0 or length_b == 0:
        raise ValueError("Cell vectors a and b must be nonzero and span a plane.")
    axis_x = a / length_a
    normal = np.cross(axis_x, b / length_b)
    sin_gamma = hypot(*normal)
    if sin_gamma == 0:
        raise ValueError("Cell vectors a and b are parallel and cannot define the xy plane.")
    axis_z = normal / sin_gamma
    axis_y = np.cross(axis_z, axis_x)

    # These projections are the lengths-and-angles construction expressed
    # without acos/cos or a subtraction of squared lengths for c_z.
    length_c = hypot(*c)
    height = 0.0
    if length_c == 0:
        if pbc[2]:
            raise ValueError("A missing c vector requires a nonperiodic third axis.")
    else:
        terms = (c / length_c) * axis_z
        projection = float(np.sum(terms))
        if abs(projection) <= 8 * np.finfo(float).eps * np.sum(np.abs(terms)):
            raise ValueError("Cell vector c must be distinguishable from the plane spanned by a and b.")
        height = length_c * projection

    reflected = height < 0
    if reflected:
        axis_z = -axis_z
    transform = np.column_stack((axis_x, axis_y, axis_z))
    target = np.array([
        [length_a, 0, 0],
        [b @ axis_x, length_b * sin_gamma, 0],
        [c @ axis_x, c @ axis_y, abs(height)],
    ])
    return target, transform, reflected


def _affine_cell_change(atoms, cell):
    """Preserve fractional coordinates relative to the box origin, including velocities."""
    if atoms.cell.rank != 3 or np.linalg.matrix_rank(atoms.cell.array) != 3:
        raise ValueError("Scaling positions needs a nonsingular source cell.")
    transform = np.linalg.solve(atoms.cell.array, cell)
    normals = np.linalg.inv(transform).T
    constraints = []
    for c in atoms.constraints:
        if isinstance(c, (FixAtoms, FixScaled, FixCom)):
            constraints.append(deepcopy(c))
        elif isinstance(c, FixedLine):
            constraints.append(FixedLine(c.index, c.dir @ transform))
        elif isinstance(c, FixedPlane):
            constraints.append(FixedPlane(c.index, c.dir @ normals))
        elif isinstance(c, FixCartesian):
            free = np.flatnonzero(~c.mask)
            if len(free) == 1:
                constraints.append(FixedLine(c.index, transform[free[0]]))
            elif len(free) == 2:
                constraints.append(FixedPlane(c.index, normals[np.flatnonzero(c.mask)[0]]))
            else:
                constraints.append(deepcopy(c))
        else:
            raise ValueError(f"Cannot safely scale {type(c).__name__} with a changed cell.")
    updated = atoms.copy()
    origin = np.asarray(atoms.get_celldisp()).reshape(3)
    updated.set_cell(cell, scale_atoms=False)
    updated.positions[:] = origin + (atoms.positions - origin) @ transform
    updated.set_constraint(constraints)
    moments = atoms.arrays.get("initial_magmoms")
    if moments is not None and moments.shape == (len(atoms), 3):
        # A spatial isometry acts on axial vectors by det(Q) Q. General
        # strain supplies no rule for reorienting noncollinear spins.
        if not np.allclose(transform.T @ transform, np.eye(3), rtol=0, atol=1e-10):
            raise ValueError("Cannot infer vector magnetic moments under strain. "
                             "Remove them before scaling and supply the new moments explicitly.")
        updated.set_initial_magnetic_moments(np.sign(np.linalg.det(transform)) * moments @ transform)
    if atoms.has("momenta"):
        updated.set_momenta(atoms.get_momenta() @ transform, apply_constraint=False)
    if not np.isfinite(updated.positions).all() or not np.isfinite(updated.get_momenta()).all():
        raise ValueError("Cell scaling exceeds floating-point range.")
    discard_stored_results(updated)
    return updated


def _aligned_constraints(atoms, transform, shifts):
    updated = []
    axes_changed = not np.array_equal(transform, np.eye(3))
    for constraint in atoms.constraints:
        if isinstance(constraint, (FixAtoms, FixScaled, FixCom, FixBondLengths, FixLinearTriatomic)):
            updated.append(deepcopy(constraint))
        elif isinstance(constraint, FixedLine):
            updated.append(FixedLine(constraint.index, constraint.dir @ transform))
        elif isinstance(constraint, FixedPlane):
            updated.append(FixedPlane(constraint.index, constraint.dir @ transform))
        elif isinstance(constraint, FixCartesian):
            free = np.flatnonzero(~constraint.mask)
            if axes_changed and len(free) == 1:
                updated.append(FixedLine(constraint.index, transform[free[0]]))
            elif axes_changed and len(free) == 2:
                fixed = np.flatnonzero(constraint.mask)
                updated.append(FixedPlane(constraint.index, transform[fixed[0]]))
            else:
                updated.append(deepcopy(constraint))
        elif isinstance(constraint, Hookean):
            options = {"rt": constraint.threshold, "k": constraint.spring}
            if constraint._type == "two atoms":
                updated.append(Hookean(*map(int, constraint.indices), **options))
            elif constraint._type == "point":
                anchor = constraint.origin @ transform + shifts[constraint.index]
                updated.append(Hookean(int(constraint.index), anchor, **options))
            elif constraint._type == "plane":
                normal = np.asarray(constraint.plane[:3]) @ transform
                # A Hookean plane does not use MIC. Follow the constrained
                # atom's selected lattice image to keep its effective anchor.
                offset = constraint.plane[3] - shifts[constraint.index] @ normal
                updated.append(Hookean(int(constraint.index), [*normal, offset], **options))
            else:
                raise ValueError("Cannot safely reorient this Hookean constraint.")
        else:
            name = type(constraint).__name__
            raise ValueError(f"Cannot safely reorient the {name} constraint.")
    return updated


def _align_cell(model: Atoms, decimals: int | None) -> tuple[Atoms, bool]:
    if not isinstance(model, Atoms):
        raise TypeError("to_new_cell expects an ASE Atoms object.")
    if decimals is not None and (isinstance(decimals, bool) or not isinstance(decimals, Integral)):
        raise ValueError("decimals must be an integer or None.")

    cell = model.cell.array
    origin = np.asarray(model.get_celldisp(), dtype=float).reshape(3)
    if not all(np.all(np.isfinite(value)) for value in (cell, model.positions, origin)):
        raise ValueError("Cell, positions and cell origin must contain only finite coordinates.")
    slab = not np.any(cell[2]) and not model.pbc[2]
    canonical = (
        not np.any(np.triu(cell, k=1)) and np.all(np.diag(cell)[:2] > 0)
        and (cell[2, 2] > 0 or slab)
    )
    if canonical:
        target, transform, reflected = cell.copy(), np.eye(3), False
    else:
        target, transform, reflected = _canonical_basis(cell, model.pbc)
    if decimals is not None:
        digits = int(decimals)
        with np.errstate(over="ignore", invalid="ignore"):
            rounded = np.round(target, digits) if -308 <= digits <= 308 else None
        if rounded is None or not np.all(np.isfinite(rounded)):
            try:
                rounded = np.array([[round(float(value), digits) for value in row] for row in target])
            except OverflowError as exc:
                raise ValueError("Rounding the cell exceeded floating-point range. Use decimals=None.") from exc
        target = rounded
    if not np.all(np.isfinite(target)):
        raise ValueError("The aligned cell is outside floating-point range.")
    required_axes = np.any(cell != 0, axis=1)
    if np.any(np.diag(target)[required_axes] <= 0):
        raise ValueError("The aligned cell lost a lattice dimension. Use decimals=None to avoid rounding.")

    try:
        unwrapped = model.cell.scaled_positions(model.positions - origin)
        scaled = unwrapped.copy()
        scaled[:, model.pbc] %= 1.
        scaled[:, model.pbc] %= 1.
    except np.linalg.LinAlgError as exc:
        raise ValueError("The cell cannot define unique scaled coordinates.") from exc
    if not np.all(np.isfinite(scaled)):
        raise ValueError("The cell cannot define finite scaled coordinates.")
    if np.array_equal(target, cell) and np.array_equal(scaled, unwrapped):
        updated = copy_atoms_with_calc(model, attach_default=False)
        if not isinstance(model.calc, SinglePointCalculator) and not is_vase_repulsion_calculator(model.calc):
            updated.calc = None
        updated.info = deepcopy(updated.info)
        return updated, reflected

    updated = model.copy()
    updated.info = deepcopy(model.info)
    updated.set_cell(target, apply_constraint=False)
    # ASE completes a rank-two cell to carry Cartesian slab height while
    # retaining a zero lattice row and the original PBC in the stored cell.
    updated.set_scaled_positions(scaled)
    rotated_origin = origin @ transform
    updated.positions[:] += rotated_origin
    if not all(np.all(np.isfinite(value)) for value in (updated.positions, rotated_origin)):
        raise ValueError("The aligned positions or cell origin exceeded floating-point range.")
    updated.set_celldisp(rotated_origin)
    shifts = (scaled - unwrapped) @ updated.cell.complete().array
    updated.set_constraint(_aligned_constraints(model, transform, shifts))
    # Use raw arrays so committing a rigid frame change does not project
    # momenta through constraints a second time.
    if model.has("momenta"):
        updated.set_momenta(model.get_momenta() @ transform, apply_constraint=False)
    moments = model.arrays.get("initial_magmoms")
    if moments is not None and moments.shape == (len(model), 3):
        updated.set_initial_magnetic_moments(((-1 if reflected else 1) * moments) @ transform)
    discard_stored_results(updated)
    if is_vase_repulsion_calculator(model.calc) and not any(bound is not None for bound in model.calc.region):
        updated.calc = copy_calculator(model.calc)
    return updated, reflected


def to_new_cell(model: Atoms, decimals: int | None = 13) -> Atoms:
    """Copy a structure into a lower-triangular cell, wrapping ASE scaled positions.

    The first vector points along positive x and the second lies in the xy
    plane with positive y. The third has nonnegative z, so a left-handed cell
    is reflected. A slab may have a missing, nonperiodic third vector.
    Set decimals=None to skip rounding the cell entries. Cartesian momenta,
    noncollinear magnetic moments, the cell origin and supported constraints
    follow the coordinate transform. A geometry change invalidates stored
    calculator results and known geometry-bound metadata. Most live calculators
    are detached from the new structure, following ASE's copy convention.
    """
    return _align_cell(model, decimals)[0]
