"""A real scale for the body scan: a printed marker of known size (owner, 8 December 2026).

One camera cannot see how big a person is: the pose model's metres are its guess from an average
body. A printed ArUco marker whose black square is MARKER_SIDE_CM gives the centimetres in a
pixel where it is held. In the scan's first step the person holds it flat in one hand, that arm
hanging straight down at their side, so it is about as far from the camera as the middle of their
body. The span between their shoulders, in pixels in the same frame, then becomes centimetres:
one size of that person, which every other measurement of the scan is in proportion to, on any
camera, at any distance.

`python -m gesture_control.scale` writes the sheet to print, on A4, at actual size.
"""

import math
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

from gesture_control.config import MARKER_FLAT, MARKER_SIDE_CM

MARKER_ID = 0
_DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
_DETECTOR = cv2.aruco.ArucoDetector(_DICTIONARY, cv2.aruco.DetectorParameters())
_DPI = 300
_A4_MM = (210, 297)


def marker_cm_per_pixel(frame_bgr):
    """Centimetres per pixel where the marker is, or None: not found, or not held flat to the camera."""
    corners, ids, _ = _DETECTOR.detectMarkers(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY))
    if ids is None:
        return None
    for found, marker in zip(corners, ids.flatten()):
        if marker != MARKER_ID:
            continue
        points = found.reshape(4, 2)
        sides = [math.dist(points[i], points[(i + 1) % 4]) for i in range(4)]
        diagonals = [math.dist(points[0], points[2]), math.dist(points[1], points[3])]
        if min(sides) <= 0 or min(sides) / max(sides) < MARKER_FLAT or \
                min(diagonals) / max(diagonals) < MARKER_FLAT:
            return None
        # The corners are given as the corner pixels' own positions, one pixel short of the square's outer
        # edges: a square drawn N pixels wide is found N - 1 wide.
        return MARKER_SIDE_CM / (sum(sides) / 4 + 1)
    return None


def sheet():
    """The A4 page to print, as a greyscale image at _DPI: the marker, centred, with how to print it."""
    width, height = (round(mm / 25.4 * _DPI) for mm in _A4_MM)
    page = np.full((height, width), 255, np.uint8)
    side = round(MARKER_SIDE_CM / 2.54 * _DPI)
    marker = cv2.aruco.generateImageMarker(_DICTIONARY, MARKER_ID, side)
    top, left = (height - side) // 2, (width - side) // 2
    page[top:top + side, left:left + side] = marker
    lines = ("Ruby's scale marker", "Print at 100% (actual size), never 'fit to page'.",
             f"Check with a ruler: the black square must be {MARKER_SIDE_CM:.1f} cm on each side.",
             "Keep it flat, on card if you can.")
    for row, text in enumerate(lines):
        cv2.putText(page, text, (round(_DPI * 0.6), round(_DPI * 0.9) + row * round(_DPI * 0.35)),
                    cv2.FONT_HERSHEY_SIMPLEX, 2.2 if row == 0 else 1.6, 0, 4 if row == 0 else 3, cv2.LINE_AA)
    return page


def write_sheet(path):
    """The page as a one-page PDF that prints at actual size (A4), with no package beyond the standard library."""
    page = sheet()
    height, width = page.shape
    pixels = zlib.compress(page.tobytes())
    points = [round(mm / 25.4 * 72, 2) for mm in _A4_MM]
    draw = f"q {points[0]} 0 0 {points[1]} 0 0 cm /Im0 Do Q".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {points[0]} {points[1]}] "
        "/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode(),
        f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceGray "
        f"/BitsPerComponent 8 /Filter /FlateDecode /Length {len(pixels)} >>\nstream\n".encode() + pixels
        + b"\nendstream",
        f"<< /Length {len(draw)} >>\nstream\n".encode() + draw + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Desktop" / "Ruby scale marker.pdf"
    write_sheet(target)
    print(f"Wrote {target}. Print it at 100% and check the square is {MARKER_SIDE_CM:.1f} cm.")
