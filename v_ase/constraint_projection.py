"""Cartesian intersections for overlapping ASE linear constraints."""

from copy import copy, deepcopy

import numpy as np
from ase import Atoms


def _intersect_constraints(atoms):
    """Use one orthogonal Cartesian projection per multiply constrained site."""
    from ase.constraints import FixAtoms, FixCartesian, FixScaled, FixedLine, FixedPlane
    if len(atoms.constraints) < 2:
        return
    normals, others = {}, []
    for c in atoms.constraints:
        if isinstance(c, FixAtoms):
            matrix = np.eye(3)
        elif isinstance(c, FixCartesian):
            matrix = np.eye(3)[c.mask]
        elif isinstance(c, FixScaled):
            matrix = np.linalg.inv(atoms.cell.complete()).T[c.mask]
        elif isinstance(c, FixedLine):
            matrix = np.eye(3) - np.outer(c.dir, c.dir)
        elif isinstance(c, FixedPlane):
            matrix = np.atleast_2d(c.dir)
        else:
            others.append(c)
            continue
        if isinstance(c, FixScaled) and len(matrix):
            # Reciprocal normals have inverse-length units. Normalize before
            # combining them with Cartesian unit vectors in a rank test.
            matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
        if len(matrix):
            for i in c.get_indices():
                if not -len(atoms) <= i < len(atoms):
                    raise ValueError("Constraint index outside the structure.")
                normals.setdefault(int(i) % len(atoms), []).append(matrix)
    if not any(len(rows) > 1 for rows in normals.values()):
        return
    fixed = []
    for i, rows in normals.items():
        matrix = np.vstack(rows)
        _, singular, vt = np.linalg.svd(matrix, full_matrices=True)
        rank = int(np.count_nonzero(singular > 1e-10 * singular[0]))
        if rank == 3:
            fixed.append(i)
        elif rank == 2:
            others.append(FixedLine(int(i), vt[-1]))
        elif rank == 1:
            others.append(FixedPlane(int(i), vt[0]))
    atoms.set_constraint(others + ([FixAtoms(indices=fixed)] if fixed else []))


def _projection_view(atoms):
    # A shallow view shares positions and the calculator. Only its constraint
    # list changes. In particular no observer can see temporary constraints.
    view = copy(atoms)
    _intersect_constraints(view)
    return view


def set_projected_positions(atoms, positions, apply_constraint=True):
    if not apply_constraint or len(atoms.constraints) < 2:
        target = atoms
    else:
        target = _projection_view(atoms)
    if isinstance(target, _EditorAtoms):
        return Atoms.set_positions(target, positions, apply_constraint=apply_constraint)
    return target.set_positions(positions, apply_constraint=apply_constraint)


class _EditorAtoms(Atoms):
    """Keep the original ASE definitions for editing and project persistence."""

    def set_positions(self, newpositions, apply_constraint=True):
        set_projected_positions(self, newpositions, apply_constraint)

    def get_forces(self, apply_constraint=True, md=False):
        if not apply_constraint or md or len(self.constraints) < 2:
            return super().get_forces(apply_constraint=apply_constraint, md=md)
        return Atoms.get_forces(_projection_view(self))

    def get_number_of_degrees_of_freedom(self):
        return Atoms.get_number_of_degrees_of_freedom(_projection_view(self))


def editor_copy(atoms):
    """Like ASE Atoms.copy(), retaining custom arrays and user subclasses."""
    if type(atoms) is not Atoms or len(atoms.constraints) < 2:
        return atoms.copy()
    result = _EditorAtoms(cell=atoms.cell, pbc=atoms.pbc, info=atoms.info,
                          celldisp=atoms.get_celldisp().copy())
    result.arrays = {name: value.copy() for name, value in atoms.arrays.items()}
    result.set_constraint(deepcopy(atoms.constraints))
    return result
