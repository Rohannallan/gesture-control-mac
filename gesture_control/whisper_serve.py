"""Whisper large-v3-turbo for Ruby, run with the `.venv-ear` interpreter.

One JSON line in, {"pcm": base64 of mono int16 at 16 kHz}; one line out, {"text"}.
Started by gesture_control.whisper_ear and stopped with Ruby's Terminal.
"""

import base64
import json
import sys

import numpy as np

MODEL = "mlx-community/whisper-large-v3-turbo"


def transcribe(samples):
    import mlx_whisper

    # Each sentence on its own: earlier text must not steer the next one.
    return mlx_whisper.transcribe(samples, path_or_hf_repo=MODEL, language="en",
                                  condition_on_previous_text=False)["text"].strip()


def main():
    transcribe(np.zeros(16000, dtype=np.float32))  # load and warm the model before Ruby listens
    print("ready", flush=True)
    for line in sys.stdin:
        try:
            pcm = np.frombuffer(base64.b64decode(json.loads(line)["pcm"]), dtype=np.int16)
            text = transcribe(pcm.astype(np.float32) / 32768.0)
        except (ValueError, KeyError) as error:
            print(f"Ruby's Whisper skipped a sentence: {error}", file=sys.stderr, flush=True)
            text = ""
        print(json.dumps({"text": text}), flush=True)


if __name__ == "__main__":
    main()
