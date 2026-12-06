"""Held things (owner, 6 December 2026): what is in a hand, from a close-up of the hand.

"If I take something in hand or show something to Ruby, Ruby should recognise it." A square
around each hand is cut from the camera's full picture, so on the watching camera at 1920x1080 it
is sharp, fingerprinted by the image embedder, and compared with the things the owner taught
(things.py). A close-up that matches none is unknown, never guessed. The close-up is kept a few
seconds for the surroundings card and for a detailed look he asks for (vision.py), never recorded.
"""

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from gesture_control.config import HELD_MIN_PX, HELD_ZOOM, VISION_PX
from gesture_control.signals import to_ns

THUMB_PX = 96  # the close-up as the card shows it


@dataclass(frozen=True)
class HeldThing:
    name: Optional[str]  # the taught thing it is, or None
    similarity: Optional[float]  # to the best taught thing; None with nothing taught through this camera
    box: tuple  # (left, top, right, bottom) of the close-up, as fractions of the picture
    picture: np.ndarray  # the close-up at THUMB_PX, for the card
    detail: np.ndarray  # the close-up at up to VISION_PX, for a detailed look he asks for
    vector: np.ndarray  # its fingerprint, for teaching


@dataclass(frozen=True)
class HeldObservation:
    source_timestamp_ns: int
    camera: str  # "mac" or "kreo"
    things: tuple  # HeldThing for each hand in view; a taught one first, then the largest close-up


def close_up(landmarks, width, height):
    """(left, top, right, bottom) in pixels: a square, inside the picture, around a hand's points."""
    xs, ys = [point.x * width for point in landmarks], [point.y * height for point in landmarks]
    side = int(min(max(max(max(xs) - min(xs), max(ys) - min(ys)) * HELD_ZOOM, HELD_MIN_PX), width, height))
    left = int(min(max((min(xs) + max(xs)) / 2 - side / 2, 0), width - side))
    top = int(min(max((min(ys) + max(ys)) / 2 - side / 2, 0), height - side))
    return left, top, left + side, top + side


class HeldLook:
    """For LatestModel: `detect(frame, stamp, hands, camera)` fingerprints a close-up of each hand
    and matches it with the taught things (shared, read-only here)."""

    def __init__(self, embedder, things):
        self._embedder, self._things = embedder, things

    def detect(self, frame, stamp, hands, camera):
        height, width = frame.shape[:2]
        found = []
        for landmarks in hands:
            left, top, right, bottom = close_up(landmarks, width, height)
            picture = frame[top:bottom, left:right]
            vector = self._embedder.embed(picture)
            name, similarity = self._things.match(camera, vector)
            side = min(right - left, VISION_PX)
            found.append(HeldThing(name, similarity, (left / width, top / height, right / width, bottom / height),
                                   cv2.resize(picture, (THUMB_PX, THUMB_PX), interpolation=cv2.INTER_AREA),
                                   cv2.resize(picture, (side, side), interpolation=cv2.INTER_AREA), vector))
        found.sort(key=lambda thing: (thing.name is None, -(thing.box[2] - thing.box[0])))
        return HeldObservation(to_ns(stamp), camera, tuple(found))

    def close(self):
        self._embedder.close()


def best(observations):
    """(HeldThing, camera): a taught thing if any camera sees one, else the sharpest close-up; (None, None)."""
    found = [(thing, observation.camera, observation.things[0].detail.shape[0])
             for observation in observations if observation is not None for thing in observation.things[:1]]
    if not found:
        return None, None
    thing, camera, _ = max(found, key=lambda item: (item[0].name is not None, item[0].similarity or 0.0, item[2]))
    return thing, camera
