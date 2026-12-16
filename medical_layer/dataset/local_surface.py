"""Camera-local surface hints and current visibility. No inferred identity or scale."""

import cv2
import numpy as np

from .. import config
from .labels import require
from .scene_change import check_image
from .scene_layers import GROUND, INTERVAL, QUIET
from .surface import SIZE, features
from .temporal_surface import MARGIN

VERSION = "local-surface-01"
NAMES = ("floor", "wall", "furniture", "equipment", "other")
BIND = ("camera", "view", "version", "reference_ns", "generation", "epoch")


def draft(image, hints):
    """Bound a connected colour component around each source pixel. Conflicts abstain."""
    check_image(image)
    h, w = image.shape[:2]
    small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
    lab, grad, _ = features(small, config.SURFACE_REPEATED.step)
    quiet = cv2.inRange(grad, (0,)*3, (config.LOCAL_EDGE,)*3)
    radius = config.LOCAL_RADIUS
    codes = np.zeros(quiet.shape, np.uint8)
    conflicts = np.zeros_like(codes, bool)
    seeds = {}
    for name, (u, v) in hints:
        require(name in NAMES and type(u) is int and type(v) is int and 0 <= u < w and 0 <= v < h,
                "invalid source hint")
        x, y = u*SIZE[0]//w, v*SIZE[1]//h
        if not quiet[y, x]:
            continue
        x0, y0 = max(0, x-radius), max(0, y-radius)
        box = np.s_[y0:y+radius+1, x0:x+radius+1]
        center = lab[y, x].astype(float)
        shade = config.EQUIPMENT_SHADE if name == "equipment" else config.LOCAL_SHADE
        delta = np.array([shade, config.LOCAL_CHROMA, config.LOCAL_CHROMA])
        match = cv2.inRange(lab[box], center-delta, center+delta) & quiet[box]
        _, parts = cv2.connectedComponents(match, connectivity=4)
        component = (parts == parts[y-y0, x-x0]).astype(np.uint8)
        component = cv2.morphologyEx(component, cv2.MORPH_OPEN, MARGIN,
                                     borderType=cv2.BORDER_CONSTANT, borderValue=0)
        _, parts = cv2.connectedComponents(component, connectivity=4)
        seed = parts[y-y0, x-x0]
        if not seed:
            continue
        region = parts == seed
        code = NAMES.index(name)+1
        seeds.setdefault(code, []).append((y, x))
        patch = codes[box]
        conflicts[box] |= region & (patch != 0) & (patch != code)
        patch[region] = code
    if conflicts.any():
        codes[conflicts] = 0
        # Removing a conflict can sever a region from its only reviewed point.
        for code, points in seeds.items():
            n, components = cv2.connectedComponents((codes == code).astype(np.uint8), connectivity=4)
            keep = np.zeros(n, bool)
            for point in points:
                keep[components[point]] = True
            keep[0] = True
            codes[~keep[components]] = 0
    return codes


class LocalSurface:
    """A fixed reference, a bounded counter per cell and no feedback from previous estimates."""

    def __init__(self, row, image, hints):
        require(row["state"] == "observed" and row["alignment"] == "observing"
                and all(row.get(k) is not None for k in BIND), "unverified view")
        self.anchor = {k:row[k] for k in BIND}
        self.source_ns = self.last_ns = row["time_ns"]
        self.last_tick = row["tick"]
        self.expired = False
        self.shape = image.shape
        hints = list(hints)
        self.base = draft(image, hints)
        self.run = np.zeros_like(self.base)
        h, w = image.shape[:2]
        require(w % SIZE[0] == h % SIZE[1] == 0, "requires integral grid scale")
        x, y, width, height = cv2.boundingRect(self.base)
        # Include the same margin as the full-frame withdrawal check.
        pad = config.SURFACE_MARGIN*(MARGIN.shape[0]//2)
        x0, y0 = max(0, x-pad), max(0, y-pad)
        x1, y1 = min(SIZE[0], x+width+pad), min(SIZE[1], y+height+pad)
        self.box = np.s_[y0:y1, x0:x1]
        self.points = [(name, u*SIZE[0]//w, v*SIZE[1]//h) for name, (u, v) in hints]
        self.offset = (x0, y0)
        sx, sy = w//SIZE[0], h//SIZE[1]
        self.crop = np.s_[y0*sy:y1*sy, x0*sx:x1*sx]
        self.reference = image[self.crop].copy()
        self.total = cv2.countNonZero(self.base)
        self.previous = np.zeros(self.base[self.box].shape, bool)
        self.codes = [code for code in np.unique(self.base) if code]

    def update(self, row, image, layer, *, exclude=None):
        require(all(row[k] == self.anchor[k] for k in ("camera", "view", "version")),
                "wrong camera, take or pipeline")
        tick, t = row["tick"], row["time_ns"]
        require(type(tick) is int and tick > self.last_tick and
                (t is None or type(t) is int and t > self.last_ns), "stale observation")
        info = dict(camera=row["camera"], view=row["view"], version=VERSION, tick=tick,
                    time_ns=t, source_ns=self.source_ns, reference_cells=self.total,
                    visible=None, withheld=None, blocked=None, newly_visible=None, lost=None)
        if tick != self.last_tick+1 or (t is not None and t-self.last_ns > config.MAX_GAP_US*1000):
            self.run.fill(0)
            self.previous.fill(False)
        self.last_tick = tick
        if t is not None:
            self.last_ns = t
        if any(row.get(k) != self.anchor[k] for k in BIND if k in row):
            self.expired = True
        if self.expired or (image is not None and image.shape != self.shape):
            self.expired = True
            self.run.fill(0)
            self.previous.fill(False)
            return dict(info, state="new_view"), None
        if (row["state"] != "observed" or row.get("alignment") != "observing" or
                any(k not in row for k in BIND) or t is None or image is None or layer is None
                or not 0 <= tick*INTERVAL-t <= config.MAX_GAP_US*1000):
            self.run.fill(0)
            self.previous.fill(False)
            return dict(info, state="unavailable"), None
        if not self.total:
            return dict(info, state="no_patch"), None
        check_image(image)
        require(layer.shape == self.base.shape and layer.dtype == np.uint8, "wrong evidence grid")
        area = self.box
        base = self.base[area]
        # Take absolute differences before reduction so opposite changes cannot cancel.
        channels = cv2.absdiff(image[self.crop], self.reference)
        change = cv2.resize(channels, base.shape[::-1], interpolation=cv2.INTER_AREA)
        bad = cv2.bitwise_not(cv2.inRange(change, (0,)*3, (config.SURFACE_LUMA_CHANGE,)*3))
        if exclude is not None:
            require(exclude.shape == image.shape[:2] and exclude.dtype == np.uint8, "wrong exclusion")
            covered = cv2.resize((exclude[self.crop] != 0).astype(np.float32), base.shape[::-1],
                                 interpolation=cv2.INTER_AREA)
            bad[covered > 0] = 255
        blocked = cv2.dilate(bad, MARGIN, iterations=config.SURFACE_MARGIN) != 0
        measured = layer[area]
        clear = (base != 0) & ~blocked & ((measured == QUIET) | (measured == GROUND))
        run = self.run[area]
        previous = self.previous
        run[~clear] = 0
        run[clear & (run < config.MATCH_FRAMES)] += 1
        confirmed = run == config.MATCH_FRAMES
        current = np.zeros_like(confirmed)
        for code in self.codes:
            patch = (confirmed & (base == code)).astype(np.uint8)
            current |= cv2.morphologyEx(patch, cv2.MORPH_OPEN, MARGIN,
                                        borderType=cv2.BORDER_CONSTANT, borderValue=0) != 0
        self.previous = current
        mask = np.zeros_like(self.base)
        mask[area][current] = base[current]
        # Point evidence must not be inferred from a surviving fragment elsewhere.
        checks = []
        for name, x, y in self.points:
            px, py = x-self.offset[0], y-self.offset[1]
            code = NAMES.index(name)+1
            if self.base[y, x] != code:
                reason = "no_draft"
            elif mask[y, x] == code:
                reason = "visible"
            elif bad[py, px]:
                reason = "local_change_or_exclusion"
            elif blocked[py, px]:
                reason = "neighbour_change_or_exclusion"
            elif not clear[py, px]:
                reason = "no_quiet_match"
            elif not confirmed[py, px]:
                reason = "collecting"
            else:
                reason = "fragment"
            checks.append(dict(category=name, cell=[x, y], state=reason))
        info["points"] = checks
        return dict(info, state="visible" if current.any() else "withheld",
                    visible=int(current.sum()), withheld=self.total-int(current.sum()),
                    blocked=int(((base != 0) & ~clear).sum()),
                    lost=int((previous & ~current).sum()), newly_visible=int((~previous & current).sum())), mask
