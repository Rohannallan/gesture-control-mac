"""Write down a folder of clips with Whisper large-v3-turbo. Run with the `.venv-ear` interpreter.

    .venv-ear/bin/python experiments/whisper_batch.py CLIPS.json OUT.json

CLIPS.json: [{"path": "...wav", "language": "hi" or null}, ...] (16 kHz mono 16-bit WAV).
OUT.json: the same list with "text" and "seconds" added. For the help-words bench (plan P6).
"""

import json
import sys
import time
import wave

import mlx_whisper
import numpy as np

MODEL = "mlx-community/whisper-large-v3-turbo"


def read(path):
    with wave.open(path) as clip:
        return np.frombuffer(clip.readframes(clip.getnframes()), np.int16).astype(np.float32) / 32768


def main():
    clips = json.loads(open(sys.argv[1], encoding="utf-8").read())
    for clip in clips:
        start = time.perf_counter()
        result = mlx_whisper.transcribe(read(clip["path"]), path_or_hf_repo=MODEL, language=clip["language"],
                                        condition_on_previous_text=False)
        clip["text"], clip["seconds"] = result["text"].strip(), round(time.perf_counter() - start, 3)
    open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(clips, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
