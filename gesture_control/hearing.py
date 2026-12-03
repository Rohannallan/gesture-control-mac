"""The one hearing path for Ruby, on Mac and Windows.

Wake is openWakeWord, trained on her phrases. A finished sentence is
Sherpa-onnx's streaming Zipformer, closed when the audio goes quiet.
WebRTC's canceller subtracts Kokoro's playback from the microphone before
Sherpa sees it.
"""

import queue
import time
from pathlib import Path

import numpy as np

from gesture_control.playback_reference import PLAYBACK

ROOT = Path(__file__).resolve().parent.parent
WAKE_DIR = ROOT / "models" / "wake"
SHERPA_DIR = ROOT / "models" / "sherpa-streaming"
RATE = 16000
WAKE_BLOCK = 1280  # 80 ms, the frame openWakeWord scores
SHERPA_BLOCK = 1600  # 100 ms
AEC_FRAME = 160  # 10 ms, the frame the canceller accepts
# A declared delay of 80 ms misses a short laptop echo and barely cancels it.
# Declaring no delay still removes an echo that arrives late.
STREAM_DELAY_MS = 0
# Kokoro checks: the wake phrases score about 1, and the loudest ordinary
# sentence ("bye bye ruby") stays under 0.5. 0.6 sits in that gap.
WAKE_THRESHOLD = 0.6
# One loud frame is not a wake. Six frames is about half a second.
WAKE_HOLD_FRAMES = 6


class Hearing:
    name = "ruby"
    engines = ("openwakeword", "sherpa-onnx", "webrtc-aec")

    def input_name(self):
        return "default microphone"

    def wake(self, phrases):
        """Block until the wake score holds, then return that audio for a word check.

        The score only nominates. A single frame, or a video that resembles the
        training clips for a moment, is not enough to open Ruby.
        """
        del phrases
        model = _wake_model()
        hit = {}
        seen = {"frames": 0, "streak": 0, "last": time.monotonic()}
        audio = np.zeros(0, dtype=np.int16)

        def callback(indata, _frames, _time, status):
            nonlocal audio
            if status or "audio" in hit:
                return
            seen["frames"] += 1
            seen["last"] = time.monotonic()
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

    def session(self, stop, on_utterance):
        """Stream the microphone through the canceller into Sherpa."""
        recognizer = _sherpa()
        canceller = _canceller()
        stream = recognizer.create_stream()
        frames = queue.Queue()

        def callback(indata, _frames, _time, status):
            if not status:
                frames.put(np.array(indata[:, 0], copy=True))

        import sounddevice
        with sounddevice.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                      blocksize=SHERPA_BLOCK, callback=callback):
            while not stop.is_set():
                try:
                    mic = frames.get(timeout=0.05)
                except queue.Empty:
                    continue
                mic = (np.clip(mic, -1, 1) * 32767.0).astype(np.int16)
                cleaned = _cancel(canceller, mic)
                if cleaned.size == 0:
                    continue
                stream.accept_waveform(RATE, cleaned)
                while recognizer.is_ready(stream):
                    recognizer.decode_stream(stream)
                if recognizer.is_endpoint(stream):
                    result = recognizer.get_result(stream)
                    text = (result.text if hasattr(result, "text") else str(result)).strip().casefold()
                    recognizer.reset(stream)
                    if text:
                        on_utterance(text)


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


def _sherpa_files():
    directory = SHERPA_DIR
    tokens = next(directory.glob("**/tokens.txt"), None)
    if tokens is None:
        raise RuntimeError(
            f"No Sherpa streaming model in {SHERPA_DIR}. "
            "The English Zipformer files belong there.")
    folder = tokens.parent
    encoder, decoder, joiner = (_model_file(folder, name) for name in ("encoder", "decoder", "joiner"))
    if not all((encoder, decoder, joiner)):
        raise RuntimeError(f"The Sherpa model in {folder} is missing encoder, decoder, or joiner.")
    return tokens, encoder, decoder, joiner


def _model_file(folder, name):
    files = list(folder.glob(f"{name}*.onnx"))
    plain = [path for path in files if "int8" not in path.name]
    return (plain or files or [None])[0]


def _sherpa():
    import sherpa_onnx
    tokens, encoder, decoder, joiner = _sherpa_files()
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(tokens), encoder=str(encoder), decoder=str(decoder), joiner=str(joiner),
        num_threads=2, sample_rate=RATE, feature_dim=80,
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.4,
        rule2_min_trailing_silence=0.8,
        rule3_min_utterance_length=20,
        provider="cpu",
    )


def _canceller():
    from aec_audio_processing import AudioProcessor
    processor = AudioProcessor(enable_aec=True, enable_ns=False, enable_agc=False, enable_vad=False)
    processor.set_stream_format(RATE, 1, RATE, 1)
    processor.set_reverse_stream_format(RATE, 1)
    processor.set_stream_delay(STREAM_DELAY_MS)
    return processor


def _cancel(processor, mic):
    """Mic samples with Kokoro's playback subtracted, as floats in -1..1."""
    cleaned = []
    for start in range(0, len(mic) - (AEC_FRAME - 1), AEC_FRAME):
        frame = mic[start:start + AEC_FRAME]
        reference = np.clip(PLAYBACK.read(AEC_FRAME), -1, 1)
        reference = (reference * 32767.0).astype(np.int16)
        processor.process_reverse_stream(reference.tobytes())
        processed = processor.process_stream(frame.tobytes())
        if not processed:
            continue
        cleaned.append(np.frombuffer(processed, dtype=np.int16).astype(np.float32) / 32768.0)
    if not cleaned:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(cleaned)
