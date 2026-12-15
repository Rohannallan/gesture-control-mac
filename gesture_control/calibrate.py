"""Makes the Mac's camera and the Kreo one measuring instrument, with a printed board.

    .venv/bin/python -m gesture_control.calibrate --page     (writes the page to print)
    .venv/bin/python -m gesture_control.calibrate            (measures both lenses and where the Kreo stands)
    .venv/bin/python -m gesture_control.calibrate --moved    (the Kreo was moved: only where it stands)

Print the page at 100% and fix it to something flat. If a printed square is not 45 mm, say so: --square 44.5.
A lens is measured once. Where the Kreo stands is measured again whenever it moves.

Both cameras look at the board at once, held still, so that when each picture was taken does not matter. At the
end the board's own size, which is known, says how far off the two cameras together are, in millimetres, on
views that were kept out of the measuring. Nothing is sent; no picture is kept.
"""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from gesture_control import lens as lenses_file
from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import (
    BOARD_APART_PX, BOARD_CHECKS, BOARD_LENS_PX, BOARD_MIN_CORNERS, BOARD_OFF_MM, BOARD_PAIRS, BOARD_STILL_PX,
    BOARD_VIEWS, KREO_FOCAL,
)
from gesture_control.hand_rig import Rig
from gesture_control.lens import MIRROR, Lens

COLUMNS, ROWS, SQUARE_MM, MARKER = 6, 4, 45.0, 0.75
PAGE = Path.home() / "Desktop" / "camera board.pdf"
WINDOW = "Camera calibration"
_WHITE, _AMBER, _GREEN = (245, 240, 235), (70, 180, 255), (120, 220, 120)


def board(square_mm=SQUARE_MM):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return cv2.aruco.CharucoBoard((COLUMNS, ROWS), square_mm / 10, square_mm / 10 * MARKER, dictionary)  # in cm


def write_page(path=PAGE):
    """The board on a sideways A4 page, as large as printed squares of SQUARE_MM make it."""
    dots = 300 / 25.4  # in a millimetre
    page = np.full((round(210 * dots), round(297 * dots)), 255, np.uint8)
    drawn = board().generateImage((round(COLUMNS * SQUARE_MM * dots), round(ROWS * SQUARE_MM * dots)))
    top, left = (page.shape[0] - drawn.shape[0]) // 2, (page.shape[1] - drawn.shape[1]) // 2
    page[top:top + drawn.shape[0], left:left + drawn.shape[1]] = drawn
    cv2.putText(page, "Print at 100%. Each square is 45 mm.", (left, page.shape[0] - round(7 * dots)),
                cv2.FONT_HERSHEY_SIMPLEX, 1.6, 90, 3, cv2.LINE_AA)
    jpeg = cv2.imencode(".jpg", page, (cv2.IMWRITE_JPEG_QUALITY, 95))[1].tobytes()
    wide, high = 297 * 72 / 25.4, 210 * 72 / 25.4  # a PDF counts in points
    draw = f"q {wide:.3f} 0 0 {high:.3f} 0 0 cm /Board Do Q".encode()
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {wide:.3f} {high:.3f}]/Contents 4 0 R"
             "/Resources<</XObject<</Board 5 0 R>>>>>>".encode(),
             b"<</Length %d>>stream\n%b\nendstream" % (len(draw), draw),
             b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/DeviceGray/BitsPerComponent 8"
             b"/Filter/DCTDecode/Length %d>>stream\n%b\nendstream" % (page.shape[1], page.shape[0], len(jpeg), jpeg)]
    document, starts = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        starts.append(len(document))
        document += b"%d 0 obj%b\nendobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % start for start in starts)
    path.write_bytes(document + b"xref\n0 6\n0000000000 65535 f \n" + table
                     + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % len(document))


def find(detector, frame):
    """{corner number: (x, y) in pixels} of the board in a picture as the camera gives it; {} without it."""
    corners, numbers, *_ = detector.detectBoard(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    if numbers is None or len(numbers) < BOARD_MIN_CORNERS:
        return {}
    return {int(i): at for i, at in zip(numbers.ravel(), corners.reshape(-1, 2))}


def apart(a, b):
    """How far the board moved between two findings, in pixels: the mean over the corners in both."""
    both = a.keys() & b.keys()
    return float(np.mean([np.linalg.norm(a[i] - b[i]) for i in both])) if both else np.inf


def _known(square_mm, views):
    corners = board(square_mm).getChessboardCorners()
    return [corners[sorted(view)].astype(np.float32) for view in views]


def _seen(view, numbers=None):
    return np.array([view[i] for i in sorted(numbers or view)], np.float32)


def measure_lens(views, size, square_mm=SQUARE_MM):
    """(Lens, how far off its corners are in pixels), from the board in many places and at many tilts."""
    off, matrix, bend, *_ = cv2.calibrateCamera(_known(square_mm, views), [_seen(view) for view in views], size,
                                                None, None, flags=cv2.CALIB_FIX_K3)
    return Lens(matrix, bend.ravel()), float(off)


def place(pairs, lenses, size, square_mm=SQUARE_MM):
    """The Rig, from [(the Mac's view, the Kreo's view of the same still board)]."""
    common = [mac.keys() & kreo.keys() for mac, kreo in pairs]
    mac, kreo = lenses["mac"], lenses["kreo"]
    *_, turn, shift, _, _ = cv2.stereoCalibrate(
        _known(square_mm, common), [_seen(a, both) for (a, _), both in zip(pairs, common)],
        [_seen(b, both) for (_, b), both in zip(pairs, common)],
        mac.matrix, mac.bend, kreo.matrix, kreo.bend, size, flags=cv2.CALIB_FIX_INTRINSIC)
    # The workshop counts in mirrored pictures.
    return Rig(MIRROR @ turn @ MIRROR, MIRROR @ shift.ravel(), KREO_FOCAL)


def off_mm(pairs, lenses, rig, square_mm=SQUARE_MM):
    """How far off the two cameras together are: every corner is found in 3D from both, the true board is laid
    on them, and this is the distance left over in the middle, and for nine corners in ten."""
    left = []
    for mac, kreo in pairs:
        both = sorted(mac.keys() & kreo.keys())
        sights = [cv2.undistortPoints(_seen(view, both)[:, None], lenses[name].matrix, lenses[name].bend)[:, 0]
                  * (-focal, focal) for (name, focal), view in zip(lenses_file.FOCALS.items(), (mac, kreo))]
        found = rig.points(*sights) @ MIRROR
        known = board(square_mm).getChessboardCorners()[both].astype(float)
        a, b = found - found.mean(axis=0), known - known.mean(axis=0)
        u, _, v = np.linalg.svd(b.T @ a)
        turn = u @ np.diag((1, 1, np.sign(np.linalg.det(u @ v)))) @ v
        left += list(np.linalg.norm(a - b @ turn, axis=1) * 10)
    return float(np.median(left)), float(np.percentile(left, 90))


class Views:
    """The board's places worth measuring from: still, and not like one already kept."""

    def __init__(self, lenses=None):
        self.lenses = lenses  # already measured: only pairs are wanted
        self.alone = {"mac": [], "kreo": []}
        self.pairs = []
        self._last = {}

    def add(self, found):
        """One look: {"mac": corners, "kreo": corners}, either of them {}."""
        still = {name: bool(view) and apart(view, self._last.get(name, {})) < BOARD_STILL_PX
                 for name, view in found.items()}
        self._last = found
        for name, view in found.items():
            if still[name] and _new(view, self.alone[name]) and len(self.alone[name]) < BOARD_VIEWS:
                self.alone[name].append(view)
        if (all(still.values()) and len(found["mac"].keys() & found["kreo"].keys()) >= BOARD_MIN_CORNERS
                and _new(found["mac"], [mac for mac, _ in self.pairs])):
            self.pairs.append((found["mac"], found["kreo"]))

    def wanted(self):
        """What to do next, or None when there is enough."""
        for name, words in (("mac", "the Mac"), ("kreo", "the Kreo")):
            if self.lenses is None and len(self.alone[name]) < BOARD_VIEWS:
                return (f"Show the board to {words}: near, far, each corner of the picture, and tilted. "
                        f"Hold still each time. {len(self.alone[name])} of {BOARD_VIEWS}")
        if len(self.pairs) < BOARD_PAIRS + BOARD_CHECKS:
            return ("Turn the board halfway, so both cameras see it. Move it about, and hold still each time. "
                    f"{len(self.pairs)} of {BOARD_PAIRS + BOARD_CHECKS}")
        return None

    def solve(self, size, square_mm=SQUARE_MM):
        """(lenses, rig, words), or (None, None, why not)."""
        lenses, words = self.lenses, []
        if lenses is None:
            lenses = {}
            for name, views in self.alone.items():
                lenses[name], off = measure_lens(views, size, square_mm)
                words.append(f"{name} lens: off by {off:.2f} pixels")
                if off > BOARD_LENS_PX:
                    return None, None, f"The {name} lens did not come out well ({off:.1f} pixels). Keep the page flat."
        self.lenses = lenses  # good: a poor fit of the two together asks for new pairs only
        step = len(self.pairs) // BOARD_CHECKS  # spread over the whole run
        checks = self.pairs[::step][:BOARD_CHECKS]
        used = [pair for pair in self.pairs if not any(pair is check for check in checks)]
        rig = place(used, lenses, size, square_mm)
        middle, most = off_mm(checks, lenses, rig, square_mm)
        words.append(f"both cameras together: off by {middle:.1f} mm, nine in ten within {most:.1f} mm")
        if most > BOARD_OFF_MM:
            return None, None, f"The cameras do not agree yet ({most:.0f} mm). Keep the page flat and hold it still."
        return lenses, rig, "; ".join(words)


def _new(view, kept):
    return all(apart(view, other) > BOARD_APART_PX for other in kept)


def _draw(frames, found, words, done):
    sides = []
    for name in ("mac", "kreo"):
        side = frames[name].copy()
        for x, y in found[name].values():
            cv2.circle(side, (round(float(x)), round(float(y))), 5, _GREEN, 2, cv2.LINE_AA)
        side = cv2.flip(side, 1)
        cv2.putText(side, "Mac" if name == "mac" else "Kreo", (16, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    _GREEN if found[name] else _WHITE, 2, cv2.LINE_AA)
        sides.append(side)
    picture = cv2.copyMakeBorder(np.hstack(sides), 0, 70, 0, 0, cv2.BORDER_CONSTANT, value=(20, 14, 10))
    cv2.putText(picture, words, (16, picture.shape[0] - 26), cv2.FONT_HERSHEY_SIMPLEX, 0.62, _GREEN if done else _AMBER,
                1, cv2.LINE_AA)
    return picture


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--page", action="store_true", help=f"write the page to print: {PAGE}")
    parser.add_argument("--moved", action="store_true", help="measure only where the Kreo stands")
    parser.add_argument("--square", type=float, default=SQUARE_MM, metavar="MM", help="a printed square's width")
    args = parser.parse_args()
    if args.page:
        write_page()
        print(f"Wrote {PAGE}. Print it at 100% and fix it to something flat.")
        return
    lenses = lenses_file.load() if args.moved else None
    if args.moved and lenses is None:
        parser.error("the lenses have not been measured yet: run it once without --moved")
    cameras, readers = [], {}
    detector = cv2.aruco.CharucoDetector(board(args.square))
    views, result, words = Views(lenses), None, None
    try:
        for name in ("mac", "kreo"):
            try:
                cameras.append(open_camera(name))
            except CameraUnavailable as error:
                raise SystemExit(str(error))
            readers[name] = LatestFrame(cameras[-1])
        while True:
            frames = {name: reader.next(0, 2.0)[0] for name, reader in readers.items()}
            if any(frame is None for frame in frames.values()):
                raise SystemExit("A camera stopped sending pictures.")
            found = {name: find(detector, frame) for name, frame in frames.items()}
            if result is None:
                views.add(found)
                if views.wanted() is None:
                    height, width = frames["mac"].shape[:2]
                    lenses, rig, words = views.solve((width, height), args.square)
                    if rig is None:
                        print(words, flush=True)
                        views = Views(views.lenses)
                    else:
                        lenses_file.save(lenses)
                        rig.save()
                        result = f"Done. {words}. Q to close."
                        print(result, flush=True)
            cv2.imshow(WINDOW, _draw(frames, found, result or views.wanted(), result is not None))
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                return
            time.sleep(0.1)  # still means still from one look to the next
    finally:
        for reader in readers.values():
            reader.running = False
        for camera in cameras:
            camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
