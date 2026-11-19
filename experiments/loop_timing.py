"""Where does each frame's time go? Runs the normal program and prints a breakdown.

    .venv/bin/python experiments/loop_timing.py

It is the ordinary program (cursor control, preview, keys) with a stopwatch around each step
of the main loop. Every five seconds it prints, per processed frame, the average time spent
in each step, and how often the head model ran on its own thread. Start it, play for a minute,
and quit with q. The same reports are added to recordings/loop_timing.txt.

Written because the combat1 and combat2 recordings show frames falling from 29 to 7 a second
while a full-screen game runs: hand inference took about 50 ms, but about 105 ms more went
somewhere else in the loop, and the recordings do not say where.
"""

import sys
import threading
import time
from collections import defaultdict
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gesture_control import (app, capture, diagnostics, head, identity, output, perception, pipeline,  # noqa: E402
                             recording)

REPORT_EVERY_S = 5.0
LOG_PATH = Path(__file__).resolve().parent.parent / "recordings" / "loop_timing.txt"  # each report is also added here
totals = defaultdict(float)  # step name -> seconds in the current report period
counts = defaultdict(int)
lock = threading.Lock()
main_thread = threading.main_thread()


def timed(name, function):
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            spent = time.perf_counter() - start
            key = name if threading.current_thread() is main_thread else f"[other thread] {name}"
            with lock:
                totals[key] += spent
                counts[key] += 1
    return wrapper


def time_method(cls, name, label):
    setattr(cls, name, timed(label, getattr(cls, name)))


time_method(capture.LatestFrame, "next", "wait for camera frame")
time_method(perception.HandLandmarker, "detect", "hand model")
time_method(perception.FaceLandmarker, "detect", "head model")
time_method(head.LatestHead, "offer", "hand frame to head thread")
time_method(identity.HandIdentities, "assign", "hand identities")
time_method(pipeline.Pipeline, "step", "gestures and fusion")
time_method(output.QuartzMouseOutput, "send", "post mouse events")
time_method(recording.SessionRecorder, "frame", "recorder")
app.status_lines = timed("status text", diagnostics.status_lines)
app.draw_overlay = timed("draw overlay", diagnostics.draw_overlay)
cv2.flip = timed("mirror frame", cv2.flip)
cv2.imshow = timed("show preview (imshow)", cv2.imshow)
cv2.waitKey = timed("preview events (waitKey)", cv2.waitKey)

_original_wait_key = cv2.waitKey
period_start = time.perf_counter()


def report_then_wait_key(delay):
    """waitKey runs once per processed frame, so it is where the report is printed."""
    global period_start
    now = time.perf_counter()
    if now - period_start >= REPORT_EVERY_S:
        with lock:
            frames = counts["preview events (waitKey)"]
            span = now - period_start
            lines = [f"\n{time.strftime('%H:%M:%S')}  {frames / span:.1f} frames a second; average ms per frame:"]
            accounted = 0.0
            for key in sorted(totals, key=totals.get, reverse=True):
                if key.startswith("[other thread]"):
                    continue
                per_frame = 1000 * totals[key] / max(frames, 1)
                accounted += per_frame
                lines.append(f"  {per_frame:6.1f}  {key}")
            lines.append(f"  {1000 * span / max(frames, 1) - accounted:6.1f}  not covered by the steps above")
            for key in sorted(k for k in totals if k.startswith("[other thread]")):
                lines.append(f"  {key}: {counts[key] / span:.1f} a second, {1000 * totals[key] / max(counts[key], 1):.1f} ms each")
            print("\n".join(lines))
            with LOG_PATH.open("a") as log:
                log.write("\n".join(lines) + "\n")
            totals.clear()
            counts.clear()
        period_start = now
    return _original_wait_key(delay)


cv2.waitKey = report_then_wait_key

if __name__ == "__main__":
    app.main([])
