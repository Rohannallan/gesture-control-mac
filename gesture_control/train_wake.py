"""Train openWakeWord on Ruby's phrases with the Kokoro voices already installed.

The result is models/wake/ruby.onnx. The wake listener loads every model in that
folder. Positives are the wake phrases. Negatives are ordinary speech, including
the gesture commands, so those do not open her.
"""

from pathlib import Path

import numpy as np

from gesture_control.ruby import resample_pcm

ROOT = Path(__file__).resolve().parent.parent
WAKE_DIR = ROOT / "models" / "wake"
PHRASES = (
    "wake up ruby",
    "ruby wake up",
    "it's time to wake up ruby",
    "ruby it's time to wake up ruby",
)
NEGATIVES = (
    "start gesture control",
    "kill the gesture control",
    "open the lab",
    "bye bye ruby",
    "goodbye ruby",
    "what time is it",
    "hello there",
    "the weather is nice today",
    "thank you",
    "gesture control",
    "turn on the mouse",
)


def main():
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    from sklearn.linear_model import LogisticRegression

    from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker, available_voices
    from openwakeword.utils import AudioFeatures, download_models

    download_models(["hey_jarvis"])
    voices = [voice for voice in available_voices() if voice != DEFAULT_VOICE][:7]
    voices = [DEFAULT_VOICE, *voices]
    features = AudioFeatures(inference_framework="onnx")
    rows = []
    for voice in voices:
        speaker = KokoroSpeaker(voice)
        for text in PHRASES:
            rows.extend(_windows(features, _render(speaker, text), positive=True))
        for text in NEGATIVES:
            rows.extend(_windows(features, _render(speaker, text), positive=False))
        rows.extend(_windows(features, np.zeros(16000 * 3, dtype=np.int16), positive=False))
        noise = np.random.randint(-400, 400, 16000 * 2).astype(np.int16)
        rows.extend(_windows(features, noise, positive=False))
    matrix = np.stack([row[0].reshape(16, 96).mean(axis=0) for row in rows])
    labels = np.array([row[1] for row in rows])
    model = LogisticRegression(max_iter=800, class_weight="balanced", C=0.2)
    model.fit(matrix, labels)
    print(f"Training accuracy {model.score(matrix, labels):.2f} on {len(labels)} windows.", flush=True)
    weight = model.coef_.T.astype(np.float32)  # (96, 1), one weight per embedding
    bias = model.intercept_.astype(np.float32)
    graph_input = helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 16, 96])
    graph_output = helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 1])
    nodes = [
        helper.make_node("ReduceMean", ["input"], ["mean"], axes=[1], keepdims=0),
        helper.make_node("Gemm", ["mean", "W", "B"], ["logit"]),
        helper.make_node("Sigmoid", ["logit"], ["output"]),
    ]
    graph = helper.make_graph(
        nodes, "ruby_wake", [graph_input], [graph_output],
        [numpy_helper.from_array(weight, "W"), numpy_helper.from_array(bias, "B")],
    )
    document = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    WAKE_DIR.mkdir(parents=True, exist_ok=True)
    destination = WAKE_DIR / "ruby.onnx"
    onnx.save(document, destination)
    separated = _separated(destination, voices[0])
    if not separated:
        destination.unlink(missing_ok=True)
        raise SystemExit("The wake model still fires on an ordinary command. It was not kept.")
    print(f"Saved {destination}", flush=True)
    return 0


def _render(speaker, text):
    audio, rate = speaker.render(text)
    mono = np.asarray(audio, dtype=np.float32).reshape(-1)
    pcm = np.clip(mono, -1, 1)
    raw = (pcm * 32767.0).astype(np.int16).tobytes()
    converted = np.frombuffer(resample_pcm(raw, rate, 16000), dtype=np.int16).copy()
    silence = np.zeros(8000, dtype=np.int16)
    audio = np.concatenate((silence, converted, silence))
    if audio.size < 16000 * 2:
        audio = np.pad(audio, (0, 16000 * 2 - audio.size))
    return audio


def _windows(features, audio, positive):
    """Every 1.28 s window the listener will score, not only the last one."""
    features.reset()
    start = features.feature_buffer.shape[0]
    features(audio)
    frames = features.feature_buffer[start:]
    energy = [
        float(np.sqrt(np.mean(audio[index:index + 1280].astype(np.float32) ** 2)) / 32768.0)
        for index in range(0, audio.size - 1279, 1280)
    ]
    windows = []
    for index in range(0, frames.shape[0] - 15, 2):
        spoken = index < len(energy) and float(np.mean(energy[index:index + 16])) > 0.01
        label = 1 if positive and spoken else 0
        windows.append((frames[index:index + 16][None].astype(np.float32), label))
    return windows


def _separated(path, voice):
    """The listener keeps the loudest moment, so a command must stay under 0.5."""
    from openwakeword.model import Model

    from gesture_control.kokoro_voice import KokoroSpeaker

    speaker = KokoroSpeaker(voice)
    checker = Model(wakeword_models=[str(path)], inference_framework="onnx", vad_threshold=0)
    ok = True
    for text, wanted in [(phrase, True) for phrase in PHRASES] + [(phrase, False) for phrase in NEGATIVES]:
        frames = checker.predict_clip(_render(speaker, text), padding=0)
        # The first frames still contain the library's random warmup, not the phrase.
        score = max((max(frame.values()) for frame in frames[20:]), default=0.0)
        print(f"{text:32} {score:.3f}", flush=True)
        if wanted and score < 0.5 or not wanted and score >= 0.5:
            ok = False
    silence = checker.predict_clip(np.zeros(16000 * 3, dtype=np.int16), padding=0)
    quiet = max((max(frame.values()) for frame in silence[20:]), default=0.0)
    print(f"{'silence':32} {quiet:.3f}", flush=True)
    return ok and quiet < 0.5


if __name__ == "__main__":
    raise SystemExit(main())
