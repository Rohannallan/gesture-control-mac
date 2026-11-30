"""Recognize a desktop transform before either pinch reaches the V2 mouse path."""

import cmath
from dataclasses import dataclass
import math

import numpy as np

from gesture_control.config import (
    GESTURE_FRAMES, HANDEDNESS_CONFIDENT, LAB_MIN_TRACK_CONFIDENCE, MIDDLE_CLEAR,
    PINCH_ENTER, PINCH_EXIT, POINTER_BASE, POINTER_FREEZE, SMOOTH_BETA, SMOOTH_MIN_CUTOFF, TRACK_FRESH_S,
    TRANSFORM_JOIN_S, TRANSFORM_MIN_SPAN,
)
from gesture_control.gestures import pinch_ratio
from gesture_control.perception import INDEX_TIP, MIDDLE_TIP
from gesture_control.tracking import OneEuro


@dataclass(frozen=True)
class ClipTransform:
    phase: str
    scale: float = 1.0
    degrees: float = 0.0


class DualPinch:
    def __init__(self):
        self._smooth = OneEuro(SMOOTH_MIN_CUTOFF, SMOOTH_BETA)
        self._clear()
        self._consumed = set()
        self._last = None

    def _clear(self):
        self._armed = False
        self._pending = None
        self._closed_frames = 0
        self._baseline = None
        self._labels = {}
        self._smooth.reset()

    def interrupt(self):
        action = ClipTransform("end") if self._baseline is not None else None
        self._clear()
        return action

    def step(self, now, observations, width, height, available):
        ratios = {}
        points = {}
        labels = {}
        for track, hand in observations.items():
            if not hand.detection_valid or hand.identity_confidence < LAB_MIN_TRACK_CONFIDENCE:
                continue
            index = pinch_ratio(hand.image_landmarks, width, height, INDEX_TIP)
            middle = pinch_ratio(hand.image_landmarks, width, height, MIDDLE_TIP)
            ratios[track] = index, middle
            if middle > MIDDLE_CLEAR:
                knuckle = hand.image_landmarks[POINTER_BASE]
                points[track] = complex(knuckle.x * width / height, knuckle.y)
            if hand.handedness_label and (hand.handedness_confidence or 0) >= HANDEDNESS_CONFIDENT:
                labels[track] = hand.handedness_label
        for track, (index, _) in ratios.items():
            if index > PINCH_EXIT:
                self._consumed.discard(track)

        gap = self._last is not None and not 0 < now - self._last <= TRACK_FRESH_S
        self._last = now
        switched = any(track in labels and labels[track] != label for track, label in self._labels.items())
        if not available or len(points) != 2 or gap or switched:
            return self.interrupt(), self._consumed
        if all(index > POINTER_FREEZE for index, _ in ratios.values()):
            ended = self.interrupt()
            self._armed, self._labels = True, labels
            return ended, self._consumed
        if not self._armed:
            return None, self._consumed
        a, b = (points[track] for track in sorted(points))
        vector = b - a
        if self._baseline is not None:
            if abs(vector) < TRANSFORM_MIN_SPAN or not all(index <= PINCH_EXIT for index, _ in ratios.values()):
                return self.interrupt(), self._consumed
            change = complex(*self._smooth(np.array((vector.real, vector.imag)), now)) / self._baseline
            return ClipTransform("update", abs(change), math.degrees(cmath.phase(change))), self._consumed

        closed = sum(index < PINCH_ENTER for index, _ in ratios.values())
        if self._pending is None:
            if not closed:
                return None, self._consumed
            if not all(index <= POINTER_FREEZE for index, _ in ratios.values()) or abs(vector) < TRANSFORM_MIN_SPAN:
                self._clear()
                return None, self._consumed
            self._pending = now
        if now - self._pending > TRANSFORM_JOIN_S:
            self._clear()
            return None, self._consumed
        self._closed_frames = self._closed_frames + 1 if closed == 2 else 0
        if self._closed_frames >= GESTURE_FRAMES and abs(vector) >= TRANSFORM_MIN_SPAN:
            self._baseline = vector
            self._smooth(np.array((vector.real, vector.imag)), now)
            self._consumed.update(points)
            return ClipTransform("begin"), self._consumed
        return None, points.keys()
