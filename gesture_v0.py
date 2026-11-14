"""Gesture Control Mac - V0 feasibility prototype.

Built-in camera -> MediaPipe hand landmarks -> cursor -> pinch click.
Everything runs locally. No frame is saved or leaves the Mac.

Run:   .venv/bin/python gesture_v0.py
Keys (OpenCV window must be focused):
    m  toggle mouse control (starts OFF: landmark-only view)
    c  toggle pinch click
    d  toggle drag (pinch-hold) instead of instant click
    r  reset metrics
    q / Esc  quit and print the metrics summary
"""

import math
import statistics
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import Quartz
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# ----------------------------------------------------------------------------
# Tunables. Everything empirical lives here.
# ----------------------------------------------------------------------------
CAMERA_INDEX = 0
CAMERA_WIDTH, CAMERA_HEIGHT = 640, 480
MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"

# Part of the (mirrored) camera image that maps to the full primary display.
# Normalized (left, top, right, bottom). Smaller region = less arm travel,
# but more amplified jitter.
ACTIVE_REGION = (0.075, 0.075, 0.925, 0.925)

# Pointer anchor landmark: 8 = index fingertip (the brief), 5 = index knuckle
# (moves far less during a pinch; try it if clicks slip off target).
POINTER_LANDMARK = 8

# One Euro filter, applied in normalized screen space (0..1).
# MIN_CUTOFF lower -> steadier when still but laggier. BETA higher -> less lag
# when moving fast. BETA = 0 makes it a plain EMA.
SMOOTH_MIN_CUTOFF = 1.2  # Hz
SMOOTH_BETA = 6.0

# Pinch = thumb-tip to index-tip distance / hand size (wrist to middle knuckle).
PINCH_ENTER = 0.22  # below this -> pinched
PINCH_EXIT = 0.35  # above this -> released (hysteresis)

# Pinching drags the index tip toward the thumb, so the cursor slips just
# before the click. Click where the cursor was this long ago instead.
CLICK_LOOKBACK_S = 0.12

MIN_DETECTION_CONFIDENCE = 0.5
MIN_TRACKING_CONFIDENCE = 0.5
# ----------------------------------------------------------------------------

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_MCP = 0, 4, 8, 9
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


class LatestFrame:
    """Background reader that keeps only the newest camera frame."""

    def __init__(self, cap):
        self.cap = cap
        self.cond = threading.Condition()
        self.frame, self.stamp, self.seq = None, 0.0, 0
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.005)
                continue
            with self.cond:
                self.frame, self.stamp = frame, time.perf_counter()
                self.seq += 1
                self.cond.notify()

    def next(self, last_seq, timeout=1.0):
        """Block until a frame newer than last_seq exists."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq != last_seq, timeout):
                return None, 0.0, last_seq
            return self.frame, self.stamp, self.seq


class OneEuro:
    """One Euro filter for a small vector (Casiez et al. 2012)."""

    def __init__(self, min_cutoff, beta, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self):
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(dt, cutoff):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))

    def __call__(self, x, t):
        if self.x is None:
            self.x, self.dx, self.t = x, np.zeros_like(x), t
            return x
        dt = max(t - self.t, 1e-3)
        a_d = self._alpha(dt, self.d_cutoff)
        self.dx = a_d * (x - self.x) / dt + (1 - a_d) * self.dx
        cutoff = self.min_cutoff + self.beta * float(np.linalg.norm(self.dx))
        a = self._alpha(dt, cutoff)
        self.x, self.t = a * x + (1 - a) * self.x, t
        return self.x


class Mouse:
    """Thin wrapper over Quartz CGEvents for the primary display."""

    def __init__(self):
        b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        self.x0, self.y0 = b.origin.x, b.origin.y
        self.w, self.h = b.size.width, b.size.height
        self.down = False

    def _post(self, kind, pos):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, pos, Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def to_screen(self, n):
        """Normalized (0..1) -> screen points, kept 1pt inside the display."""
        x = self.x0 + min(max(n[0], 0.0), 1.0) * (self.w - 1)
        y = self.y0 + min(max(n[1], 0.0), 1.0) * (self.h - 1)
        return (x, y)

    def move(self, pos):
        kind = Quartz.kCGEventLeftMouseDragged if self.down else Quartz.kCGEventMouseMoved
        self._post(kind, pos)

    def press(self, pos):
        if not self.down:
            self._post(Quartz.kCGEventLeftMouseDown, pos)
            self.down = True

    def release(self, pos):
        if self.down:
            self._post(Quartz.kCGEventLeftMouseUp, pos)
            self.down = False


class Metrics:
    def __init__(self):
        self.reset()

    def reset(self):
        self.start = time.perf_counter()
        self.frames = self.hand_frames = self.dropouts = self.clicks = 0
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
            f"clicks emitted      {self.clicks:6d}",
        ]
        if self.infer_ms:
            lines.append(f"inference ms        median {statistics.median(self.infer_ms):.1f}   p95 {pct(self.infer_ms, 0.95):.1f}")
        if self.latency_ms:
            lines.append(
                f"frame->cursor ms    median {statistics.median(self.latency_ms):.1f}   p95 {pct(self.latency_ms, 0.95):.1f}"
                "   (excludes camera sensor/exposure delay, ~1 frame)"
            )
        return "\n".join(lines)


def pinch_ratio(lm, w, h):
    """Thumb-index distance over hand size, in pixel space (aspect-correct)."""
    def d(a, b):
        return math.hypot((lm[a].x - lm[b].x) * w, (lm[a].y - lm[b].y) * h)
    return d(THUMB_TIP, INDEX_TIP) / max(d(WRIST, MIDDLE_MCP), 1e-6)


def to_region(x, y):
    """Camera-normalized point -> 0..1 inside the active region (unclamped)."""
    l, t, r, b = ACTIVE_REGION
    return np.array([(x - l) / (r - l), (y - t) / (b - t)])


def draw_overlay(frame, lm, lines, pinched):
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
    for i, text in enumerate(lines):
        y = 18 + 18 * i
        cv2.putText(frame, text, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(frame, text, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)


def main():
    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}\nSee README.md (Setup) for the download command.")
    if hasattr(Quartz, "CGPreflightPostEventAccess") and not Quartz.CGPreflightPostEventAccess():
        print("WARNING: no Accessibility permission, so cursor/click events will be ignored.\n"
              "  Grant it to your terminal app in System Settings > Privacy & Security > Accessibility,\n"
              "  then restart the terminal.")
        if hasattr(Quartz, "CGRequestPostEventAccess"):
            Quartz.CGRequestPostEventAccess()

    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_AVFOUNDATION)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    if not cap.isOpened():
        raise SystemExit("Could not open the camera. Grant Camera permission to your terminal app\n"
                         "in System Settings > Privacy & Security > Camera, then retry.")

    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(MODEL_PATH)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=MIN_DETECTION_CONFIDENCE,
        min_tracking_confidence=MIN_TRACKING_CONFIDENCE,
    ))

    frames = LatestFrame(cap)
    mouse = Mouse()
    smooth = OneEuro(SMOOTH_MIN_CUTOFF, SMOOTH_BETA)
    metrics = Metrics()
    history = deque()  # (time, normalized screen pos) for click lookback

    control = drag = False
    clicking = True
    pinched = had_hand = False
    drag_offset = np.zeros(2)
    frozen = None  # cursor position held during a non-drag pinch
    seq, fps, last_t, last_ts_ms = 0, 0.0, time.perf_counter(), 0
    ratio = float("nan")

    print(__doc__)
    try:
        while True:
            frame, stamp, seq = frames.next(seq)
            if frame is None:
                print("No camera frames arriving (camera permission?).")
                break
            frame = cv2.flip(frame, 1)  # mirror, so moving right moves the cursor right
            h, w = frame.shape[:2]

            t0 = time.perf_counter()
            ts_ms = max(int(stamp * 1000), last_ts_ms + 1)
            last_ts_ms = ts_ms
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts_ms)
            now = time.perf_counter()
            metrics.infer_ms.append((now - t0) * 1000)
            metrics.frames += 1
            fps = 0.9 * fps + 0.1 / max(now - last_t, 1e-6) if fps else 1 / max(now - last_t, 1e-6)
            last_t = now

            lm = result.hand_landmarks[0] if result.hand_landmarks else None
            if lm:
                metrics.hand_frames += 1
                had_hand = True
                ratio = pinch_ratio(lm, w, h)
                p = lm[POINTER_LANDMARK]
                pos = smooth(to_region(p.x, p.y), now)
                history.append((now, pos))
                while history and now - history[0][0] > 0.5:
                    history.popleft()

                was = pinched
                pinched = ratio < (PINCH_EXIT if pinched else PINCH_ENTER)
                if pinched and not was:
                    # Anchor the click where the cursor was before the pinch moved the fingertip.
                    anchor = next((q for ts, q in history if now - ts <= CLICK_LOOKBACK_S), pos)
                    drag_offset = anchor - pos
                    frozen = anchor
                    if control and clicking:
                        spos = mouse.to_screen(anchor)
                        mouse.move(spos)
                        mouse.press(spos)
                        if not drag:
                            mouse.release(spos)
                        metrics.clicks += 1
                elif was and not pinched:
                    mouse.release(mouse.to_screen(pos + drag_offset))
                    frozen = None
                    smooth.reset()  # avoid a slide from the frozen spot

                if control:
                    if pinched and not (drag and mouse.down):
                        target = frozen  # hold still during a click pinch
                    elif pinched:
                        target = pos + drag_offset
                    else:
                        target = pos
                    mouse.move(mouse.to_screen(target))
                    metrics.latency_ms.append((time.perf_counter() - stamp) * 1000)
            else:
                if had_hand:
                    metrics.dropouts += 1
                    had_hand = False
                if mouse.down:
                    loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                    mouse.release((loc.x, loc.y))
                pinched, frozen, ratio = False, None, float("nan")
                smooth.reset()
                history.clear()

            lat = metrics.latency_ms[-1] if (control and lm and metrics.latency_ms) else float("nan")
            draw_overlay(frame, lm, [
                f"FPS {fps:4.1f}   infer {metrics.infer_ms[-1]:4.1f} ms   frame->cursor {lat:4.1f} ms",
                f"hand {'YES' if lm else 'no '}   dropouts {metrics.dropouts}   pinch ratio {ratio:.2f}"
                f"  [{'PINCHED' if pinched else 'open'}]",
                f"[m] control {'ON' if control else 'off'}   [c] click {'ON' if clicking else 'off'}"
                f"   [d] drag {'ON' if drag else 'off'}   clicks {metrics.clicks}",
                "[r] reset metrics   [q] quit",
            ], pinched)
            cv2.imshow("Gesture Control V0", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord("m"):
                control = not control
            elif key == ord("c"):
                clicking = not clicking
            elif key == ord("d"):
                drag = not drag
            elif key == ord("r"):
                metrics.reset()
            if key in (ord("m"), ord("c"), ord("d")) and mouse.down:
                loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                mouse.release((loc.x, loc.y))
    except KeyboardInterrupt:
        pass
    finally:
        if mouse.down:
            loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
            mouse.release((loc.x, loc.y))
        frames.running = False
        time.sleep(0.05)
        cap.release()
        landmarker.close()
        cv2.destroyAllWindows()
        print(metrics.summary())


if __name__ == "__main__":
    main()
