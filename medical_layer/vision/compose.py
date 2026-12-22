"""Rendered people placed into real photos that contain nobody, with exact outlines."""

import json
from pathlib import Path

import cv2
import numpy as np

HELD_OUT_VERSION = 4    # this version of every scene is never trained on
SOLID = 128             # alpha from which a pixel is the person
MIN_SEEN = 0.30         # less of the body than this showing: neither wanted nor punished


def load_cutouts(folder, held_out=False):
    rows = [dict(row, file=str(Path(folder) / row["file"]))
            for path in sorted(Path(folder).glob("*.json")) for row in json.loads(path.read_text())]
    return [r for r in rows if (r["version"] == HELD_OUT_VERSION) == held_out]


def read_cutout(row):
    """BGRA, cropped to the body."""
    image = cv2.imread(row["file"], cv2.IMREAD_UNCHANGED)
    if image is None or image.shape[2] != 4:
        raise ValueError(f"cannot read a clear-background picture from {row['file']}")
    ys, xs = np.nonzero(image[:, :, 3] >= SOLID)
    if not len(xs):
        raise ValueError(f"nobody in {row['file']}")
    return image[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def spread(cutout, side, length, middle, angle, mirror):
    """The cutout on a side x side canvas, its longest edge `length` pixels, its centre at `middle`."""
    height, width = cutout.shape[:2]
    scale = length / max(height, width)
    if scale < 0.5:     # shrink by averaging first, or far people turn to speckle
        cutout = cv2.resize(cutout, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width, scale = *cutout.shape[:2], 1.0
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, scale)
    matrix[:, 2] += np.array(middle) - (width / 2, height / 2)
    if mirror:
        cutout = cutout[:, ::-1]
    # Colour is weighted by alpha so the clear background never bleeds into the edge.
    alpha = cutout[:, :, 3:].astype(np.float32) / 255
    layer = np.dstack((cutout[:, :, :3] * alpha, alpha)).astype(np.float32)
    return cv2.warpAffine(layer, matrix, (side, side), flags=cv2.INTER_LINEAR)


def hide_part(alpha, rng):
    """Cut the body along a straight edge, as a rack, a door or a counter in front would."""
    ys, xs = np.nonzero(alpha > 0.5)
    if not len(xs):
        return alpha
    turn = rng.uniform(0, 2 * np.pi)
    along = xs * np.cos(turn) + ys * np.sin(turn)
    edge = np.quantile(along, rng.uniform(0.55, 0.9))
    grid = np.arange(alpha.shape[0])
    return alpha * (grid[None] * np.cos(turn) + grid[:, None] * np.sin(turn) < edge)


def compose(view, cutouts, rng):
    """Place people far to near. Returns the picture, each visible outline, and areas too hidden to judge."""
    side = view.shape[0]
    image = view.astype(np.float32)
    lengths = sorted(side * np.exp(rng.uniform(np.log(0.10), np.log(0.95), len(cutouts))))
    placed = []
    for cutout, length in zip(cutouts, lengths, strict=True):
        layer = spread(cutout, side, length, rng.uniform(0.08, 0.92, 2) * side, rng.uniform(-12, 12), rng.random() < 0.5)
        colour, alpha = layer[:, :, :3], layer[:, :, 3]
        whole = float((alpha > 0.5).sum())
        if rng.random() < 0.35:
            shown = hide_part(alpha, rng)
            colour, alpha = colour * (shown > 0)[:, :, None], shown
        seen = alpha > 0.5
        if seen.any():
            # Bring the person half way to the light of the place they stand in.
            place, person = image[seen].mean(), colour[seen].mean()
            colour = (colour * np.clip(1 + 0.5 * (place / max(person, 1) - 1), 0.5, 1.6)).clip(0, 255)
        shadow = cv2.GaussianBlur(alpha, (0, 0), max(1.0, length * 0.04))
        shadow = cv2.warpAffine(shadow, np.float32([[1, 0, 0], [0, 1, length * 0.03]]), (side, side))
        image *= 1 - rng.uniform(0.1, 0.5) * shadow[:, :, None]
        image = image * (1 - alpha[:, :, None]) + colour
        for other in placed:
            other["seen"] &= ~seen
        placed.append(dict(seen=seen, whole=whole))
    people, unsure = [], []
    for person in placed:
        outline = person["seen"].astype(np.uint8)
        edges = [c[:, 0].astype(np.float32) + 0.5 for c in
                 cv2.findContours(outline, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0] if len(c) >= 3]
        if not edges:
            continue
        if outline.sum() >= MIN_SEEN * person["whole"]:
            people.append(edges)
        else:
            x, y, w, h = cv2.boundingRect(np.concatenate(edges))
            unsure.append(np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]))
    return image.clip(0, 255).astype(np.uint8), people, unsure
