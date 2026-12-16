"""Offline, per-view drafts of currently visible ground. Never fill an occlusion."""

from collections import deque

import cv2
import numpy as np

from .. import config
from .labels import identifier, require
from .scene_change import check_image
from .site import CameraMap
from .surface import SIZE, features, proposal, supported

VERSION = "temporal-surface-01"
MARGIN = np.ones((config.SURFACE_REPEATED.step,)*2, np.uint8)


class GroundWatch:
    """Keep only small, recent observations and the camera's fixed appearance reference."""

    def __init__(self, camera, *, complementary=False, check_support=False, refine=False):
        require(not refine or check_support, "boundary needs supported patches")
        self.refine = refine
        self.passage = None
        self.check_support = check_support
        self.complementary = complementary
        self.mapping = CameraMap(camera)
        self.view = None
        self.history = deque(maxlen=config.MATCH_FRAMES)

    def update(self, camera, view, time_ns, image, *, exclude=None):
        """Return a diagnostic record and a fresh byte mask, or None if evidence is unavailable."""
        require(camera == self.mapping.camera and identifier(view), "wrong camera or missing view")
        self.passage = None
        last = self.mapping.last
        require(type(time_ns) is int and time_ns >= 0 and (last is None or time_ns > last),
                "stale or unordered timestamp")
        if image is not None:
            check_image(image)
        if exclude is not None:
            require(image is not None and isinstance(exclude, np.ndarray)
                    and exclude.shape == image.shape[:2] and exclude.dtype == np.uint8,
                    "wrong exclusion mask")
        if self.view is not None and view != self.view:
            self.history.clear()
            self.mapping = CameraMap(camera)
        self.view = view
        row = self.mapping.update(time_ns, image)
        version = "dual-surface-01" if self.complementary else VERSION
        info = dict(camera=camera, view=view, time_ns=time_ns,
                    version=version+("-boundary" if self.refine else "-supported" if self.check_support else ""),
                    alignment=row, evidence_ns=[], pixels=None)
        if row["state"] != "observing":
            # Even a verified translation changes the pixel coordinates of the draft.
            self.history.clear()
            return dict(info, state="unavailable", reason=row["reason"] or row["state"]), None

        small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
        veto = None
        if exclude is not None:
            blocked = cv2.resize((exclude != 0).astype(np.float32), SIZE, interpolation=cv2.INTER_AREA)
            veto = (blocked > 0).astype(np.uint8)
        shared = features(small, config.SURFACE_REPEATED.step)
        patch = proposal(small, veto, limits=config.SURFACE_REPEATED, prepared=shared)
        extra = None
        if self.complementary:
            extra = proposal(small, veto, limits=config.SURFACE_COMPLEMENT, local=True, prepared=shared)
        if self.check_support:
            support = supported(patch if extra is None else patch | extra)
            patch &= support
            if extra is not None:
                extra &= support
        # Also veto coherent, low-contrast steps which are easy to miss in compression noise.
        delta = cv2.absdiff(small, self.mapping.color)
        gray = cv2.absdiff(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), self.mapping.gray)
        faint = cv2.bitwise_not(cv2.inRange(delta, (0,)*3, (config.FAINT_CHANNEL,)*3))
        faint |= cv2.compare(gray, config.SURFACE_LUMA_CHANGE, cv2.CMP_GT)
        coherent = cv2.morphologyEx(faint, cv2.MORPH_OPEN, MARGIN)
        changed = cv2.dilate(coherent, MARGIN, iterations=config.SURFACE_MARGIN) != 0
        patch[changed] = 0
        if extra is not None:
            extra[changed] = 0
        self.history.append((time_ns, small, patch, extra))
        info["evidence_ns"] = [t for t, _, _, _ in self.history]
        if len(self.history) < config.MATCH_FRAMES:
            return dict(info, state="checking", reason="settling"), None

        # A stationary new object can look like floor in several consecutive frames.
        # Test the whole colour range against the original view as well as recent looks.
        low = high = self.mapping.color
        visible = patch.copy()
        alternate = extra.copy() if extra is not None else None
        for _, color, mask, second in self.history:
            low = cv2.min(low, color)
            high = cv2.max(high, color)
            cv2.bitwise_and(visible, mask, dst=visible)
            if alternate is not None:
                cv2.bitwise_and(alternate, second, dst=alternate)
        # Each profile must survive the full history on its own.
        if alternate is not None:
            visible |= alternate
        stable = cv2.inRange(cv2.subtract(high, low), (0,)*3, (config.CHANGE_CHANNEL,)*3)
        stable = cv2.erode(stable, MARGIN)
        visible &= stable
        if self.refine and cv2.countNonZero(visible):
            smooth = cv2.inRange(shared[1], (0,)*3, (config.BOUNDARY_CONTRAST,)*3)
            self.passage = (stable != 0) & ~changed & (smooth != 0)
            if veto is not None:
                self.passage &= veto == 0
        h, w = image.shape[:2]
        result = cv2.resize(visible, (w, h), interpolation=cv2.INTER_NEAREST)
        if exclude is not None:
            result[exclude != 0] = 0
        pixels = cv2.countNonZero(result)
        return dict(info, pixels=pixels, state="draft" if pixels else "empty",
                    reason=None if pixels else "no_stable_patch"), result
