"""Ruby's wake listener: openWakeWord, trained on her phrases.

The score only nominates. Ruby Wake then reads the same audio with Whisper
(gesture_control.ruby_wake). Inside her Terminal, gesture_control.whisper_ear hears.
"""

import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WAKE_DIR = ROOT / "models" / "wake"
RATE = 16000
WAKE_BLOCK = 1280  # 80 ms, the frame openWakeWord scores
# Kokoro checks: the wake phrases score about 1, and the loudest ordinary
# sentence ("bye bye ruby") stays under 0.5. 0.6 sits in that gap.
WAKE_THRESHOLD = 0.6
# One loud frame is not a wake. Six frames is about half a second.
WAKE_HOLD_FRAMES = 6


class Hearing:
    name = "ruby"
    engines = ("openwakeword", "silero-vad", "whisper")
    # When sound last arrived, or a stream was last asked to open. Ruby Wake's heartbeat reads
    # it: a stream that hangs opening or closing inside Core Audio delivers nothing, and must
    # not look alive.
    heard_at = None

    def input_name(self):
        return "default microphone"

    def wake(self, phrases):
        """Block until the wake score holds, then return that audio for a word check.

        The score only nominates. A single frame, or a video that resembles the
        training clips for a moment, is not enough to open Ruby.
        """
        del phrases
        self.heard_at = time.monotonic()
        model = _wake_model()
        hit = {}
        seen = {"frames": 0, "streak": 0, "last": time.monotonic()}
        audio = np.zeros(0, dtype=np.int16)

        def callback(indata, _frames, _time, status):
            nonlocal audio
            if status or "audio" in hit:
                return
            seen["frames"] += 1
            seen["last"] = self.heard_at = time.monotonic()
            pcm = (np.clip(indata[:, 0], -1, 1) * 32767.0).astype(np.int16)
            audio = np.concatenate((audio, pcm))
            if audio.size > RATE * 3:
                audio = audio[-RATE * 3:]
            # openWakeWord starts with random features. Ignore that warmup.
            if seen["frames"] < 20:
                model.predict(pcm)
                return
            scores = model.predict(pcm)
            seen["streak"] = wake_streak(
                seen["streak"], any(score >= WAKE_THRESHOLD for score in scores.values()))
            if seen["streak"] >= WAKE_HOLD_FRAMES:
                hit["audio"] = audio.copy()

        import sounddevice
        with sounddevice.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                      blocksize=WAKE_BLOCK, callback=callback):
            while "audio" not in hit:
                quiet = time.monotonic() - seen["last"]
                if seen["frames"] == 0 and quiet > 5.0:
                    raise RuntimeError("microphone did not start")
                if seen["frames"] > 0 and quiet > 3.0:
                    raise RuntimeError("microphone went silent")
                time.sleep(0.05)
        return hit["audio"]


def wake_streak(streak, hot):
    """Consecutive frames at or above the wake threshold. A quieter frame starts over."""
    return streak + 1 if hot else 0


def _wake_model():
    models = sorted(WAKE_DIR.glob("*.onnx"))
    if not models:
        raise RuntimeError(
            f"No wake model in {WAKE_DIR}. Train Ruby's phrases with "
            "python -m gesture_control.train_wake")
    from openwakeword.model import Model
    return Model(wakeword_models=[str(path) for path in models],
                 inference_framework="onnx", vad_threshold=0)
