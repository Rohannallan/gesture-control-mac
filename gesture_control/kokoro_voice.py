"""Synthesize Ruby's replies with the installed Kokoro model."""

from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "kokoro"
MODEL_FILE = MODEL_DIR / "kokoro-v1.0.int8.onnx"
VOICE_FILE = MODEL_DIR / "voices-v1.0.bin"
DEFAULT_VOICE = "af_bella"


def available_voices():
    import numpy as np

    with np.load(VOICE_FILE, allow_pickle=False) as voices:
        return sorted(voices.files)


class KokoroSpeaker:
    def __init__(self, voice):
        import onnxruntime
        import sounddevice
        from kokoro_onnx import Kokoro

        if not MODEL_FILE.is_file() or not VOICE_FILE.is_file():
            raise FileNotFoundError(f"Install the Kokoro model and voice pack in {MODEL_DIR}. See README.md.")
        onnxruntime.disable_telemetry_events()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = onnxruntime.InferenceSession(str(MODEL_FILE), sess_options=options,
                                               providers=["CPUExecutionProvider"])
        self._model = Kokoro.from_session(session, str(VOICE_FILE))
        self._audio = sounddevice
        self._voice = voice
        self._language = "en-gb" if voice.startswith("b") else "en-us"

    def render(self, text):
        """Generate a fresh PCM waveform for a reply."""
        return self._model.create(text, voice=self._voice, lang=self._language)

    def speak(self, text, stop, muted, *, on_start=None, audio=None):
        """Play PCM in short blocks. Return whether the whole segment played.

        `audio` is this text's (samples, rate) when it was rendered ahead of time.
        """
        if stop.is_set() or muted.is_set():
            return False
        audio, rate = audio if audio is not None else self.render(text)
        if stop.is_set() or muted.is_set() or not audio.size:
            return False
        block = rate // 20
        with self._audio.OutputStream(samplerate=rate, channels=1, dtype="float32") as stream:
            for start in range(0, len(audio), block):
                if stop.is_set() or muted.is_set():
                    stream.abort()
                    return False
                chunk = audio[start:start + block].astype("float32", copy=False)
                from gesture_control.playback_reference import PLAYBACK
                PLAYBACK.write(chunk, rate)
                stream.write(chunk.reshape(-1, 1))
                if start == 0 and on_start is not None:
                    on_start()
        return not stop.is_set() and not muted.is_set()
