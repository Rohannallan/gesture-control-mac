"""Where does each frame's time go? Runs the normal program and prints a breakdown.

    .venv/bin/python experiments/loop_timing.py

It is the ordinary program (cursor control, preview, keys) with a stopwatch around each step.
Every five seconds it prints, for the processing thread (camera frame to cursor) and for the
preview on the main thread, how many updates a second each made and the average time per
update spent in each step, and how often the head model ran on its own thread. Start it, play for a minute,
and quit with q. The same reports are added to recordings/loop_timing.txt.

Written because the combat1 and combat2 recordings show frames falling from 29 to 7 a second
while a full-screen game runs. Its first run found the preview's waitKey taking about 95 ms
a frame behind the game, which is why the cursor now has a thread of its own.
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
totals = defaultdict(float)  # (thread name, step name) -> seconds in the current report period
counts = defaultdict(int)
lock = threading.Lock()


def timed(name, function):
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            spent = time.perf_counter() - start
            key = (threading.current_thread().name, name)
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
    """The preview calls waitKey many times a second, so it is where the report is printed."""
    global period_start
    now = time.perf_counter()
    if now - period_start >= REPORT_EVERY_S:
        with lock:
            span = now - period_start
            lines = [f"\n{time.strftime('%H:%M:%S')}"]
            for thread, counted_step, what in (("processing", "hand model", "cursor updates"),
                                               ("MainThread", "show preview (imshow)", "preview updates")):
                per = counts[(thread, counted_step)]
                lines.append(f"  {thread} thread: {per / span:.1f} {what} a second; average ms per update:")
                steps = [(name, seconds) for (t, name), seconds in totals.items() if t == thread]
                accounted = 0.0
                for name, seconds in sorted(steps, key=lambda item: item[1], reverse=True):
                    accounted += 1000 * seconds / max(per, 1)
                    lines.append(f"    {1000 * seconds / max(per, 1):6.1f}  {name}")
                lines.append(f"    {1000 * span / max(per, 1) - accounted:6.1f}  not covered by the steps above")
            for (thread, name), seconds in sorted(totals.items()):
                if thread not in ("processing", "MainThread"):
                    lines.append(f"  [{thread}] {name}: {counts[(thread, name)] / span:.1f} a second, "
                                 f"{1000 * seconds / max(counts[(thread, name)], 1):.1f} ms each")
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
