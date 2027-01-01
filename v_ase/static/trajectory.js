const CELL_EPSILON = 1e-12;
const MAX_MIC_ATOM_CANDIDATES = 10000;
const MAX_MIC_FRAME_CANDIDATES = 2000000;

export function normalizeInterpolationMultiplier(value, maximum = 64) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return 1;
    return Math.max(1, Math.min(maximum, Math.round(numeric)));
}

export function interpolatedFrameCount(frameCount, multiplier = 1) {
    const count = Math.max(0, Math.floor(Number(frameCount) || 0));
    if (count <= 1) return count;
    const factor = normalizeInterpolationMultiplier(multiplier);
    return (count - 1) * factor + 1;
}

function positionCount(positions) {
    if (ArrayBuffer.isView(positions)) {
        return positions.length % 3 === 0 ? positions.length / 3 : 0;
    }
    return Array.isArray(positions) && positions.every(row => row?.length === 3)
        ? positions.length : 0;
}

function readPosition(positions, flat, index, out) {
    const row = flat ? positions : positions[index];
    const offset = flat ? index * 3 : 0;
    for (let axis = 0; axis < 3; axis++) {
        const value = row[offset + axis];
        if (!Number.isFinite(value)) {
            throw new Error('Frame interpolation requires finite XYZ positions.');
        }
        out[axis] = value;
    }
}

function normalizedCell(cell) {
    if (cell == null) return null;
    if (
        !Array.isArray(cell)
        || cell.length !== 3
        || cell.some(row => !Array.isArray(row) || row.length !== 3)
    ) {
        throw new Error('Frame interpolation cell must be a finite 3 x 3 matrix.');
    }
    const normalized = cell.map(row => row.map(Number));
    if (!normalized.every(row => row.every(Number.isFinite))) {
        throw new Error('Frame interpolation cell must be a finite 3 x 3 matrix.');
    }
    return normalized;
}

function determinant3(matrix) {
    return (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    );
}

function normalizedOrigin(origin) {
    if (origin == null) return [0, 0, 0];
    if (!Array.isArray(origin) || origin.length !== 3 || !origin.every(Number.isFinite)) {
        throw new Error('Frame interpolation cell origin must contain finite XYZ values.');
    }
    return origin;
}

function inverse3(matrix) {
    const determinant = determinant3(matrix);
    if (!Number.isFinite(determinant) || Math.abs(determinant) < CELL_EPSILON) return null;
    const inverseDeterminant = 1 / determinant;
    return [
        [
            (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1]) * inverseDeterminant,
            (matrix[0][2] * matrix[2][1] - matrix[0][1] * matrix[2][2]) * inverseDeterminant,
            (matrix[0][1] * matrix[1][2] - matrix[0][2] * matrix[1][1]) * inverseDeterminant
        ],
        [
            (matrix[1][2] * matrix[2][0] - matrix[1][0] * matrix[2][2]) * inverseDeterminant,
            (matrix[0][0] * matrix[2][2] - matrix[0][2] * matrix[2][0]) * inverseDeterminant,
            (matrix[0][2] * matrix[1][0] - matrix[0][0] * matrix[1][2]) * inverseDeterminant
        ],
        [
            (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0]) * inverseDeterminant,
            (matrix[0][1] * matrix[2][0] - matrix[0][0] * matrix[2][1]) * inverseDeterminant,
            (matrix[0][0] * matrix[1][1] - matrix[0][1] * matrix[1][0]) * inverseDeterminant
        ]
    ];
}

function multiplyRowVector(vector, matrix, out) {
    for (let axis = 0; axis < 3; axis++) {
        out[axis] = vector[0] * matrix[0][axis] + vector[1] * matrix[1][axis] + vector[2] * matrix[2][axis];
    }
}

function interpolatedCell(first, second, amount) {
    if (!first || !second) return first || second || null;
    return first.map((row, i) => row.map(
        (value, j) => value + (second[i][j] - value) * amount
    ));
}

function normalizedPbc(first = [], second = []) {
    return [0, 1, 2].map(axis => Boolean(first?.[axis]) && Boolean(second?.[axis]));
}

function wrapFractional(value) {
    let wrapped = value - Math.floor(value);
    if (Math.abs(wrapped) < CELL_EPSILON || Math.abs(1 - wrapped) < CELL_EPSILON) {
        wrapped = 0;
    }
    return wrapped;
}

function dot3(first, second) {
    return first[0] * second[0] + first[1] * second[1] + first[2] * second[2];
}

function cross3(a, b) {
    return [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]];
}

function unit3(vector) {
    const length = Math.hypot(...vector);
    if (!length) throw new Error('Minimum-image geometry requires independent periodic vectors.');
    return vector.map(value => value / length);
}

export function periodicCellBasis(cell, pbc) {
    if (!pbc?.some(Boolean)) return null;
    if (cell?.length !== 3 || !cell.every(row => row?.length === 3 && row.every(Number.isFinite))) {
        throw new Error('Periodic geometry requires a finite cell.');
    }
    const basis = [...cell];
    const periodic = [0, 1, 2].filter(axis => pbc[axis]);
    const finite = [0, 1, 2].filter(axis => !pbc[axis]);
    // The finite rows are grid coordinates only. Use orthogonal complements
    // to keep their directions independent of cell padding and slab vacuum.
    if (periodic.length === 1) {
        const direction = unit3(basis[periodic[0]]);
        const helper = Math.abs(direction[0]) < 0.75 ? [1, 0, 0] : [0, 1, 0];
        basis[finite[0]] = unit3(cross3(direction, helper));
        basis[finite[1]] = cross3(direction, basis[finite[0]]);
    } else if (periodic.length === 2) {
        basis[finite[0]] = unit3(cross3(basis[periodic[0]], basis[periodic[1]]));
    }
    const cofactors = [cross3(basis[1], basis[2]), cross3(basis[2], basis[0]), cross3(basis[0], basis[1])];
    const determinant = dot3(basis[0], cofactors[0]);
    if (!determinant) throw new Error('Minimum-image geometry requires independent periodic vectors.');
    return { cell: basis, reciprocal: cofactors.map(row => row.map(value => value / determinant)), pbc };
}

export function periodicImageSearch(cell, pbc, { batchLimit = Infinity } = {}) {
    const axes = [0, 1, 2].filter(axis => pbc[axis]);
    const basis = axes.map(axis => cell[axis]);
    const dimension = axes.length;
    const q = [];
    const r = Array.from({length: dimension}, () => new Array(dimension).fill(0));
    let orthogonal = true;
    for (let column = 0; column < dimension; column++) {
        const vector = [...basis[column]];
        // Reorthogonalized modified Gram-Schmidt: columns are the periodic
        // lattice vectors only. Tilted finite rows must never become shifts.
        for (let pass = 0; pass < 2; pass++) {
            for (let row = 0; row < column; row++) {
                const projection = dot3(q[row], vector);
                r[row][column] += projection;
                for (let axis = 0; axis < 3; axis++) vector[axis] -= projection * q[row][axis];
            }
        }
        const length = Math.hypot(...vector);
        if (!Number.isFinite(length) || length <= 32 * Number.EPSILON * Math.hypot(...basis[column])) {
            throw new Error('Minimum-image geometry requires independent periodic vectors.');
        }
        r[column][column] = length;
        q.push(vector.map(value => value / length));
        for (let row = 0; row < column; row++) {
            if (dot3(basis[row], basis[column]) !== 0) orthogonal = false;
        }
    }
    let frameCandidates = 0;
    const checkedInteger = value => {
        if (!Number.isSafeInteger(value)) {
            throw new Error('Trajectory MIC lattice shifts exceed exact integer precision.');
        }
        return value;
    };
    if (orthogonal) {
        // Independent projections are already the exact closest lattice
        // point. Avoid sphere-search allocations for ordinary orthogonal MD.
        return displacement => {
            const shift = [0, 0, 0];
            for (let index = 0; index < dimension; index++) {
                shift[axes[index]] = checkedInteger(Math.round(
                    dot3(q[index], displacement) / r[index][index]
                ));
            }
            return shift;
        };
    }
    return displacement => {
        const projected = q.map(vector => dot3(vector, displacement));
        if (!projected.every(Number.isFinite)) {
            throw new Error('Trajectory MIC displacement must be finite.');
        }
        const candidate = new Array(dimension).fill(0);
        for (let row = dimension - 1; row >= 0; row--) {
            let residual = projected[row];
            for (let column = row + 1; column < dimension; column++) {
                residual -= r[row][column] * candidate[column];
            }
            candidate[row] = checkedInteger(Math.round(residual / r[row][row]));
        }
        let best = [...candidate];
        let bestSquared = 0;
        for (let row = 0; row < dimension; row++) {
            let residual = projected[row];
            for (let column = row; column < dimension; column++) residual -= r[row][column] * candidate[column];
            bestSquared += residual * residual;
        }
        if (!Number.isFinite(bestSquared)) {
            throw new Error('Trajectory MIC distance exceeds finite numeric precision.');
        }
        let atomCandidates = 0;
        const search = (row, partialSquared) => {
            if (row < 0) {
                if (partialSquared < bestSquared) {
                    bestSquared = partialSquared;
                    best = [...candidate];
                }
                return;
            }
            let residual = projected[row];
            for (let column = row + 1; column < dimension; column++) residual -= r[row][column] * candidate[column];
            const center = residual / r[row][row];
            const nearest = checkedInteger(Math.round(center));
            const radius = Math.sqrt(Math.max(0, bestSquared - partialSquared + 64 * Number.EPSILON * bestSquared)) / r[row][row];
            const slack = 32 * Number.EPSILON * Math.max(1, Math.abs(center), radius);
            const lower = checkedInteger(Math.ceil(center - radius - slack));
            const upper = checkedInteger(Math.floor(center + radius + slack));
            const maximumOffset = Math.max(nearest - lower, upper - nearest);
            // Visit nearest integers first to tighten the sphere quickly. The
            // bound is explicit: difficult unreduced cells fail, never silently
            // fall back to a fixed image neighborhood or component rounding.
            for (let offset = 0; offset <= maximumOffset; offset++) {
                const currentRadius = Math.sqrt(Math.max(0, bestSquared - partialSquared + 64 * Number.EPSILON * bestSquared)) / r[row][row];
                if (offset > currentRadius + Math.abs(nearest - center) + slack) break;
                for (const value of offset === 0 ? [nearest] : [nearest + offset, nearest - offset]) {
                    if (value < lower || value > upper) continue;
                    if (++atomCandidates > MAX_MIC_ATOM_CANDIDATES || ++frameCandidates > batchLimit) {
                        throw new Error(`Minimum-image search exceeded its safety limit (${MAX_MIC_ATOM_CANDIDATES} candidates per atom${Number.isFinite(batchLimit) ? ` or ${batchLimit} per frame` : ''}). Reduce the cell basis or disable MIC.`);
                    }
                    const error = residual - r[row][row] * value;
                    const squared = partialSquared + error * error;
                    if (squared <= bestSquared + 64 * Number.EPSILON * bestSquared) {
                        candidate[row] = value;
                        search(row - 1, squared);
                    }
                }
            }
        };
        if (bestSquared > 0) search(dimension - 1, 0);
        const shift = [0, 0, 0];
        axes.forEach((axis, index) => { shift[axis] = best[index]; });
        return shift;
    };
}

export function interpolateTrajectoryFrames(
    firstFrame,
    secondFrame,
    amount,
    { useMic = false } = {}
) {
    const firstPositions = firstFrame?.positions;
    const secondPositions = secondFrame?.positions;
    const count = positionCount(firstPositions);
    if (!count || count !== positionCount(secondPositions)) {
        throw new Error('Frame interpolation requires the same atom count in adjacent frames.');
    }

    const numericAmount = Number(amount);
    if (!Number.isFinite(numericAmount)) throw new Error('Frame interpolation amount must be finite.');
    const t = Math.max(0, Math.min(1, numericAmount));
    const firstCell = normalizedCell(firstFrame?.cell);
    const secondCell = normalizedCell(secondFrame?.cell);
    const firstOrigin = normalizedOrigin(firstFrame?.cell_origin);
    const secondOrigin = normalizedOrigin(secondFrame?.cell_origin);
    const cellOrigin = firstOrigin.map((value, axis) => (1 - t) * value + t * secondOrigin[axis]);
    const hasOrigin = firstOrigin.some(value => value !== 0) || secondOrigin.some(value => value !== 0);
    const cell = interpolatedCell(firstCell, secondCell, t);
    const pbc = normalizedPbc(firstFrame?.pbc, secondFrame?.pbc);
    const firstInverse = firstCell ? inverse3(firstCell) : null;
    const secondInverse = secondCell ? inverse3(secondCell) : null;
    const micApplied = Boolean(
        useMic
        && pbc.some(Boolean)
        && firstInverse
        && secondInverse
        && cell
    );
    // One metric per frame interval keeps image choice independent of t.
    // Endpoint fractional positions still use their own cells, preserving
    // affine cell interpolation. Singular endpoints retain Cartesian fallback.
    const referenceCell = micApplied ? interpolatedCell(firstCell, secondCell, 0.5) : null;
    let closestImage = null;
    if (micApplied) {
        try {
            closestImage = periodicImageSearch(referenceCell, pbc, { batchLimit: MAX_MIC_FRAME_CANDIDATES });
        } catch (error) {
            throw new Error('Trajectory MIC requires independent periodic vectors in the midpoint cell.', { cause: error });
        }
    }
    const positions = new Float64Array(count * 3);

    // Scratch vectors belong to this interpolation only. Avoid creating
    // coordinate arrays and map callbacks for every atom on every frame.
    const flatFirst = ArrayBuffer.isView(firstPositions);
    const flatSecond = ArrayBuffer.isView(secondPositions);
    const first = [0, 0, 0], second = [0, 0, 0], interpolated = [0, 0, 0];
    const start = [0, 0, 0], end = [0, 0, 0], delta = [0, 0, 0], cartesian = [0, 0, 0];
    for (let index = 0; index < count; index++) {
        readPosition(firstPositions, flatFirst, index, first);
        readPosition(secondPositions, flatSecond, index, second);
        if (micApplied) {
            if (hasOrigin) {
                for (let axis = 0; axis < 3; axis++) {
                    first[axis] -= firstOrigin[axis];
                    second[axis] -= secondOrigin[axis];
                }
            }
            multiplyRowVector(first, firstInverse, start);
            multiplyRowVector(second, secondInverse, end);
            for (let axis = 0; axis < 3; axis++) delta[axis] = end[axis] - start[axis];
            multiplyRowVector(delta, referenceCell, cartesian);
            const shift = closestImage(cartesian);
            for (let axis = 0; axis < 3; axis++) {
                const value = start[axis] + (delta[axis] - shift[axis]) * t;
                start[axis] = pbc[axis] ? wrapFractional(value) : value;
            }
            multiplyRowVector(start, cell, interpolated);
            if (hasOrigin) {
                for (let axis = 0; axis < 3; axis++) interpolated[axis] += cellOrigin[axis];
            }
        } else {
            for (let axis = 0; axis < 3; axis++) {
                interpolated[axis] = first[axis] + (second[axis] - first[axis]) * t;
            }
        }
        for (let axis = 0; axis < 3; axis++) {
            if (!Number.isFinite(interpolated[axis])) {
                throw new Error('Frame interpolation produced nonfinite XYZ positions.');
            }
            positions[index * 3 + axis] = interpolated[axis];
        }
    }

    return { positions, count, cell, pbc, cell_origin: cellOrigin, micApplied };
}
