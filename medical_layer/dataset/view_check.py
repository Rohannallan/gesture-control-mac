"""Offline test of a local planar hypothesis. Never used to merge or transfer scene labels."""

import cv2
import numpy as np

from .. import config
from .labels import require
from .scene_change import check_image


def corresponding_points(left, right):
    """Mutual distinctive features in reference coordinates. No identity inference."""
    detector = cv2.SIFT_create(contrastThreshold=config.PAIR_CONTRAST)
    for image in (left, right):
        check_image(image)
        require(image.shape[:2] == (720, 1280), "expected a 1280 by 720 view")
    a, x = detector.detectAndCompute(left, None)
    b, y = detector.detectAndCompute(right, None)
    if min(len(a), len(b)) < 2:
        return np.empty((0, 2, 2), np.float32)

    def distinct(src, dst):
        pairs = cv2.BFMatcher().knnMatch(src, dst, k=2)
        return {(m.queryIdx, m.trainIdx) for m, second in pairs
                if m.distance < config.PAIR_RATIO * second.distance}

    mutual = distinct(x, y) & {(j, i) for i, j in distinct(y, x)}
    # Multiple feature orientations at a single location count only once.
    points = np.float32([[a[i].pt, b[j].pt] for i, j in sorted(mutual)]).reshape(-1, 2, 2)
    return np.unique(points.round(), axis=0)


def fit_plane(points):
    """Fit only to the setup pair. Require separate evaluation on later observations."""
    if len(points) < config.PAIR_SUPPORT:
        return None
    matrix, _ = cv2.findHomography(points[:, 0], points[:, 1], cv2.RANSAC, config.PAIR_ERROR_PX)
    if matrix is None or not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix) < 3:
        return None
    return matrix


def assess_plane(matrix, points):
    """Symmetric error and spatial coverage. A match is a candidate for review only."""
    result = dict(state="unverified", matches=len(points), supporting=0, areas=None)
    if matrix is None or not len(points):
        return result
    left, right = points[:, 0], points[:, 1]

    def error(x, y, transform):
        predicted = cv2.perspectiveTransform(x[None], transform)[0]
        return np.linalg.norm(predicted-y, axis=1)

    residual = np.maximum(error(left, right, matrix), error(right, left, np.linalg.inv(matrix)))
    support = residual <= config.PAIR_ERROR_PX
    result["supporting"] = int(support.sum())
    if result["supporting"] < config.PAIR_SUPPORT:
        return result
    areas = [cv2.contourArea(cv2.convexHull(p[support])) / (1280*720) for p in (left, right)]
    result["areas"] = areas
    if min(areas) >= config.PAIR_AREA:
        result["state"] = "candidate"
    return result
