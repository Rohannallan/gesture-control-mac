"""Transcribe a speech manifest with an MLX speech model, loaded once.

Run with the separate `.venv-ear` interpreter. One JSON line per clip:
{"audio", "heard", "elapsed_s"}. `ruby_voice_eval asr --mlx-python` calls this.
"""

import argparse
import json
import os
import wave
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VAD_MODEL = ROOT / "models" / "vad" / "silero_vad.onnx"
FRAME = 512  # 32 ms at 16 kHz, the frame Silero VAD v5 scores
CONTEXT = 64  # samples of the previous frame that v5 expects in front of each frame
SPEECH = 0.5  # a frame above this is speech
MIN_SPEECH_S = 0.25  # less speech than this in a clip is a click or a breath
PAD_S = 0.2  # audio kept either side of the speech

ENGINES = {
    "whisper": "mlx-community/whisper-large-v3-turbo",
    "parakeet": "mlx-community/parakeet-tdt-0.6b-v2",
}
# Words Ruby listens for. Whisper reads this as earlier text, which favours these spellings.
WHISPER_PROMPT = ("Ruby, start gesture control. Activate two-hand mode. Turn off the drag. "
                  "Turn on clicking. Turn off mouse control. Kill the gesture control.")


def read_wav(path):
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
            raise ValueError(f"{path} needs mono 16-bit PCM at 16 kHz")
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype=np.int16)
    return samples.astype(np.float32) / 32768.0


class Vad:
    """Silero VAD: speech probability per 32 ms frame."""

    def __init__(self):
        import onnxruntime

        onnxruntime.disable_telemetry_events()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(str(VAD_MODEL), sess_options=options,
                                                     providers=["CPUExecutionProvider"])

    def probabilities(self, samples):
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros(CONTEXT, dtype=np.float32)
        rate = np.array(16000, dtype=np.int64)
        scores = []
        for start in range(0, len(samples) - FRAME + 1, FRAME):
            frame = samples[start:start + FRAME].astype(np.float32)
            window = np.concatenate([context, frame])[None, :]
            out, state = self._session.run(None, {"input": window, "state": state, "sr": rate})
            scores.append(float(out[0][0]))
            context = frame[-CONTEXT:]
        return np.array(scores)

    def speech(self, samples):
        """The clip trimmed to its speech, or None when it holds no speech."""
        scores = self.probabilities(samples)
        voiced = np.flatnonzero(scores > SPEECH)
        if len(voiced) * FRAME / 16000 < MIN_SPEECH_S:
            return None
        pad = int(PAD_S * 16000)
        return samples[max(0, voiced[0] * FRAME - pad):(voiced[-1] + 1) * FRAME + pad]


def transcriber(engine, prompt, vad=None):
    if engine == "whisper":
        import mlx_whisper

        def whisper(path):
            samples = read_wav(path)
            if vad is not None:
                samples = vad.speech(samples)
                if samples is None:
                    return ""
            result = mlx_whisper.transcribe(samples, path_or_hf_repo=ENGINES["whisper"],
                                            language="en", initial_prompt=WHISPER_PROMPT if prompt else None,
                                            condition_on_previous_text=False)
            return result["text"]
        return whisper
    from parakeet_mlx import from_pretrained

    model = from_pretrained(ENGINES["parakeet"])
    return lambda path: model.transcribe(str(path)).text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=sorted(ENGINES))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--prompt", action="store_true", help="give Whisper Ruby's command words")
    parser.add_argument("--vad", action="store_true", help="send Whisper only the speech Silero VAD finds")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.manifest.read_text().splitlines() if line.strip()]
    transcribe = transcriber(args.engine, args.prompt, Vad() if args.vad else None)
    transcribe(args.manifest.parent / rows[0]["audio"])  # load and warm the model outside the timing
    for row in rows:
        start = perf_counter()
        heard = transcribe(args.manifest.parent / row["audio"]).strip()
        print(json.dumps({"audio": row["audio"], "heard": heard, "elapsed_s": round(perf_counter() - start, 3)},
                         ensure_ascii=False), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    main()
