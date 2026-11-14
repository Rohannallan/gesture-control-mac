"""Gesture Control Mac - V0 feasibility prototype.

Built-in camera -> MediaPipe hand landmarks -> cursor -> pinch click.
Gestures: thumb+index pinch = click, two quick pinches = double-click (open),
thumb+middle pinch held while moving the hand up/down = scroll.
Everything runs locally. No frame is saved or leaves the Mac.

Run:   .venv/bin/python gesture_v0.py
Keys (OpenCV window must be focused):
    m  toggle mouse control (starts OFF: landmark-only view)
    c  toggle pinch click
    d  toggle drag (pinch-hold) instead of instant click
    r  reset metrics
    1 / 2 / 3  record labelled samples while you hold an index pinch /
               middle pinch / open hand; 0 stops (see SAMPLES_PATH)
    4  record a normal-use session (keeps recording after the window loses focus)
    q / Esc  quit and print the metrics summary
"""

import csv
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

# The cursor follows the index fingertip (8) while the hand is open. Pinching
# curls that fingertip ~100 px across the screen, so the cursor is really
# "index knuckle (5) + fingertip offset": the offset trails the fingertip by
# POINTER_FINGER_LAG and stops updating once either pinch ratio drops below
# POINTER_FREEZE, which leaves the knuckle (barely moved by a pinch) in charge.
POINTER_LANDMARK = 8
POINTER_BASE = 5
POINTER_FINGER_LAG = 0.15  # seconds
POINTER_FREEZE = 0.40

# One Euro filter, applied in normalized screen space (0..1).
# MIN_CUTOFF lower -> steadier when still but laggier. BETA higher -> less lag
# when moving fast. BETA = 0 makes it a plain EMA.
# Speed is measured in screen-widths per second, so these depend on the
# ACTIVE_REGION size: a bigger region means smaller speeds and less jitter.
SMOOTH_MIN_CUTOFF = 2.5  # Hz
SMOOTH_BETA = 20.0

# Pinch = thumb-tip to fingertip distance / hand size (wrist to middle knuckle),
# measured in the flat image. Thresholds below come from recorded samples
# (pinch_samples.csv): the MIDDLE finger is what tells the two gestures apart.
# In a click pinch it stays well clear of the thumb (0.65+); in a scroll pinch
# it sits at 0.13-0.30, while the index tip lands anywhere from 0.1 to 0.7.
PINCH_ENTER = 0.22  # index: below this -> click pinch...
MIDDLE_CLEAR = 0.55  # ...but only while the middle finger is at least this far away
# Kept just above the highest value seen during a held pinch (0.23), so a
# small opening between the two halves of a double pinch counts as a release.
PINCH_EXIT = 0.27  # index: above this -> released (hysteresis)
SCROLL_ENTER = 0.30  # middle: below this -> scroll pinch, whatever the index does
SCROLL_EXIT = 0.45  # middle: above this -> scroll released...
# ...but only after it has stayed that way this long. A moving hand blurs, so
# the pinch can read as open, or the hand vanish, for a few frames mid-scroll.
SCROLL_GRACE_S = 0.25
GESTURE_FRAMES = 2  # consecutive frames a pinch must hold before it counts

# Pinching drags the index tip toward the thumb, so the cursor slips just
# before the click. Click where the cursor was this long ago instead.
CLICK_LOOKBACK_S = 0.12

# Two thumb+index pinches this close in time and place = one double-click.
DOUBLE_PINCH_S = 1.5  # max seconds between the two pinch starts
DOUBLE_PINCH_RADIUS = 0.12  # max distance apart, as a fraction of the screen

# Scroll = hold a thumb+middle-finger pinch and move the hand up/down. The page
# follows the hand. Pixels scrolled per full screen-height of hand travel;
# make it negative to reverse the direction.
SCROLL_GAIN = 3000

# Diagnostic recorder: every frame's landmarks, tagged with the pose you say
# you are holding, so the gesture rules can be designed from real data.
SAMPLES_PATH = Path(__file__).parent / "pinch_samples.csv"
RECORD_KEYS = {ord("1"): "index_pinch", ord("2"): "middle_pinch", ord("3"): "open",
               ord("4"): "session", ord("0"): ""}

MIN_DETECTION_CONFIDENCE = 0.5
MIN_TRACKING_CONFIDENCE = 0.5
# ----------------------------------------------------------------------------

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP = 0, 4, 8, 9, 12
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
        self.clicks = 1  # 2 marks the press/release as a double-click

    def _post(self, kind, pos):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, pos, Quartz.kCGMouseButtonLeft)
        if kind != Quartz.kCGEventMouseMoved:
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, self.clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def to_screen(self, n):
        """Normalized (0..1) -> screen points, kept 1pt inside the display."""
        x = self.x0 + min(max(n[0], 0.0), 1.0) * (self.w - 1)
        y = self.y0 + min(max(n[1], 0.0), 1.0) * (self.h - 1)
        return (x, y)

    def move(self, pos):
        kind = Quartz.kCGEventLeftMouseDragged if self.down else Quartz.kCGEventMouseMoved
        self._post(kind, pos)

    def press(self, pos, clicks=1):
        if not self.down:
            self.clicks = clicks
            self._post(Quartz.kCGEventLeftMouseDown, pos)
            self.down = True

    def release(self, pos):
        if self.down:
            self._post(Quartz.kCGEventLeftMouseUp, pos)
            self.down = False

    def scroll(self, pixels):
        """Vertical scroll at the cursor. Positive moves the page content down."""
        ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, pixels)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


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


def pinch_ratio(lm, w, h, tip):
    """Thumb-to-fingertip distance over hand size, in pixel space (aspect-correct)."""
    def d(a, b):
        return math.hypot((lm[a].x - lm[b].x) * w, (lm[a].y - lm[b].y) * h)
    return d(THUMB_TIP, tip) / max(d(WRIST, MIDDLE_MCP), 1e-6)


def to_region(x, y):
    """Camera-normalized point -> 0..1 inside the active region (unclamped)."""
    l, t, r, b = ACTIVE_REGION
    return np.array([(x - l) / (r - l), (y - t) / (b - t)])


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
    pinched = scrolling = had_hand = False
    scroll_last = scroll_rem = scroll_ok_t = 0.0
    click_run = scroll_run = 0
    finger_offset, pointer_t = None, 0.0
    last_click_t, last_click_pos = -1e9, np.zeros(2)
    drag_offset = np.zeros(2)
    frozen = None  # cursor position held during a non-drag pinch
    seq, fps, last_t, last_ts_ms = 0, 0.0, time.perf_counter(), 0
    ratio = mratio = float("nan")
    rec_label, rec_file, rec_writer, rec_rows = "", None, None, 0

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
                ratio = pinch_ratio(lm, w, h, INDEX_TIP)
                mratio = pinch_ratio(lm, w, h, MIDDLE_TIP)
                if rec_label:
                    wl = result.hand_world_landmarks[0]
                    if rec_file is None:
                        new = not SAMPLES_PATH.exists()
                        rec_file = open(SAMPLES_PATH, "a", newline="")
                        rec_writer = csv.writer(rec_file)
                        if new:
                            rec_writer.writerow(["label", "t", "w", "h"]
                                                + [f"{k}{i}{a}" for k in ("img", "world") for i in range(21) for a in "xyz"])
                    rec_writer.writerow([rec_label, f"{now:.3f}", w, h]
                                        + [f"{getattr(q, a):.5f}" for pts in (lm, wl) for q in pts for a in "xyz"])
                    rec_rows += 1
                tip, base = lm[POINTER_LANDMARK], lm[POINTER_BASE]
                base_pos = to_region(base.x, base.y)
                reach = to_region(tip.x, tip.y) - base_pos
                if finger_offset is None:
                    finger_offset = reach
                elif min(ratio, mratio) > POINTER_FREEZE:  # hand open: let the fingertip steer
                    dt = now - pointer_t
                    finger_offset = finger_offset + dt / (POINTER_FINGER_LAG + dt) * (reach - finger_offset)
                pointer_t = now
                pos = smooth(base_pos + finger_offset, now)
                history.append((now, pos))
                while history and now - history[0][0] > 0.5:
                    history.popleft()

                # One gesture at a time. The middle finger decides which: near the
                # thumb = scroll, well clear of it = the index is free to click.
                was, was_scrolling = pinched, scrolling
                if scrolling:
                    if mratio < SCROLL_EXIT:
                        scroll_ok_t = now
                    scrolling = now - scroll_ok_t <= SCROLL_GRACE_S
                elif pinched:
                    pinched = ratio < PINCH_EXIT
                else:
                    click_run = click_run + 1 if ratio < PINCH_ENTER and mratio > MIDDLE_CLEAR else 0
                    scroll_run = scroll_run + 1 if mratio < SCROLL_ENTER else 0
                    if scroll_run >= GESTURE_FRAMES:
                        scrolling, scroll_ok_t = True, now
                    elif click_run >= GESTURE_FRAMES:
                        pinched = True
                    if pinched or scrolling:
                        click_run = scroll_run = 0

                if (pinched and not was) or (scrolling and not was_scrolling):
                    # Anchor where the cursor was before the pinch moved the fingertip.
                    anchor = next((q for ts, q in history if now - ts <= CLICK_LOOKBACK_S), pos)
                    frozen = anchor

                if pinched and not was:
                    if control and clicking:
                        double = (now - last_click_t <= DOUBLE_PINCH_S
                                  and np.linalg.norm(anchor - last_click_pos) <= DOUBLE_PINCH_RADIUS)
                        if double:
                            anchor = frozen = last_click_pos  # land exactly on the first click
                            last_click_t = -1e9  # a third pinch starts a fresh click
                            metrics.double_clicks += 1
                        else:
                            last_click_t, last_click_pos = now, anchor
                        spos = mouse.to_screen(anchor)
                        mouse.move(spos)
                        mouse.press(spos, 2 if double else 1)
                        if not drag:
                            mouse.release(spos)
                        metrics.clicks += 1
                    drag_offset = anchor - pos
                elif was and not pinched:
                    mouse.release(mouse.to_screen(pos + drag_offset))
                    frozen = None
                    smooth.reset()  # avoid a slide from the frozen spot
                elif scrolling and not was_scrolling:
                    scroll_last, scroll_rem = pos[1], 0.0
                elif scrolling and scroll_ok_t == now:  # skip frames where the pinch reads open
                    scroll_rem += (pos[1] - scroll_last) * SCROLL_GAIN
                    scroll_last = pos[1]
                    step = int(scroll_rem)  # carry the sub-pixel remainder
                    scroll_rem -= step
                    if step and control:
                        mouse.scroll(step)
                elif was_scrolling and not scrolling:
                    frozen = None
                    smooth.reset()

                if control:
                    if scrolling or (pinched and not (drag and mouse.down)):
                        target = frozen  # hold still during a click pinch or a scroll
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
                if scrolling and now - scroll_ok_t <= SCROLL_GRACE_S:
                    pass  # brief dropout mid-scroll: keep the scroll alive
                else:
                    if mouse.down:
                        loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                        mouse.release((loc.x, loc.y))
                    pinched = scrolling = False
                    click_run = scroll_run = 0
                    finger_offset = None
                    frozen, ratio, mratio = None, float("nan"), float("nan")
                    smooth.reset()
                    history.clear()

            lat = metrics.latency_ms[-1] if (control and lm and metrics.latency_ms) else float("nan")
            draw_overlay(frame, lm, [
                f"FPS {fps:4.1f}   infer {metrics.infer_ms[-1]:4.1f} ms   frame->cursor {lat:4.1f} ms",
                f"hand {'YES' if lm else 'no '}   dropouts {metrics.dropouts}   pinch {ratio:.2f}"
                f"   scroll {mratio:.2f}  [{'PINCHED' if pinched else 'SCROLL' if scrolling else 'open'}]",
                f"[m] control {'ON' if control else 'off'}   [c] click {'ON' if clicking else 'off'}"
                f"   [d] drag {'ON' if drag else 'off'}   clicks {metrics.clicks}"
                f" (double {metrics.double_clicks})",
                "[r] reset metrics   [q] quit"
                + (f"   REC {rec_label}: {rec_rows} rows  [0] stop" if rec_label else ""),
            ], pinched, scrolling)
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
            elif key in RECORD_KEYS:
                rec_label = RECORD_KEYS[key]
            if key in (ord("m"), ord("c"), ord("d")) and mouse.down:
                loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                mouse.release((loc.x, loc.y))
    except KeyboardInterrupt:
        pass
    finally:
        if mouse.down:
            loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
            mouse.release((loc.x, loc.y))
        if rec_file:
            rec_file.close()
            print(f"Saved {rec_rows} labelled samples to {SAMPLES_PATH}")
        frames.running = False
        time.sleep(0.05)
        cap.release()
        landmarker.close()
        cv2.destroyAllWindows()
        print(metrics.summary())


if __name__ == "__main__":
    main()
