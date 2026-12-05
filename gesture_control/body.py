"""Slower models beside the control loop, never in it: the pose model, and the object detector.

Each runs on its own thread, on the newest frame it is offered, at most once per interval. The
camera loop offers a frame and reads the latest result; neither call waits. A slow or failed
model does not move the cursor and does not stop the hands.
"""

import threading
import time

from gesture_control.config import BODY_INTERVAL_S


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
