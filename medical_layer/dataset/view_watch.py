"""Sparse offline checks against the original setup picture. No floor or identity claims."""

import cv2
import numpy as np

from .. import config
from .scene_change import check_image
from .view_check import features, fit_plane, match_features, relative_area, supported_points


def reference_size(image):
    check_image(image)
    return cv2.resize(image, (1280, 720), interpolation=cv2.INTER_AREA)


class ViewWatch:
    """Cache a reference in memory and compare at sparse checks, never on every frame."""

    def __init__(self, reference):
        self.size = reference.shape
        self.features = features(reference_size(reference))

    def compare(self, current):
        if self.size != current.shape:
            return dict(state="resolution_changed")
        return self.compare_features(features(reference_size(current)))

    def compare_features(self, current_features, *, measure=False):
        """Reuse a 1280 x 720 feature extraction for same-size offline pairs."""
        points = match_features(self.features, current_features)
        matrix = fit_plane(points)
        support = supported_points(matrix, points) if matrix is not None else []
        result = dict(matches=len(points), supporting=len(support), state="uncertain")
        if len(support) < config.SETUP_SUPPORT:
            return result
        xy, other = support[:, 0], support[:, 1]
        for locations in (xy, other):
            quadrants = (locations[:, 0] >= 640).astype(int) + 2*(locations[:, 1] >= 360)
            area = relative_area(locations)
            if len(np.unique(quadrants)) < config.ANCHOR_QUADRANTS or area < config.PAIR_AREA:
                return result
        if measure:
            similarity, _ = cv2.estimateAffinePartial2D(
                xy.copy(), other.copy(), ransacReprojThreshold=config.PAIR_ERROR_PX)
            if similarity is not None and np.isfinite(similarity).all():
                predicted = cv2.transform(xy[None], similarity)[0]
                result.update(image_ratio=float(np.linalg.norm(similarity[:, 0])),
                              residual_px=float(np.median(np.linalg.norm(predicted-other, axis=1))))
        distances = np.linalg.norm(xy-other, axis=1)
        fixed = float((distances <= config.PAIR_ERROR_PX).mean())
        result.update(median_px=float(np.median(distances)), fixed_fraction=fixed)
        if fixed >= config.SETUP_FIXED_FRACTION:
            result["state"] = "consistent"
        elif 1-fixed >= config.SETUP_FIXED_FRACTION:
            result["state"] = "changed"
        return result
