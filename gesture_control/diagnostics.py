"""Diagnostics: the session metrics and what is drawn over the camera preview.

The preview is meant to show which stage a failure is in without editing code:
camera (camera FPS, skipped, stalls) -> hand model (hand, dropouts, inference time) ->
gesture (the two pinch readings against their thresholds) -> interaction (mode, toggles,
clicks) -> output (the position last sent, and whether macOS accepts events at all).
"""

import statistics
import time

import cv2

from gesture_control.config import ACTIVE_REGION, MIDDLE_CLEAR, PINCH_ENTER, POINTER_LANDMARK, SCROLL_ENTER
from gesture_control.mapping import to_screen
from gesture_control.perception import HAND_CONNECTIONS, INDEX_TIP, MIDDLE_TIP, THUMB_TIP


class Metrics:
    def __init__(self):
        self.reset()

    def reset(self):
        self.start = time.perf_counter()
        self.frames = self.hand_frames = self.dropouts = self.clicks = self.double_clicks = 0
        self.skipped = self.stalls = 0  # camera frames never processed; waits with no frame at all
        self.infer_ms, self.latency_ms = [], []
        self.camera_fps = self.processed_fps = 0.0
        self._last_t = self._last_seq = None

    def frame(self, now, seq):
        """Count one processed frame. `seq` numbers the camera's frames, so gaps are frames it skipped."""
        self.frames += 1
        if self._last_t is not None:
            dt, delivered = max(now - self._last_t, 1e-6), seq - self._last_seq
            self.skipped += delivered - 1
            for name, rate in (("processed_fps", 1 / dt), ("camera_fps", delivered / dt)):
                previous = getattr(self, name)
                setattr(self, name, 0.9 * previous + 0.1 * rate if previous else rate)
        self._last_t, self._last_seq = now, seq

    def summary(self):
        dur = time.perf_counter() - self.start

        def pct(v, p):
            return sorted(v)[min(len(v) - 1, int(len(v) * p))] if v else float("nan")

        lines = [
            "", "=== Metrics summary ===",
            f"duration            {dur:6.1f} s",
            f"processed FPS       {self.frames / dur if dur else 0:6.1f}   (target >= 20)",
            f"camera frames       {self.skipped:6d} skipped, {self.stalls} stalls",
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


def mode(facts, hand_seen, holding, dragging):
    """What the interaction is doing on this frame, in a word or two."""
    if facts.scrolling:
        return "SCROLL" if facts.scroll_live else "SCROLL kept (no hand)" if not hand_seen else "SCROLL kept (reads open)"
    if facts.pinched:
        name = "DRAG" if dragging else "HOLD" if holding else "PINCH"
        return name if hand_seen else f"{name} kept (no hand)"
    if not hand_seen:
        return "no hand"
    return "settling (just came into view)" if facts.settling else "point"


def status_lines(metrics, hand, pipeline, sent, recording=None):
    """The text shown over the preview, one stage of the pipeline per line.

    hand: the HandState of the hand that drives the cursor. sent: the screen position last
    sent to macOS, or None. recording: (name, frames, dropped) or None.
    """
    facts = hand.facts

    def on(flag):
        return "ON" if flag else "off"

    def at(point):
        return "(   -,   -)" if point is None else f"({point[0]:4.0f},{point[1]:4.0f})"

    def screen(region_point):
        return None if region_point is None else to_screen(region_point, pipeline.display)

    latency = metrics.latency_ms[-1] if pipeline.control and hand.seen and metrics.latency_ms else float("nan")
    lines = [
        f"camera {metrics.camera_fps:4.1f} fps   processed {metrics.processed_fps:4.1f} fps"
        f"   skipped {metrics.skipped}   stalls {metrics.stalls}",
        f"hand {'YES' if hand.seen else 'no '}   dropouts {metrics.dropouts}   infer {metrics.infer_ms[-1]:4.1f} ms"
        f"   frame->cursor {latency:4.1f} ms",
        f"index {facts.index_ratio:.2f} (click <{PINCH_ENTER:.2f})   middle {facts.middle_ratio:.2f}"
        f" (scroll <{SCROLL_ENTER:.2f}, click >{MIDDLE_CLEAR:.2f})",
        f"mode {mode(facts, hand.seen, hand.holding, hand.dragging)}"
        f"   clicks {metrics.clicks} (double {metrics.double_clicks})",
        f"pointer raw {at(screen(hand.pointer_raw))}  filtered {at(screen(hand.pointer_filtered))}  sent {at(sent)}",
        f"[m] control {on(pipeline.control)}   [c] click {on(pipeline.clicking)}   [d] drag {on(pipeline.drag)}"
        "   [r] reset   [q] quit",
    ]
    if recording:
        name, frames, dropped = recording
        lines.append(f"REC {name}: {frames} frames" + (f"   DROPPED {dropped}" if dropped else ""))
    return lines


def draw_overlay(frame, lm, lines, pinched, scrolling, banner=None):
    """Draw the hand, the active region, the status lines and, top right, a (text, colour) banner."""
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
    if lines:
        # Darken the strip behind the text. An outline was used before, but a thicker stroke is
        # also a wider one in this OpenCV, so the outline drifted off the letters along the line.
        strip = frame[:10 + 18 * len(lines)]
        strip[:] = strip // 3
    for i, text in enumerate(lines):
        cv2.putText(frame, text, (8, 18 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    if banner:
        text, colour = banner
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.rectangle(frame, (w - tw - 20, h - th - 22), (w - 6, h - 6), colour, -1)
        cv2.putText(frame, text, (w - tw - 13, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)


def control_banner(control, events_allowed):
    """The one thing that must be readable at a glance: is this program moving the mouse?"""
    if not control:
        return "MOUSE CONTROL OFF", (90, 90, 90)
    if not events_allowed:
        return "ON, BUT NO ACCESSIBILITY PERMISSION", (0, 0, 200)
    return "MOUSE CONTROL ON", (0, 150, 0)
