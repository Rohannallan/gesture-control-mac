"""Independent, timestamped change maps. These maps contain no semantic or identity claims."""

from bisect import bisect_right
from copy import deepcopy
import math

import cv2
import numpy as np

from .. import config
from .labels import identifier, require
from .scene_change import check_image

VERSION = "site-appearance-07"
GRID = (6, 8)
CORE = np.ones((config.CHANGE_CORE_PX, config.CHANGE_CORE_PX), np.uint8)


def registered(image, dx, dy):
    h, w = image.shape[:2]
    if not (dx or dy):
        return image
    transform = np.float32([[1, 0, -dx], [0, 1, -dy]])
    return cv2.warpAffine(image, transform, (w, h), borderValue=-1000)


def tile_values(mask):
    h, w = mask.shape
    rows, cols = GRID
    return mask.reshape(rows, h//rows, cols, w//cols)


def alignment(reference, current, dx=0.0, dy=0.0):
    # Test geometry on luminance. Exclude newly exposed borders from baseline reuse.
    image = registered(current, dx, dy)
    valid = image >= 0
    delta = image - reference
    offset = int(np.median(delta[valid]))
    changed = (np.abs(delta - offset) > config.CHANGE_CHANNEL) | ~valid
    return offset, tile_values(changed).mean(axis=(1, 3)), tile_values(~valid).any(axis=(1, 3))


def uniform_offsets(expected, current, fraction, border):
    """Measure near-uniform brightness shifts on textured tiles, without assigning cause."""
    result = []
    for y, x in np.argwhere((fraction >= config.LIGHT_TILE_SUPPORT) & ~border):
        height, width = expected.shape[0]//GRID[0], expected.shape[1]//GRID[1]
        region = np.s_[y*height:(y+1)*height, x*width:(x+1)*width]
        a, b = expected[region], current[region]
        if any(cv2.meanStdDev(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))[1][0, 0]
               < config.LIGHT_TEXTURE for im in (a, b)):
            continue
        step = int(np.median(b.astype(np.int16) - a))
        if abs(step) <= config.CHANGE_CHANNEL:
            continue
        predicted = cv2.add(a, (step, step, step, 0))
        matched = cv2.inRange(cv2.absdiff(predicted, b), (0,)*3, (config.LIGHT_RESIDUAL,)*3)
        if cv2.countNonZero(matched) / matched.size >= config.LIGHT_TILE_SUPPORT:
            result.append(dict(tile=int(y*GRID[1]+x), offset=step))
    return result


def local_changes(reference, current, offset, border):
    # Equal luminance can hide different colours. Saturate predicted global exposure at 8 bits.
    expected = cv2.add(reference, (offset, offset, offset, 0)) if offset else reference
    delta = cv2.absdiff(current, expected)
    changed = cv2.bitwise_not(cv2.inRange(delta, (0,)*3, (config.CHANGE_CHANNEL,)*3))
    core = cv2.erode(changed, CORE, borderType=cv2.BORDER_CONSTANT, borderValue=0)
    frac = tile_values(changed).mean(axis=(1, 3)) / 255
    check = (frac >= config.REGION_CHANGED) | border | tile_values(core).any(axis=(1, 3))
    # Low-amplitude colour differences often come from chroma compression.
    luminance = cv2.absdiff(cv2.cvtColor(current, cv2.COLOR_BGR2GRAY),
                            cv2.cvtColor(expected, cv2.COLOR_BGR2GRAY))
    faint_mask = cv2.compare(luminance, config.FAINT_CHANNEL, cv2.CMP_GT)
    faint_core = cv2.erode(faint_mask, CORE, borderType=cv2.BORDER_CONSTANT, borderValue=0)
    extent = tile_values(faint_mask).mean(axis=(1, 3)) / 255
    faint = (extent >= config.REGION_CHANGED) & tile_values(faint_core).any(axis=(1, 3)) & ~check
    return dict(faint=np.flatnonzero(faint).tolist(),
                recheck=np.flatnonzero(check | faint).tolist(), uncovered=np.flatnonzero(border).tolist(),
                fractions=frac.round(6).ravel().tolist(),
                uniform_offsets=uniform_offsets(expected, current, frac, border))


def stationary_support(reference, current, corners, *, reject_drift=False):
    """Check the fixed-view hypothesis across spatially distributed features."""
    src, dst = reference, current.astype(np.uint8)
    if corners is None or len(corners) < config.ANCHOR_COUNT:
        return None
    # A local search reduces influence from motion elsewhere in the image.
    points, status, error = cv2.calcOpticalFlowPyrLK(
        src, dst, corners, None, winSize=(config.FLOW_WINDOW,)*2, maxLevel=0)
    valid = (status.ravel() == 1) & (error.ravel() < config.ANCHOR_ERROR)
    if int(valid.sum()) < config.ANCHOR_COUNT:
        return None
    flow = (points - corners).reshape(-1, 2)
    # Test a fixed-view hypothesis using distributed stationary features. Motion elsewhere
    # is allowed. A translation still needs both phase and independent pixel support.
    displacement = np.linalg.norm(flow, axis=1)
    # A minority of fixed-looking points can hide coherent subpixel drift.
    if reject_drift and np.median(displacement[valid]) > config.ANCHOR_TOLERANCE:
        return None
    matches = valid & (displacement <= config.ANCHOR_TOLERANCE)
    count = int(matches.sum())
    if count < config.ANCHOR_COUNT:
        return None
    xy = corners[matches, 0]
    quadrants = (xy[:, 0] >= src.shape[1]/2).astype(int) + 2*(xy[:, 1] >= src.shape[0]/2)
    # Ignore isolated corner matches at either extreme of each axis.
    ordered = np.sort(xy, axis=0)
    trim = config.ANCHOR_TRIM
    span = ordered[-1-trim] - ordered[trim]
    if (len(np.unique(quadrants)) < config.ANCHOR_QUADRANTS
            or np.any(span < np.array(src.shape[::-1])*config.ANCHOR_SPAN)):
        return None
    return count


class CameraMap:
    """Validate a single view. A replacement appearance baseline never restores old labels."""

    def __init__(self, camera):
        require(identifier(camera), "missing camera")
        self.camera = camera
        self.last = None
        self.anchor = None
        self.epoch = 0
        self.agreement = 0

    def update(self, time_ns, image):
        require(type(time_ns) is int and time_ns >= 0 and (self.last is None or time_ns > self.last),
                "stale or unordered timestamp")
        if image is not None:
            check_image(image)
        gap = self.last is not None and time_ns-self.last > config.MAX_GAP_US * 1000
        self.last = time_ns
        row = dict(camera=self.camera, time_ns=time_ns, version=VERSION, epoch=self.epoch,
                   baseline_ns=None, state="unavailable", reason=None, metrics=None, tiles=None)
        if image is None:
            self.anchor = None
            return dict(row, reason="feed_gap")

        color = cv2.resize(image, (320, 180), interpolation=cv2.INTER_AREA)
        now = cv2.cvtColor(color,cv2.COLOR_BGR2GRAY).astype(np.float32)

        def restart(reason):
            self.anchor, self.start, self.shape = now, time_ns, image.shape
            self.color = color
            self.gray = now.astype(np.uint8)
            self.corners = cv2.goodFeaturesToTrack(
                self.gray, config.ANCHORS, config.ANCHOR_QUALITY, config.ANCHOR_SPACING)
            self.agreement = 0
            self.runs = {}
            self.epoch += 1
            return dict(row, epoch=self.epoch, baseline_ns=time_ns, state="checking", reason=reason)

        if self.anchor is None or gap:
            return restart("start" if not self.epoch else "reconnect")
        if self.shape != image.shape:
            return restart("resolution")
        if time_ns - self.start >= config.MAX_REFERENCE_US * 1000:
            return restart("reference_expired")

        (dx, dy), response = cv2.phaseCorrelate(self.anchor, now)
        if not all(math.isfinite(v) for v in (dx, dy, response)):
            return restart("unreliable_alignment")
        shift = math.hypot(dx, dy)
        row["metrics"] = dict(dx=dx, dy=dy, response=response)
        offset, frac, border = alignment(self.anchor, now)
        before = float(frac.mean())
        # A zoom or rotation may have near-zero average displacement. Check
        # stationary landmarks even for a convincing phase peak in this case.
        if (response < config.MIN_ALIGNMENT or shift >= config.MAX_SHIFT
                or before >= config.VERIFY_VIEW_FRACTION):
            count = stationary_support(self.gray, now, self.corners)
            if count is not None:
                row["metrics"]["anchors"] = count
                shift = 0
            elif response < config.MIN_ALIGNMENT or shift < config.MAX_SHIFT:
                return restart("unreliable_alignment")
        if shift > config.MAX_REALIGN_PX:
            return restart("new_view")

        translated = shift >= config.MAX_SHIFT
        if translated:
            offset, frac, border = alignment(self.anchor, now, dx, dy)
        support = float((frac <= config.MAX_TILE_DIFFERENCE).mean())
        row["metrics"].update(brightness=offset, before=before, after=float(frac.mean()), support=support)
        if abs(offset) > config.MAX_BRIGHTNESS_OFFSET:
            return restart("exposure")
        if translated and (support < config.ALIGNMENT_SUPPORT or frac.mean() >= before):
            return restart("translation_rejected")
        if translated:
            # A shift which merely reduces the error could also be a rotation or zoom.
            corrected = registered(now, dx, dy).clip(0, 255)
            support_count = stationary_support(self.gray, corrected, self.corners)
            if support_count is None:
                return restart("translation_unverified")
            row["metrics"]["aligned_anchors"] = support_count
        if frac.mean() >= config.VIEW_CHANGED:
            return restart("widespread_change")

        self.agreement += 1
        row["baseline_ns"] = self.start
        if self.agreement < config.MATCH_FRAMES:
            return dict(row, state="checking", reason="settling")
        aligned = registered(color, dx, dy) if translated else color
        tiles = local_changes(self.color, aligned, offset, border)
        self._history(tiles)
        return dict(row, state="aligned" if translated else "observing", tiles=tiles)

    def _history(self, tiles):
        """Count consecutive differences (+) and subsequent baseline matches (-).

        Report differences immediately. A return is only a visual observation.
        Never bridge an exposed border or a new baseline.
        """
        unavailable = set(tiles["uncovered"])
        changed = set(tiles["recheck"]) - unavailable
        returned, repeated, pending = [], [], []
        for index in sorted(self.runs.keys() | changed):
            if index in unavailable:
                self.runs.pop(index)
                continue
            previous = self.runs.get(index, 0)
            if index in changed:
                self.runs[index] = max(previous, 0) + 1
                if self.runs[index] >= config.MATCH_FRAMES:
                    repeated.append(index)
            else:
                self.runs[index] = min(previous, 0) - 1
                if -self.runs[index] >= config.MATCH_FRAMES:
                    returned.append(index)
                    del self.runs[index]
                else:
                    pending.append(index)
        tiles.update(repeated=repeated, returning=pending, returned=returned)


class SiteHistory:
    """Read per-camera evidence as of a shared monotonic time, without looking ahead."""

    def __init__(self, streams):
        require(isinstance(streams, dict) and streams, "missing streams")
        self._streams = {}
        for camera, records in streams.items():
            require(identifier(camera) and isinstance(records, list), "invalid camera stream")
            times = []
            last = -1
            for row in records:
                require(row["camera"] == camera, "camera mismatch")
                t = row["time_ns"]
                tick = row.get("tick_ns", t)
                require(type(t) is int and last < t and type(tick) is int and tick >= t and
                        (not times or times[-1] < tick), "unordered stream")
                last = t
                times.append(tick)
            self._streams[camera] = times, deepcopy(records)

    def snapshot(self, time_ns):
        require(type(time_ns) is int and time_ns >= 0, "invalid incident time")
        views = {}
        for camera, (times, rows) in self._streams.items():
            i = bisect_right(times, time_ns) - 1
            if i < 0:
                views[camera] = dict(camera=camera, state="unavailable", reason="no_sample", time_ns=None)
            elif time_ns-rows[i]["time_ns"] > config.MAX_GAP_US*1000:
                views[camera] = dict(camera=camera, state="unavailable", reason="stale", time_ns=rows[i]["time_ns"])
            else:
                views[camera] = deepcopy(rows[i])
        return dict(time_ns=time_ns, cameras=views)
