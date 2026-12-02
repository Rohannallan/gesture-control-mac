"""Body tracking beside the control loop, never in it.

The pose model runs on its own thread, on the newest frame it is offered. The camera loop
offers a frame and reads the latest result; neither call waits. A slow or failed pose model
does not move the cursor and does not stop the hands.
"""

import threading
import time

from gesture_control.config import BODY_INTERVAL_S


class LatestBody:
    def __init__(self, landmarker):
        self.error = None
        self._landmarker = landmarker
        self._cond = threading.Condition()
        self._job = None
        self._offered_stamp = float("-inf")
        self._result = (None, None)
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="body", daemon=True)
        self._thread.start()

    def offer(self, frame, stamp):
        """Hand over a camera frame taken at `stamp` seconds. Returns at once."""
        if self.error is not None or stamp - self._offered_stamp < BODY_INTERVAL_S:
            return
        self._offered_stamp = stamp
        with self._cond:
            self._job = (frame.copy(), stamp)
            self._cond.notify()

    def latest(self):
        """(the newest BodyObservation, the milliseconds it took), or (None, None) before the first."""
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
                (frame, stamp), self._job = self._job, None
            started = time.perf_counter()
            try:
                observation = self._landmarker.detect(frame, stamp)
            except Exception as error:  # a pose-model failure ends body tracking, not the session
                self.error = error
                self._result = (None, None)
                return
            self._result = (observation, (time.perf_counter() - started) * 1000)
