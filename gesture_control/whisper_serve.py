"""Whisper large-v3-turbo for Ruby, run with the `.venv-ear` interpreter.

One JSON line in, {"pcm": base64 of mono int16 at 16 kHz, "listen": "hi", "te" or null}; one line
out, {"text", "language"}. Started by gesture_control.whisper_ear and stopped with Ruby's Terminal.

Each sentence's language (languages.py, owner 6 December 2026): Whisper scores how much it sounds
like each language. English when English scores at least ENGLISH_SURE; otherwise the language
Ruby was told to expect, or Hindi when it scores above English. Measured 6 December 2026 on the
Mac's voices: English, including Indian English, scored 0.97 to 1.0; Hindi and Telugu sentences
0.05 or less. Telugu itself is not recognised (Whisper scored it as Hindi), so it is heard only
when it is expected. Detecting costs about 0.3 s a sentence.
"""

import base64
import json
import sys

import numpy as np

MODEL = "mlx-community/whisper-large-v3-turbo"
ENGLISH_SURE = 0.5
EXPECTED = ("hi", "te")


def language(samples, listen):
    """The language to write a sentence down in: "en", "hi" or "te"."""
    import mlx.core as mx
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    from mlx_whisper.transcribe import ModelHolder

    model = ModelHolder.get_model(MODEL, mx.float16)
    mel = pad_or_trim(log_mel_spectrogram(samples, n_mels=model.dims.n_mels, padding=N_SAMPLES), N_FRAMES, axis=-2)
    _, probs = model.detect_language(mel.astype(mx.float16))
    return choose(probs, listen)


def choose(probs, listen):
    """English when it is sure; else the expected language; else Hindi when it beats English."""
    if probs.get("en", 0.0) >= ENGLISH_SURE:
        return "en"
    if listen in EXPECTED:
        return listen
    return "hi" if probs.get("hi", 0.0) > probs.get("en", 0.0) else "en"


def transcribe(samples, listen=None):
    import mlx_whisper

    spoken = language(samples, listen)
    # Each sentence on its own: earlier text must not steer the next one.
    text = mlx_whisper.transcribe(samples, path_or_hf_repo=MODEL, language=spoken,
                                  condition_on_previous_text=False)["text"].strip()
    return {"text": text, "language": spoken}


def main():
    transcribe(np.zeros(16000, dtype=np.float32))  # load and warm the model before Ruby listens
    print("ready", flush=True)
    for line in sys.stdin:
        try:
            request = json.loads(line)
            pcm = np.frombuffer(base64.b64decode(request["pcm"]), dtype=np.int16)
            heard = transcribe(pcm.astype(np.float32) / 32768.0, request.get("listen"))
        except (ValueError, KeyError) as error:
            print(f"Ruby's Whisper skipped a sentence: {error}", file=sys.stderr, flush=True)
            heard = {"text": "", "language": "en"}
        print(json.dumps(heard, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
