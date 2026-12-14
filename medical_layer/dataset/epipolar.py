"""Offline screen for multi-depth correspondence. Never transfer a point or label."""

import cv2
import numpy as np

from .. import config
from .repeat_geometry import split_points
from .view_check import relative_area


def line_error(matrix, points):
    """Maximum distance to the corresponding epipolar line in either image."""
    a, b = [np.column_stack((p, np.ones(len(p)))) for p in (points[:, 0], points[:, 1])]
    left, right = b @ matrix, a @ matrix.T
    residual = np.abs(np.sum(b * right, axis=1))
    scale = np.minimum(np.linalg.norm(left[:, :2], axis=1), np.linalg.norm(right[:, :2], axis=1))
    return np.divide(residual, scale, out=np.full(len(a), np.inf), where=scale > 0)


def assess(matrix, points):
    result = dict(matches=len(points), supporting=None, areas=None, state="unverified")
    if matrix is None:
        return result
    accepted = points[line_error(matrix, points) <= config.PAIR_ERROR_PX]
    result["supporting"] = len(accepted)
    if len(accepted) >= config.PAIR_SUPPORT:
        result["areas"] = [relative_area(accepted[:, i]) for i in (0, 1)]
        if min(result["areas"]) >= config.PAIR_AREA:
            result["state"] = "candidate"
    return result


def screen(looks, split_ns):
    """Fit once before the split. Test only later landmarks new in both views."""
    pairs = [(r["tick_ns"], np.asarray(r["points"], np.float32).reshape(-1, 2, 2))
             for r in looks if r["eligible"]]
    early, late, fresh = split_points(pairs, split_ns)
    matrix = None
    if len(early) >= config.PAIR_SUPPORT:
        candidate, _ = cv2.findFundamentalMat(early[:, 0].copy(), early[:, 1].copy(),
                                              cv2.FM_RANSAC, config.PAIR_ERROR_PX)
        if (candidate is not None and candidate.shape == (3, 3)
                and np.isfinite(candidate).all() and np.linalg.matrix_rank(candidate) == 2):
            matrix = candidate
    fit, test = assess(matrix, early), assess(matrix, fresh)
    return dict(fit=fit, later=assess(matrix, late), novel=test,
                candidate=fit["state"] == test["state"] == "candidate",
                scale_m=None, shared_floor="unverified")
