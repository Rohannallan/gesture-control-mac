"""Offline automatic setup and fresh visibility evidence for one independent camera."""

from collections import deque

import cv2
import numpy as np

from .. import config
from .appearance_history import AppearanceHistory
from .labels import identifier, require
from .scene_change import check_image
from .scene_layers import DIFFERENT, GROUND, INTERVAL, MAX_GAP, QUIET, Layers, residual
from .site import stationary_support, tile_values
from .surface import SIZE
from .temporal_surface import GroundWatch

VERSION = "auto-view-02"


def version(check_support, refine, regional=False):
    if regional:
        return VERSION+"-regional-fallback"
    if refine:
        return VERSION+"-boundary"
    return VERSION+"-supported" if check_support else VERSION


def detail(gray):
    """Compare local detail separately so a brightness change need not hide a fixed corner."""
    blurred = cv2.GaussianBlur(gray, (config.FLOW_WINDOW,)*2, 0)
    return cv2.addWeighted(gray, 1, blurred, -1, 128)


def corners(gray):
    """Allocate the same corner budget across quadrants to limit clustering."""
    height, width = gray.shape
    groups = []
    for y in (0, height//2):
        for x in (0, width//2):
            region = gray[y:y+height//2, x:x+width//2]
            part = cv2.goodFeaturesToTrack(region, config.ANCHORS//4,
                                           config.ANCHOR_QUALITY, config.ANCHOR_SPACING)
            if part is not None:
                groups.append(part + np.float32([x, y]))
    return np.concatenate(groups) if groups else None


class AutoView:
    """Select a quiet appearance reference from past frames. Never adopt a shifted view."""

    def __init__(self, camera, view, *, check_support=False, refine=False, regional=False):
        require(not regional or refine, "regional setup requires boundary checks")
        self.regional = regional
        self.first_ns = None
        self.partial = False
        self.setup_mask = None
        self.refine = refine
        self.check_support = check_support or refine
        require(identifier(camera) and identifier(view), "invalid camera or view")
        self.camera, self.view = camera, view
        self.last = self.tick = self.previous = self.signature = None
        self.gray = self.points = self.size = self.reference_ns = None
        self.generation = 0
        self.layers = Layers(reference_tick=None, refine=refine)
        self.window = deque(maxlen=config.ROOM_HZ+1)
        self.reset()

    def reset(self):
        """Retain the fixed anchor solely for comparison. No prior draft may return."""
        self.window.clear()
        self.previous = self.signature = None
        self.ground = GroundWatch(self.camera, complementary=True, check_support=self.check_support,
                                  refine=self.refine)
        if self.gray is None:
            self.first_ns = self.setup_mask = None
            self.partial = False
        self.layers.history.clear()
        self.layers.visibility.clear()
        self.layers.raw_ground = None
        self.layers.verified = None
        self.history = AppearanceHistory(self.camera)
        self.generation += 1

    def ready(self, epoch, gray, recent):
        if self.window and self.window[-1][0] != epoch:
            self.window.clear()
        if recent is None or (not self.partial and recent.mean() >= config.VERIFY_VIEW_FRACTION):
            self.window.clear()
        self.window.append((epoch, gray))
        if len(self.window) < self.window.maxlen:
            return None
        first = self.window[0][1]
        if not self.partial and stationary_support(first, gray, corners(first)) is None:
            return None
        low = high = first
        for _, image in self.window:
            low = cv2.min(low, image)
            high = cv2.max(high, image)
        changed = tile_values(cv2.subtract(high, low) > config.CHANGE_CHANNEL)
        stable = changed.mean(axis=(1, 3)) <= config.MAX_TILE_DIFFERENCE
        if stable.mean() < config.SETUP_MIN_STABLE:
            return None
        if self.partial:
            self.setup_mask = cv2.resize(stable.astype(np.uint8), gray.shape[::-1],
                                         interpolation=cv2.INTER_NEAREST) != 0
            points = self.setup_points(first)
            if stationary_support(first, gray, points, reject_drift=True) is None:
                return None
        return int(stable.sum())

    def setup_points(self, gray):
        pts = corners(gray)
        if not self.partial or pts is None:
            return pts
        xy = pts[:, 0].astype(np.int32)
        return pts[self.setup_mask[xy[:, 1], xy[:, 0]]]

    def update(self, camera, tick, time_ns, image):
        """One scheduled tick. Missing frames must have neither image nor timestamp."""
        require(camera == self.camera and type(tick) is int and tick >= 0 and
                (self.tick is None or tick > self.tick), "wrong camera or tick")
        require((image is None) == (time_ns is None), "incomplete frame")
        if image is not None:
            check_image(image)
            require(type(time_ns) is int and 0 <= time_ns <= tick*INTERVAL and
                    (self.last is None or time_ns > self.last), "invalid receipt")
        missed = self.tick is not None and tick != self.tick+1
        self.tick = tick
        row = dict(camera=camera, view=self.view, tick=tick, time_ns=time_ns,
                   version=version(self.check_support, self.refine, self.regional),
                   reference_ns=self.reference_ns, anchors=None,
                   stable_tiles=None, alignment=None, evidence_ns=[], ground_cells=None)

        def unavailable(reason):
            if self.ground.mapping.last is not None or self.window:
                self.reset()
            self.previous = self.signature = None
            return dict(row, state=reason, generation=self.generation), None, None

        if image is None:
            return unavailable("missing")
        gap = self.last is not None and time_ns-self.last > MAX_GAP
        self.last = time_ns
        if tick*INTERVAL-time_ns > MAX_GAP:
            return unavailable("stale")
        if missed or gap:
            self.reset()
        if self.size is not None and self.size != image.shape:
            return unavailable("resolution_changed")
        small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if gray.min() == gray.max():
            return unavailable("flat")
        signature = cv2.resize(small, config.REPEAT_GRID, interpolation=cv2.INTER_AREA)
        if self.signature is not None:
            delta = cv2.absdiff(signature, self.signature)
            row["grid_mean"] = float(delta.mean())
            row["grid_peak"] = int(delta.max())
            if row["grid_mean"] <= config.REPEAT_MEAN and row["grid_peak"] <= config.REPEAT_PEAK:
                row["detail_mean"] = float(np.mean(cv2.mean(cv2.absdiff(small, self.previous))[:3]))
                if row["detail_mean"] <= config.REPEAT_DETAIL_MEAN:
                    result = unavailable("possible_repeat")
                    self.signature = signature
                    self.previous = small
                    return result
        self.signature = signature
        recent = None
        if self.previous is not None:
            _, _, recent = residual(cv2.cvtColor(self.previous, cv2.COLOR_BGR2GRAY), gray)
        self.previous = small
        if self.gray is not None:
            row["anchors"] = stationary_support(self.gray, gray, self.points, reject_drift=True)
            if row["anchors"] is None:
                row["detail_anchors"] = stationary_support(
                    self.texture, detail(gray), self.points, reject_drift=True)
                if row["detail_anchors"] is None:
                    return unavailable("unverified")

        evidence, draft = self.ground.update(camera, self.view, time_ns, image)
        alignment = evidence["alignment"]
        row.update(alignment=alignment["state"], epoch=alignment["epoch"], reason=alignment["reason"])
        if self.gray is None:
            if self.first_ns is None:
                self.first_ns = time_ns
            if self.regional and not self.partial and time_ns-self.first_ns >= config.REGIONAL_WAIT_NS:
                self.window.clear()
                self.partial = True
            if alignment["state"] == "observing":
                row["stable_tiles"] = self.ready(alignment["epoch"], gray, recent)
            else:
                self.window.clear()
            if row["stable_tiles"] is not None:
                points = self.setup_points(gray)
                count = stationary_support(gray, self.window[0][1], points, reject_drift=self.partial)
                if count is not None:
                    self.gray, self.points, self.size = gray, points, image.shape
                    self.texture = detail(gray)
                    self.layers.reference_tick = tick
                    self.reference_ns = time_ns
                    row.update(reference_ns=time_ns, anchors=count)
                    self.window.clear()
        check = dict(state="consistent") if self.gray is not None else None
        layer = self.layers.update(tick, small, recent, alignment, draft, check, image,
                                   passage=self.ground.passage, reference_area=self.setup_mask)
        events = self.history.update(tick, layer, alignment, check)
        row.update(generation=self.generation, evidence_ns=evidence["evidence_ns"])
        if self.regional:
            row["regional_setup"] = self.partial
        if self.layers.reference is None:
            return dict(row, state="setup"), None, None
        if (recent is None or alignment["state"] != "observing"
                or len(self.layers.history) < self.layers.history.maxlen):
            return dict(row, state="settling"), None, None
        ground_count = int(np.count_nonzero(layer == GROUND))
        quiet_count = int(np.count_nonzero(layer == QUIET))
        if not (ground_count or quiet_count or np.any(layer == DIFFERENT)):
            return dict(row, state="no_comparison"), None, None
        row.update(state="observed", ground_cells=ground_count)
        if self.refine:
            row["quiet_cells"] = quiet_count
            raw = self.layers.raw_ground
            row["raw_cells"] = 0 if raw is None else int(raw.sum())
            row["floor_evidence"] = "patch" if row["ground_cells"] else (
                "fragment" if row["raw_cells"] else "no_patch")
        return row, layer, events
