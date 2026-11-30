"""Ruby, GestureLayer's local microphone command listener."""

import json
import re
import threading
import time
from collections import deque
from enum import Enum
from pathlib import Path

from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker

MODEL_NAME = "vosk-model-small-en-us-0.15"
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / MODEL_NAME


class Command(Enum):
    START = "start gesture control"
    STOP = "deactivate gesture control"
    TWO_HAND_ON = "activate two-hand mode"
    TWO_HAND_OFF = "deactivate two-hand mode"
    REPORT = "give me the analysis"


def _phrases():
    targets = ("two hand mode", "two hands mode", "both hands", "two hands")
    phrases = {
        Command.START.value: Command.START,
        "activate gesture control": Command.START,
        "activate the gesture control": Command.START,
        "start the gesture control": Command.START,
        Command.STOP.value: Command.STOP,
        "kill gesture control": Command.STOP,
        "kill off gesture control": Command.STOP,
        "kill off the gesture control": Command.STOP,
    }
    for target in targets:
        for verb in ("activate", "enable", "turn on", "switch to", "give me access to"):
            phrases[f"{verb} {target}"] = Command.TWO_HAND_ON
        for verb in ("deactivate", "disable", "turn off", "exit", "cut off", "revoke access to"):
            phrases[f"{verb} {target}"] = Command.TWO_HAND_OFF
    phrases["cut off two hands access"] = Command.TWO_HAND_OFF
    phrases["cut off two hand access"] = Command.TWO_HAND_OFF
    phrases["cut off both hands access"] = Command.TWO_HAND_OFF
    phrases["switch to single hand mode"] = Command.TWO_HAND_OFF
    for wording in (Command.REPORT.value, "give me my session analysis", "tell me what happened",
                    "review my last session", "analyze my last session", "what did i do in my last session",
                    "tell me about my last session", "read my last session report"):
        phrases[wording] = Command.REPORT
    return phrases


_PHRASES = _phrases()
_GRAMMAR = json.dumps(["[unk]", "ruby", "ruby please", "please", *_PHRASES,
                       *(f"ruby {phrase}" for phrase in _PHRASES)])
_WAKE_WINDOW_S = 3.0
_MIN_WORD_CONFIDENCE = 0.65
_SPEECH_ECHO_S = 0.2
_DEACTIVATIONS = {phrase for phrase in _PHRASES if phrase.startswith("deactivate ")}
_SPLIT_DEACTIVATIONS = {phrase.replace("deactivate ", "the activate ", 1): phrase
                         for phrase in _DEACTIVATIONS}


class CommandInterpreter:
    """Accept an addressed command or a command shortly after a separate 'Ruby'."""

    def __init__(self):
        self._awake_until = 0.0

    def accept(self, result, now):
        text = (result.get("text") or "").casefold()
        words = result.get("result", ())
        # Vosk sometimes hears "deactivate" as "the activate". With a known
        # target, accept a majority vote on that verb. Other words keep the
        # regular confidence threshold.
        phrase = text.removeprefix("ruby ")
        deactivation_words = ()
        if phrase in _DEACTIVATIONS:
            deactivation_words = ("deactivate",)
        elif phrase in _SPLIT_DEACTIVATIONS:
            deactivation_words = ("the", "activate")
        weak = any(word["conf"] < (0.5 if word.get("word") in deactivation_words
                                  else _MIN_WORD_CONFIDENCE) for word in words)
        if "[unk]" in text or weak:
            self._awake_until = 0.0
            return None
        tokens = re.findall(r"[a-z0-9]+", text)
        if not tokens:
            return None
        addressed = tokens[0] == "ruby"
        if addressed:
            tokens = tokens[1:]
        if tokens and tokens[0] == "please":
            tokens = tokens[1:]
        if tokens and tokens[-1] == "please":
            tokens = tokens[:-1]
        if addressed and not tokens:
            self._awake_until = now + _WAKE_WINDOW_S
            return None
        awake = addressed or now < self._awake_until
        self._awake_until = 0.0
        if not awake:
            return None
        wording = " ".join(tokens).replace("2 hand", "two hand")
        return _PHRASES.get(_SPLIT_DEACTIVATIONS.get(wording, wording))


class RubyUnavailable(RuntimeError):
    pass


class RubyListener:
    """Decode on a dedicated thread and pass only accepted commands to the gesture loop."""

    def __init__(self, model_path=MODEL_PATH, *, voice=DEFAULT_VOICE):
        self._model_path = model_path
        self._voice = voice
        self._speaker = None
        self._review_worker = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._muted = threading.Event()
        self._condition = threading.Condition()
        self._commands = deque(maxlen=8)
        self._replies = deque(maxlen=4)
        self._worker = threading.Thread(target=self._listen, name="ruby-voice", daemon=True)
        self.error = None

    def __enter__(self):
        self._worker.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._worker.join(2.0)

    def wait_for_start(self, recordings_dir=None):
        """Wait with the camera closed. True starts GestureLayer directly in two-hand mode."""
        while not self._ready.wait(0.1):
            pass
        if self.error:
            raise RubyUnavailable(self.error)
        print(f'Ruby is listening. Say "Ruby, {Command.START.value}". The camera is off.', flush=True)
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._commands or self.error, timeout=0.1)
                if self.error:
                    raise RubyUnavailable(self.error)
                if not self._commands:
                    continue
                command = self._commands.popleft()
            if command in (Command.START, Command.TWO_HAND_ON):
                return command == Command.TWO_HAND_ON
            if command == Command.REPORT and recordings_dir is not None:
                self.review(recordings_dir)

    def take_commands(self):
        """Drain commands for the current session, leaving anything after a stop queued."""
        with self._condition:
            commands = []
            while self._commands:
                command = self._commands.popleft()
                commands.append(command)
                if command == Command.STOP:
                    break
            return tuple(commands)

    def mute_for_dictation(self, active):
        with self._condition:
            if active:
                self._muted.set()
                self._commands.clear()
            else:
                self._muted.clear()

    def speak(self, text):
        with self._condition:
            self._replies.append(text)

    def review(self, recordings_dir):
        """Find the finished session's report without holding up voice commands."""
        if self._review_worker is not None and self._review_worker.is_alive():
            return
        self._review_worker = threading.Thread(target=self._review_latest, args=(recordings_dir,),
                                               name="ruby-session-review", daemon=True)
        self._review_worker.start()

    def _review_latest(self, recordings_dir):
        from gesture_control.analysis import latest_spoken_summary

        try:
            result = latest_spoken_summary(recordings_dir)
        except (OSError, ValueError, KeyError) as error:
            print(f"Ruby could not read the session analysis: {error}", flush=True)
            self.speak("I couldn't read the last session's analysis.")
        else:
            if result is None:
                self.speak("I don't have a finished session to review yet.")
                return
            summary, report = result
            print(f"{summary}\nSession analysis: {report}", flush=True)
            self.speak(summary)

    def _play_reply(self):
        with self._condition:
            if self._speaker is None or self._muted.is_set() or not self._replies:
                return None
            text = self._replies.popleft()
        playback = threading.Thread(target=self._speak, args=(text,), name="ruby-playback", daemon=True)
        playback.start()
        return playback

    def _speak(self, text):
        try:
            self._speaker.speak(text, self._stop, self._muted)
        except Exception as error:  # Report backend failures from the playback thread.
            print(f"Ruby could not speak: {error}", flush=True)

    def _listen(self):
        try:
            import sounddevice
            from vosk import KaldiRecognizer, Model, SetLogLevel
        except (ImportError, OSError) as error:
            self._fail(f"Install the pinned voice dependencies in requirements.txt ({error}).")
            return
        if not self._model_path.is_dir():
            self._fail(f"Local speech model missing at {self._model_path}. See Ruby setup in README.md.")
            return
        try:
            rate = int(sounddevice.query_devices(kind="input")["default_samplerate"])
        except sounddevice.PortAudioError as error:
            self._fail(f"No microphone available ({error}). Check macOS Sound input settings.")
            return
        try:
            SetLogLevel(-1)
            # Passing a local path prevents Vosk from downloading a model.
            model = Model(model_path=str(self._model_path))
            decoder = KaldiRecognizer(model, rate, _GRAMMAR)
            decoder.SetWords(True)
        except Exception as error:  # Vosk raises plain Exception for a model or decoder failure.
            self._fail(f"Could not load the local speech model ({error}).")
            return
        try:
            self._speaker = KokoroSpeaker(self._voice)
        except Exception as error:  # An unavailable output voice must not stop command recognition.
            print(f"Ruby's Kokoro voice is unavailable: {error}", flush=True)
        try:
            with sounddevice.RawInputStream(samplerate=rate, channels=1, dtype="int16") as stream:
                self._ready.set()
                self._decode(stream, rate, decoder)
        except (sounddevice.PortAudioError, ValueError) as error:
            self._fail(f"Microphone unavailable ({error}). Check the input device and Terminal's Microphone permission.")

    def _fail(self, message):
        with self._condition:
            self.error = message
            self._condition.notify_all()
        self._ready.set()

    def _decode(self, stream, rate, decoder):
        parser = CommandInterpreter()
        frames = rate // 12
        first_audio = time.monotonic()
        heard_audio = False
        playback = None
        listen_after = 0.0
        try:
            while not self._stop.is_set():
                now = time.monotonic()
                if playback is not None and not playback.is_alive():
                    playback = None
                    listen_after = now + _SPEECH_ECHO_S
                if playback is None and now >= listen_after:
                    playback = self._play_reply()
                buffer, overflowed = stream.read(frames)
                data = bytes(buffer)
                if not heard_audio:
                    heard_audio = any(data)
                    if not heard_audio and time.monotonic() - first_audio > 5:
                        self._fail("Microphone is silent. Check Terminal's Microphone permission and the input device.")
                        return
                # Consume audio while Ruby talks so the microphone does not feed it back to Vosk.
                if self._muted.is_set() or playback is not None or now < listen_after or overflowed:
                    decoder.Reset()
                    parser = CommandInterpreter()
                    continue
                if decoder.AcceptWaveform(data):
                    command = parser.accept(json.loads(decoder.Result()), time.monotonic())
                    if command:
                        with self._condition:
                            if not self._muted.is_set():
                                self._commands.append(command)
                                self._condition.notify_all()
        finally:
            if playback is not None:
                self._stop.set()
                playback.join(timeout=2)
