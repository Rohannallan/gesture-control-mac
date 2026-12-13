"""Generate and locate a printable reference. Detections have no physical scale until checked."""

from pathlib import Path
import argparse

import cv2
import numpy as np

from .. import config
from .scene_change import check_image

# Seven separate 5 x 5 codes, with a black border. The minimum distance between
# rotations and reflections is eight bits. Only exact, non-reflected codes pass.
CODES = (
    "0010111100111010010101101", "1010110100100010100111001",
    "0101001100111001001011101", "1001010101011010100011110",
    "0101010011010010101010011", "1010011101001011100001000",
    "1110001010110110001100010",
)
# Millimetres relative to the upper left fit mark. The last three test the fit.
POINTS = ((0, 0), (160, 0), (160, 240), (0, 240), (35, 66), (125, 66), (80, 174))
ORIGIN = (25, 28.5)
MODULE = 5
SQUARE = np.float32([[0, 0], [56, 0], [56, 56], [0, 56]])
VERSION = "floor-a4-01"


def pattern(code):
    cells = np.fromiter(map(int, code), np.uint8).reshape(5, 5)
    return np.pad(cells, 1)


def svg():
    """Vector geometry in millimetres. No printer-specific scaling."""
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">',
             '<rect width="210" height="297" fill="white"/>',
             '<g font-family="sans-serif" text-anchor="middle" fill="#152e40">',
             '<text x="105" y="19" font-size="4" font-weight="bold">FLOOR  /  A4   01</text>',
             '<text x="105" y="28" font-size="3.5">Print at 100% on A4</text>',
             '<text x="105" y="35" font-size="3.5">Check both rulers before use</text>',
             '<text x="105" y="61" font-size="4">160 mm</text>',
             '<text x="105" y="273" font-size="3.4">Place flat and keep all seven marks visible</text>',
             '<text transform="translate(14,148.5) rotate(-90)" font-size="4">180 mm</text>',
             '</g>',
             '<path d="M25 54H185 M25 51V57 M185 51V57 M20 58.5V238.5 M17 58.5H23 M17 238.5H23" '
             'fill="none" stroke="#152e40" stroke-width=".4"/>']
    for (x, y), code in zip(POINTS, CODES):
        x += ORIGIN[0] - 3.5*MODULE
        y += ORIGIN[1] - 3.5*MODULE
        lines.append(f'<rect x="{x}" y="{y}" width="35" height="35"/>')
        for row, col in np.argwhere(pattern(code)):
            lines.append(f'<rect x="{x+col*MODULE}" y="{y+row*MODULE}" '
                         f'width="{MODULE}" height="{MODULE}" fill="white"/>')
    return "\n".join(lines + ["</svg>"])


def decode(gray, quad):
    warp = cv2.getPerspectiveTransform(quad, SQUARE)
    patch = cv2.warpPerspective(gray, warp, (56, 56))
    levels = patch.reshape(7, 8, 7, 8)[:, 2:6, :, 2:6].mean(axis=(1, 3))
    if np.ptp(levels) < config.TAG_CONTRAST:
        return None
    bits = levels > levels.min() + config.TAG_STEP*np.ptp(levels)
    if bits[[0, -1]].any() or bits[:, [0, -1]].any():
        return None
    for k in range(4):
        code = "".join(map(str, np.rot90(bits[1:-1, 1:-1], k).astype(int).ravel()))
        if code in CODES:
            centre = cv2.perspectiveTransform(np.float32([[[28, 28]]]), np.linalg.inv(warp))
            return CODES.index(code), centre[0, 0].tolist()
    return None


def locate(image):
    """One unambiguous set per image. Missing or duplicate marks withhold geometry."""
    check_image(image)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(ink, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    found = {}
    for contour in contours:
        if cv2.contourArea(contour) < config.TAG_MIN_EDGE**2:
            continue
        approx = cv2.approxPolyDP(contour, cv2.arcLength(contour, True)*config.TAG_APPROX, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        quad = approx.reshape(4, 2).astype(np.float32)
        if cv2.contourArea(quad, oriented=True) < 0:
            quad = quad[::-1].copy()
        if np.linalg.norm(quad-np.roll(quad, 1, axis=0), axis=1).min() < config.TAG_MIN_EDGE:
            continue
        decoded = decode(gray, quad)
        if decoded is None:
            continue
        index, centre = decoded
        if index in found:
            return dict(reason="duplicate_mark", points=None)
        found[index] = centre
    missing = sorted(set(range(len(POINTS))) - set(found))
    if missing:
        return dict(reason="missing_marks", missing=missing, points=None)
    return dict(reason=None, points=[found[i] for i in range(len(POINTS))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(svg())
