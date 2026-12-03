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

from gesture_control.speech_vad import Vad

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
