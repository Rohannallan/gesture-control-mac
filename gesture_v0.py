"""Gesture Control Mac - V0 feasibility prototype.

Built-in camera -> MediaPipe hand landmarks -> cursor -> pinch click.
Gestures: thumb+index pinch = click, two quick pinches = double-click (open),
thumb+middle pinch held while moving the hand up/down = scroll.
Everything runs locally. No frame is saved or leaves the Mac.

Run:   .venv/bin/python gesture_v0.py
       .venv/bin/python gesture_v0.py --record NAME   (also saves hand landmarks, never
                                                       images, to recordings/NAME.jsonl)
Keys (OpenCV window must be focused):
    m  toggle mouse control (starts OFF: landmark-only view)
    c  toggle pinch click
    d  toggle drag (pinch-hold) instead of instant click
    r  reset metrics
    q / Esc  quit and print the metrics summary
"""

import argparse
import signal
import time
from pathlib import Path

import cv2

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera
from gesture_control.config import CAMERA_GIVE_UP_S, CAMERA_STALL_S
from gesture_control.diagnostics import Metrics, draw_overlay
from gesture_control.interaction import Press
from gesture_control.output import QuartzMouseOutput, ensure_event_access
from gesture_control.perception import HandLandmarker
from gesture_control.pipeline import Pipeline
from gesture_control.recording import Recorder

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"
RECORDINGS_DIR = Path(__file__).parent / "recordings"
TOGGLE_KEYS = {ord("m"): "control", ord("c"): "clicking", ord("d"): "drag"}
# Ways the program is told to stop other than q or Ctrl-C: `kill`, and the terminal window closing.
STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP)


def _stop(signum, frame):
    raise SystemExit(0)  # unwinds through main()'s cleanup, so no button is left held


def main(argv=None):
    parser = argparse.ArgumentParser(description="Control the Mac cursor with hand gestures from the built-in camera.")
    parser.add_argument("--record", metavar="NAME", help="save this run's hand landmarks to recordings/NAME.jsonl")
    args = parser.parse_args(argv)
    record_path = RECORDINGS_DIR / f"{args.record}.jsonl" if args.record else None
    if record_path and record_path.exists():
        raise SystemExit(f"{record_path} already exists. Pick another name or delete it first.")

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
    pipeline = Pipeline(output.display)
    controller = pipeline.controller
    metrics = Metrics()
    recorder = None

    pinched = scrolling = had_hand = False
    seq, fps, last_t = 0, 0.0, time.perf_counter()
    last_frame_t, size = last_t, None
    ratio = mratio = float("nan")

    def send(commands):
        for command in commands:
            output.send(command)
            if isinstance(command, Press):
                metrics.clicks += 1
                metrics.double_clicks += command.clicks == 2

    print(__doc__)
    previous_handlers = {s: signal.signal(s, _stop) for s in STOP_SIGNALS}
    try:
        while True:
            frame, stamp, seq = frames.next(seq, CAMERA_STALL_S)
            if frame is None:
                now = time.perf_counter()
                if now - last_frame_t >= CAMERA_GIVE_UP_S:
                    print("No camera frames arriving (camera permission?).")
                    break
                if size:
                    # A camera that has stopped delivering is a hand that cannot be seen: the
                    # usual grace periods run out and anything held is let go.
                    if recorder:
                        recorder.frame(now, None)
                    send(pipeline.step(None, *size, now)[1])
                continue
            frame = cv2.flip(frame, 1)  # mirror, so moving right moves the cursor right
            h, w = frame.shape[:2]
            size = (w, h)

            t0 = time.perf_counter()
            hand = landmarker.detect(frame, stamp)
            now = last_frame_t = time.perf_counter()
            metrics.infer_ms.append((now - t0) * 1000)
            metrics.frames += 1
            fps = 0.9 * fps + 0.1 / max(now - last_t, 1e-6) if fps else 1 / max(now - last_t, 1e-6)
            last_t = now

            if record_path and recorder is None:
                RECORDINGS_DIR.mkdir(exist_ok=True)
                recorder = Recorder(record_path, w, h)
            if recorder:
                recorder.frame(now, hand)

            lm = hand.image if hand else None
            facts, commands = pipeline.step(hand, w, h, now)
            send(commands)
            ratio, mratio = facts.index_ratio, facts.middle_ratio
            pinched, scrolling = facts.pinched, facts.scrolling
            if lm:
                metrics.hand_frames += 1
                had_hand = True
                if controller.control:
                    metrics.latency_ms.append((time.perf_counter() - stamp) * 1000)
            elif had_hand:
                metrics.dropouts += 1
                had_hand = False

            lat = metrics.latency_ms[-1] if (controller.control and lm and metrics.latency_ms) else float("nan")
            draw_overlay(frame, lm, [
                f"FPS {fps:4.1f}   infer {metrics.infer_ms[-1]:4.1f} ms   frame->cursor {lat:4.1f} ms",
                f"hand {'YES' if lm else 'no '}   dropouts {metrics.dropouts}   pinch {ratio:.2f}"
                f"   scroll {mratio:.2f}  [{'PINCHED' if pinched else 'SCROLL' if scrolling else 'open'}]",
                f"[m] control {'ON' if controller.control else 'off'}   [c] click {'ON' if controller.clicking else 'off'}"
                f"   [d] drag {'ON' if controller.drag else 'off'}   clicks {metrics.clicks}"
                f" (double {metrics.double_clicks})",
                "[r] reset metrics   [q] quit"
                + (f"   REC {record_path.stem}: {recorder.frames} frames" if recorder else ""),
            ], pinched, scrolling)
            cv2.imshow("Gesture Control V0", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key in TOGGLE_KEYS:
                send(pipeline.toggle(TOGGLE_KEYS[key]))
                if recorder:
                    recorder.toggle(TOGGLE_KEYS[key])
            elif key == ord("r"):
                metrics.reset()
    except KeyboardInterrupt:
        pass
    finally:
        # The one way out, whatever ended the loop: q, Ctrl-C, a stop signal, a dead camera
        # or an error. Releasing comes first so nothing below can leave a button held.
        send(pipeline.shutdown())
        for s, handler in previous_handlers.items():
            signal.signal(s, handler)
        if recorder:
            recorder.close()
            print(f"Saved {recorder.frames} frames to {record_path}")
        frames.running = False
        time.sleep(0.05)
        cap.release()
        landmarker.close()
        cv2.destroyAllWindows()
        print(metrics.summary())


if __name__ == "__main__":
    main()
