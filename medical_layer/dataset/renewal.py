"""Check a measured floor survey at a routine appearance refresh. No drifting references."""

from copy import deepcopy

import cv2
import numpy as np

from .. import config
from .floor import calibrate
from .labels import require
from .view_watch import ViewWatch


def patch_check(before, after, point):
    """Verify the same textured landmark against nearby alternatives."""
    x, y = (int(round(v)) for v in point[2:])
    r, search = config.SETUP_RADIUS, config.SETUP_SEARCH
    limit = r + search
    if not (limit <= x < before.shape[1]-limit and limit <= y < before.shape[0]-limit):
        return dict(reason="border")
    patch = before[y-r:y+r+1, x-r:x+r+1]
    if patch.std() < config.SETUP_TEXTURE:
        return dict(reason="low_texture")
    region = after[y-limit:y+limit+1, x-limit:x+limit+1]
    scores = cv2.matchTemplate(region, patch, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (u, v) = cv2.minMaxLoc(scores)
    dx, dy = u-search, v-search
    # Exclude the central peak's immediate neighbours when testing uniqueness.
    scores[max(0, v-1):v+2, max(0, u-1):u+2] = -1
    margin = peak - float(scores.max())
    reason = None
    if peak < config.SETUP_MIN_CORRELATION or margin < config.SETUP_PEAK_MARGIN:
        reason = "ambiguous"
    elif np.hypot(dx, dy) > config.SETUP_PATCH_SHIFT:
        reason = "displaced"
    return dict(peak=peak, margin=margin, dx=dx, dy=dy, reason=reason)


class SurveyReference:
    """One in-memory original for a confirmed camera. Renewal never changes the anchor."""

    def __init__(self, view, row, image):
        require(row["camera"] == view["camera"] and row["epoch"] == view["epoch"]
                and row["baseline_ns"] == view["baseline_ns"] == row["time_ns"]
                and list(image.shape[1::-1]) == view["size"], "reference mismatch")
        calibrate(view, view["size"])
        self.original = deepcopy(view)
        self.anchor = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        self.watch = ViewWatch(image)
        self.epoch = view["epoch"]
        self.last = row["time_ns"]
        self.retired = False

    def refresh(self, row, image):
        """Call once per new baseline, in order. Only consecutive routine refreshes qualify."""
        view = self.original
        t = row["time_ns"]
        require(row["camera"] == view["camera"] and row["epoch"] > self.epoch
                and t > self.last and row["baseline_ns"] == t, "invalid refresh order")
        valid = (not self.retired and row["epoch"] == self.epoch+1
                 and row["reason"] == "reference_expired" and row["state"] == "checking"
                 and t >= view.get("valid_from_ns", view["baseline_ns"])
                 and (view.get("valid_until_ns") is None or t < view["valid_until_ns"]))
        self.epoch, self.last = row["epoch"], t
        self.retired = True
        if not valid or image is None or list(image.shape[1::-1]) != view["size"]:
            return dict(reason="new_setup_required", view=None)
        current = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        patches = [patch_check(self.anchor, current, p) for p in view["fit"] + view["check"]]
        if any(p["reason"] for p in patches):
            return dict(reason="landmark_mismatch", patches=patches, view=None)
        evidence = self.watch.compare(image)
        if evidence["state"] != "consistent":
            return dict(reason="view_unverified", patches=patches, evidence=evidence, view=None)
        renewed = dict(deepcopy(view), baseline_ns=t, epoch=row["epoch"],
                       valid_from_ns=t, original_ns=view["baseline_ns"])
        self.retired = False
        return dict(reason="verified", patches=patches, evidence=evidence, view=renewed)


def suggest_points(image, boundary):
    """Propose distinctive pixels inside a candidate floor polygon. Never infer scale."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mask = np.zeros_like(gray)
    boundary = np.asarray(boundary, dtype=np.float32)
    require(boundary.ndim == 2 and boundary.shape[1] == 2 and len(boundary) >= 3 and
            np.isfinite(boundary).all() and (boundary >= 0).all() and
            (boundary < gray.shape[::-1]).all(), "invalid boundary")
    require(cv2.isContourConvex(boundary), "expected a convex floor patch")
    cv2.fillConvexPoly(mask, np.int32(boundary), 255)
    margin = 2*config.SETUP_RADIUS+1
    mask = cv2.erode(mask, np.ones((margin, margin), np.uint8))
    corners = cv2.goodFeaturesToTrack(gray, config.ANCHORS, config.ANCHOR_QUALITY,
                                      config.SETUP_RADIUS, mask=mask)
    if corners is None:
        return None
    good = np.float32([p for p in corners[:, 0]
                       if patch_check(gray, gray, (0, 0, *p))["reason"] is None])
    if len(good) < 4 + config.FLOOR_CHECKS:
        return None
    outside = cv2.convexHull(good).reshape(-1, 2)
    if len(outside) < 4 or cv2.contourArea(outside) < config.PAIR_AREA*gray.size:
        return None
    # Reduce the outer hull to four well-spaced corners by removing the point
    # that contributes least area. Choose independent checks inside that hull.
    while len(outside) > 4:
        areas = [cv2.contourArea(np.delete(outside, i, axis=0)) for i in range(len(outside))]
        outside = np.delete(outside, np.argmax(areas), axis=0)
    area = cv2.contourArea(outside)
    if area < config.PAIR_AREA*gray.size:
        return None
    inside = np.float32([p for p in good if cv2.pointPolygonTest(outside, tuple(p), False) > 0])
    if len(inside) < config.FLOOR_CHECKS:
        return None
    selected = []
    for _ in range(config.FLOOR_CHECKS):
        anchors = np.vstack([outside, *selected])
        distances = np.linalg.norm(inside[:, None] - anchors, axis=2).min(axis=1)
        selected.append(inside[distances.argmax()])
    if cv2.contourArea(cv2.convexHull(np.float32(selected))) < area*config.FLOOR_CHECK_SPREAD:
        return None
    return dict(fit=outside.tolist(), check=np.float32(selected).tolist(), review="draft")
