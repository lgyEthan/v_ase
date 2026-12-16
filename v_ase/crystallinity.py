"""Continuous local order for a single ASE frame. No phase labels or fitted cutoffs."""

from __future__ import annotations

import importlib.util
import math
import json
from pathlib import Path
import subprocess
import sys
from numbers import Integral, Real

import numpy as np
from scipy.spatial import cKDTree

METHODS = ("averaged", "steinhardt", "coherence", "ptm")
NEIGHBORS = ("nearest", "cutoff", "voronoi", "area")
MAX_EDGES = 2_000_000
TIE_ATOL, TIE_RTOL = 1e-7, 2e-6  # Angstrom and dimensionless


def _bundled_ptm():
    root = Path(sys.prefix).resolve()
    return (root / "v_ase-desktop-runtime.json").is_file() and (
        root / "ptm" / "mdapy"
    ).is_dir()


def capabilities():
    return {
        "freud": importlib.util.find_spec("freud") is not None,
        "mdapy": _bundled_ptm() or importlib.util.find_spec("mdapy") is not None,
    }


def _geometry(atoms):
    cell = np.asarray(atoms.cell, float)
    p = np.asarray(atoms.positions, float)
    if len(p) > MAX_EDGES // 2:
        raise ValueError("Too many sites for a local order map.")
    if not len(p) or not np.isfinite(p).all() or not np.isfinite(cell).all():
        raise ValueError("Load finite coordinates and a finite cell.")
    if not np.all(atoms.pbc) or abs(np.linalg.det(cell)) < 1e-10:
        raise ValueError("Local crystallinity requires a fully periodic 3D cell.")
    return p, cell


def _unique(tree, x):
    if tree.query(x, k=2)[0][:, 1].min() < 1e-8:
        raise ValueError("Overlapping periodic sites have no bond direction.")


def _shell(atoms, kind, k, cutoff):
    """Orthogonal fast path. General boxes use ASE's image-resolved search."""
    from ase.geometry import minkowski_reduce
    from ase.neighborlist import neighbor_list

    p, h = _geometry(atoms)
    n = len(p)
    if n > MAX_EDGES // (k + 1 if kind == "nearest" else 1):
        raise ValueError("Too many neighbor pairs. Use a smaller system.")
    nearest = kind == "nearest"
    ortho = atoms.cell.orthorhombic
    if ortho:
        lengths = np.abs(np.diag(h))
        x = np.mod(p, lengths)
        x[x >= lengths] = 0.0
        tree = cKDTree(x, boxsize=lengths)
        _unique(tree, x)
        if nearest and n >= k + 2:
            dist, ids = tree.query(x, k=k + 2)
            bound = dist[:, k]
            tol = TIE_ATOL + TIE_RTOL * bound
            if np.all(bound + tol < lengths.min() / 2):
                tied = dist[:, k + 1] <= bound + tol
                keep = np.flatnonzero(~tied)
                i, j = np.repeat(keep, k), ids[keep, 1 : k + 1].ravel()
                weight = np.ones(len(i))
                if tied.any():
                    centers = np.flatnonzero(tied)
                    radius = np.nextafter((bound + tol)[centers], np.inf)
                    sizes = tree.query_ball_point(
                        x[centers], radius, return_length=True
                    )
                    if sizes.sum() + len(i) > MAX_EDGES:
                        raise ValueError(
                            "Too many tied neighbors. Check for duplicate sites."
                        )
                    rows = tree.query_ball_point(x[centers], radius)
                    ti = np.repeat(centers, sizes)
                    tj = np.concatenate(rows)
                    ti, tj = ti[ti != tj], tj[ti != tj]
                    dv = x[tj] - x[ti]
                    dv -= np.rint(dv / lengths) * lengths
                    inside = np.linalg.norm(dv, axis=1) < (bound - tol)[ti]
                    slots = k - np.bincount(ti[inside], minlength=n)
                    size = np.bincount(ti[~inside], minlength=n)
                    if (size[centers] < slots[centers]).any():
                        raise ValueError("A shell was numerically unresolved.")
                    edge = np.ones(len(ti))
                    ring = ti[~inside]
                    edge[~inside] = slots[ring] / size[ring]
                    i, j, weight = np.r_[i, ti], np.r_[j, tj], np.r_[weight, edge]
                vec = x[j] - x[i]
                vec -= np.rint(vec / lengths) * lengths
                return i, j, vec, weight, tied
        if not nearest and cutoff < lengths.min() / 2:
            count = tree.query_ball_point(x, cutoff, return_length=True)
            if count.sum() - n > MAX_EDGES:
                raise ValueError("Reduce the distance cutoff.")
            pairs = tree.query_pairs(cutoff, output_type="ndarray")
            i, j = pairs.T
            i, j = np.r_[i, j], np.r_[j, i]
            v = x[j] - x[i]
            v -= np.rint(v / lengths) * lengths
            ok = np.linalg.norm(v, axis=1) < cutoff
            return i[ok], j[ok], v[ok], np.ones(ok.sum()), np.zeros(n, bool)
    # Small periodic cells can contain multiple real images of the same site.
    reduced, _ = minkowski_reduce(h)
    volume = abs(np.linalg.det(reduced))
    radius = (
        1.3 * (3 * (k + 1) * volume / (4 * math.pi * n)) ** (1 / 3)
        if nearest
        else cutoff
    )
    work = atoms.copy()
    work.set_cell(reduced, scale_atoms=False)
    work.wrap()
    for _ in range(16):
        if n * n * (4 * math.pi / 3) * radius**3 / volume > 3 * MAX_EDGES:
            raise ValueError("Neighbor search too large. Reduce the cutoff or k.")
        i, j, v, r = neighbor_list("ijDd", work, radius, max_nbins=100000)
        if len(i) > MAX_EDGES:
            raise ValueError("Too many neighbor pairs. Reduce the cutoff or k.")
        if np.any(r < 1e-8):
            raise ValueError("Overlapping periodic sites have no bond direction.")
        if not nearest:
            return i, j, v, np.ones(len(i)), np.zeros(n, bool)
        counts = np.bincount(i, minlength=n)
        if counts.min() >= k:
            order = np.lexsort((r, i))
            boundary = r[order[np.cumsum(counts) - counts + k - 1]]
            tol = TIE_ATOL + TIE_RTOL * boundary
            if (boundary + tol < radius).all():
                inner = r < (boundary - tol)[i]
                equal = np.abs(r - boundary[i]) <= tol[i]
                remaining = k - np.bincount(i[inner], minlength=n)
                size = np.bincount(i[equal], minlength=n)
                if np.any(size < remaining):
                    raise ValueError("A shell was numerically unresolved.")
                keep = inner | equal
                # Divide the remaining k slots among *all* tied directions.
                weights = np.where(inner, 1.0, (remaining / size)[i])
                return i[keep], j[keep], v[keep], weights[keep], size > remaining
        radius *= 1.6
    raise ValueError("Cannot resolve the first k neighbors in this cell.")


def _canonical(atoms):
    from ase.cell import Cell
    from ase.geometry import minkowski_reduce

    p, h = _geometry(atoms)
    h = h.copy()
    if np.linalg.det(h) < 0:
        h[[0, 1]] = h[[1, 0]]
    reduced, _ = minkowski_reduce(h)
    lower, _ = Cell(reduced).standard_form("lower")
    s = p @ np.linalg.inv(reduced)
    xyz = (s - np.floor(s + 0.5)) @ lower.array
    if len(np.unique(xyz.astype(np.float32), axis=0)) != len(p):
        raise ValueError("Check for coincident sites.")
    return xyz, lower.array


def _voronoi(atoms, weighted):
    try:
        import freud
    except ImportError as exc:
        raise ValueError("Voronoi neighbors require freud-analysis.") from exc
    if len(atoms) > MAX_EDGES // 24:
        raise ValueError("Use a smaller structure for Voronoi analysis.")
    p, h = _canonical(atoms)
    box = freud.box.Box.from_matrix(h.T)
    vor = freud.locality.Voronoi().compute((box, p))
    nl = vor.nlist
    area = np.asarray(nl.weights, dtype=float)
    if (
        not np.isclose(sum(vor.volumes), box.volume, rtol=2e-5)
        or not np.isfinite(area).all()
        or np.any(area <= 0)
    ):
        raise ValueError("Invalid periodic tessellation. Check the cell and positions.")
    return (
        nl.query_point_indices.astype(int),
        nl.point_indices.astype(int),
        np.array(nl.vectors, dtype=float),
        area if weighted else np.ones(len(area)),
        np.zeros(len(p), bool),
    )


def _ptm(atoms):
    if len(atoms) < 19:
        raise ValueError("Use a larger supercell for PTM (at least 19 atoms).")
    p, h = _canonical(atoms)
    if _bundled_ptm():
        # Keep the NumPy 2 dependency out of the Python 3.11 scientific stack.
        worker = Path(__file__).with_name("_ptm_worker.py")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-S", str(worker)],
                input=json.dumps([p.tolist(), h.tolist()], allow_nan=False).encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
                timeout=120,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            code, values = json.loads(proc.stdout)
            code, values = np.asarray(code, int), np.asarray(values, float)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise ValueError(
                "PTM could not analyze this cell in the isolated runtime."
            ) from exc
    else:
        from ._ptm_worker import match

        try:
            code, values = match(p, h)
        except ImportError as exc:
            raise ValueError("PTM requires mdapy 2.2.1.") from exc
    return dict(values=values, templates=code, tied=np.zeros(len(p), bool), counts=None)


def _moments(n, degree, i, vec, w):
    """Real orthonormal basis scaled by sqrt(4 pi/(2l+1))."""
    from numpy.polynomial.legendre import Legendre

    length = np.linalg.norm(vec, axis=1)
    if np.any(length <= 0) or not np.isfinite(length).all():
        raise ValueError("Check for overlapping sites.")
    x, y, z = (vec / length[:, None]).T
    poly = Legendre.basis(degree)
    q = np.zeros((n, 2 * degree + 1))
    q[:, 0] = np.bincount(i, w * poly(z), minlength=n)
    power = np.ones(len(w), complex)
    for m in range(1, degree + 1):
        power *= -(x + 1j * y)
        scale = math.sqrt(2 * math.factorial(degree - m) / math.factorial(degree + m))
        a = w * scale * power * poly.deriv(m)(z)
        q[:, 2 * m - 1] = np.bincount(i, a.real, minlength=n)
        q[:, 2 * m] = np.bincount(i, a.imag, minlength=n)
    return q


def local_crystallinity(
    atoms, *, method="averaged", neighbors="nearest", degree=6, k=7, cutoff=3.5
):
    """Return per-site order for one periodic host frame in ASE order.

    The two averaging stages operate on vectors. Invalid sites are NaN.
    Counts are actual directions, including all ties and periodic images.
    """
    if method not in METHODS or neighbors not in NEIGHBORS:
        raise ValueError("Unknown order method or neighbor definition.")
    if method == "ptm":
        return _ptm(atoms)
    for name, value, upper in (("degree", degree, 12), ("k", k, 64)):
        if (
            isinstance(value, bool)
            or not isinstance(value, Integral)
            or not 1 <= value <= upper
        ):
            raise ValueError(f"{name} must be an integer between 1 and {upper}.")
    if not isinstance(cutoff, Real) or isinstance(cutoff, bool) or not 0 < cutoff <= 50:
        raise ValueError("Cutoff must be in (0, 50] Å.")
    n = len(atoms)
    i, j, v, weight, tied = (
        _shell(atoms, neighbors, k, cutoff)
        if neighbors in ("nearest", "cutoff")
        else _voronoi(atoms, neighbors == "area")
    )
    counts = np.bincount(i, minlength=n)
    mass = np.bincount(i, weight, minlength=n)
    w = weight / mass[i]
    q = _moments(n, degree, i, v, w)
    length = np.linalg.norm(q, axis=1)
    values = length.copy()
    if method == "averaged":
        # For nearest and cutoff the central atom has weight 1.
        # Voronoi variants give it weight 1/2, as defined in the manual.
        area = neighbors in ("area", "voronoi")
        a = w if area else weight
        mean = q.copy()
        for start in range(0, len(i), 32768):
            s = slice(start, start + 32768)
            np.add.at(mean, i[s], a[s, None] * q[j[s]])
        mean /= 2 if area else (1 + mass[:, None])
        values = np.linalg.norm(mean, axis=1)
    elif method == "coherence":
        good = length > 1e-12
        unit = q / np.where(good, length, 1)[:, None]
        dot = np.empty(len(i))
        for start in range(0, len(i), 32768):
            s = slice(start, start + 32768)
            dot[s] = np.einsum("ij,ij->i", unit[i[s]], unit[j[s]])
        denom = np.bincount(i, w * good[j], minlength=n)
        values = np.divide(
            np.bincount(i, w * dot * good[j], minlength=n),
            denom,
            out=np.full(n, np.nan),
            where=good & (denom > 0),
        )
        values = np.clip(values, -1, 1)
    values[counts == 0] = np.nan
    return dict(values=values, tied=tied, counts=counts, templates=None)


def inspect_shells(atoms, max_rank=16):
    """Median rank distances and median within-site gaps in Angstrom."""
    i, _, v, _, _ = _shell(atoms, "nearest", max_rank + 1, None)
    r = np.linalg.norm(v, axis=1)
    counts = np.bincount(i)
    first = np.cumsum(counts) - counts
    distances = r[np.lexsort((r, i))][first[:, None] + np.arange(max_rank + 1)]
    return dict(
        radii=np.median(distances[:, :-1], axis=0).tolist(),
        gaps=np.median(np.diff(distances, axis=1), axis=0).tolist(),
    )


def describe_frame(atoms, index, options, *, detail=True):
    result = local_crystallinity(atoms, **options)
    vals = result["values"]
    ok = vals[np.isfinite(vals)]
    q = np.percentile(ok, [25, 50, 75]).tolist() if len(ok) else [None] * 3
    out = dict(
        frame=index,
        n=len(vals),
        valid=len(ok),
        ties=int(result["tied"].sum()),
        mean=float(ok.mean()) if len(ok) else None,
        q25=q[0],
        median=q[1],
        q75=q[2],
    )
    if detail:
        for key, array in result.items():
            out[key] = (
                None
                if array is None
                else (
                    [float(v) if np.isfinite(v) else None for v in array]
                    if key == "values"
                    else array.tolist()
                )
            )
    return out
