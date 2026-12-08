"""Ruby's hearing with Whisper: Silero VAD finds each sentence, Whisper writes it down.

Ruby feeds `WhisperEar` microphone audio with AcceptWaveform, reads each finished sentence
with Result, and calls Reset after her own speech. Whisper runs in its own process
(gesture_control/whisper_serve.py, `.venv-ear`) and is asked on a worker thread, so the
microphone is never held up. The process is closed when no one has spoken for REST_S and
started again for the next sentence.

The result has text and no per-word scores: Whisper's word probabilities are not a
usable confidence (a correctly heard "Ruby" scored 0.46), and computing them doubles the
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

from gesture_control.speech_vad import FRAME, QUIET, RATE, SPEECH, Vad

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv-ear" / "bin" / "python"
START_FRAMES = 2  # 64 ms of speech starts a sentence
END_S = 0.5  # this much quiet ends it
PREROLL_S = 0.3  # audio kept from just before the speech was detected
MAX_S = 15.0  # a sentence this long is sent anyway
OVERLAP_S = 1.0  # a sentence cut at `cut_s` keeps this much for the next, so "Ruby, stop" is not split
REPLY_S = 10.0  # a transcription that takes longer than this is abandoned
# Whisper holds about 2.3 GB. It is closed after this long with no sentence to write
# down, and the next sentence loads it again (about 3 s).
REST_S = 60.0
VOICE_WAIT_S = 1.0  # the most a voice check may add once Whisper has written the sentence (about 20 ms)


class ProcessLines:
    """The Whisper server's output lines, read on their own thread.

    select() on the pipe misses a line that readline() has already pulled into
    Python's buffer, so two lines written together left the second one waiting
    for the timeout.
    """

    def __init__(self, stream):
        self._queue = queue.Queue()
        threading.Thread(target=self._pump, args=(stream,), name="ruby-whisper-output", daemon=True).start()

    def _pump(self, stream):
        try:
            for line in stream:
                self._queue.put(line.strip())
        except (OSError, ValueError):  # The stream was closed with the process.
            pass
        self._queue.put("")

    def read(self, timeout):
        """The next line, or "" when the process ended or the timeout passed."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return ""


class WhisperProcess:
    """The Whisper server. `transcribe` returns {"text", "language"}; the text is "" when the server cannot answer."""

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

    def transcribe(self, pcm, listen=None):
        """`listen`: the language other than English to expect ("hi" or "te"), or None (languages.py)."""
        nothing = {"text": "", "language": "en"}
        process = self._process
        if process is None or process.poll() is not None:
            if not self.start():
                return nothing
            process = self._process
        try:
            process.stdin.write(json.dumps({"pcm": base64.b64encode(pcm).decode("ascii"), "listen": listen}) + "\n")
            process.stdin.flush()
        except OSError:
            self.close()
            return nothing
        line = self._lines.read(REPLY_S)
        if not line:
            print("Ruby's Whisper did not answer. Restarting it.", flush=True)
            self.close()
            return nothing
        try:
            heard = json.loads(line)
        except json.JSONDecodeError:
            return nothing
        return {"text": heard.get("text", ""), "language": heard.get("language", "en")}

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

    def __init__(self, transcribe, vad, rest=None):
        self._transcribe = transcribe
        self._rest = rest
        self._vad = vad
        self._jobs = queue.Queue()
        self._done = queue.Queue()
        self._generation = 0
        self._result = {"text": "", "language": "en"}
        self._voice = None
        self.listen = None  # the language besides English to expect, set by Ruby from her preferences
        # Seconds, set by Ruby while she talks: her voice keeps the sentence from ending in quiet, so it
        # is written down this often, overlapping by OVERLAP_S. None: sentences end in quiet.
        self.cut_s = None
        # voice_id.Voiceprints, set by Ruby when the voice model is here: each sentence is also read
        # for who said it, beside Whisper, so it adds no wait.
        self.voices = None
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
                generation, text, voice = self._done.get_nowait()
            except queue.Empty:
                return False
            if generation == self._generation:
                self._result, self._voice = text, voice
                return True

    def take_voice(self):
        """(voiceprint, seconds) of the sentence Result just gave, or None when it was not read."""
        voice, self._voice = self._voice, None
        return voice

    def Result(self):
        """{"text", "language"} as JSON: the language each sentence was heard in (languages.py)."""
        heard, self._result = self._result, {"text": "", "language": "en"}
        return json.dumps(heard, ensure_ascii=False)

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
        seconds = len(self._sentence) * FRAME / RATE
        ended = self._quiet * FRAME / RATE >= END_S or seconds >= MAX_S
        if ended or (self.cut_s is not None and seconds >= self.cut_s):
            self._jobs.put((self._generation, np.concatenate(self._sentence).tobytes()))
            if not ended:
                self._sentence = self._sentence[-max(1, int(OVERLAP_S * RATE / FRAME)):]
                return
            self._sentence = []
            self._before.clear()
            self._voiced = 0

    def _work(self):
        """Write each sentence down. Whisper is closed here, on the only thread that uses it."""
        busy = True
        while True:
            try:
                generation, pcm = self._jobs.get(timeout=REST_S)
            except queue.Empty:
                if busy and self._rest is not None:
                    self._rest()
                busy = False
                continue
            busy = True
            if generation != self._generation:
                continue
            voices, voice = self.voices, {}
            reader = None
            if voices is not None:
                reader = threading.Thread(target=_read_voice, args=(voices, pcm, voice), name="ruby-voice", daemon=True)
                reader.start()
            heard = self._transcribe(pcm, self.listen)
            if reader is not None:
                reader.join(VOICE_WAIT_S)
            self._done.put((generation, heard, voice.get("print")))


def _read_voice(voices, pcm, into):
    """Who said this sentence. A failure leaves it unread: hearing goes on without it."""
    try:
        into["print"] = voices.read(pcm)
    except (RuntimeError, ValueError) as error:
        print(f"Ruby could not read the voice: {error}", flush=True)


def open_whisper_ear():
    """(ear, process), or None when Whisper cannot start here."""
    if not PYTHON.is_file():
        print(f"Ruby's Whisper hearing needs {PYTHON}.", flush=True)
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
    return WhisperEar(process.transcribe, vad, process.close), process
