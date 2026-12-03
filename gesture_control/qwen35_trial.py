"""Talk to Qwen3.5-9B and hear the reply in Kokoro's Bella voice.

Vosk turns speech into text. Qwen3.5 writes the reply. Bella speaks it.
Nothing starts the camera or sends an alert. Ctrl-C ends the trial.
"""

import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QWEN = ROOT / ".venv-qwen35" / "bin" / "python"
SERVE = Path(__file__).resolve().parent / "qwen35_serve.py"


def main():
    if not QWEN.is_file():
        print("Qwen3.5 is not installed. The trial environment is missing at .venv-qwen35.", flush=True)
        return 1
    import sounddevice
    from vosk import KaldiRecognizer, Model, SetLogLevel

    from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
    from gesture_control.ruby import MODEL_PATH, SPEECH_RATE, accept_waveform, open_speech_input, resample_pcm

    if not MODEL_PATH.is_dir():
        print(f"Vosk model missing at {MODEL_PATH}.", flush=True)
        return 1
    print("Loading Qwen3.5. The first reply can take a few seconds.", flush=True)
    brain = subprocess.Popen(
        [str(QWEN), "-u", str(SERVE)],
        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
        text=True, start_new_session=True,
    )
    if brain.stdout.readline().strip() != "ready":
        print("Qwen3.5 did not start.", flush=True)
        _stop(brain)
        return 1
    SetLogLevel(-1)
    recognizer = KaldiRecognizer(Model(model_path=str(MODEL_PATH)), SPEECH_RATE)
    recognizer.SetWords(True)
    speaker = KokoroSpeaker(DEFAULT_VOICE)
    stop = threading.Event()
    muted = threading.Event()
    shown = ""

    def halt(_signum, _frame):
        stop.set()
        _stop(brain)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, halt)
    signal.signal(signal.SIGTERM, halt)
    print("Ruby is listening, with Qwen3.5 and Bella. Say something.", flush=True)
    stream, rate = open_speech_input(sounddevice)
    try:
        with stream:
            while not stop.is_set():
                block, overflowed = stream.read(max(1, rate // 10))
                if overflowed:
                    recognizer.Reset()
                    continue
                ended = accept_waveform(recognizer, resample_pcm(bytes(block), rate))
                if not ended:
                    partial = (json.loads(recognizer.PartialResult()).get("partial") or "").strip()
                    if partial and partial != shown:
                        shown = partial
                        print(f"\rHearing: {partial}", end="", flush=True)
                    continue
                text = (json.loads(recognizer.Result()).get("text") or "").strip()
                if shown:
                    print(flush=True)
                    shown = ""
                if not text:
                    continue
                print(f"Heard: {text}", flush=True)
                if not _speak_reply(brain, text, speaker, stop, muted):
                    print("Ruby: I missed that.", flush=True)
                recognizer.Reset()
    finally:
        _stop(brain)
    return 0


def _speak_reply(brain, text, speaker, stop, muted):
    """Speak the first clause as soon as it exists. Do not wait for the rest."""
    try:
        brain.stdin.write(text + "\n")
        brain.stdin.flush()
    except OSError:
        return False
    pending = ""
    started = False
    while True:
        line = brain.stdout.readline()
        if not line:
            return started
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        pending += message.get("token") or ""
        if not started:
            clause, pending = _first_clause(pending)
            if clause:
                print(f"Ruby: {clause}", flush=True)
                speaker.speak(clause, stop, muted)
                started = True
        if message.get("done"):
            if not started:
                sentence = (message.get("say") or pending).strip()
                if sentence:
                    print(f"Ruby: {sentence}", flush=True)
                    speaker.speak(sentence, stop, muted)
                    started = True
            return started


def _first_clause(text):
    """The first finished sentence. Extra words after it are not spoken."""
    stripped = text.lstrip()
    for mark in (".", "?", "!"):
        at = stripped.find(mark)
        if at >= 0:
            return stripped[:at + 1].strip(), ""
    return "", text


def _stop(process):
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except OSError:
        process.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
