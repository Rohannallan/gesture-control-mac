"""Time per visible cell on one fixed view. A return is a match in appearance only."""

import numpy as np

from .. import config
from .labels import require
from .scene_layers import DIFFERENT, GROUND, INTERVAL, MAX_GAP, QUIET, RECENT

PERSISTING, RETURNED = 1, 2


class AppearanceHistory:
    """Keep one bounded state per cell. Never bridge unverified views or missing ticks."""

    def __init__(self, camera):
        self.camera = camera
        self.epoch = None
        self.last = None
        self.verified = None

    def reset(self, shape):
        self.start = np.full(shape, -1, np.int64)
        self.run = np.zeros(shape, np.int32)
        self.seen = np.zeros(shape, bool)
        self.away = np.zeros(shape, bool)

    def update(self, tick, layer, row, check):
        t = row["time_ns"]
        require(self.camera == row["camera"] and
                (self.last is None or (t > self.last and tick > self.tick)), "wrong camera or time")
        if (self.epoch != row["epoch"] or self.last is None or t-self.last > MAX_GAP
                or tick != self.tick+1 or row["state"] == "aligned"):
            self.reset(layer.shape)
            self.verified = None
        self.epoch, self.last, self.tick = row["epoch"], t, tick
        if check is not None:
            self.verified = t if check["state"] == "consistent" else None
        events = np.zeros(layer.shape, np.uint8)
        if (row["state"] != "observing" or self.verified is None
                or t-self.verified > config.SETUP_WINDOW_NS + INTERVAL):
            self.reset(layer.shape)
            return events
        # Only uninterrupted, observed settled differences count towards duration.
        different = layer == DIFFERENT
        self.start[~different] = -1
        self.start[different & (self.start < 0)] = t
        events[different & (t-self.start >= config.SETUP_WINDOW_NS)] = PERSISTING

        # A short obstruction may never settle. Require matches on both sides
        # and an actual difference between them. Unknown alone never starts one.
        match = (layer == GROUND) | (layer == QUIET)
        self.run[~match] = 0
        self.run[match] += 1
        self.away |= self.seen & (different | (layer == RECENT))
        ready = self.run >= config.MATCH_FRAMES
        events[self.away & ready] = RETURNED
        self.seen |= ready
        self.away[ready] = False
        return events
