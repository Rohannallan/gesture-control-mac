"""Slower models beside the control loop, never in it: the pose model, and the object detector;
and one-off readings of a model on one camera (OneReading).

Each runs on its own thread, on the newest frame it is offered, at most once per interval. The
camera loop offers a frame and reads the latest result; neither call waits. A slow or failed
model does not move the cursor and does not stop the hands.
"""

import threading
import time

from gesture_control.capture import CameraUnavailable, open_camera
from gesture_control.config import BODY_INTERVAL_S, LOOK_SETTLE_S


class LatestModel:
    def __init__(self, landmarker, interval=BODY_INTERVAL_S, name="body"):
        """`landmarker.detect(frame, stamp)` gives an observation; it runs at most every `interval` s."""
        self.error = None
        self._interval = interval
        self._landmarker = landmarker
        self._cond = threading.Condition()
        self._job = None
        self._offered_stamp = float("-inf")
        self._result = (None, None)
        self._running = True
        self._thread = threading.Thread(target=self._loop, name=name, daemon=True)
        self._thread.start()

    def offer(self, frame, stamp, *more):
        """Hand over a camera frame taken at `stamp` seconds, and anything more `detect` takes. Returns at once."""
        if self.error is not None or stamp - self._offered_stamp < self._interval:
            return
        self._offered_stamp = stamp
        with self._cond:
            self._job = (frame.copy(), stamp, more)
            self._cond.notify()

    def latest(self):
        """(the newest observation, the milliseconds it took), or (None, None) before the first."""
        return self._result

    def close(self):
        with self._cond:
            self._running = False
            self._cond.notify()
        self._thread.join()
        self._landmarker.close()

    def _loop(self):
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._job is not None or not self._running)
                if not self._running:
                    return
                (frame, stamp, more), self._job = self._job, None
            started = time.perf_counter()
            try:
                observation = self._landmarker.detect(frame, stamp, *more)
            except Exception as error:  # a model failure ends this model's tracking, not the session
                self.error = error
                self._result = (None, None)
                return
            self._result = (observation, (time.perf_counter() - started) * 1000)


class OneReading:
    """One reading of a model on one camera, beside the loop: "what do you see through the webcam?".

    The loop offers frames of a camera already open, and the first is read; or, given `camera`, a
    closed camera is opened, read for LOOK_SETTLE_S so its exposure settles, and closed again.
    `result` is the model's observation once `done`; `error` says why there is none.
    """

    def __init__(self, landmarker, *, camera=None, inline=False):
        self.result = self.error = None
        self.done = False
        self._landmarker, self._inline = landmarker, inline
        self._cond = threading.Condition()
        self._job = None
        self._taken = False
        if camera is not None:
            if inline:
                self._open(camera)
            else:
                threading.Thread(target=self._open, args=(camera,), name="one-reading", daemon=True).start()
        elif not inline:
            threading.Thread(target=self._loop, name="one-reading", daemon=True).start()

    def offer(self, frame, now):
        """A frame of the open camera, taken at `now` seconds. Only the first is read."""
        with self._cond:
            if self._taken:
                return
            self._taken = True
            if not self._inline:
                self._job = (frame.copy(), now)
                self._cond.notify()
                return
        self._read(frame, now)

    def _loop(self):
        with self._cond:
            self._cond.wait_for(lambda: self._job is not None)
            frame, now = self._job
        self._read(frame, now)

    def _open(self, camera):
        try:
            cap = open_camera(camera)
        except CameraUnavailable as error:
            self.error = error
            self._finish()
            return
        frame = None
        try:
            opened = time.monotonic()
            while time.monotonic() - opened < LOOK_SETTLE_S:
                ok, picture = cap.read()
                if ok:
                    frame = picture
        finally:
            cap.release()
        if frame is None:
            self.error = CameraUnavailable("No picture arrived.")
            self._finish()
            return
        self._read(frame, time.perf_counter())

    def _read(self, frame, now):
        try:
            self.result = self._landmarker.detect(frame, now)
        except Exception as error:  # a model failure is this answer's, said; it never stops the session
            self.error = error
        self._finish()

    def _finish(self):
        self._landmarker.close()
        self.done = True
