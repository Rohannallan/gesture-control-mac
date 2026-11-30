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
    phrases = {}
    for target in ("gesture control", "the gesture control", "gesture layer"):
        for verb in ("start", "activate", "open", "launch", "turn on"):
            phrases[f"{verb} {target}"] = Command.START
        for verb in ("stop", "close", "kill", "kill off", "deactivate", "turn off", "shut down"):
            phrases[f"{verb} {target}"] = Command.STOP
        phrases[f"turn {target} on"] = Command.START
        phrases[f"turn {target} off"] = Command.STOP
    for target in ("two hand mode", "the two hand mode", "two hands mode", "both hands", "two hands"):
        for verb in ("activate", "enable", "turn on", "switch to", "give me access to"):
            phrases[f"{verb} {target}"] = Command.TWO_HAND_ON
        for verb in ("deactivate", "disable", "turn off", "exit", "cut off", "revoke access to"):
            phrases[f"{verb} {target}"] = Command.TWO_HAND_OFF
        phrases[f"turn {target} on"] = Command.TWO_HAND_ON
        phrases[f"turn {target} off"] = Command.TWO_HAND_OFF
    for phrase in ("cut off two hands access", "cut off two hand access", "cut off both hands access",
                   "switch to single hand mode", "go back to single hand mode"):
        phrases[phrase] = Command.TWO_HAND_OFF
    for phrase in (Command.REPORT.value, "give me my session analysis", "tell me what happened",
                   "review my last session", "analyze my last session", "what did i do in my last session",
                   "tell me about my last session", "read my last session report", "how did my last session go",
                   "what happened in my last session", "give me a recap of my last session"):
        phrases[phrase] = Command.REPORT
    return phrases


def _grammar(phrases):
    # These examples give Vosk the relevant word orders before we match an intent.
    examples = ["[unk]", "ruby", "hey ruby", "okay ruby", "ruby please", "please"]
    for command in phrases:
        examples.extend((command, f"ruby {command}", f"{command} ruby",
                         f"ruby can you {command}", f"could you {command} ruby",
                         f"ruby would you {command} for me", f"{command} for me ruby",
                         f"ruby do not {command}", f"don't {command} ruby"))
    return json.dumps(examples)


_PHRASES = _phrases()
_GRAMMAR = _grammar(_PHRASES)
_COURTESY = re.compile(r"^(?:please )?(?:(?:can|could|would) you )?(?:please )?")
_COURTESY_WORDS = {"hey", "okay", "can", "could", "would", "please"}

_WAKE_WINDOW_S = 3.0
_MIN_WORD_CONFIDENCE = 0.65
_SPEECH_ECHO_S = 0.2
_DEACTIVATIONS = {phrase for phrase in _PHRASES if phrase.startswith("deactivate ")}
_SPLIT_DEACTIVATIONS = {phrase.replace("deactivate ", "the activate ", 1): phrase
                         for phrase in _DEACTIVATIONS}


class CommandInterpreter:
    """Map paraphrases to actions when Ruby is addressed at either end of the utterance."""

    def __init__(self):
        self._awake_until = 0.0

    def accept(self, result, now):
        text = (result.get("text") or "").casefold()
        if "[unk]" in text:
            self._awake_until = 0.0
            return None
        wording = " ".join(re.findall(r"[a-z0-9]+", text))
        if not wording:
            return None
        if wording.startswith(("hey ruby", "okay ruby")):
            wording = wording.split(" ", 1)[1]
        wording = wording.removesuffix(" please")
        addressed = wording == "ruby" or wording.startswith("ruby ") or wording.endswith(" ruby")
        phrase = "" if wording == "ruby" else wording.removeprefix("ruby ").removesuffix(" ruby")
        phrase = _COURTESY.sub("", phrase, count=1).removesuffix(" please").removesuffix(" for me")
        phrase = phrase.replace("gesturelayer", "gesture layer").replace("2 hand", "two hand")

        # Vosk sometimes splits the word "deactivate". Only relax its verb
        # confidence when the target itself matches a known deactivation.
        deactivation_words = ()
        if phrase in _DEACTIVATIONS:
            deactivation_words = ("deactivate",)
        elif phrase in _SPLIT_DEACTIVATIONS:
            deactivation_words = ("the", "activate")
        if any(word["conf"] < (0.5 if word.get("word") in deactivation_words else _MIN_WORD_CONFIDENCE)
               for word in result.get("result", ()) if word.get("word") not in _COURTESY_WORDS):
            self._awake_until = 0.0
            return None
        if addressed and not phrase:
            self._awake_until = now + _WAKE_WINDOW_S
            return None
        awake = addressed or now < self._awake_until
        self._awake_until = 0.0
        if not awake:
            return None
        return _PHRASES.get(_SPLIT_DEACTIVATIONS.get(phrase, phrase))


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
