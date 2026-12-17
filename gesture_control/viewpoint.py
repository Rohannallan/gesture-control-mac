"""The viewer's eye in the workshop, from where his head is: the screen is a window, and the model is behind it.

The face model gives how far the head is, by its size, and the picture in which direction. Over 22 recordings
that trembled by 0.2 mm sideways and 0.7 mm in distance. Where the head was when it was first seen counts as
straight in front; from there the eye moves as the head does.

Display only: the head changes what is seen and never takes, moves or lets go of anything.
"""

import math

import numpy as np

from gesture_control.config import (
    HEAD_MAX_AGE_S, MAC_FOCAL, WORKSHOP_EYE_CM, WORKSHOP_EYE_LIMITS_CM, WORKSHOP_HEAD_EASE_S, WORKSHOP_HEAD_GAIN,
    WORKSHOP_HEAD_HOME_S, WORKSHOP_HEAD_SAMPLES,
)
from gesture_control.perception import NOSE

_MODEL_FOCAL = 0.5 / math.tan(math.radians(63) / 2)  # the camera the face model takes for granted, in picture heights
STRAIGHT = np.array((0.0, 0.0, WORKSHOP_EYE_CM))
HALF_UP = WORKSHOP_EYE_CM * math.tan(math.radians(17))  # cm from the middle of the screen to its top, in the scene


def on_glass(point, eye):
    """Where on the screen a point in the scene is seen: (right, up) from its middle, in halves of its height."""
    away = max(eye[2] - point[2], 1e-3)
    return (eye[:2] + (np.asarray(point[:2]) - eye[:2]) * eye[2] / away) / HALF_UP


def head_place(head, width, height):
    """The head in cm from the Mac's camera (x right in the mirrored picture, y down, z away), or None."""
    if head is None or not head.valid:
        return None
    away = -head.transform_4x4[11] * MAC_FOCAL / _MODEL_FOCAL
    nose = head.face_landmarks[NOSE]
    return np.array(((nose.x - 0.5) * width / height / MAC_FOCAL * away, (nose.y - 0.5) / MAC_FOCAL * away, away))


class Viewpoint:
    def __init__(self):
        self.on = True
        self._eye, self._t = STRAIGHT, -math.inf
        self.centre()

    def centre(self):
        """Wherever the head is next counts as straight in front."""
        self._first, self._ahead, self._stamp, self._goal = [], None, -math.inf, STRAIGHT

    def see(self, place, stamp):
        """The head at `place` (head_place) in the picture taken at `stamp`. The same picture twice counts once."""
        if place is None or stamp <= self._stamp:
            return
        self._stamp = stamp
        if self._ahead is None:
            self._first.append(place)
            if len(self._first) == WORKSHOP_HEAD_SAMPLES:
                self._ahead = np.median(self._first, axis=0)
            return
        across, down, _ = (place - self._ahead) * WORKSHOP_HEAD_GAIN
        least, most = WORKSHOP_EYE_LIMITS_CM
        self._goal = np.clip((across, -down, WORKSHOP_EYE_CM * place[2] / self._ahead[2]), least, most)

    def eye(self, now):
        """Where the eye is in the scene, at `now`. A head lost for a while lets it drift back to the middle."""
        gone = not self.on or now - self._stamp > HEAD_MAX_AGE_S
        goal, seconds = (STRAIGHT, WORKSHOP_HEAD_HOME_S) if gone else (self._goal, WORKSHOP_HEAD_EASE_S)
        self._eye = self._eye + (goal - self._eye) * (1 - math.exp(-max(min(now - self._t, 1.0), 0.0) / seconds))
        self._t = now
        return self._eye
