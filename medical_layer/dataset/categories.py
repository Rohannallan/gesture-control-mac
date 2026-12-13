"""Offline Level 1 category masks. One byte per pixel, with zero reserved for unknown."""

import cv2
import numpy as np

from .labels import identifier, require

UNKNOWN = 0


def check_names(names):
    require(isinstance(names, list) and 0 < len(names) <= 255 and all(map(identifier, names))
            and "unknown" not in names and len(set(names)) == len(names), "invalid category list")


def rasterize(canvas, names, regions):
    """Draw only explicitly labelled polygons. Conflicting classes need human review."""
    require(isinstance(canvas, list) and len(canvas) == 2 and
            all(type(n) is int and n > 0 for n in canvas), "invalid canvas")
    check_names(names)
    require(isinstance(regions, list), "missing regions")
    width, height = canvas
    result = np.zeros((height, width), np.uint8)
    for region in regions:
        require(isinstance(region, dict) and region.get("category") in names, "unknown category")
        points = region.get("polygon")
        require(isinstance(points, list) and len(points) >= 3, "polygon needs three vertices")
        for point in points:
            require(isinstance(point, list) and len(point) == 2 and
                    all(type(v) is int and 0 <= v < bound for v, bound in zip(point, canvas)),
                    "invalid polygon vertex")
        polygon = np.asarray(points, np.int32)
        require(cv2.contourArea(polygon) > 0, "empty polygon")
        x, y, w, h = cv2.boundingRect(polygon)
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [polygon - np.array([x, y], np.int32)], 1)
        patch = result[y:y+h, x:x+w]
        code = names.index(region["category"]) + 1
        require(not np.any(mask & (patch != UNKNOWN) & (patch != code)),
                f"conflicting {region['category']} at region {x},{y}")
        patch[mask.view(np.bool_)] = code
    return result


def isolate(mask, code):
    """Return the selection only. Never fill areas hidden by people or missing labels."""
    require(type(code) is int and 1 <= code <= 255, "invalid category code")
    require(isinstance(mask, np.ndarray) and mask.ndim == 2 and mask.size and mask.dtype == np.uint8,
            "expected a byte category map")
    return cv2.inRange(mask, code, code)


def compare(reference, predicted, names):
    """Score registered maps on the labelled subset. A missing prediction counts as a miss."""
    check_names(names)
    size = len(names) + 1
    for mask in (reference, predicted):
        require(isinstance(mask, np.ndarray) and mask.ndim == 2 and mask.size and
                mask.dtype == np.uint8 and mask.max() < size, "invalid category map")
    require(reference.shape == predicted.shape, "different canvas sizes")
    ids = reference.astype(np.int32) * size + predicted
    counts = np.bincount(ids.ravel(), minlength=size*size).reshape(size, size)
    labelled = int(counts[1:].sum())
    classes = {}
    for i, name in enumerate(names, 1):
        hit = int(counts[i, i])
        actual = int(counts[i].sum())
        extra = int(counts[1:, i].sum()) - hit
        union = actual + extra
        classes[name] = dict(reference=actual, matched=hit, missed=actual-hit, extra=extra,
                             iou=hit / union if union else None)
    return dict(pixels=reference.size, labelled=labelled, unavailable=int(counts[1:, 0].sum()),
                classes=classes, confusion=counts.tolist())
