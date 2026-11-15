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
from pathlib import Path

import cv2

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import ACTIVE_REGION, POINTER_LANDMARK
from gesture_control.gestures import GestureRecognizer
from gesture_control.interaction import InteractionController, Press
from gesture_control.output import QuartzMouseOutput, ensure_event_access
from gesture_control.perception import HAND_CONNECTIONS, INDEX_TIP, MIDDLE_TIP, THUMB_TIP, HandLandmarker
from gesture_control.tracking import PointerTracker

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"

# Diagnostic recorder: every frame's landmarks, tagged with the pose you say
# you are holding, so the gesture rules can be designed from real data.
SAMPLES_PATH = Path(__file__).parent / "pinch_samples.csv"
RECORD_KEYS = {ord("1"): "index_pinch", ord("2"): "middle_pinch", ord("3"): "open",
               ord("4"): "session", ord("0"): ""}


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
    if not ensure_event_access():
        print("WARNING: no Accessibility permission, so cursor/click events will be ignored.\n"
              "  Grant it to your terminal app in System Settings > Privacy & Security > Accessibility,\n"
              "  then restart the terminal.")

    try:
        cap = open_camera()
    except CameraUnavailable as error:
        raise SystemExit(str(error))

    landmarker = HandLandmarker(MODEL_PATH)

    frames = LatestFrame(cap)
    output = QuartzMouseOutput()
    recognizer = GestureRecognizer()
    pointer = PointerTracker()
    controller = InteractionController(output.display)
    metrics = Metrics()

    pinched = scrolling = had_hand = False
    seq, fps, last_t = 0, 0.0, time.perf_counter()
    ratio = mratio = float("nan")
    rec_label, rec_file, rec_writer, rec_rows = "", None, None, 0

    def send(commands):
        for command in commands:
            output.send(command)
            if isinstance(command, Press):
                metrics.clicks += 1
                metrics.double_clicks += command.clicks == 2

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
                facts = recognizer.update(lm, w, h, now)
                ratio, mratio = facts.index_ratio, facts.middle_ratio
                pinched, scrolling = facts.pinched, facts.scrolling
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
                commands, restart_smoothing = controller.update(facts, pos, now)
                send(commands)
                if restart_smoothing:
                    pointer.restart_smoothing()
                if controller.control:
                    metrics.latency_ms.append((time.perf_counter() - stamp) * 1000)
            else:
                if had_hand:
                    metrics.dropouts += 1
                    had_hand = False
                facts = recognizer.hand_lost(now)
                ratio, mratio = facts.index_ratio, facts.middle_ratio
                pinched, scrolling = facts.pinched, facts.scrolling
                send(controller.hand_lost(facts))
                if not scrolling:  # otherwise a brief dropout mid-scroll: keep the scroll alive
                    pointer.reset()

            lat = metrics.latency_ms[-1] if (controller.control and lm and metrics.latency_ms) else float("nan")
            draw_overlay(frame, lm, [
                f"FPS {fps:4.1f}   infer {metrics.infer_ms[-1]:4.1f} ms   frame->cursor {lat:4.1f} ms",
                f"hand {'YES' if lm else 'no '}   dropouts {metrics.dropouts}   pinch {ratio:.2f}"
                f"   scroll {mratio:.2f}  [{'PINCHED' if pinched else 'SCROLL' if scrolling else 'open'}]",
                f"[m] control {'ON' if controller.control else 'off'}   [c] click {'ON' if controller.clicking else 'off'}"
                f"   [d] drag {'ON' if controller.drag else 'off'}   clicks {metrics.clicks}"
                f" (double {metrics.double_clicks})",
                "[r] reset metrics   [q] quit"
                + (f"   REC {rec_label}: {rec_rows} rows  [0] stop" if rec_label else ""),
            ], pinched, scrolling)
            cv2.imshow("Gesture Control V0", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord("m"):
                send(controller.toggle_control())
            elif key == ord("c"):
                send(controller.toggle_clicking())
            elif key == ord("d"):
                send(controller.toggle_drag())
            elif key == ord("r"):
                metrics.reset()
            elif key in RECORD_KEYS:
                rec_label = RECORD_KEYS[key]
    except KeyboardInterrupt:
        pass
    finally:
        send(controller.shutdown())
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
