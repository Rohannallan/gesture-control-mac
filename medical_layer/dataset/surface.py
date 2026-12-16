"""Conservative draft of a ground-like patch. No geometry, floor label or occupancy claim."""

import cv2
import numpy as np

from .. import config
from .labels import require
from .scene_change import check_image

SIZE = (320, 180)


def features(small, step):
    """Both temporal profiles use the same colour and local contrast measurements."""
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (config.SURFACE_BLUR_SIZE,)*2, 0), cv2.COLOR_BGR2LAB)
    kernel = np.ones((step,)*2, np.uint8)
    return lab, cv2.morphologyEx(lab, cv2.MORPH_GRADIENT, kernel), kernel


def proposal(image, exclude=None, *, limits=config.SURFACE_DEFAULT, local=False, prepared=None):
    """Find a smooth, similar-colour region connected to the lower part of the image."""
    check_image(image)
    h, w = image.shape[:2]
    width, height = SIZE
    if prepared is None:
        prepared = features(cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA), limits.step)
    lab, contrast, kernel = prepared
    require(lab.shape == contrast.shape == (height, width, 3) and kernel.shape == (limits.step,)*2,
            "incompatible surface features")
    allowed = cv2.inRange(contrast, (0,)*3, (limits.edge,)*3)
    allowed[:int(height*config.SURFACE_START)] = 0
    if exclude is not None:
        require(exclude.shape == (h, w) and exclude.dtype == np.uint8, "wrong exclusion mask")
        blocked = cv2.resize((exclude != 0).astype(np.float32), SIZE, interpolation=cv2.INTER_AREA)
        allowed[cv2.dilate(blocked, kernel) > 0] = 0
    seed = int(height*limits.seed)
    band = lab[seed:][allowed[seed:] != 0]
    empty = np.zeros((h, w), np.uint8)
    if not len(band):
        return empty
    centre = np.median(band, axis=0)
    limit = np.array([limits.shade, limits.chroma, limits.chroma])
    similar = cv2.inRange(lab, centre-limit, centre+limit)
    if local:
        # Each central seed band describes only its own neighbourhood.
        span = int(width*config.SURFACE_SIDE)
        for x in range(span, width-span, span):
            selection = np.s_[seed:, x:x+span]
            cells = lab[selection][allowed[selection] != 0]
            if len(cells) < span*limits.step:
                continue
            color = np.median(cells, axis=0)
            similar[:, x:x+span] |= cv2.inRange(lab[:, x:x+span], color-limit, color+limit)
    eligible = cv2.morphologyEx(allowed & similar, cv2.MORPH_OPEN, kernel)
    interior = cv2.erode(eligible, kernel)
    _, labels, stats, centres = cv2.connectedComponentsWithStats(interior, connectivity=4)
    keep = np.zeros(len(stats), dtype=np.uint8)
    side = int(width*config.SURFACE_SIDE)
    for k in np.unique(labels[seed:, side:width-side]):
        if (k and side <= centres[k, 0] < width-side and
                stats[k, cv2.CC_STAT_AREA] >= width*height*limits.area):
            keep[k] = 255
    mask = keep[labels]
    if np.count_nonzero(mask) >= width*height*config.SURFACE_MAX_AREA:
        return empty
    result = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)
    if exclude is not None:
        result[exclude != 0] = 0
    return result


def interior(mask):
    """Return a draft square entirely inside the proposal, never a hull spanning a hole."""
    require(mask.ndim == 2 and mask.dtype == np.uint8 and mask.size, "expected a byte mask")
    bordered = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    distances = cv2.distanceTransform(bordered, cv2.DIST_C, 3)
    _, radius, _, (x, y) = cv2.minMaxLoc(distances)
    r = int(radius)-1
    if r <= 0 or 4*r*r < config.PAIR_AREA*mask.size:
        return None
    x, y = x-1, y-1
    return [[x-r, y-r], [x+r, y-r], [x+r, y+r], [x-r, y+r]]


def supported(mask):
    """Withhold floating patches and narrow upright strips. Never expand a mask."""
    require(mask.dtype == np.uint8 and mask.shape == SIZE[::-1], "wrong proposal size")
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    keep = np.zeros(n, np.uint8)
    bottom = labels[-config.SURFACE_CONTACT_ROWS:]
    contact = np.bincount(bottom.ravel(), minlength=n)
    broad = stats[:, cv2.CC_STAT_WIDTH] >= config.SURFACE_MIN_ASPECT * stats[:, cv2.CC_STAT_HEIGHT]
    keep[broad & (contact >= config.SURFACE_CONTACT_CELLS)] = 255
    keep[0] = 0
    return cv2.bitwise_and(mask, keep[labels])


def refine_boundary(raw, passage):
    """Keep whole 3x3 patches and follow short four-connected paths from them.

    A passage is the intersection of the camera's recent clear, low-contrast cells.
    Never use an expanded cell as an anchor in the following frame.
    """
    require(raw.dtype == passage.dtype == np.bool_ and raw.shape == passage.shape == SIZE[::-1],
            "expected two boolean grids")
    kernel = np.ones((config.SURFACE_REPEATED.step,)*2, np.uint8)
    anchor = cv2.morphologyEx(raw.astype(np.uint8), cv2.MORPH_OPEN, kernel,
                              borderType=cv2.BORDER_CONSTANT, borderValue=0)
    if not cv2.countNonZero(anchor):
        return anchor.astype(bool)
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    allowed = passage.astype(np.uint8)
    active = anchor & allowed
    for _ in range(config.BOUNDARY_STEPS):
        active = cv2.dilate(active, cross) & allowed
    return (anchor | active).astype(bool)
