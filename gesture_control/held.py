"""Held things (owner, 6 December 2026): what is in a hand, from a close-up of the hand.

"If I take something in hand or show something to Ruby, Ruby should recognise it." The object
detector knows 80 kinds and scores a small thing in a hand low (docs/experiments/
2026-12-05-closer-look-at-hands.md). Here a square around each hand is cut from the camera's full
picture, so on the watching camera at 1920x1080 it is sharp, and the image classifier (1000
kinds: a mouse, a remote control, a mug, a water bottle, a notebook...) says what it shows.

The classifier always names something, even for an empty hand, so a name counts only at
HELD_SURE_SCORE ("it's a remote"), as "might be" from HELD_MAYBE_SCORE, and not at all below:
levels to be set from the owner's held-things check (held_check.py). The close-up is kept only
for the surroundings card, a few seconds, and is never recorded.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from gesture_control.config import HELD_MAYBE_SCORE, HELD_MIN_PX, HELD_SURE_SCORE, HELD_ZOOM
from gesture_control.signals import to_ns

THUMB_PX = 96  # the close-up as the card shows it

# The classifier's names as Ruby says them; others are said as they are.
SAID = {"cellular telephone": "phone", "remote control": "remote", "mouse": "computer mouse",
        "coffee mug": "mug", "computer keyboard": "keyboard", "water bottle": "water bottle",
        "pop bottle": "bottle", "digital watch": "watch", "notebook": "laptop",
        "iPod": "music player", "hand-held computer": "handheld device", "sunglasses": "pair of glasses",
        "ballpoint": "pen", "fountain pen": "pen"}


@dataclass(frozen=True)
class HeldThing:
    name: str  # the classifier's name
    score: float
    box: tuple  # (left, top, right, bottom) of the close-up, as fractions of the picture
    picture: np.ndarray  # the close-up at THUMB_PX, for the card only


@dataclass(frozen=True)
class HeldObservation:
    source_timestamp_ns: int
    camera: str  # "mac" or "kreo"
    things: tuple  # HeldThing for each hand in view, most sure first


def close_up(landmarks, width, height):
    """(left, top, right, bottom) in pixels: a square, inside the picture, around a hand's points."""
    xs, ys = [point.x * width for point in landmarks], [point.y * height for point in landmarks]
    side = int(min(max(max(max(xs) - min(xs), max(ys) - min(ys)) * HELD_ZOOM, HELD_MIN_PX), width, height))
    left = int(min(max((min(xs) + max(xs)) / 2 - side / 2, 0), width - side))
    top = int(min(max((min(ys) + max(ys)) / 2 - side / 2, 0), height - side))
    return left, top, left + side, top + side


class HeldLook:
    """For LatestModel: `detect(frame, stamp, hands, camera)` classifies a close-up of each hand."""

    def __init__(self, classifier):
        self._classifier = classifier

    def detect(self, frame, stamp, hands, camera):
        height, width = frame.shape[:2]
        things = []
        for landmarks in hands:
            left, top, right, bottom = close_up(landmarks, width, height)
            picture = frame[top:bottom, left:right]
            name, score = self._classifier.classify(picture)[0]
            things.append(HeldThing(name, score, (left / width, top / height, right / width, bottom / height),
                                    cv2.resize(picture, (THUMB_PX, THUMB_PX), interpolation=cv2.INTER_AREA)))
        return HeldObservation(to_ns(stamp), camera, tuple(sorted(things, key=lambda thing: -thing.score)))

    def close(self):
        self._classifier.close()


def said(name):
    """The thing with "a" or "an", as Ruby says it."""
    word = SAID.get(name, name)
    return f"an {word}" if word[0].lower() in "aeiou" else f"a {word}"


def best(observations):
    """The most sure HeldThing of several cameras' observations, with its camera, or (None, None)."""
    found = [(thing, observation.camera) for observation in observations if observation is not None
             for thing in observation.things]
    return max(found, key=lambda pair: pair[0].score) if found else (None, None)


def held_reply(observations, hands_seen):
    """Ruby's answer to "what am I holding?", from the newest close-ups of every camera."""
    if not hands_seen:
        return "I can't see your hands. Hold it up where a camera can see it."
    thing, _ = best(observations)
    if thing is None:
        return "I haven't had a close look yet. Hold it still and ask me again."
    if thing.score >= HELD_SURE_SCORE:
        return f"You're holding {said(thing.name)}."
    if thing.score >= HELD_MAYBE_SCORE:
        return f"It might be {said(thing.name)}, but I'm not sure."
    return "I can't make out what's in your hand. Try holding it up, closer to a camera."
