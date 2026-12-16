"""Words said to the workshop: "isolate this", "rotate it 90 degrees to the right", "undo".

Heard on this Mac with Ruby's hearing. A sentence counts only when all of it means one thing here: words that carry
none, such as "can you" and "for me", are left out, and any word that is not known makes it talk. "Ruby" may go
before it. A single word needs the "Ruby", as "fine" is said for other reasons. So talking near the workshop does
nothing. Asked with "Ruby" what a part is, it answers aloud, from what the model says of it. Nothing is kept or
sent. Everything said here can be undone or said back.
"""

import json
import queue
import re
import threading
from collections import deque

import sounddevice

from gesture_control.config import WORKSHOP_ECHO_S, WORKSHOP_SAID_DEG
from gesture_control.kokoro_voice import DEFAULT_VOICE, KokoroSpeaker
from gesture_control.ruby import open_speech_input, resample_pcm
from gesture_control.whisper_ear import RATE, open_whisper_ear

_PHRASES = {
    "undo": ("undo", "undo that", "go back"),
    "reset": ("reset", "start over"),
    "apart": ("take it apart", "pull it apart", "explode", "explode it", "exploded view", "explore view",
              "expand view", "expanded view", "open it up"),
    "together": ("put it together", "put it back together", "put everything back together", "close it",
                 "close it up", "assemble it", "normal view"),
    "fine": ("fine", "fine mode"),
    "exact": ("exact", "exact turn", "exact mode", "lock it", "lock the axis"),
    "free": ("normal", "normal mode", "free", "unlock", "unlock it"),
    "straighten": ("straighten", "straighten it", "make it straight"),
    "stop": ("stop", "stop it", "stop turning", "stop rotating", "stop spinning", "stop the engine", "stop running",
             "stop the motor", "switch off the engine"),
    "run": ("run", "run it", "run the engine", "start the engine", "start it up", "start the motor", "run the motor",
            "start engine", "run engine", "show me how it works", "show me how it runs"),
    "faster": ("faster", "go faster", "run it faster", "speed up", "speed it up", "run faster"),
    "slower": ("slower", "go slower", "go slow", "run it slower", "slow down", "slow it down", "run slower"),
    "zoom": ("zoom", "zoom in", "zoom in here", "zoom into this", "zoom into that", "zoom in on this",
             "zoom in on that"),
    "zoom out": ("zoom out", "zoom back", "zoom back out"),
    "isolate": ("isolate", "isolate this", "isolate it", "only this", "show only this", "hide everything else",
                "hide the rest", "hide the others", "hide all the others"),
    "what": ("what am i holding", "what is in my hand"),
    "hide": ("hide this", "hide it", "hide that"),
    "everything": ("show everything", "show all", "bring everything back", "bring it all back"),
}
_MEANS = {phrase: command for command, phrases in _PHRASES.items() for phrase in phrases}
_NUMBERS = {"one": "1", "two": "2", "to": "2", "too": "2", "three": "3", "four": "4", "for": "4"}
_EMPTY = re.compile(r"\b(?:please|can you|could you|would you|i want you to|for me|now|just|give me (?:an|the|a)"
                    r"|show me (?:an|the|a) (?=explo|expan))\b")
_THING = r"(?:everything|it|this|that|all|the engine|the whole engine|the whole thing|the model)"
_WHAT = re.compile(r"(?:what (?:is|s|does|are)|tell me about|explain|describe)(?: (?:the|a|an))? (.+?)"
                   r"(?: (?:do|for|called))?")
_THIS = ("this", "that", "it", "this part", "that part", "this one", "this thing", "this part here")
_ONE_PART = re.compile(r"(?:(isolate|show only|only|show me|hide)"
                       r"|(?:zoom|focus)(?: in)?(?: into| on to| onto| on| to)?) (?:the )?(.+)")
# The side that faces him goes the way he says, as if he had pushed it. Axes: x right, y up, z to him.
WAYS = {"right": (0, 1, 0), "left": (0, -1, 0), "up": (-1, 0, 0), "down": (1, 0, 0),
         "clockwise": (0, 0, -1), "anticlockwise": (0, 0, 1), "counterclockwise": (0, 0, 1)}
_TENS = {"ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50,
         "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "one eighty": 180, "three sixty": 360,
         "a hundred and eighty": 180, "one hundred and eighty": 180, "a little": 15, "a little bit": 15, "a bit": 15,
         "slightly": 15, "a quarter": 90, "a quarter turn": 90, "half way": 180, "halfway": 180, "a half turn": 180,
         "all the way": 360, "all the way around": 360, "all the way round": 360, "a full turn": 360, "around": 180}


def _turn(said):
    """("turn" or "keep turning", (axis, degrees or None, the way in words)), or None."""
    begun = re.fullmatch(rf"(keep )?(?:rotat|turn|spinn?)(?:e|ed|ing)?(?: {_THING})?(?: (.+))?", said)
    if begun is None:
        return None
    rest = re.sub(r"\bcounter clockwise\b", "counterclockwise", begun[2] or "")
    rest = re.sub(r"\banti clockwise\b", "anticlockwise", rest)
    ways = [word for word in rest.split() if word in WAYS]
    if len(ways) > 1:
        return None
    way = ways[0] if ways else "right"
    rest = re.sub(rf"\b(?:(?:to|towards) (?:the |my )?)?{way}(?: side| wards)?\b", " ", rest)
    rest = " ".join(word for word in rest.split() if word not in ("by", "degrees", "degree", "some"))
    if begun[1]:
        return None if rest else ("keep turning", (WAYS[way], None, way))
    degrees = float(rest) if re.fullmatch(r"\d{1,3}", rest) else _TENS.get(rest) if rest else WORKSHOP_SAID_DEG
    return None if not degrees else ("turn", (WAYS[way], float(degrees), way))


def understood(text, parts):
    """(command, what or None) for a sentence, or None. `parts`: the names of the model's parts. `what` is a part,
    or for a turn its (axis, degrees, the way in words)."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    named = words[:1] == ["ruby"]
    if named:
        words = words[1:]
    said = " ".join(_EMPTY.sub(" ", " ".join(words)).split())
    if said in _MEANS and (named or len(said.split()) > 1):
        return _MEANS[said], None
    if (turn := _turn(said)) is not None:
        return turn if named or len(said.split()) > 1 else None
    if named and (asked := _WHAT.fullmatch(said)) is not None:
        part = None if asked[1] in _THIS else _part(asked[1], parts)
        return ("what", part) if part or asked[1] in _THIS else None
    asked = _ONE_PART.fullmatch(said)
    part = asked and _part(asked[2], parts)
    if part is None:
        return None
    return "hide" if asked[1] == "hide" else "isolate" if asked[1] else "zoom", part


def _part(said, parts):
    """The part that is meant, or None. Of several alike, such as the pistons, the first when no number is said."""
    words = said.split()
    meant = "".join([*words[:-1], _NUMBERS.get(words[-1], words[-1])])  # "crank shaft" is the crankshaft
    return next((name for number in ("", "1") for name in sorted(parts)
                 if name.replace(" ", "") in (meant + number, meant.removesuffix("s") + number)), None)


class Voice:
    """Raises OSError when the hearing or the microphone cannot be had."""

    def __init__(self, parts):
        self._parts, self._heard, self._running = parts, deque(), True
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
                said = understood(json.loads(self._ear.Result())["text"], self._parts)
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

    def next(self):
        """The next (command, what or None), or None."""
        return self._heard.popleft() if self._heard else None

    def close(self):
        self._running = False
        self._closing.set()
        self._to_say.put(None)
        self._thread.join(2.0)
        self._mouth.join(2.0)
        self._stream.close()
        self._process.close()
