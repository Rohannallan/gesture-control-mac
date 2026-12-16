"""Per-camera appearance measurements. No category, identity or physical motion inference."""

from collections import deque

import cv2
import numpy as np

from .. import config
from .labels import require
from .scene_change import CORE
from .site_replay import SECOND
from .surface import SIZE, refine_boundary
from .temporal_surface import MARGIN

UNKNOWN, QUIET, RECENT, DIFFERENT, GROUND = range(5)
KEY = ("unknown", "quiet", "recent", "different", "ground_draft")
INTERVAL = SECOND // config.ROOM_HZ
MAX_GAP = config.MAX_GAP_US * 1000


def residual(old, new):
    """Keep the raw change even when a global luminance shift explains it."""
    delta = cv2.subtract(new, old, dtype=cv2.CV_16S)
    offset = int(np.median(delta))
    raw = float((np.abs(delta) > config.CHANGE_CHANNEL).mean())
    if abs(offset) > config.MAX_BRIGHTNESS_OFFSET:
        return raw, offset, None
    return raw, offset, np.abs(delta - offset) > config.CHANGE_CHANNEL


class FrameChange:
    """Measure every frame against a comparable interval regardless of frame rate."""

    def __init__(self):
        self.history = deque()

    def update(self, t, small):
        past = self.history
        if past:
            gap = t - past[-1][0]
            require(gap > 0, "unordered frame")
            if gap > MAX_GAP:
                past.clear()
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        mean, std = cv2.meanStdDev(gray)
        record = dict(time_ns=t, luma=mean.item(), contrast=std.item(),
                      laplacian_var=float(cv2.Laplacian(gray, cv2.CV_32F).var()),
                      clipped=float(((gray == 0) | (gray == 255)).mean()),
                      compared_ns=None, raw=None, offset=None, recent=None)
        target = t - INTERVAL
        while len(past) > 1 and past[1][0] <= target:
            past.popleft()
        mask = None
        if past and past[0][0] <= target:
            then, old = min(list(past)[:2], key=lambda p: abs(p[0]-target))
            if t-then <= MAX_GAP:
                raw, offset, mask = residual(old, gray)
                record.update(compared_ns=then, raw=raw, offset=offset,
                              recent=None if mask is None else float(mask.mean()))
        past.append((t, gray))
        return record, mask


class Layers:
    """Compare two quiet intervals only while the original view is supported."""

    def __init__(self, *, reference_tick=config.ROOM_REFERENCE_TICK, refine=False):
        self.refine = refine
        self.last_tick = None
        self.raw_ground = None
        self.reference_tick = reference_tick
        self.history = deque(maxlen=config.ROOM_HZ)
        self.visibility = deque(maxlen=config.MATCH_FRAMES)
        self.reference = None
        self.epoch = None
        self.verified = None

    def update(self, tick, small, recent, row, ground, check, image, *, passage=None, reference_area=None):
        self.raw_ground = None
        if self.refine and self.last_tick is not None and tick != self.last_tick + 1:
            self.visibility.clear()
        self.last_tick = tick
        t = row["time_ns"]
        epoch = row["epoch"]
        if (epoch != self.epoch or row["state"] == "aligned"
                or (self.history and t-self.history[-1][0] > MAX_GAP)):
            self.history.clear()
            self.visibility.clear()
            self.verified = None
        self.epoch = epoch
        if check is not None:
            self.verified = t if check["state"] == "consistent" else None
        self.history.append((t, small))
        layer = np.zeros(small.shape[:2], np.uint8)
        if recent is None:
            self.visibility.clear()
            return layer
        layer[recent] = RECENT
        if (row["state"] != "observing" or self.verified is None
                or t-self.verified > config.SETUP_WINDOW_NS + INTERVAL
                or len(self.history) < self.history.maxlen):
            self.visibility.clear()
            return layer
        lo = hi = small
        for _, im in self.history:
            lo, hi = cv2.min(lo, im), cv2.max(hi, im)
        steady = cv2.inRange(cv2.subtract(hi, lo), (0,)*3, (config.CHANGE_CHANNEL,)*3)
        stable = (steady != 0) & ~recent
        if tick == self.reference_tick:
            if reference_area is not None:
                require(reference_area.dtype == np.bool_ and reference_area.shape == stable.shape,
                        "wrong reference area")
                stable &= reference_area
            self.reference = (small, stable, lo, hi)
            self.full_reference = image.copy()
        if self.reference is None:
            return layer
        base, valid, base_lo, base_hi = self.reference
        _, bias, change = residual(cv2.cvtColor(base, cv2.COLOR_BGR2GRAY),
                                   cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        if change is None:
            self.visibility.clear()
            return layer
        expected = cv2.add(base, (bias, bias, bias, 0))
        delta = cv2.absdiff(expected, small)
        same = cv2.inRange(delta, (0,)*3, (config.FAINT_CHANNEL,)*3)
        # Require separated colour ranges over both windows in at least one channel.
        step = (bias, bias, bias, 0)
        gap = cv2.max(cv2.subtract(lo, cv2.add(base_hi, step)),
                      cv2.subtract(cv2.add(base_lo, step), hi))
        strong = cv2.bitwise_not(cv2.inRange(gap, (0,)*3, (config.CHANGE_CHANNEL,)*3))
        coherent = cv2.morphologyEx(strong, cv2.MORPH_OPEN, CORE)
        shared = stable & valid
        layer[shared & (coherent != 0)] = DIFFERENT
        quiet = shared & (same != 0)
        layer[quiet] = QUIET
        if ground is not None and cv2.countNonZero(ground):
            draft = cv2.resize(ground, SIZE, interpolation=cv2.INTER_NEAREST)
            # Take the absolute difference BEFORE reducing. Opposing changes in
            # a single cell can cancel entirely when the images are reduced first.
            channels = cv2.absdiff(image, cv2.add(self.full_reference, step))
            raw = cv2.cvtColor(channels, cv2.COLOR_BGR2GRAY)
            diff = cv2.resize(raw, SIZE, interpolation=cv2.INTER_AREA)
            veto = cv2.compare(diff, config.SURFACE_LUMA_CHANGE, cv2.CMP_GT)
            veto = cv2.dilate(veto, MARGIN, iterations=config.SURFACE_MARGIN)
            clear = quiet & (veto == 0)
            observed = clear & (draft != 0)
            if self.refine:
                require(passage is not None and passage.shape == clear.shape and passage.dtype == np.bool_,
                        "missing boundary evidence")
                self.visibility.append((observed, clear & passage))
            else:
                self.visibility.append(observed)
            if len(self.visibility) == config.MATCH_FRAMES:
                if self.refine:
                    patches, paths = zip(*self.visibility)
                    self.raw_ground = np.logical_and.reduce(patches)
                    visible = refine_boundary(self.raw_ground, np.logical_and.reduce(paths))
                else:
                    visible = np.logical_and.reduce(self.visibility)
                layer[visible] = GROUND
        else:
            self.visibility.clear()
        return layer


def bursts(frames):
    """Group nearby high-change samples for review without labelling incidents."""
    result = []
    current = None
    for row in frames:
        level, t = row["recent"], row["time_ns"]
        if level is None:
            current = None
        elif level >= config.REGION_CHANGED:
            if current is None or t-current["last_ns"] > MAX_GAP:
                current = dict(first_ns=t, last_ns=t, peak_ns=t, peak=level, samples=0)
                result.append(current)
            current["last_ns"] = t
            current["samples"] += 1
            if level > current["peak"]:
                current.update(peak=level, peak_ns=t)
    return result
