"""Offline test of a local planar hypothesis. Never used to merge or transfer scene labels."""

import cv2
import numpy as np

from .. import config
from .labels import require
from .scene_change import check_image


def corresponding_points(left, right):
    """Mutual distinctive features in reference coordinates. No identity inference."""
    return match_features(features(left), features(right))


def features(image):
    check_image(image)
    require(image.shape[:2] == (720, 1280), "expected a 1280 by 720 view")
    return cv2.SIFT_create(contrastThreshold=config.PAIR_CONTRAST).detectAndCompute(image, None)


def match_features(left, right):
    a, x = left
    b, y = right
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


def supported_points(matrix, points):
    """Require agreement in both directions at the reference resolution."""
    left, right = points[:, 0], points[:, 1]

    def error(x, y, transform):
        predicted = cv2.perspectiveTransform(x[None], transform)[0]
        return np.linalg.norm(predicted-y, axis=1)

    residual = np.maximum(error(left, right, matrix), error(right, left, np.linalg.inv(matrix)))
    return points[residual <= config.PAIR_ERROR_PX]


def relative_area(points):
    hull = cv2.convexHull(np.ascontiguousarray(points, dtype=np.float32))
    return cv2.contourArea(hull) / (1280*720)


def assess_plane(matrix, points):
    """Symmetric error and spatial coverage. A match is a candidate for review only."""
    result = dict(state="unverified", matches=len(points), supporting=0, areas=None)
    if matrix is None or not len(points):
        return result
    support = supported_points(matrix, points)
    result["supporting"] = len(support)
    if len(support) < config.PAIR_SUPPORT:
        return result
    areas = [relative_area(support[:, i]) for i in (0, 1)]
    result["areas"] = areas
    if min(areas) >= config.PAIR_AREA:
        result["state"] = "candidate"
    return result
