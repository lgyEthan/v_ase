"""Coordination hulls from image-resolved atomic neighborhoods.

Geometry is independent of visual bonds and calculators. Periodic vertices keep
(base index, integer image shift) identities; no ideal coordination is imposed.
"""
from __future__ import annotations

import itertools
import math
from copy import deepcopy

import numpy as np
from scipy.spatial import ConvexHull, QhullError, cKDTree

from .coordination import classify_sharing, crystal_neighbors, site_metrics, voronoi_faces
from .io import atom_labels
from .label_pairs import bond_pair_value
from .neighbors import _partial_periodic_search_geometry, _nonperiodic_search_geometry, find_mic

MAX_CENTERS = 5000
MAX_VERTICES = 100000
MAX_NEIGHBORS = 512
MAX_IMAGE_QUERIES = 2000000
AUTOMATIC_LIGANDS = ('O', 'N', 'F', 'S', 'Cl', 'Se', 'Br', 'I')


def automatic_rules(atoms):
    """One editable mixed-ligand rule per center element, with pair-specific limits."""
    from ase.data import atomic_numbers, covalent_radii
    present = set(atoms.get_chemical_symbols())
    ligands = [element for element in AUTOMATIC_LIGANDS if element in present]
    if not ligands:
        return []
    centers = sorted(present - set(AUTOMATIC_LIGANDS) - {'H', 'He', 'Ne', 'Ar', 'Kr', 'Xe', 'Rn', 'Og', 'X'})
    if len(centers) > 32:
        raise ValueError('Automatic coordination exceeds 32 center elements. Select custom centers.')
    largest = max(covalent_radii[atomic_numbers[s]] for s in ligands)
    return [{'id': f'auto-{center}-{"-".join(ligands)}', 'name': f'{center}–{"/".join(ligands)}',
             'centers': {'elements': [center]}, 'ligands': {'elements': ligands.copy()},
             'method': 'covalent', 'radiusScale': 1.25,
             'maxDistance': round(1.25 * (covalent_radii[atomic_numbers[center]] + largest), 6),
             'periodic': True, 'planar': False, 'minCoordination': 4}
            for center in centers]


def _bond_neighbor_filter(atoms, labels, settings):
    """Apply bond definitions to each periodic image, irrespective of drawing.

    Automatic/pairwise distances retain all eligible periodic sites, including
    tied images of one base atom. Manual pairs retain only their displayed
    direct/minimum-image connections. No bond mesh or calculator is consulted.
    """
    from ase.data import covalent_radii
    from .export import _automatic_bond_cutoff, _normalized_bond_mode, _pairwise_bond_ranges
    mode = _normalized_bond_mode(settings)
    symbols = atoms.get_chemical_symbols()
    radii = covalent_radii[atoms.numbers]
    ranges = _pairwise_bond_ranges(settings) if mode == 'pairwise' else {}
    label_set = set(labels)
    manual = {tuple(sorted(map(int, pair))) for pair in settings.get('manualBondPairs', [])}
    excluded = {tuple(sorted(map(int, constraint.indices))) for constraint in atoms.constraints
                if type(constraint).__name__=='Hookean' and getattr(constraint,'_type',None)=='two atoms'}
    scale = float(settings.get('bondCutoffScale', 1.0))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError('Bond cutoff scale must be finite and positive.')

    def permitted(center, hit):
        neighbor, shift, _, distance = hit
        if tuple(sorted((int(center),neighbor))) in excluded:
            return False
        if mode == 'manual':
            if tuple(sorted((int(center), neighbor))) not in manual:
                return False
            if not settings.get('showPeriodicBonds'):
                return not any(shift)
            _, minimum = find_mic(atoms.positions[neighbor] - atoms.positions[center], atoms.cell, atoms.pbc)
            return abs(distance - float(minimum)) < 1e-8
        if mode == 'pairwise':
            pair = bond_pair_value(ranges, labels[center], labels[neighbor], label_set) or {}
            maximum = float(pair.get('max', 0)) if pair.get('enabled') is not False else 0
        else:
            maximum = _automatic_bond_cutoff(symbols[center], symbols[neighbor], radii[center], radii[neighbor]) * scale
        return distance > .15 and np.isfinite(maximum) and maximum > 0 and distance <= maximum + 1e-10
    return permitted

SELECTOR_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'elements': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 118},
        'labels': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 512},
        'indices': {'type': 'array', 'items': {'type': 'integer', 'minimum': 0}, 'maxItems': MAX_CENTERS},
    },
}
RULE_SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['id', 'centers'],
    'properties': {
        'id': {'type': 'string', 'minLength': 1, 'maxLength': 80},
        'name': {'type': 'string', 'maxLength': 120}, 'enabled': {'type': 'boolean'},
        'centers': SELECTOR_SCHEMA, 'ligands': SELECTOR_SCHEMA,
        'method': {'enum': ['distance', 'covalent', 'crystalnn', 'voronoi', 'exact'],
                   'description': 'Manual distance requires maxDistance. Exact requires explicit sites. CrystalNN uses neutral radii.'},
        'radiusScale': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 5},
        'voronoiTolerance': {'type': 'number', 'minimum': 0, 'maximum': 1},
        'minDistance': {'type': 'number', 'minimum': 0},
        'maxDistance': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 100},
        'periodic': {'type': 'boolean'},
        'minCoordination': {'type': 'integer', 'minimum': 3, 'maximum': MAX_NEIGHBORS},
        'maxCoordination': {'type': 'integer', 'minimum': 3, 'maximum': MAX_NEIGHBORS},
        'planar': {'type': 'boolean'}, 'showFaces': {'type': 'boolean'}, 'showEdges': {'type': 'boolean'},
        'color': {'type': ['string', 'null'], 'pattern': '^#[0-9a-fA-F]{6}$'},
        'opacity': {'type': 'number', 'minimum': 0, 'maximum': 1},
        'edgeColor': {'type': 'string', 'pattern': '^#[0-9a-fA-F]{6}$'},
        'edgeRadius': {'type': 'number', 'minimum': 0.001, 'maximum': 0.3},
        'explicit': {'type': 'array', 'minItems': 1, 'maxItems': MAX_CENTERS, 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['center', 'vertices'],
            'properties': {
                'center': {'type': 'integer', 'minimum': 0},
                'vertices': {'type': 'array', 'minItems': 3, 'maxItems': MAX_NEIGHBORS, 'items': {
                    'type': 'object', 'additionalProperties': False, 'required': ['index'],
                    'properties': {'index': {'type': 'integer', 'minimum': 0},
                        'cellOffset': {'type': 'array', 'minItems': 3, 'maxItems': 3,
                                       'items': {'type': 'integer', 'minimum': -128, 'maximum': 128}}},
                }},
            },
        }},
    },
}
RULES_SCHEMA = {'type': 'array', 'items': RULE_SCHEMA, 'maxItems': 32}


def normalize_rules(rules):
    from jsonschema import Draft202012Validator
    errors = list(Draft202012Validator(RULES_SCHEMA).iter_errors(rules))
    if errors:
        raise ValueError(f'Invalid polyhedra rule: {errors[0].message}')
    result = []
    ids = set()
    for supplied in rules:
        rule = {'enabled': True, 'ligands': {}, 'minDistance': 0., 'periodic': True,
                'minCoordination': 3, 'maxCoordination': 32, 'planar': True,
                'showFaces': True, 'showEdges': True, 'color': None, 'opacity': .28,
                'edgeColor': '#374151', 'edgeRadius': .025, **deepcopy(supplied)}
        method = rule.setdefault('method', 'exact' if 'explicit' in rule else 'distance')
        if (method == 'exact') != ('explicit' in rule):
            raise ValueError('Exact vertices require explicit groups. Other methods cannot use explicit vertices.')
        if method == 'distance' and 'maxDistance' not in rule:
            raise ValueError('Manual distance requires maxDistance in angstroms.')
        if method == 'covalent':
            rule.setdefault('radiusScale', 1.25)
        if method == 'voronoi':
            rule.setdefault('voronoiTolerance', 0.)
        if not np.isfinite([rule.get('radiusScale', 1.), rule.get('voronoiTolerance', 0.)]).all():
            raise ValueError('Neighbor method parameters must be finite.')
        if rule['id'] in ids:
            raise ValueError('Polyhedra rule IDs must be unique.')
        ids.add(rule['id'])
        if not np.isfinite([rule['minDistance'], rule.get('maxDistance', 1.), rule['opacity'], rule['edgeRadius']]).all():
            raise ValueError('Polyhedra distances and appearance values must be finite.')
        if method == 'distance' and rule['minDistance'] >= rule['maxDistance']:
            raise ValueError('Polyhedra minimum distance must be smaller than maximum distance.')
        if rule['minCoordination'] > rule['maxCoordination']:
            raise ValueError('Polyhedra minimum coordination exceeds maximum coordination.')
        result.append(rule)
    return result


def _select(atoms, selector, labels):
    chosen = np.ones(len(atoms), dtype=bool)
    for field, values in selector.items():
        if field == 'indices':
            if any(i >= len(atoms) for i in values):
                raise ValueError('A polyhedra atom index is outside this frame. Update the rule or use labels.')
            chosen &= np.isin(np.arange(len(atoms)), values)
        elif field == 'elements':
            from ase.data import atomic_numbers
            if any(x not in atomic_numbers for x in values):
                raise ValueError('A polyhedra element selector is not an ASE element symbol.')
            chosen &= np.isin(atoms.get_chemical_symbols(), values)
        else:
            chosen &= np.isin(labels, values)
    return np.flatnonzero(chosen)


def _neighborhoods(atoms, centers, ligands, rule):
    """Stream image queries; count before materializing neighbor lists."""
    if not len(centers) or not len(ligands):
        return {int(i): [] for i in centers}
    positions = np.asarray(atoms.positions, dtype=float)
    pbc = np.asarray(atoms.pbc, dtype=bool) & rule['periodic']
    cutoff = rule['maxDistance']
    if pbc.any():
        if np.linalg.matrix_rank(np.asarray(atoms.cell)[pbc], tol=1e-12) != int(pbc.sum()):
            raise ValueError('Periodic polyhedra require independent periodic cell vectors.')
        cell, _ = _partial_periodic_search_geometry(np.asarray(atoms.cell), positions, pbc, cutoff)
    else:
        cell, _ = _nonperiodic_search_geometry(positions, cutoff)
    inverse = np.linalg.inv(cell)
    fractional = positions @ inverse
    wraps = np.zeros_like(fractional, dtype=np.int64)
    wraps[:, pbc] = np.floor(fractional[:, pbc]).astype(np.int64)
    canonical = positions - wraps @ cell
    cf = canonical[centers] @ inverse
    lf = canonical[ligands] @ inverse
    radius = cutoff * np.linalg.norm(inverse, axis=0)
    ranges = [range(math.ceil(cf[:, k].min() - lf[:, k].max() - radius[k] - 1e-10),
                    math.floor(cf[:, k].max() - lf[:, k].min() + radius[k] + 1e-10) + 1)
              if pbc[k] else range(1) for k in range(3)]
    if math.prod(map(len, ranges)) * len(centers) > MAX_IMAGE_QUERIES:
        raise ValueError('Polyhedra image search exceeds the work budget. Reduce the cutoff or center selection.')
    tree = cKDTree(canonical[ligands])
    found = {int(i): [] for i in centers}
    epsilon = max(1e-10, cutoff * 1e-12)
    for offset in itertools.product(*ranges):
        offset = np.asarray(offset, dtype=np.int64)
        for start in range(0, len(centers), 256):
            group = centers[start:start + 256]
            query = canonical[group] - offset @ cell
            counts = tree.query_ball_point(query, cutoff + epsilon, return_length=True)
            if any(len(found[int(i)]) + int(n) > MAX_NEIGHBORS + 1 for i, n in zip(group, counts)):
                raise ValueError('A polyhedra center has over 512 candidate neighbors. Reduce the cutoff or ligand selection.')
            for center, hits in zip(group, tree.query_ball_point(query, cutoff + epsilon)):
                for hit in hits:
                    vertex = int(ligands[hit])
                    shift = offset + wraps[center] - wraps[vertex]
                    delta = positions[vertex] + shift @ cell - positions[center]
                    distance = float(np.linalg.norm(delta))
                    if distance < rule['minDistance'] - epsilon:
                        continue
                    if distance <= epsilon:
                        if vertex == center and not np.any(shift): continue
                        raise ValueError('A ligand coincides with its polyhedra center. Adjust the selection or minimum distance.')
                    found[int(center)].append((vertex, shift.tolist(), delta, distance))
    return found


def _choose_neighbors(atoms, centers, ligands, rule):
    """Use the full structure for space partitioning, then filter by ligand."""
    from ase.data import covalent_radii
    method = rule['method']
    info = {}
    if method == 'distance' or not len(centers) or not len(ligands):
        return _neighborhoods(atoms, centers, ligands, rule), info
    if method == 'covalent':
        radii = covalent_radii[atoms.numbers]
        factor = rule['radiusScale']
        limit = factor * (radii[centers].max() + radii[ligands].max())
        lookup = _neighborhoods(atoms, centers, ligands, {**rule, 'maxDistance': limit})
        for i, hits in lookup.items():
            lookup[i] = [h for h in hits if h[3] <= factor * (radii[i] + radii[h[0]]) + 1e-10]
        return lookup, info

    # Grow the search until even the furthest Voronoi vertex is certified.
    # Never invent caps around surface sites or ignore a missing periodic axis.
    candidates = np.arange(len(atoms))
    allowed = set(ligands)
    lookup = {}
    remaining = centers
    radius = 4.0
    # A supporting plane parallel to all periodic vectors proves an exposed
    # site's cell is open, regardless of how many lateral images we add.
    axes = np.asarray(atoms.cell)[np.asarray(atoms.pbc) & rule['periodic']]
    if len(axes) == 2:
        normal = np.cross(*axes)
        magnitude = np.linalg.norm(normal)
        if magnitude < 1e-12:
            raise ValueError('Periodic polyhedra require independent periodic cell vectors.')
        heights = atoms.positions @ (normal / magnitude)
        exposed = (heights <= heights.min()+1e-10) | (heights >= heights.max()-1e-10)
        for i in centers[exposed[centers]]:
            info[int(i)] = {'status':'open-voronoi-cell'}
            lookup[int(i)] = []
        remaining = centers[~exposed[centers]]
    while len(remaining):
        pool = _neighborhoods(atoms, remaining, candidates,
                              {**rule, 'minDistance': 0., 'maxDistance': radius})
        retry = []
        for i, hits in pool.items():
            required, faces = voronoi_faces(hits)
            complete = not (rule['periodic'] and atoms.pbc.any()) and len(hits) == len(atoms)-1
            if required is None or (not complete and required > radius + 1e-9):
                if not complete and radius < 32 and len(hits) < 140:
                    retry.append(i)
                    continue
                info[i] = {'status': 'open-voronoi-cell' if complete else 'unresolved-voronoi-cell'}
                lookup[i] = []
                continue
            if method == 'crystalnn':
                selected, info[i] = crystal_neighbors(faces, atoms.numbers, i)
            else:
                bound = max(angle for _, angle, _ in faces) * rule['voronoiTolerance']
                selected = [h for h, angle, _ in faces if angle + 1e-12 >= bound]
                info[i] = {'voronoiCN': len(faces)}
            lookup[i] = [h for h in selected if h[0] in allowed]
        remaining = np.array(retry, dtype=int)
        radius *= 1.5
    return lookup, info


def _polygon_boundaries(triangles, groups):
    """Cancel internal half-edges and trace one outward boundary per patch."""
    patches = {}
    for triangle, group in zip(triangles, groups):
        boundary = patches.setdefault(group, set())
        for a, b in zip(triangle, triangle[1:] + triangle[:1]):
            if (b, a) in boundary:
                boundary.remove((b, a))
            else:
                boundary.add((a, b))
    faces = []
    edges = set()
    vertices = set()
    for boundary in patches.values():
        successor = dict(boundary)
        # A pinched patch, a hole or a second loop cannot be represented by
        # one polygon. Keep the original closed triangulation in that case.
        if (len(boundary) < 3 or len(successor) != len(boundary)
                or set(successor) != set(successor.values())):
            return None
        start = min(successor)
        face = [start]
        while successor[face[-1]] != start:
            face.append(successor[face[-1]])
        if len(face) != len(boundary):
            return None
        faces.append(face)
        vertices.update(face)
        edges.update(tuple(sorted(edge)) for edge in boundary)
    if len(vertices) - len(edges) + len(faces) != 2:
        return None
    return faces, [list(edge) for edge in sorted(edges)], len(vertices)


def _hull(points):
    """Return outward triangles and true polygon edges, without facet diagonals."""
    points = np.asarray(points, dtype=float)
    mean = points.mean(axis=0)
    centered = points - mean
    scale = max(float(np.linalg.norm(centered, axis=1).max(initial=0)), 1e-12)
    _, singular, axes = np.linalg.svd(centered / scale, full_matrices=False)
    tolerance = max(1e-10, scale * 1e-9)
    rank = int(np.sum(singular > tolerance / scale))
    if rank < 2:
        return {'rank': rank, 'status': 'collinear-or-coincident', 'toleranceAngstrom': tolerance}
    try:
        if rank == 2:
            projected = centered @ axes[:2].T / scale
            hull = ConvexHull(projected)
            polygon = [int(i) for i in hull.vertices]
            triangles = [[polygon[0], polygon[i], polygon[i + 1]] for i in range(1, len(polygon)-1)]
            edges = [[polygon[i], polygon[(i+1) % len(polygon)]] for i in range(len(polygon))]
            origin = (-mean) @ axes[:2].T / scale
            in_plane = abs(float(mean @ axes[2])) <= tolerance
            inside = in_plane and bool(np.all(hull.equations[:, :2] @ origin + hull.equations[:, 2] <= 1e-9))
            return {'rank': 2, 'status': 'planar', 'triangles': triangles, 'edges': edges,
                    'faces': [polygon], 'area': float(hull.volume * scale**2), 'volume': 0.,
                    'centerInside': inside, 'hullVertexCount': len(polygon), 'toleranceAngstrom': tolerance}
        hull = ConvexHull(centered / scale)
    except QhullError:
        return {'rank': rank, 'status': 'numerically-degenerate', 'toleranceAngstrom': tolerance}
    triangles = []
    # Grow connected patches only. Compare every new facet to the seed
    # plane so a succession of small bends cannot join a curved surface.
    normalized = centered / scale
    max_tilt = math.cos(math.radians(.5))
    max_residual = .005
    facet_groups = np.full(len(hull.simplices), -1, dtype=int)
    for seed, equation in enumerate(hull.equations):
        if facet_groups[seed] >= 0:
            continue
        pending = [seed]
        while pending:
            facet = pending.pop()
            if facet < 0 or facet_groups[facet] >= 0:
                continue
            indices = hull.simplices[facet]
            if (hull.equations[facet, :3] @ equation[:3] < max_tilt
                    or np.max(abs(normalized[indices] @ equation[:3] + equation[3])) > max_residual):
                continue
            facet_groups[facet] = seed
            pending.extend(hull.neighbors[facet])
    for simplex, equation in zip(hull.simplices, hull.equations):
        triangle = list(map(int, simplex))
        a, b, c = points[triangle]
        if np.dot(np.cross(b-a, c-a), equation[:3]) < 0:
            triangle[1], triangle[2] = triangle[2], triangle[1]
        triangles.append(triangle)
    polygons = _polygon_boundaries(triangles, facet_groups)
    if polygons is None:
        polygons = _polygon_boundaries(triangles, range(len(triangles)))
    if polygons is None:
        return {'rank': rank, 'status': 'numerically-degenerate', 'toleranceAngstrom': tolerance}
    faces, edges, vertex_count = polygons
    inside = np.all(hull.equations[:, :3] @ (-mean / scale) + hull.equations[:, 3] <= 1e-9)
    return {'rank': 3, 'status': 'solid', 'triangles': triangles, 'edges': edges, 'faces': faces,
            'volume': float(hull.volume * scale**3), 'area': float(hull.area * scale**2),
            'centerInside': bool(inside), 'hullVertexCount': vertex_count, 'toleranceAngstrom': tolerance}


def calculate_polyhedra(atoms, rules, *, labels=None, bond_settings=None):
    """Calculate deterministic coordination hulls. No calculator is evaluated."""
    rules = normalize_rules(rules)
    positions = np.asarray(atoms.positions, dtype=float)
    if not np.all(np.isfinite(positions)) or not np.all(np.isfinite(atoms.cell)):
        raise ValueError('Polyhedra require finite coordinates and cell vectors.')
    labels = list(atom_labels(atoms) if labels is None else labels)
    if len(labels) != len(atoms) or any(not isinstance(x, str) for x in labels):
        raise ValueError('Polyhedra labels must contain one string per atom.')
    permitted = _bond_neighbor_filter(atoms, labels, bond_settings) if bond_settings is not None else None
    result, diagnostics = [], []
    total_centers = total_vertices = 0
    unique_centers = set()
    pair_limits = {}
    symbols = atoms.get_chemical_symbols()
    for rule in rules:
        if not rule['enabled']: continue
        centers = _select(atoms, rule['centers'], labels)
        ligands = _select(atoms, rule['ligands'], labels)
        if rule['method'] == 'covalent':
            from ase.data import atomic_numbers, covalent_radii
            pairs = {}
            for c in sorted({symbols[i] for i in centers}):
                for v in sorted({symbols[i] for i in ligands}):
                    cutoff = rule['radiusScale'] * (covalent_radii[atomic_numbers[c]] + covalent_radii[atomic_numbers[v]])
                    pairs[f'{c}–{v}'] = float(cutoff)
            pair_limits[rule['id']] = pairs
            if pairs:
                rule['maxDistance'] = max(pairs.values())
        information = {}
        if 'explicit' in rule:
            lookup = {}
            for group in rule['explicit']:
                center = group['center']
                if center not in centers or center in lookup:
                    raise ValueError('Explicit polyhedra centers must be unique members of the center selection.')
                hits = []
                for vertex in group['vertices']:
                    index = vertex['index']; shift = vertex.get('cellOffset', [0,0,0])
                    if index not in ligands:
                        raise ValueError('An explicit polyhedra vertex is outside the ligand selection.')
                    if any(s and (not atoms.pbc[k] or not rule['periodic']) for k, s in enumerate(shift)):
                        raise ValueError('Explicit image shifts require periodicity in that direction.')
                    delta = positions[index] + np.asarray(shift) @ atoms.cell - positions[center]
                    distance = float(np.linalg.norm(delta))
                    if distance <= 1e-10:
                        raise ValueError('A polyhedra vertex coincides with its center.')
                    hits.append((index, shift, delta, distance))
                lookup[center] = hits
            centers = np.asarray(sorted(lookup), dtype=int)
        else:
            if total_centers + len(centers) > MAX_CENTERS:
                raise ValueError('Polyhedra exceed 5000 centers. Use a smaller center selection.')
            lookup, information = _choose_neighbors(atoms, centers, ligands, rule)
        unique_centers.update(map(int, centers))
        total_centers += len(centers)
        if total_centers > MAX_CENTERS:
            raise ValueError('Polyhedra exceed 5000 centers. Use a smaller center selection.')
        for center in centers:
            hits = sorted(lookup[int(center)], key=lambda x: (x[3], x[0], tuple(x[1])))
            unfiltered_count = len(hits)
            if permitted:
                hits = [hit for hit in hits if permitted(center, hit)]
            unique = []
            for hit in hits:
                if not any(np.linalg.norm(hit[2] - existing[2]) <= 1e-9 for existing in unique):
                    unique.append(hit)
            count = len(unique)
            record = {'ruleId': rule['id'], 'center': int(center), 'neighborCount': count,
                      'centerLabel': labels[center], 'method': rule['method'],
                      'duplicateVertexCount': len(hits)-count, **information.get(int(center), {})}
            if 'status' in record:
                record['neighborCount'] = None
                diagnostics.append(record)
                continue
            if permitted:
                record['unfilteredNeighborCount'] = unfiltered_count
            if count < rule['minCoordination'] or count > rule['maxCoordination']:
                status = 'bonded-neighbors-outside-range' if permitted and len(hits) < unfiltered_count else 'coordination-outside-range'
                diagnostics.append({**record, 'status': status}); continue
            total_vertices += count
            if total_vertices > MAX_VERTICES:
                raise ValueError('Polyhedra exceed 100000 vertices. Reduce the center selection.')
            geometry = _hull([x[2] for x in unique])
            record.update(geometry)
            if 'triangles' not in geometry or (geometry['rank'] == 2 and not rule['planar']):
                diagnostics.append({**record, 'status': 'planar-disabled' if geometry['rank'] == 2 and not rule['planar'] else geometry['status']});continue
            record.update({'vertices': [dict(index=x[0], element=symbols[x[0]], cellOffset=x[1], position=(positions[center]+x[2]).tolist(), distance=x[3]) for x in unique],
                           'centerPosition': positions[center].tolist(), 'centerLabel': labels[center],
                           'style': {key: rule[key] for key in ('color','opacity','showFaces','showEdges','edgeColor','edgeRadius')}})
            site_metrics(record, unique)
            result.append(record)
    classify_sharing(result, {r['id'] for r in rules if r['periodic']})
    summaries = []
    for rule in rules:
        hulls = [item for item in result if item['ruleId'] == rule['id']]
        omitted = [item for item in diagnostics if item['ruleId'] == rule['id']]
        summaries.append({'ruleId':rule['id'], 'name':rule.get('name') or rule['id'],
                          'maxDistance':rule.get('maxDistance'), 'method':rule['method'],
                          'pairCutoffs':pair_limits.get(rule['id'], {}), 'polyhedronCount':len(hulls),
                          'omittedCount':len(omitted),
                          'coordinationCounts':{str(n):sum(item['neighborCount']==n for item in hulls)
                                                for n in sorted({item['neighborCount'] for item in hulls})}})
    return {'polyhedra': result, 'diagnostics': diagnostics, 'centerCount': len(unique_centers), 'ruleCenterCount': total_centers,
            'polyhedronCount': len(result), 'vertexCount': total_vertices,
            'rules':rules, 'ruleSummaries':summaries, 'bondedOnly':permitted is not None,
            'units': {'length': 'angstrom', 'area': 'angstrom^2', 'volume': 'angstrom^3', 'bondAngleVariance': 'degree^2'},
            'definition': 'Convex hull of the specified ligand sites; geometry is not a bonding or oxidation-state inference.'}
