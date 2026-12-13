"""Check reviewed image regions for changes on one fixed camera, using source time."""

import math

import cv2
import numpy as np

from .. import config
from .labels import identifier, require

VERSION = "region-change-02"
CORE = np.ones((config.CHANGE_CORE_PX, config.CHANGE_CORE_PX), np.uint8)


def thumbnail(image):
    reduced = cv2.resize(image, (320, 180), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(reduced, cv2.COLOR_BGR2GRAY).astype(np.float32)


def crop(image, box):
    x, y, right, bottom = box
    return cv2.GaussianBlur(image[y:bottom, x:right], (3, 3), 0)


def difference(reference, current, offset):
    # Signed differences prevent 8-bit overflow and preserve clipped pixels.
    diff = cv2.subtract(current, reference, dtype=cv2.CV_16S)
    lo = int(offset) - config.CHANGE_CHANNEL
    hi = int(offset) + config.CHANGE_CHANNEL
    same = cv2.inRange(diff, (lo,) * 3, (hi,) * 3)
    count = same.size - cv2.countNonZero(same)
    fraction = count / same.size
    # Complementary test for local changes that a large surrounding box would dilute.
    concentrated = False
    if count >= CORE.size:
        core = cv2.erode(cv2.bitwise_not(same), CORE, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        concentrated = cv2.countNonZero(core) > 0
    return fraction, concentrated


def check_image(image):
    require(isinstance(image, np.ndarray) and image.dtype == np.uint8 and
            image.ndim == 3 and image.shape[2] == 3 and image.size > 0, "expected BGR frame")


class RegionWatch:
    """Compare with the reviewed baseline, never with an automatically learned background."""

    def __init__(self, camera, view, time_us, image, regions):
        check_image(image)
        require(identifier(camera) and identifier(view), "missing camera or view")
        require(type(time_us) is int and time_us >= 0, "invalid reference timestamp")
        require(isinstance(regions, dict) and regions, "missing regions")
        self.camera, self.view = camera, view
        self.start = self.last = time_us
        self.shape = image.shape
        self.anchor = thumbnail(image)
        self.reference = {}
        self.boxes = {}
        self.matches = {}
        self.invalid = None
        for name, box in regions.items():
            require(identifier(name) and isinstance(box, (list, tuple)) and len(box) == 4 and
                    all(type(v) is int for v in box), "invalid region")
            x, y, r, b = box
            require(0 <= x < r <= image.shape[1] and 0 <= y < b <= image.shape[0],
                    "region outside frame")
            self.boxes[name] = tuple(box)
            self.reference[name] = crop(image, box)
            self.matches[name] = config.MATCH_FRAMES

    def _record(self, now, measures, regions):
        return dict(camera=self.camera, view=self.view, version=VERSION, time_us=now,
                    reference_us=self.start, invalid=self.invalid, measures=measures, regions=regions)

    def _invalidate(self, now, reason, measures=None):
        # A new reviewed view is required. A later return to similar pixels cannot undo this.
        self.invalid = self.invalid or reason
        self.last = now
        regions = {name: dict(state="unavailable", changed=None) for name in self.boxes}
        return self._record(now, measures, regions)

    def update(self, camera, view, time_us, image):
        """Process the newest sample. Pass None on a source-clock timeout or disconnect."""
        require(camera == self.camera, "wrong camera")
        require(type(time_us) is int and time_us > self.last, "stale or unordered sample")
        if self.invalid:
            return self._invalidate(time_us, self.invalid)
        if view != self.view:
            return self._invalidate(time_us, "different_view")
        if image is None or time_us - self.last > config.MAX_GAP_US:
            return self._invalidate(time_us, "feed_gap")
        if time_us - self.start >= config.MAX_REFERENCE_US:
            return self._invalidate(time_us, "reference_expired")
        check_image(image)
        if image.shape != self.shape:
            return self._invalidate(time_us, "resolution")
        current = thumbnail(image)
        (dx, dy), response = cv2.phaseCorrelate(self.anchor, current)
        delta = current - self.anchor
        offset = int(np.median(delta))
        changed = float(np.mean(np.abs(delta - offset) > config.CHANGE_CHANNEL))
        measures = dict(dx=dx, dy=dy, alignment=response, brightness=offset, changed=changed)
        if not all(math.isfinite(v) for v in measures.values()):
            return self._invalidate(time_us, "unreliable_alignment")
        if changed >= config.VIEW_CHANGED:
            return self._invalidate(time_us, "widespread_change", measures)
        if response < config.MIN_ALIGNMENT:
            return self._invalidate(time_us, "unreliable_alignment", measures)
        if math.hypot(dx, dy) >= config.MAX_SHIFT:
            return self._invalidate(time_us, "camera_shift", measures)
        if abs(offset) > config.MAX_BRIGHTNESS_OFFSET:
            return self._invalidate(time_us, "exposure", measures)
        results = {}
        for name, box in self.boxes.items():
            fraction, concentrated = difference(self.reference[name], crop(image, box), offset)
            if fraction >= config.REGION_CHANGED or concentrated:
                self.matches[name] = 0
                state = "recheck"
            else:
                self.matches[name] = min(config.MATCH_FRAMES, self.matches[name] + 1)
                state = "matches" if self.matches[name] == config.MATCH_FRAMES else "settling"
            results[name] = dict(state=state, changed=fraction, concentrated=concentrated)
        self.last = time_us
        return self._record(time_us, measures, results)


def candidate_map(watch, categories, person_code, *, people=None):
    """Retain matching parts of the source mask for review, never confirm a current label.

    'categories' is the original map in reference coordinates. 'people' is an optional
    current boolean mask. A changed box vetoes any overlapping candidate.
    """
    require(isinstance(categories, np.ndarray) and categories.dtype == np.uint8
            and categories.shape == watch.shape[:2], "wrong reference map")
    require(type(person_code) is int and 0 < person_code <= 255, "invalid person code")
    if people is not None:
        require(isinstance(people, np.ndarray) and people.dtype == np.bool_
                and people.shape == categories.shape, "wrong current person mask")
    result = np.zeros_like(categories)
    if watch.invalid:
        return result
    for name, (x, y, r, b) in watch.boxes.items():
        if watch.matches[name] == config.MATCH_FRAMES:
            result[y:b, x:r] = categories[y:b, x:r]
    for name, (x, y, r, b) in watch.boxes.items():
        if watch.matches[name] < config.MATCH_FRAMES:
            result[y:b, x:r] = 0
    result[result == person_code] = 0
    if people is not None:
        result[people] = 0
    return result
