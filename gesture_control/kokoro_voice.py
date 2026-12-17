"""Synthesize Ruby's replies with the installed Kokoro model.

The voice follows the script of the text (languages.py): English in her chosen Kokoro voice,
Hindi in Kokoro's Hindi voice, Telugu in the Mac's own Telugu voice (Kokoro has none), rendered
to a file by `say` and played the same way, so stopping and muting work alike.
"""

import subprocess
import tempfile
import wave
from pathlib import Path

from gesture_control.config import SOUND_SLICE
from gesture_control.languages import script

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "kokoro"
MODEL_FILE = MODEL_DIR / "kokoro-v1.0.int8.onnx"
VOICE_FILE = MODEL_DIR / "voices-v1.0.bin"
DEFAULT_VOICE = "af_bella"
HINDI_VOICE = "hf_alpha"
TELUGU_VOICE = "Geeta"  # macOS, te_IN, installed with the system
RATE = 24000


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
        """Generate a fresh PCM waveform for a reply: (samples, rate)."""
        written = script(text)
        if written == "te":
            return say_telugu(text)
        if written == "hi":
            return self._model.create(text, voice=HINDI_VOICE, lang="hi")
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
        with self._audio.OutputStream(samplerate=rate, channels=1, dtype="float32", blocksize=SOUND_SLICE,
                                      latency=0.1) as stream:
            for start in range(0, len(audio), block):
                if stop.is_set() or muted.is_set():
                    stream.abort()
                    return False
                chunk = audio[start:start + block].astype("float32", copy=False)
                stream.write(chunk.reshape(-1, 1))
                if start == 0 and on_start is not None:
                    on_start()
        return not stop.is_set() and not muted.is_set()


def say_telugu(text):
    """(float32 samples, rate) of `text` in the Mac's Telugu voice. OSError when `say` cannot."""
    import numpy as np

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "telugu.wav"
        try:
            subprocess.run(["say", "-v", TELUGU_VOICE, "-o", str(path), "--file-format=WAVE",
                            f"--data-format=LEI16@{RATE}", text], check=True, capture_output=True, timeout=20)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise OSError(f"the Mac's Telugu voice did not speak: {error}") from error
        with wave.open(str(path)) as audio:
            samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype=np.int16)
    return samples.astype(np.float32) / 32768.0, RATE
