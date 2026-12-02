// Use the same Unicode code point order as the Python export and analysis.
function orderedPair(left, right) {
    for (let index = 0; index < Math.min(left.length, right.length); index++) {
        const a = left.codePointAt(index), b = right.codePointAt(index);
        if (a !== b) return a < b ? [left, right] : [right, left];
        if (a > 0xffff) index++;
    }
    return left.length <= right.length ? [left, right] : [right, left];
}

export function pairKey(left, right, separator = '|') {
    const labels = orderedPair(String(left), String(right));
    return labels.some(label => label.includes(separator) || label.startsWith('['))
        ? JSON.stringify(labels) : labels.join(separator);
}

export function pairKeyLabels(key, separator = '|', labels = null) {
    if (key.startsWith('[')) {
        try {
            const decoded = JSON.parse(key);
            if (Array.isArray(decoded) && decoded.length === 2 && decoded.every(label => typeof label === 'string' && label)) {
                return orderedPair(...decoded);
            }
        } catch {
            // Older saved keys can start with the bracket as part of a label.
        }
    }
    const parts = key.split(separator);
    if (parts.length === 2 && parts.every(Boolean)) return orderedPair(...parts);
    const matches = legacyPairCandidates(key, separator, labels);
    return matches.size === 1 ? matches.values().next().value : null;
}

export function legacyPairCandidates(key, separator, labels) {
    const parts = key.split(separator);
    const matches = new Map();
    if (!labels || parts.length < 3) return matches;
    const known = labels instanceof Set ? labels : new Set(labels);
    for (let index = 1; index < parts.length; index++) {
        const left = parts.slice(0, index).join(separator);
        const right = parts.slice(index).join(separator);
        if (known.has(left) && known.has(right)) matches.set(pairKey(left, right, separator), orderedPair(left, right));
    }
    return matches;
}

export function bondPairValue(table, left, right, labels) {
    if (!table) return undefined;
    const key = pairKey(left, right, '-');
    if (Object.hasOwn(table, key)) return table[key];
    const legacy = [left, right].sort().join('-');
    if (key === legacy || !Object.hasOwn(table, legacy)) return undefined;
    const resolved = pairKeyLabels(legacy, '-', labels);
    return resolved && pairKey(...resolved, '-') === key ? table[legacy] : undefined;
}
