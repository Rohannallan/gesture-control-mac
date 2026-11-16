"""Diagnostics: the session metrics and what is drawn over the camera preview."""

import statistics
import time

import cv2

from gesture_control.config import ACTIVE_REGION, POINTER_LANDMARK
from gesture_control.perception import HAND_CONNECTIONS, INDEX_TIP, MIDDLE_TIP, THUMB_TIP


class Metrics:
    def __init__(self):
        self.reset()

    def reset(self):
        self.start = time.perf_counter()
        self.frames = self.hand_frames = self.dropouts = self.clicks = self.double_clicks = 0
        self.infer_ms, self.latency_ms = [], []

    def summary(self):
        dur = time.perf_counter() - self.start

        def pct(v, p):
            return sorted(v)[min(len(v) - 1, int(len(v) * p))] if v else float("nan")

        lines = [
            "", "=== V0 metrics summary ===",
            f"duration            {dur:6.1f} s",
            f"processed FPS       {self.frames / dur if dur else 0:6.1f}   (target >= 20)",
            f"hand detected       {100 * self.hand_frames / max(self.frames, 1):6.1f} % of frames",
            f"tracking dropouts   {self.dropouts:6d}",
            f"clicks emitted      {self.clicks:6d}   (of which double-clicks: {self.double_clicks})",
        ]
        if self.infer_ms:
            lines.append(f"inference ms        median {statistics.median(self.infer_ms):.1f}   p95 {pct(self.infer_ms, 0.95):.1f}")
        if self.latency_ms:
            lines.append(
                f"frame->cursor ms    median {statistics.median(self.latency_ms):.1f}   p95 {pct(self.latency_ms, 0.95):.1f}"
                "   (excludes camera sensor/exposure delay, ~1 frame)"
            )
        return "\n".join(lines)


def draw_overlay(frame, lm, lines, pinched, scrolling):
    h, w = frame.shape[:2]
    l, t, r, b = ACTIVE_REGION
    cv2.rectangle(frame, (int(l * w), int(t * h)), (int(r * w), int(b * h)), (255, 200, 0), 1)
    if lm:
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        for a, c in HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[c], (0, 200, 0), 1)
        for p in pts:
            cv2.circle(frame, p, 2, (0, 255, 0), -1)
        color = (0, 0, 255) if pinched else (0, 255, 255)
        cv2.line(frame, pts[THUMB_TIP], pts[INDEX_TIP], color, 2)
        cv2.circle(frame, pts[POINTER_LANDMARK], 7, color, 2)
        if scrolling:
            cv2.line(frame, pts[THUMB_TIP], pts[MIDDLE_TIP], (255, 0, 255), 2)
    for i, text in enumerate(lines):
        y = 18 + 18 * i
        cv2.putText(frame, text, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(frame, text, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
