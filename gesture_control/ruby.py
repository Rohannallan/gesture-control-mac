"""Ruby, GestureLayer's local microphone command listener."""

import json
import os
import re
import tempfile
import threading
import time
from datetime import datetime
from collections import deque
from enum import Enum
from pathlib import Path

from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
from gesture_control.qwen_commands import open_qwen_commands

MODEL_NAME = "vosk-model-small-en-us-0.15"
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / MODEL_NAME
SPEECH_RATE = 16000
LEARNED_PHRASES_PATH = MODEL_PATH.parent / "ruby" / "learned-phrases.json"


class Command(Enum):
    START = "start gesture control"
    STOP = "deactivate gesture control"
    TWO_HAND_ON = "activate two-hand mode"
    TWO_HAND_OFF = "deactivate two-hand mode"
    REPORT = "give me the analysis"
    STATUS = "what is happening"
    MOUSE_ON = "turn on mouse control"
    MOUSE_OFF = "turn off mouse control"
    CLICK_ON = "turn on clicking"
    CLICK_OFF = "turn off clicking"
    DRAG_ON = "turn on drag"
    DRAG_OFF = "turn off drag"
    SLEEP = "bye bye"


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
    for phrase in ("what is happening", "what is going on", "why is gesture control not working"):
        phrases[phrase] = Command.STATUS
    for target, on, off in (
        ("mouse control", Command.MOUSE_ON, Command.MOUSE_OFF),
        ("clicking", Command.CLICK_ON, Command.CLICK_OFF),
        ("click", Command.CLICK_ON, Command.CLICK_OFF),
        ("drag", Command.DRAG_ON, Command.DRAG_OFF),
        ("the drag", Command.DRAG_ON, Command.DRAG_OFF),
    ):
        phrases[f"turn on {target}"] = on
        phrases[f"turn {target} on"] = on
        phrases[f"turn off {target}"] = off
        phrases[f"turn {target} off"] = off
        phrases[f"enable {target}"] = on
        phrases[f"disable {target}"] = off
        phrases[f"{target} on"] = on
        phrases[f"{target} off"] = off
    phrases["start drag"] = Command.DRAG_ON
    phrases["start the drag"] = Command.DRAG_ON
    phrases["stop drag"] = Command.DRAG_OFF
    phrases["stop the drag"] = Command.DRAG_OFF
    phrases["bye bye"] = Command.SLEEP
    return phrases


def _grammar(phrases):
    # These examples give Vosk the relevant word orders before we match an intent.
    examples = ["[unk]", "ruby", "hey ruby", "okay ruby", "ruby please", "please",
                "ruby [unk]", "[unk] ruby", "ruby cancel lesson", "cancel lesson ruby"]
    for command in phrases:
        examples.extend((command, f"ruby {command}", f"{command} ruby",
                         f"ruby can you {command}", f"could you {command} ruby",
                         f"ruby would you {command} for me", f"{command} for me ruby",
                         f"ruby do not {command}", f"don't {command} ruby"))
    for action in Command:
        command = action.value.replace("-", " ")
        examples.extend((f"ruby teach {command}", f"teach {command} ruby"))
    return json.dumps(examples)


_PHRASES = _phrases()
_GRAMMAR = _grammar(_PHRASES)
_COURTESY = re.compile(r"^(?:please )?(?:(?:can|could|would) you )?(?:please )?")
_COURTESY_WORDS = {"hey", "okay", "can", "could", "would", "please"}

_WAKE_WINDOW_S = 3.0
_ATTENTION_S = 10.0
_MIN_WORD_CONFIDENCE = 0.65
_SPEECH_ECHO_S = 0.2
_QWEN_CONTROL = {
    "START": Command.START,
    "STOP": Command.STOP,
    "TWO_HAND_ON": Command.TWO_HAND_ON,
    "TWO_HAND_OFF": Command.TWO_HAND_OFF,
    "MOUSE_ON": Command.MOUSE_ON,
    "MOUSE_OFF": Command.MOUSE_OFF,
    "CLICK_ON": Command.CLICK_ON,
    "CLICK_OFF": Command.CLICK_OFF,
    "DRAG_ON": Command.DRAG_ON,
    "DRAG_OFF": Command.DRAG_OFF,
    "REPORT": Command.REPORT,
    "SLEEP": Command.SLEEP,
}
_LESSON_WINDOW_S = 45.0
_LESSON_AUDIO_SECONDS = 10
_TRANSCRIPTION_TAIL_S = 3.0
_NEGATION = re.compile(r"\b(?:not|never|don t|dont|can t|cannot|cant|won t|wont)\b")
_DEACTIVATIONS = {phrase for phrase in _PHRASES if phrase.startswith("deactivate ")}
_SPLIT_DEACTIVATIONS = {phrase.replace("deactivate ", "the activate ", 1): phrase
                         for phrase in _DEACTIVATIONS}


def resample_pcm(data, source_rate, target_rate=SPEECH_RATE):
    """Resample 16-bit mono audio. Vosk's model is 16 kHz and rejects 8 kHz Bluetooth audio."""
    if source_rate == target_rate or not data or len(data) % 2:
        return data
    import numpy as np
    samples = np.frombuffer(data, dtype=np.int16)
    if len(samples) < 2:
        return data
    target_len = max(1, int(round(len(samples) * target_rate / source_rate)))
    if target_len == len(samples):
        return data
    positions = np.linspace(0, len(samples) - 1, target_len)
    left = np.floor(positions).astype(np.int32)
    right = np.minimum(left + 1, len(samples) - 1)
    weight = positions - left
    mixed = samples[left] * (1 - weight) + samples[right] * weight
    return mixed.astype(np.int16).tobytes()


def open_speech_input(audio):
    """Open the microphone at 16 kHz. If the device cannot, open its own rate for resampling."""
    try:
        return audio.RawInputStream(samplerate=SPEECH_RATE, channels=1, dtype="int16"), SPEECH_RATE
    except (getattr(audio, "PortAudioError", OSError), ValueError, OSError):
        native = int(audio.query_devices(kind="input")["default_samplerate"])
        if native == SPEECH_RATE:
            raise
        print(f"Microphone is {native:.0f} Hz. Resampling to 16 kHz.", flush=True)
        return audio.RawInputStream(samplerate=native, channels=1, dtype="int16"), native


def accept_waveform(decoder, data):
    try:
        return decoder.AcceptWaveform(data)
    except Exception as error:  # Vosk raises Exception when the sample rate does not match.
        print(f"Ruby ignored a bad microphone buffer ({error}).", flush=True)
        decoder.Reset()
        return False


def _request(text):
    wording = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    if wording.startswith(("hey ruby", "okay ruby")):
        wording = wording.split(" ", 1)[1]
    wording = wording.removesuffix(" please")
    addressed = wording == "ruby" or wording.startswith("ruby ") or wording.endswith(" ruby")
    phrase = "" if wording == "ruby" else wording.removeprefix("ruby ").removesuffix(" ruby")
    phrase = _COURTESY.sub("", phrase, count=1).removesuffix(" please").removesuffix(" for me")
    return addressed, phrase.replace("gesturelayer", "gesture layer").replace("2 hand", "two hand")


def _known_command(phrase):
    phrase = _SPLIT_DEACTIVATIONS.get(phrase, phrase)
    command = _PHRASES.get(phrase)
    if command is not None:
        return command
    # "the" is optional: "turn on the mouse control" is the same request as without it.
    without_the = " ".join(word for word in phrase.split() if word != "the")
    return _PHRASES.get(without_the)


def _teaching_command(phrase):
    if phrase.startswith("teach "):
        target = phrase.removeprefix("teach ")
        return _PHRASES.get(_SPLIT_DEACTIVATIONS.get(target, target))
    return None


def _learnable_phrase(phrase):
    return (bool(phrase) and len(phrase) <= 160 and not _NEGATION.search(phrase)
            and phrase not in _PHRASES and phrase not in _SPLIT_DEACTIVATIONS
            and phrase != "cancel lesson" and not phrase.startswith("teach "))


class PhraseLesson:
    """Learn a new phrase only after an explicit assignment to an existing action."""

    def __init__(self, path):
        self._path = path
        self._pending = None
        self.aliases = {}
        try:
            saved = json.loads(path.read_text())
        except FileNotFoundError:
            return
        if not isinstance(saved, dict):
            raise ValueError("expected a map of learned phrases")
        self.aliases = {phrase: Command[name] for phrase, name in saved.items()
                        if _learnable_phrase(phrase) and isinstance(name, str) and name in Command.__members__}

    def accept(self, phrase, now):
        if self._pending is not None and now >= self._pending[1]:
            self._pending = None
        if phrase == "cancel lesson":
            self._pending = None
            return "Lesson canceled."
        if phrase.startswith("teach "):
            action = _teaching_command(phrase)
            if self._pending is None:
                return "Say the new phrase first, with my name."
            if action is None:
                return "Choose a GestureLayer command, for example, Ruby, teach start gesture control."
            learned, _ = self._pending
            self._save(learned, action)
            self._pending = None
            return f"Learned. That phrase means {action.value}."
        if _learnable_phrase(phrase):
            return self.note(phrase, now)
        return None

    def pending(self, now):
        if self._pending is not None and now >= self._pending[1]:
            self._pending = None
        return None if self._pending is None else self._pending[0]

    def note(self, phrase, now):
        """Hold an unrecognized sentence until the next utterance names its action."""
        if self._pending is not None and now >= self._pending[1]:
            self._pending = None
        if not _learnable_phrase(phrase):
            return None
        self._pending = (phrase, now + _LESSON_WINDOW_S)
        return f'I heard "{phrase}". What should that do?'

    def assign(self, action):
        """Remember the held sentence as this action, and keep it for the next training run."""
        if self._pending is None:
            return None
        learned, _ = self._pending
        self._save(learned, action)
        self._pending = None
        remember_example(learned, action)
        return f'Learned. "{learned}" means {action.value}.'

    def clear(self):
        self._pending = None

    def _save(self, phrase, action):
        aliases = self.aliases | {phrase: action}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=self._path.parent, delete=False, encoding="utf-8") as output:
                temporary = Path(output.name)
                json.dump({words: command.name for words, command in aliases.items()}, output, indent=2, sort_keys=True)
                output.write("\n")
            os.replace(temporary, self._path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self.aliases = aliases


def remember_example(phrase, action):
    """Append one taught sentence to the command training set. Failure must not stop listening."""
    root = Path.home() / "Library" / "Application Support" / "GestureLayer" / "ruby-intent" / "qwen-1.5b"
    try:
        root.mkdir(parents=True, exist_ok=True)
        with (root / "commands.jsonl").open("a", encoding="utf-8") as commands:
            commands.write(json.dumps({"text": phrase, "label": action.name}, ensure_ascii=False) + "\n")
        trained = root / "data" / "train.jsonl"
        if trained.parent.is_dir():
            from experiments.ruby_qwen_serve import INSTRUCTION
            row = {"messages": [
                {"role": "system", "content": INSTRUCTION},
                {"role": "user", "content": phrase},
                {"role": "assistant", "content": action.name},
            ]}
            with trained.open("a", encoding="utf-8") as output:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, ImportError) as error:
        print(f"Ruby could not store that sentence for training: {error}", flush=True)


class CommandInterpreter:
    """Map paraphrases to actions when Ruby is addressed at either end of the utterance."""

    def __init__(self, session=False):
        self.session = session
        self._awake_until = 0.0

    def _window(self):
        return _ATTENTION_S if self.session else _WAKE_WINDOW_S

    def directed(self, text, now):
        """True when this sentence is for Ruby, or it follows one that was."""
        addressed, phrase = _request(text)
        if addressed:
            self._awake_until = now + self._window()
        return (addressed or now < self._awake_until) and bool(phrase), phrase

    def accept(self, result, now):
        text = result.get("text") or ""
        if "[unk]" in text:
            if not self.session:
                self._awake_until = 0.0
            return None
        addressed, phrase = _request(text)
        if addressed:
            self._awake_until = now + self._window()
        if not addressed and not phrase:
            return None

        # Vosk sometimes splits the word "deactivate". Only relax its verb
        # confidence when the target itself matches a known deactivation.
        deactivation_words = ()
        if phrase in _DEACTIVATIONS:
            deactivation_words = ("deactivate",)
        elif phrase in _SPLIT_DEACTIVATIONS:
            deactivation_words = ("the", "activate")
        if any(word["conf"] < (0.5 if word.get("word") in deactivation_words else _MIN_WORD_CONFIDENCE)
               for word in result.get("result", ()) if word.get("word") not in _COURTESY_WORDS):
            if not self.session:
                self._awake_until = 0.0
            return None
        if addressed and not phrase:
            return None
        if not (addressed or now < self._awake_until):
            return None
        if not self.session:
            self._awake_until = 0.0
        command = _known_command(phrase)
        if command is not None and self.session:
            self._awake_until = now + self._window()
        return command


class RubyUnavailable(RuntimeError):
    pass


class RubyAsleep(Exception):
    """Ruby was told to leave. Her Terminal closes. GestureLayer is left as it is."""


def greeting(when):
    """A short welcome that follows the clock, and sometimes a plain welcome back."""
    hour = when.hour
    if 5 <= hour < 12:
        timed = "Good morning, sir."
    elif 12 <= hour < 17:
        timed = "Good afternoon, sir."
    elif 17 <= hour < 22:
        timed = "Good evening, sir."
    else:
        timed = "I'm here, sir."
    return (timed, "Welcome back, how are you doing?", "Welcome back, sir.")[when.minute % 3]


def describe_status(status):
    """Say only what the running session reported. Missing data stays missing."""
    if not status or status.get("gesture_layer") != "running":
        return "Gesture control is not running."
    hands = status.get("hands_detected")
    mode = "both hands" if status.get("interaction_mode") == "two_hand" else "one hand"
    visible = "no hand count" if hands is None else f"{hands} hand" if hands == 1 else f"{hands} hands"
    camera = status.get("camera", "unknown")
    mouse = status.get("mouse_control", "unknown")
    return (f"Gesture control is running. The camera is {camera}. "
            f"I can see {visible}, in {mode} mode. Mouse control is {mouse}.")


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
        self._qwen = None
        self._session = True
        self._quiet = threading.Event()
        self._quiet.set()
        self._history = deque(maxlen=8)
        self.status_path = None
        self._worker = threading.Thread(target=self._listen, name="ruby-voice", daemon=True)
        self.error = None

    def __enter__(self):
        self._worker.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._worker.join(2.0)
        if self._qwen is not None:
            self._qwen.close()
            self._qwen = None

    def wait_for_start(self, recordings_dir=None, *, announce=False):
        """Wait with the camera closed. True starts GestureLayer directly in two-hand mode."""
        while not self._ready.wait(0.1):
            pass
        if self.error:
            raise RubyUnavailable(self.error)
        print(f'Ruby is listening. Say "Ruby, {Command.START.value}". The camera is off.', flush=True)
        if announce:
            noted = datetime.now().astimezone()
            print(f"Ruby noted the time: {noted.strftime('%H:%M')}.", flush=True)
            self.speak(greeting(noted))
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._commands or self.error, timeout=0.1)
                if self.error:
                    raise RubyUnavailable(self.error)
                if not self._commands:
                    continue
                command = self._commands.popleft()
            if command == Command.SLEEP:
                self.dismiss()
                raise RubyAsleep()
            if command in (Command.START, Command.TWO_HAND_ON):
                return command == Command.TWO_HAND_ON
            if command == Command.STATUS:
                self.speak_status()
                continue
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
            self._quiet.clear()

    def gesture_status(self):
        path = self.status_path
        if path is not None and Path(path).is_file():
            try:
                loaded = json.loads(Path(path).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, TypeError):
                loaded = None
            if isinstance(loaded, dict):
                return loaded
        return {"gesture_layer": "stopped", "camera": "off", "hands_detected": 0,
                "interaction_mode": "single_hand", "mouse_control": "off"}

    def speak_status(self):
        self.speak(describe_status(self.gesture_status()))

    def dismiss(self):
        """Say goodbye and wait until that reply has been spoken."""
        self.speak("Goodbye, sir.")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if self._quiet.wait(0.05):
                return

    def await_reply(self):
        self._quiet.wait(8)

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
            SetLogLevel(-1)
            # Passing a local path prevents Vosk from downloading a model.
            # The recognizer is always 16 kHz. The microphone is converted to that rate.
            model = Model(model_path=str(self._model_path))
            decoder = KaldiRecognizer(model, SPEECH_RATE, _GRAMMAR)
            decoder.SetWords(True)
            transcription = KaldiRecognizer(model, SPEECH_RATE)
            transcription.SetWords(True)
        except Exception as error:  # Vosk raises plain Exception for a model or decoder failure.
            self._fail(f"Could not load the local speech model ({error}).")
            return
        try:
            self._speaker = KokoroSpeaker(self._voice)
        except Exception as error:  # An unavailable output voice must not stop command recognition.
            print(f"Ruby's Kokoro voice is unavailable: {error}", flush=True)
        try:
            lesson = PhraseLesson(LEARNED_PHRASES_PATH)
        except (OSError, ValueError) as error:
            print(f"Ruby could not load learned phrases: {error}", flush=True)
            lesson = None
        print("Ruby is loading the command model.", flush=True)
        try:
            self._qwen = open_qwen_commands()
        except OSError as error:
            print(f"Ruby command model is unavailable: {error}", flush=True)
            self._qwen = None
        if self._qwen is None:
            print("Ruby command model is unavailable. Exact phrases still work.", flush=True)
        try:
            stream, device_rate = open_speech_input(sounddevice)
        except (sounddevice.PortAudioError, ValueError, OSError) as error:
            self._fail(f"No microphone available ({error}). Check macOS Sound input settings.")
            return
        try:
            with stream:
                self._ready.set()
                self._decode(stream, device_rate, decoder, transcription=transcription, lesson=lesson)
        except (sounddevice.PortAudioError, ValueError) as error:
            self._fail(f"Microphone unavailable ({error}). Check the input device and Terminal's Microphone permission.")
        finally:
            if self._qwen is not None:
                self._qwen.close()
                self._qwen = None

    def _fail(self, message):
        with self._condition:
            self.error = message
            self._condition.notify_all()
        self._ready.set()

    def _decode(self, stream, rate, decoder, *, transcription=None, lesson=None):
        parser = CommandInterpreter(session=True)
        audio = deque(maxlen=_LESSON_AUDIO_SECONDS * 12)
        transcription_until = 0.0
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
                    if not self._replies:
                        self._quiet.set()
                if playback is None and now >= listen_after:
                    playback = self._play_reply()
                    if playback is None and not self._replies:
                        self._quiet.set()
                buffer, overflowed = stream.read(max(1, rate // 12))
                data = resample_pcm(bytes(buffer), rate)
                if not heard_audio:
                    heard_audio = any(data)
                    if not heard_audio and time.monotonic() - first_audio > 5:
                        self._fail("Microphone is silent. Check Terminal's Microphone permission and the input device.")
                        return
                # Consume audio while Ruby talks so the microphone does not feed it back to Vosk.
                if self._muted.is_set() or playback is not None or now < listen_after or overflowed:
                    decoder.Reset()
                    parser = CommandInterpreter(session=True)
                    audio.clear()
                    transcription_until = 0.0
                    continue
                if transcription_until:
                    if not accept_waveform(transcription, data):
                        if now < transcription_until:
                            continue
                        transcription_until = 0.0
                        decoder.Reset()
                        continue
                    result = json.loads(transcription.Result())
                    transcription_until = 0.0
                    decoder.Reset()
                    command = self._command_from_transcript(result, now, lesson, parser)
                else:
                    if lesson is not None:
                        audio.append(data)
                    if not accept_waveform(decoder, data):
                        continue
                    result = json.loads(decoder.Result())
                    command = parser.accept(result, now)
                    if command is not None and lesson is not None and lesson.pending(now):
                        self._remember(lesson, command)
                        command = None
                    if command is None:
                        text = result.get("text", "")
                        addressed, phrase = _request(text)
                        if (lesson is not None and addressed and "[unk]" not in text
                                and (phrase.startswith("teach ") or phrase == "cancel lesson")
                                and _confident_request(result)):
                            command = self._lesson_request(result, now, lesson)
                        elif "[unk]" in text or ("ruby" in text.split() and (phrase or not addressed)):
                            # The command decoder may end early on unknown words. Let the
                            # unrestricted decoder reach the end, including a trailing address.
                            transcription.Reset()
                            if transcription.AcceptWaveform(b"".join(audio)):
                                command = self._command_from_transcript(
                                    json.loads(transcription.Result()), now, lesson, parser)
                            else:
                                transcription_until = now + _TRANSCRIPTION_TAIL_S
                        else:
                            command = self._command_from_transcript(result, now, lesson, parser)
                    audio.clear()
                if command:
                    if lesson is not None:
                        lesson.clear()
                    with self._condition:
                        if not self._muted.is_set():
                            self._commands.append(command)
                            self._condition.notify_all()
        finally:
            if playback is not None:
                self._stop.set()
                playback.join(timeout=2)

    def _remember(self, lesson, command):
        reply = lesson.assign(command)
        if reply:
            print(f"Ruby: {reply}", flush=True)
            self.speak(reply)

    def _command_from_transcript(self, result, now, lesson, parser):
        """Use the trained adapter for a paraphrase. Exact commands never reach this point."""
        text = result.get("text", "")
        if "[unk]" in text:
            return None
        directed, phrase = parser.directed(text, now)
        addressed, _ = _request(text)
        if not directed or not phrase or not _content_clear(result, require_ruby=addressed):
            return None
        if phrase.startswith("teach ") or phrase == "cancel lesson":
            return self._lesson_request(result, now, lesson) if lesson is not None else None
        if lesson is not None and phrase in {"nothing", "never mind", "ignore that", "cancel"} and lesson.pending(now):
            lesson.clear()
            self.speak("All right. I won't remember that.")
            return None
        if lesson is not None and phrase in lesson.aliases:
            parser._awake_until = now + parser._window()
            return lesson.aliases[phrase]
        answer = None
        if addressed:
            answer = self._ask_model(text)
            if answer is not None and answer["label"] == "STATUS":
                spoken = describe_status(self.gesture_status())
                self._note_turn(text, spoken)
                self.speak(spoken)
                return None
            if answer is not None and answer["label"] == "NONE" and answer["say"]:
                self._note_turn(text, answer["say"])
                print(f"Ruby: {answer['say']}", flush=True)
                self.speak(answer["say"])
                return None
        if not addressed:
            command = _known_command(phrase)
            if lesson is not None and lesson.pending(now) and command is not None:
                self._remember(lesson, command)
                return None
            if command is not None:
                parser._awake_until = now + parser._window()
            return command
        known = _known_command(phrase)
        label = None if answer is None else answer.get("label")
        if label in {None, "NONE", "STATUS"}:
            label = None
        command = known or _QWEN_CONTROL.get(label)
        if lesson is not None and lesson.pending(now) and command is not None:
            self._remember(lesson, command)
            return None
        if command is not None:
            if self._session:
                parser._awake_until = now + parser._window()
            lesson.clear() if lesson is not None else None
            return command
        if lesson is not None and _learnable_phrase(phrase):
            parser._awake_until = now + parser._window()
            reply = lesson.note(phrase, now)
            if reply:
                print(f"Ruby: {reply}", flush=True)
                self.speak(reply)
        return None

    def _ask_model(self, text):
        if self._qwen is None:
            return None
        try:
            answer = self._qwen.reply(text, history=list(self._history), status=self.gesture_status())
        except TypeError:
            answer = None
        if isinstance(answer, dict) and answer.get("label") in _QWEN_CONTROL or (
                isinstance(answer, dict) and answer.get("label") in {"NONE", "STATUS", "REPORT", "SLEEP"}):
            return answer
        label = self._qwen.classify(text)
        if not isinstance(label, str):
            return None
        return {"say": "", "label": label}

    def _note_turn(self, user, assistant):
        self._history.append({"role": "user", "content": user})
        self._history.append({"role": "assistant", "content": assistant})

    def _lesson_request(self, result, now, lesson):
        text = result.get("text", "")
        if "[unk]" in text:
            return None
        addressed, phrase = _request(text)
        if not addressed or not phrase or not _confident_request(result):
            return None
        action = lesson.aliases.get(phrase)
        if action is not None:
            return action
        try:
            reply = lesson.accept(phrase, now)
        except OSError as error:
            print(f"Ruby could not save the learned phrase: {error}", flush=True)
            reply = "I couldn't save that phrase."
        if reply:
            print(f"Ruby: {reply}", flush=True)
            self.speak(reply)
        return None


def _content_clear(result, require_ruby):
    words = result.get("result", ())
    if not words:
        return True
    if require_ruby and not _ruby_clear(result):
        return False
    return all(word.get("conf", 1) >= 0.5 or word.get("word") in _COURTESY_WORDS for word in words)


def _ruby_clear(result):
    return any(word.get("word") == "ruby" and word.get("conf", 0) >= _MIN_WORD_CONFIDENCE
               for word in result.get("result", ()))


def _confident_request(result):
    words = result.get("result", ())
    if not any(word.get("word") == "ruby" and word["conf"] >= _MIN_WORD_CONFIDENCE for word in words):
        return False
    # Require a reliable teaching verb or phrase before saving it or dispatching a learned action.
    return all(word["conf"] >= 0.5 for word in words if word.get("word") not in _COURTESY_WORDS)
