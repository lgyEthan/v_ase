"""Coordination-site analysis. Coordinates here are relative to the center in Å."""

from collections import Counter, defaultdict
import math

import numpy as np
from ase.data import covalent_radii
from scipy.spatial import ConvexHull, QhullError, cKDTree

# Pauling electronegativities (Z=1..103), as tabulated in pymatgen 2025.10.7.
# Unknown values leave the chemical weight unchanged.
_PAULING = np.fromstring("""
nan 2.2 nan 0.98 1.57 2.04 2.55 3.04 3.44 3.98 nan
0.93 1.31 1.61 1.9 2.19 2.58 3.16 nan 0.82 1.0
1.36 1.54 1.63 1.66 1.55 1.83 1.88 1.91 1.9 1.65
1.81 2.01 2.18 2.55 2.96 3.0 0.82 0.95 1.22 1.33
1.6 2.16 1.9 2.2 2.28 2.2 1.93 1.69 1.78 1.96
2.05 2.1 2.66 2.6 0.79 0.89 1.1 1.12 1.13 1.14
1.13 1.17 1.2 1.2 1.1 1.22 1.23 1.24 1.25 1.1
1.27 1.3 1.5 2.36 1.9 2.2 2.2 2.28 2.54 2.0
1.62 2.33 2.02 2.0 2.2 2.2 0.7 0.9 1.1 1.3
1.5 1.38 1.36 1.28 1.3 1.3 1.3 1.3 1.3 1.3 1.3 1.3 1.3
""", sep=' ')
# Neutral Cordero radii. pymatgen's neutral table differs from ASE for four elements.
_NEUTRAL = covalent_radii[:97].copy()
_NEUTRAL[[6, 25, 26, 27]] = [.73, 1.50, 1.42, 1.38]


def voronoi_faces(hits):
    """Return (required search radius, faces). A missing radius means an open cell.

    The bisectors are x · (2r/|r|²) <= 1. The polar hull of the scaled
    position vectors yields the Voronoi vertices without fictitious box sites.
    An omitted site cannot cut a cell if it is farther than twice the maximum
    vertex distance. Caller must check this before accepting any face.
    """
    if len(hits) < 4:
        return None, []
    points = np.array([h[2] for h in hits])
    if cKDTree(points).query_pairs(1e-9):
        raise ValueError('Coincident sites make Voronoi neighbors ambiguous. Resolve duplicate positions first.')
    dual = 2 * points / np.sum(points**2, axis=1)[:, None]
    try:
        hull = ConvexHull(dual)
    except QhullError:
        return None, []
    offsets = hull.equations[:, 3]
    if np.any(offsets >= -1e-12):
        return None, []
    vertices = -hull.equations[:, :3] / offsets[:, None]
    radius = 2 * np.linalg.norm(vertices, axis=1).max()
    incidence = defaultdict(list)
    for face, triangle in enumerate(hull.simplices):
        for i in triangle:
            incidence[i].append(face)
    faces = []
    for i, indices in incidence.items():
        # Coplanar dual triangles can repeat a Voronoi vertex.
        polygon = vertices[indices]
        mid = polygon.mean(axis=0)
        rel = polygon - mid
        axis = rel[np.argmax(np.linalg.norm(rel, axis=1))]
        normal = points[i] / hits[i][3]
        order = np.argsort(np.arctan2(rel @ np.cross(normal, axis), rel @ axis))
        a = polygon[order]
        b = np.roll(a, -1, axis=0)
        area = .5 * abs(np.cross(a - mid, b - mid).sum(axis=0) @ normal)
        if area < 1e-12:
            continue
        # Oriented solid angle of a fan triangulated about the face centroid.
        a = a / np.linalg.norm(a, axis=1)[:, None]
        b = np.roll(a, -1, axis=0)
        u = mid / np.linalg.norm(mid)
        angle = 2 * np.arctan2(np.cross(a, b) @ u, 1 + (a+b) @ u + (a*b).sum(axis=1))
        faces.append((hits[i], float(abs(angle.sum())), float(area)))
    if not math.isclose(sum(x[1] for x in faces), 4*math.pi, abs_tol=1e-7):
        raise ValueError('Could not resolve a closed Voronoi cell. Inspect near-coincident sites.')
    return float(radius), faces


def crystal_neighbors(faces, numbers, center):
    """Modal neutral-site CrystalNN, Pan et al. (2021), DOI 10.1021/acs.inorgchem.0c02996.

    Work on the whole environment *before* ligand/bond filters. ASE partial
    charges are not formal oxidation states. Keep the CN distribution for audit.
    """
    z = numbers[center]
    other = numbers[[h[0] for h, _, _ in faces]]
    if not 1 <= z <= 96 or np.any((other < 1) | (other > 96)):
        raise ValueError('CrystalNN needs known neutral radii (H through Cm). Use Voronoi or a manual cutoff.')
    angles = np.array([f[1] for f in faces])
    areas = np.array([f[2] for f in faces])
    difference = np.nan_to_num(np.abs(_PAULING[z] - _PAULING[other]))
    scores = angles**2 / areas * (1 + 3 * np.sqrt(difference / 3.3))
    gaps = np.array([f[0][3] for f in faces]) - (_NEUTRAL[z] + _NEUTRAL[other])
    taper = np.cos(np.pi * np.clip(gaps - .5, 0, .5))**2
    weights = [round(float(w), 3) for w in taper * scores / scores.max()]
    # Area of a normalized quarter disk to the left of each weight.
    def integral(x):
        return (math.asin(x) + x * math.sqrt(1 - x*x)) * 2 / math.pi
    distribution = {}
    by_cn = {0: []}
    previous = 0.
    for threshold in sorted(set(weights) - {0.}):
        selected = [entry[0] for entry, w in zip(faces, weights) if w >= threshold]
        boundary = integral(threshold)
        distribution[len(selected)] = boundary - previous
        by_cn[len(selected)] = selected
        previous = boundary
    if previous < 1:
        distribution[0] = 1 - previous
    mode = max(distribution, key=distribution.get)
    return by_cn[mode], {'crystalCN': mode, 'cnWeights': {str(k): v for k, v in distribution.items()}}


def site_metrics(record, hits):
    """Baur distortion over neighbors. Robinson metrics only on matching graphs."""
    lengths = np.array([h[3] for h in hits])
    average = float(lengths.mean())
    record.update(meanBondLength=average, minBondLength=float(lengths.min()), maxBondLength=float(lengths.max()),
                  distortionIndex=float(np.mean(np.abs(lengths / average - 1))),
                  quadraticElongation=None, bondAngleVariance=None, referenceShape=None)
    n = len(hits)
    warnings = []
    if not record['centerInside']:
        warnings.append('center-outside-hull')
    if n != record['hullVertexCount']:
        warnings.append('nonvertex-neighbors')
    if record['duplicateVertexCount']:
        warnings.append('coincident-ligands')
    record['warnings'] = warnings
    if record['rank'] != 3 or warnings:
        return
    # shape, face size, vertex degree, volume at unit circumradius, cos(ideal edge angle)
    phi = (math.sqrt(5) + 1) / 2
    reference = {
        4: ('tetrahedron', 3, 3, 8 / (9*math.sqrt(3)), -1/3),
        6: ('octahedron', 3, 4, 4/3, 0.),
        8: ('cube', 4, 3, 8 / (3*math.sqrt(3)), 1/3),
        12: ('icosahedron', 3, 5, 5*(3+math.sqrt(5))/12 * (2/math.sqrt(1+phi**2))**3, 1/math.sqrt(5)),
        20: ('dodecahedron', 5, 3, (15+7*math.sqrt(5))/4 * (2/(phi*math.sqrt(3)))**3, math.sqrt(5)/3)
    }.get(n)
    if reference is None:
        return
    name, size, degree, unit_volume, cosine = reference
    edges = np.asarray(record['edges'])
    if any(len(face) != size for face in record['faces']) or not np.all(np.bincount(edges.ravel(), minlength=n) == degree):
        return
    unit = np.array([h[2] for h in hits]) / lengths[:, None]
    cosines = np.sum(unit[edges[:, 0]] * unit[edges[:, 1]], axis=1)
    delta = np.degrees(np.arccos(np.clip(cosines, -1, 1)) - math.acos(cosine))
    radius = (record['volume'] / unit_volume)**(1/3)
    record.update(referenceShape=name, quadraticElongation=float(np.mean((lengths/radius)**2)),
                  bondAngleVariance=float(delta @ delta / (len(edges) - 1)))


def classify_sharing(hulls, periodic_rules):
    """Join by ligand identity and relative image, including translated self-neighbors."""
    incidence = defaultdict(list)
    edges, faces = [], []
    work = 0
    for i, h in enumerate(hulls):
        edges.append({frozenset(e) for e in h['edges']})
        faces.append({frozenset(f) for f in h['faces']} if h['rank'] == 3 else set())
        for k in sorted(set().union(*edges[-1])):
            v = h['vertices'][k]
            incidence[v['index']].append((i, k, v['cellOffset']))
    for i, h in enumerate(hulls):
        pairs = defaultdict(dict)
        for k in sorted(set().union(*edges[i])):
            v = h['vertices'][k]
            for j, l, other in incidence[v['index']]:
                work += 1
                if work > 3000000:
                    raise ValueError('Too many shared-site comparisons. Narrow the center selection.')
                target = hulls[j]
                shift = tuple(a-b for a,b in zip(v['cellOffset'], other))
                if any(shift):
                    if h['ruleId'] not in periodic_rules or target['ruleId'] not in periodic_rules:
                        continue
                elif target['center'] == h['center']:
                    continue
                pairs[j, shift][k] = l
        shared = []
        for (j, shift), match in sorted(pairs.items()):
            if len(match) == 1:
                kind = 'corner'
            elif len(match) == 2 and frozenset(match) in edges[i] and frozenset(match.values()) in edges[j]:
                kind = 'edge'
            elif frozenset(match) in faces[i] and frozenset(match.values()) in faces[j]:
                kind = 'face'
            else:
                kind = 'other'
            shared.append({'kind': kind, 'center': hulls[j]['center'], 'ruleId': hulls[j]['ruleId'],
                           'cellOffset': list(shift), 'sharedVertices': len(match)})
        h['sharing'] = shared
        h['sharingCounts'] = dict(Counter(x['kind'] for x in shared))
