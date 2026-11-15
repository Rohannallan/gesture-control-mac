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
import statistics
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import Quartz

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import (
    ACTIVE_REGION,
    CLICK_LOOKBACK_S,
    CURSOR_HISTORY_S,
    DOUBLE_PINCH_RADIUS,
    DOUBLE_PINCH_S,
    POINTER_LANDMARK,
    SCROLL_GAIN,
)
from gesture_control.gestures import GestureRecognizer
from gesture_control.mapping import Display, to_screen
from gesture_control.perception import HAND_CONNECTIONS, INDEX_TIP, MIDDLE_TIP, THUMB_TIP, HandLandmarker
from gesture_control.tracking import PointerTracker

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"

# Diagnostic recorder: every frame's landmarks, tagged with the pose you say
# you are holding, so the gesture rules can be designed from real data.
SAMPLES_PATH = Path(__file__).parent / "pinch_samples.csv"
RECORD_KEYS = {ord("1"): "index_pinch", ord("2"): "middle_pinch", ord("3"): "open",
               ord("4"): "session", ord("0"): ""}

class Mouse:
    """Thin wrapper over Quartz CGEvents for the primary display."""

    def __init__(self):
        b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        self.display = Display(b.origin.x, b.origin.y, b.size.width, b.size.height)
        self.down = False
        self.clicks = 1  # 2 marks the press/release as a double-click

    def _post(self, kind, pos):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, pos, Quartz.kCGMouseButtonLeft)
        if kind != Quartz.kCGEventMouseMoved:
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, self.clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def to_screen(self, n):
        """Normalized (0..1) -> screen points, kept 1pt inside the display."""
        return to_screen(n, self.display)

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

    try:
        cap = open_camera()
    except CameraUnavailable as error:
        raise SystemExit(str(error))

    landmarker = HandLandmarker(MODEL_PATH)

    frames = LatestFrame(cap)
    mouse = Mouse()
    recognizer = GestureRecognizer()
    pointer = PointerTracker()
    metrics = Metrics()
    history = deque()  # (time, normalized screen pos) for click lookback

    control = drag = False
    clicking = True
    pinched = scrolling = had_hand = False
    scroll_last = scroll_rem = 0.0
    scroll_live = False
    last_click_t, last_click_pos = -1e9, np.zeros(2)
    drag_offset = np.zeros(2)
    frozen = None  # cursor position held during a non-drag pinch
    seq, fps, last_t = 0, 0.0, time.perf_counter()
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
            hand = landmarker.detect(frame, stamp)
            now = time.perf_counter()
            metrics.infer_ms.append((now - t0) * 1000)
            metrics.frames += 1
            fps = 0.9 * fps + 0.1 / max(now - last_t, 1e-6) if fps else 1 / max(now - last_t, 1e-6)
            last_t = now

            lm = hand.image if hand else None
            if lm:
                metrics.hand_frames += 1
                had_hand = True
                was, was_scrolling = pinched, scrolling
                facts = recognizer.update(lm, w, h, now)
                ratio, mratio = facts.index_ratio, facts.middle_ratio
                pinched, scrolling, scroll_live = facts.pinched, facts.scrolling, facts.scroll_live
                if rec_label:
                    wl = hand.world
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
                pos = pointer.update(lm, facts.fingertip_steers, now)
                history.append((now, pos))
                while history and now - history[0][0] > CURSOR_HISTORY_S:
                    history.popleft()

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
                    pointer.restart_smoothing()  # avoid a slide from the frozen spot
                elif scrolling and not was_scrolling:
                    scroll_last, scroll_rem = pos[1], 0.0
                elif scrolling and scroll_live:  # skip frames where the pinch reads open
                    scroll_rem += (pos[1] - scroll_last) * SCROLL_GAIN
                    scroll_last = pos[1]
                    step = int(scroll_rem)  # carry the sub-pixel remainder
                    scroll_rem -= step
                    if step and control:
                        mouse.scroll(step)
                elif was_scrolling and not scrolling:
                    frozen = None
                    pointer.restart_smoothing()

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
                facts = recognizer.hand_lost(now)
                ratio, mratio = facts.index_ratio, facts.middle_ratio
                pinched, scrolling, scroll_live = facts.pinched, facts.scrolling, facts.scroll_live
                if not scrolling:  # otherwise a brief dropout mid-scroll: keep the scroll alive
                    if mouse.down:
                        loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                        mouse.release((loc.x, loc.y))
                    frozen = None
                    pointer.reset()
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
