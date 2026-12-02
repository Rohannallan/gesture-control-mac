"""The audio Kokoro is playing, kept so the echo canceller can subtract it."""

import threading

import numpy as np

from gesture_control.ruby import resample_pcm


class PlaybackReference:
    """A short queue of playback samples at 16 kHz."""

    def __init__(self, max_samples=16000):
        self._lock = threading.Lock()
        self._samples = np.zeros(0, dtype=np.float32)
        self._max = max_samples

    def write(self, samples, rate):
        """Append one played block. `samples` is mono float audio at `rate`."""
        mono = np.asarray(samples, dtype=np.float32).reshape(-1)
        if mono.size == 0:
            return
        if rate != 16000:
            pcm = np.clip(mono, -1, 1)
            raw = (pcm * 32767.0).astype(np.int16).tobytes()
            converted = np.frombuffer(resample_pcm(raw, rate, 16000), dtype=np.int16)
            mono = converted.astype(np.float32) / 32768.0
        with self._lock:
            self._samples = np.concatenate((self._samples, mono))
            if self._samples.size > self._max:
                self._samples = self._samples[-self._max:]

    def read(self, count):
        """The next playback samples, or silence when she is not speaking."""
        with self._lock:
            if self._samples.size == 0:
                return np.zeros(count, dtype=np.float32)
            take = min(count, self._samples.size)
            out = np.zeros(count, dtype=np.float32)
            out[:take] = self._samples[:take]
            self._samples = self._samples[take:]
            return out


PLAYBACK = PlaybackReference()
