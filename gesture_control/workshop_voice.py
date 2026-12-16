"""The workshop's own ear and mouth, for when Ruby did not open it (workshop_ruby.py is for when she did).

Heard on this Mac with Ruby's hearing; workshop_words.py says what a sentence means. Asked with "Ruby" what a part
is, it answers aloud, from what the model says of it. Nothing is kept or sent.
"""

import json
import queue
import threading
from collections import deque

import sounddevice

from gesture_control.config import WORKSHOP_ECHO_S
from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
from gesture_control.ruby import open_speech_input, resample_pcm
from gesture_control.whisper_ear import RATE, open_whisper_ear
from gesture_control.workshop_words import steps


class Voice:
    """Raises OSError when the hearing or the microphone cannot be had."""

    closing = False  # it never asks for the workshop to be closed

    def __init__(self):
        self._known, self._heard, self._running = ((), ()), deque(), True
        opened = open_whisper_ear()
        if opened is None:
            raise OSError("the hearing did not start")
        self._ear, self._process = opened
        try:
            self._stream, self._rate = open_speech_input(sounddevice)
            self._stream.start()
        except sounddevice.PortAudioError as error:
            self._process.close()
            raise OSError(str(error)) from error
        self.error = None  # why it stopped hearing, or does not speak, if so
        self._to_say, self._closing = queue.SimpleQueue(), threading.Event()
        self._speaking = threading.Event()  # set while it speaks: it is not to hear itself
        self._mouth = threading.Thread(target=self._talk, name="workshop-speech", daemon=True)
        self._mouth.start()
        self._thread = threading.Thread(target=self._loop, name="workshop-voice", daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            try:
                data, _ = self._stream.read(self._rate // 10)
            except sounddevice.PortAudioError as error:
                self.error = str(error)
                return
            if self._speaking.is_set():
                continue
            if self._ear.AcceptWaveform(resample_pcm(bytes(data), self._rate, RATE)):
                said = steps(json.loads(self._ear.Result())["text"], *self._known)
                if said is not None:
                    self._heard.append(said)

    def _talk(self):
        try:
            speaker = KokoroSpeaker(DEFAULT_VOICE)
        except (ImportError, OSError) as error:
            self.error = f"no speech: {error}"
            print(f"The workshop cannot speak: {error}. Its answers are on the screen.", flush=True)
            return
        while (text := self._to_say.get()) is not None:
            audio = speaker.render(text)
            self._speaking.set()
            try:
                speaker.speak(text, self._closing, threading.Event(), audio=audio)
                self._closing.wait(WORKSHOP_ECHO_S)
            except sounddevice.PortAudioError as error:
                print(f"The workshop could not speak: {error}", flush=True)
            finally:
                self._speaking.clear()

    def say(self, text):
        """Says it in Ruby's voice, made on this Mac."""
        self._to_say.put(text)

    def tell(self, parts, models, hands, live, told):
        """The names it is to know now, as `steps` has them."""
        self._known = parts, models

    def answered(self, text, aloud, told=False):
        """What came of the last thing asked for."""
        if aloud:
            self.say(text)

    def next(self):
        """The next thing said: its ((command, what or None), ...), or None."""
        return self._heard.popleft() if self._heard else None

    def close(self):
        self._running = False
        self._closing.set()
        self._to_say.put(None)
        self._thread.join(2.0)
        self._mouth.join(2.0)
        self._stream.close()
        self._process.close()
