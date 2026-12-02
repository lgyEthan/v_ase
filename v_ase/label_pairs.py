"""Reversible keys for unordered pairs of display labels."""

import json


def pair_key(left, right, separator="|"):
    labels = sorted((str(left), str(right)))
    if any(separator in label or label.startswith("[") for label in labels):
        return json.dumps(labels, ensure_ascii=False, separators=(",", ":"))
    return separator.join(labels)


def pair_key_labels(key, separator="|", labels=None):
    if key.startswith("["):
        try:
            decoded = json.loads(key)
        except ValueError:
            pass
        else:
            if isinstance(decoded, list) and len(decoded) == 2 and all(isinstance(x, str) and x for x in decoded):
                return tuple(sorted(decoded))
    if key.count(separator) == 1:
        left, right = key.split(separator)
        return tuple(sorted((left, right))) if left and right else None
    matches = legacy_pair_candidates(key, separator, labels)
    return next(iter(matches)) if len(matches) == 1 else None


def legacy_pair_candidates(key, separator, labels):
    matches = set()
    if labels is not None:
        for offset, char in enumerate(key):
            if char == separator:
                left, right = key[:offset], key[offset + 1:]
                if left in labels and right in labels:
                    matches.add(tuple(sorted((left, right))))
    return matches


def bond_pair_value(table, left, right, labels):
    key = pair_key(left, right, "-")
    if key in table:
        return table[key]
    legacy = "-".join(sorted((left, right)))
    if legacy in table and pair_key_labels(legacy, "-", labels) == tuple(sorted((left, right))):
        return table[legacy]
    return None
