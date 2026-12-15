"""What each camera's lens does to a picture, measured with the printed board (calibrate.py), and undone.

Readings come mirrored, as the hand model sees them. `Lens.straight` gives the same reading as a camera with
no bend, its middle in the middle, and the focal length the workshop counts with would have seen it, so that a
line of sight is simply where a point is in the picture.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np

from gesture_control.config import KREO_FOCAL, MAC_FOCAL
from gesture_control.signals import Landmark

LENS_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "lenses.json"
FOCALS = {"mac": MAC_FOCAL, "kreo": KREO_FOCAL}
MIRROR = np.diag((-1.0, 1.0, 1.0))


@dataclass(frozen=True)
class Lens:
    matrix: np.ndarray  # 3x3, in pixels of the picture as the camera gives it, not mirrored
    bend: np.ndarray  # OpenCV's distortion numbers

    def straight(self, reading, focal):
        """A reading (stamp, hands, width, height) with every hand's points put right."""
        stamp, hands, width, height = reading
        return stamp, tuple(replace(hand, image_landmarks=self._straight(hand.image_landmarks, width, height, focal))
                            for hand in hands), width, height

    def _straight(self, landmarks, width, height, focal):
        pixels = np.array([((1 - p.x) * width, p.y * height) for p in landmarks])
        sight = cv2.undistortPoints(pixels[:, None], self.matrix, self.bend)[:, 0] * focal * height
        return tuple(Landmark(0.5 - float(x) / width, 0.5 + float(y) / height, p.z)
                     for p, (x, y) in zip(landmarks, sight))


def save(lenses, path=LENS_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({name: {"matrix": lens.matrix.tolist(), "bend": lens.bend.ravel().tolist()}
                                for name, lens in lenses.items()}), encoding="utf-8")


def load(path=LENS_PATH):
    """{"mac": Lens, "kreo": Lens}, or None until both were measured."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return {name: Lens(np.array(saved[name]["matrix"], float).reshape(3, 3), np.array(saved[name]["bend"], float))
                for name in FOCALS}
    except (OSError, ValueError, KeyError, TypeError):
        return None
