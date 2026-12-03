"""Silero VAD: how likely each 32 ms of microphone audio is to be speech.

Ruby's Whisper hearing uses it to find where a sentence starts and ends, and to keep
silence and noise away from Whisper, which invents words in them.
"""

from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent.parent / "models" / "vad" / "silero_vad.onnx"
RATE = 16000
FRAME = 512  # 32 ms, the frame Silero VAD v5 scores
CONTEXT = 64  # samples of the previous frame that v5 expects in front of each frame
SPEECH = 0.5  # a frame above this is speech
QUIET = 0.35  # a frame below this is not; between the two, a sentence keeps going
MIN_SPEECH_S = 0.25  # less speech than this in a clip is a click or a breath
PAD_S = 0.2  # audio kept either side of trimmed speech


class Vad:
    def __init__(self):
        import onnxruntime

        if not MODEL.is_file():
            raise FileNotFoundError(f"Silero VAD is missing at {MODEL}. See docs/experiments/ruby_speech_models.md.")
        onnxruntime.disable_telemetry_events()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(str(MODEL), sess_options=options,
                                                     providers=["CPUExecutionProvider"])
        self._rate = np.array(RATE, dtype=np.int64)
        self.reset()

    def reset(self):
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(CONTEXT, dtype=np.float32)

    def score(self, frame):
        """Speech probability of the next FRAME float32 samples in [-1, 1]. Keeps state between calls."""
        window = np.concatenate([self._context, frame.astype(np.float32)])[None, :]
        out, self._state = self._session.run(None, {"input": window, "state": self._state, "sr": self._rate})
        self._context = frame[-CONTEXT:].astype(np.float32)
        return float(out[0][0])

    def speech(self, samples):
        """A whole clip trimmed to its speech, or None when it holds none."""
        self.reset()
        scores = np.array([self.score(samples[start:start + FRAME])
                           for start in range(0, len(samples) - FRAME + 1, FRAME)])
        voiced = np.flatnonzero(scores > SPEECH)
        if len(voiced) * FRAME / RATE < MIN_SPEECH_S:
            return None
        pad = int(PAD_S * RATE)
        return samples[max(0, voiced[0] * FRAME - pad):(voiced[-1] + 1) * FRAME + pad]
