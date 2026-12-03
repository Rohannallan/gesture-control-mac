"""Ruby's hearing with Whisper: Silero VAD finds each sentence, Whisper writes it down.

`WhisperEar` answers the calls Ruby makes on a Vosk recognizer (AcceptWaveform, Result,
FinalResult, PartialResult, Reset), so her listening loop and command rules are unchanged.
Whisper runs in its own process (gesture_control/whisper_serve.py, `.venv-ear`) and is
asked on a worker thread, so the microphone is never held up.

The result has text and no per-word scores. Whisper's word probabilities are not on
Vosk's scale (a correctly heard "Ruby" scored 0.46), and computing them doubles the
time. The VAD keeps silence and noise out instead.
"""

import base64
import json
import os
import queue
import subprocess
import threading
from collections import deque
from pathlib import Path

import numpy as np

from gesture_control.qwen_commands import ProcessLines
from gesture_control.speech_vad import FRAME, QUIET, RATE, SPEECH, Vad

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv-ear" / "bin" / "python"
START_FRAMES = 2  # 64 ms of speech starts a sentence
END_S = 0.5  # this much quiet ends it. Vosk waited 1.3 to 1.5 s.
PREROLL_S = 0.3  # audio kept from just before the speech was detected
MAX_S = 15.0  # a sentence this long is sent anyway
REPLY_S = 10.0  # a transcription that takes longer than this is abandoned


class WhisperProcess:
    """The Whisper server. `transcribe` returns text, or "" when the server cannot answer."""

    def __init__(self):
        self._process = None
        self._lines = None

    def start(self):
        self._process = subprocess.Popen(
            [str(PYTHON), "-u", "-m", "gesture_control.whisper_serve"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None, text=True, cwd=ROOT,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"},
        )
        self._lines = ProcessLines(self._process.stdout)
        if self._lines.read(90) != "ready":
            self.close()
            return False
        return True

    def transcribe(self, pcm):
        process = self._process
        if process is None or process.poll() is not None:
            if not self.start():
                return ""
            process = self._process
        try:
            process.stdin.write(json.dumps({"pcm": base64.b64encode(pcm).decode("ascii")}) + "\n")
            process.stdin.flush()
        except OSError:
            self.close()
            return ""
        line = self._lines.read(REPLY_S)
        if not line:
            print("Ruby's Whisper did not answer. Restarting it.", flush=True)
            self.close()
            return ""
        try:
            return json.loads(line).get("text", "")
        except json.JSONDecodeError:
            return ""

    def close(self):
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()


class WhisperEar:
    """Feed it 16 kHz int16 audio. AcceptWaveform is True once a sentence has been written down."""

    def __init__(self, transcribe, vad):
        self._transcribe = transcribe
        self._vad = vad
        self._jobs = queue.Queue()
        self._done = queue.Queue()
        self._generation = 0
        self._result = ""
        self.Reset()
        threading.Thread(target=self._work, name="ruby-whisper", daemon=True).start()

    def Reset(self):
        """Forget the sentence in progress and any transcription still on its way."""
        self._generation += 1
        self._vad.reset()
        self._pending = np.zeros(0, dtype=np.int16)
        self._before = deque(maxlen=max(1, int(PREROLL_S * RATE / FRAME)))
        self._sentence = []
        self._voiced = 0
        self._quiet = 0

    def AcceptWaveform(self, data):
        samples = np.frombuffer(data, dtype=np.int16)
        self._pending = np.concatenate([self._pending, samples])
        while len(self._pending) >= FRAME:
            frame, self._pending = self._pending[:FRAME], self._pending[FRAME:]
            self._step(frame)
        while True:
            try:
                generation, text = self._done.get_nowait()
            except queue.Empty:
                return False
            if generation == self._generation:
                self._result = text
                return True

    def Result(self):
        text, self._result = self._result, ""
        return json.dumps({"text": text})

    def FinalResult(self):
        return self.Result()

    def PartialResult(self):
        return json.dumps({"partial": ""})

    def _step(self, frame):
        probability = self._vad.score(frame.astype(np.float32) / 32768.0)
        if not self._sentence:
            self._before.append(frame)
            self._voiced = self._voiced + 1 if probability > SPEECH else 0
            if self._voiced >= START_FRAMES:
                self._sentence = list(self._before)
                self._quiet = 0
            return
        self._sentence.append(frame)
        self._quiet = self._quiet + 1 if probability < QUIET else 0
        if self._quiet * FRAME / RATE >= END_S or len(self._sentence) * FRAME / RATE >= MAX_S:
            self._jobs.put((self._generation, np.concatenate(self._sentence).tobytes()))
            self._sentence = []
            self._before.clear()
            self._voiced = 0

    def _work(self):
        while True:
            generation, pcm = self._jobs.get()
            if generation != self._generation:
                continue
            self._done.put((generation, self._transcribe(pcm)))


def open_whisper_ear():
    """(ear, process), or None when RUBY_EAR=vosk or Whisper cannot start here."""
    if os.environ.get("RUBY_EAR") == "vosk" or not PYTHON.is_file():
        return None
    try:
        vad = Vad()
    except (FileNotFoundError, ImportError, OSError) as error:
        print(f"Ruby's Whisper hearing is unavailable: {error}", flush=True)
        return None
    process = WhisperProcess()
    if not process.start():
        print("Ruby's Whisper model did not start.", flush=True)
        return None
    return WhisperEar(process.transcribe, vad), process
