"""Head tracking beside the control loop, never in it.

The face model runs on its own thread, on the newest frame it is offered. The control loop
offers a frame and reads the latest result; neither call waits. So head tracking can be
slow, late or broken without the cursor noticing: an old head observation simply ages, and
whoever uses it checks its age.
"""

import threading
import time

from gesture_control.config import HEAD_INTERVAL_S


class LatestHead:
    def __init__(self, landmarker):
        self.error = None  # the exception that ended head tracking, if one did
        self._landmarker = landmarker
        self._cond = threading.Condition()
        self._job = None  # (frame, stamp) waiting to be looked at; a newer offer replaces it
        self._offered_stamp = float("-inf")
        self._result = (None, None)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def offer(self, frame, stamp):
        """Hand over a camera frame taken at `stamp` seconds. Returns at once.

        Frames closer together than HEAD_INTERVAL_S are not taken: the head moves slowly, and
        the hand model needs the processor more.
        """
        if self.error is not None or stamp - self._offered_stamp < HEAD_INTERVAL_S:
            return
        self._offered_stamp = stamp
        with self._cond:
            self._job = (frame.copy(), stamp)  # the caller goes on to draw on its frame
            self._cond.notify()

    def latest(self):
        """(the newest HeadObservation, the milliseconds it took), or (None, None) before the first."""
        return self._result

    def surface(self):
        """The face model's newest full surface for the HUD (perception.FaceLandmarker.surface), or None."""
        return getattr(self._landmarker, "surface", None)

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
            except Exception as error:  # whatever the face model raises must end head tracking, not the program
                self.error = error
                self._result = (None, None)
                return
            self._result = (observation, (time.perf_counter() - started) * 1000)
