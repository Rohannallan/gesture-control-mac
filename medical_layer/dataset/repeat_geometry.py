"""Test a shared plane with repeated landmarks in disjoint time windows."""

import numpy as np

from .. import config
from .view_check import assess_plane, fit_plane, match_features


def repeated(samples):
    """Each pair gets at most one vote per look. Never chain small drifts together."""
    samples = list(samples)
    anchors = np.empty((sum(map(len, samples)), 2, 2), np.float32)
    counts = []
    for points in samples:
        seen = set()
        for p in points:
            distance = np.sum((anchors[:len(counts)]-p)**2, axis=2).max(axis=1)
            hits = np.flatnonzero(distance <= config.PAIR_ERROR_PX**2)
            if hits.size:
                seen.add(int(hits[0]))
            else:
                seen.add(len(counts))
                anchors[len(counts)] = p
                counts.append(0)
        for i in seen:
            counts[i] += 1
    result = []
    for p, count in sorted(zip(anchors, counts), key=lambda x: -x[1]):
        if count < config.MATCH_FRAMES:
            break
        # Distinct locations in BOTH images, even for ambiguous repeated patterns.
        if all(np.min(np.linalg.norm(p-q, axis=1)) > config.PAIR_ERROR_PX for q in result):
            result.append(p)
    return np.asarray(result, np.float32).reshape(-1, 2, 2)


def split_points(pairs, middle_ns):
    early = repeated(p for t, p in pairs if t < middle_ns)
    late = repeated(p for t, p in pairs if t >= middle_ns)
    novel = [p for p in late if all(np.min(np.linalg.norm(p-q, axis=1)) >
                                    config.PAIR_ERROR_PX for q in early)]
    fresh = np.asarray(novel, np.float32).reshape(-1, 2, 2)
    return early, late, fresh


def assess_windows(pairs, middle_ns):
    early, late, fresh = split_points(pairs, middle_ns)
    matrix = fit_plane(early)
    return dict(split_ns=middle_ns, fit=assess_plane(matrix, early),
                later=assess_plane(matrix, late), new_locations=assess_plane(matrix, fresh),
                repeated_early=early.tolist(), repeated_late=late.tolist(),
                scale_m=None, shared_floor="unverified")


def compare_views(left, right, middle_ns):
    looks, usable = [], []
    for tick in sorted(left.keys() & right.keys()):
        a, b = left[tick], right[tick]
        points = match_features(a[1], b[1])
        accepted = a[0] == b[0] == "consistent"
        if accepted:
            usable.append((tick, points))
        looks.append(dict(tick_ns=tick, eligible=accepted, matches=len(points),
                          points=points.tolist()))
    return dict(looks=looks, **assess_windows(usable, middle_ns))
