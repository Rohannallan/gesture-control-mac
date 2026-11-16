"""Gesture Control Mac: the app.

Built-in camera -> MediaPipe hand landmarks -> cursor, click, drag and scroll.
Gestures: thumb+index pinch = click, two quick pinches = double-click (open),
thumb+middle pinch held while moving the hand up/down = scroll.
Everything runs locally. No frame is saved or leaves the Mac.

Run:   .venv/bin/python -m gesture_control
       .venv/bin/python -m gesture_control --record NAME   (also saves hand landmarks, never
                                                            images, to recordings/NAME.jsonl)
Keys (the preview window must be focused):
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
from gesture_control.diagnostics import Metrics, control_banner, draw_overlay, status_lines
from gesture_control.interaction import Drag, Move, Press
from gesture_control.output import QuartzMouseOutput, ensure_event_access
from gesture_control.perception import HandLandmarker
from gesture_control.pipeline import Pipeline
from gesture_control.recording import Recorder

# Tuning values live in gesture_control/config.py. What stays here is not tuning.
ROOT = Path(__file__).resolve().parent.parent  # the repository: the model and recordings live beside the package
MODEL_PATH = ROOT / "models" / "hand_landmarker.task"
RECORDINGS_DIR = ROOT / "recordings"
TOGGLE_KEYS = {ord("m"): "control", ord("c"): "clicking", ord("d"): "drag"}
# Ways the program is told to stop other than q or Ctrl-C: `kill`, and the terminal window closing.
STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP)


def _stop(signum, frame):
    raise SystemExit(0)  # unwinds through main()'s cleanup, so no button is left held


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m gesture_control", description="Control the Mac cursor with hand gestures from the built-in camera.")
    parser.add_argument("--record", metavar="NAME", help="save this run's hand landmarks to recordings/NAME.jsonl")
    args = parser.parse_args(argv)
    record_path = RECORDINGS_DIR / f"{args.record}.jsonl" if args.record else None
    if record_path and record_path.exists():
        raise SystemExit(f"{record_path} already exists. Pick another name or delete it first.")

    if not MODEL_PATH.exists():
        raise SystemExit(f"Missing model file: {MODEL_PATH}\nSee README.md (Setup) for the download command.")
    events_allowed = ensure_event_access()
    if not events_allowed:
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

    had_hand = False
    seq, last_frame_t, size = 0, time.perf_counter(), None
    sent = None  # the screen position last sent to macOS

    def send(commands):
        nonlocal sent
        for command in commands:
            output.send(command)
            if isinstance(command, (Move, Drag)):
                sent = command.pos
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
                metrics.stalls += 1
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
            metrics.frame(now, seq)

            if record_path and recorder is None:
                RECORDINGS_DIR.mkdir(exist_ok=True)
                recorder = Recorder(record_path, w, h)
            if recorder:
                recorder.frame(now, hand)

            lm = hand.image if hand else None
            facts, commands = pipeline.step(hand, w, h, now)
            send(commands)
            if lm:
                metrics.hand_frames += 1
                had_hand = True
                if controller.control:
                    metrics.latency_ms.append((time.perf_counter() - stamp) * 1000)
            elif had_hand:
                metrics.dropouts += 1
                had_hand = False

            lines = status_lines(metrics, facts, bool(lm), pipeline, sent,
                                 (record_path.stem, recorder.frames) if recorder else None)
            draw_overlay(frame, lm, lines, facts.pinched, facts.scrolling,
                         control_banner(controller.control, events_allowed))
            cv2.imshow("Gesture Control", frame)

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
