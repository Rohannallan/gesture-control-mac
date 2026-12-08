"""What a request to know a person asks for, in any words (docs/identity/PLAN.md, I1).

Owner, 7 December 2026: "remember my face" and "remember my voice" are not the only ways to ask.
"Do a facial recognition", "remember me", "register Nani", "scan my body", "learn her voice" and
"turn on face recognition" ask the same things. Each request is a signal (face, voice or body),
what to do (learn or check), and whose: the speaker, a person named, or someone not named yet
("scan her body"), whose name Ruby then asks for. Registering gives a person recognition, never
authority. The words decide, nothing else: a sentence that is not one of these is left alone.
"""

import re
from typing import NamedTuple, Optional

FACE, VOICE, BODY = "face", "voice", "body"
LEARN, CHECK = "learn", "check"

_NOUNS = (
    (FACE, r"(?:facial|face) (?:recognition|scan|id|enrolment|enrollment)|face"),
    (VOICE, r"voice (?:recognition|scan|id|print|enrolment|enrollment)|voiceprint|voice"),
    (BODY, r"(?:full )?body (?:scan|recognition|measurements?|proportions|profile)|body"),
)
_START = r"(?:do|run|start|begin|take|perform|try|turn on|switch on|set up|get)"
_LEARN = r"(?:remember|learn|save|register|enrol|enroll|record|memorise|memorize|scan|measure|map)"
_ARTICLE = r"(?:a |an |the |my |her |his |their |our )?"
_WHOSE = r"(my|her|his|their|[a-z]+ s)"  # "nani s" is how "Nani's" is heard
_FOR = r"(?: (?:on|of|for|with) (me|him|her|them|[a-z]+(?: [a-z]+)?))?"
_NAME_TAIL = r"(?: (?:my name is|i am|i m|as|this is|her name is|his name is|their name is) ([a-z]+(?: [a-z]+)?))?"
_OTHER = {"her", "his", "their", "him", "them"}
_SELF = {"my", "me"}
# Words that look like a name in these sentences but are not one.
_NOT_NAMES = {"a", "an", "the", "this", "that", "it", "back", "later", "again", "now", "please", "everyone",
              "everybody", "somebody", "someone", "people", "here", "there", "today", "too", "also", "properly",
              "ruby", "you", "us", "what", "who"}
_WHO_IS_THIS = {"who is this", "who s this", "who is that", "who s that", "who is here", "who s here",
                "who is in front of the camera", "who is standing here", "who is with me", "recognise this person",
                "recognize this person", "do you know this person", "do you know who this is"}


class Ask(NamedTuple):
    signal: str  # FACE, VOICE or BODY
    kind: str  # LEARN or CHECK
    name: Optional[str] = None  # title-cased; None for the speaker or a person not yet named
    other: bool = False  # someone else, not named: Ruby asks for the name first


def _who(word, tail_name):
    """(name, other) from "my", "her", "nani s", "me", "Nani" and a name said after."""
    if tail_name and tail_name.split()[0] not in _NOT_NAMES:
        return tail_name.title(), False
    if word is None or word in _SELF:
        return None, False
    if word in _OTHER:
        return None, True
    word = word.removesuffix(" s")
    if word.split()[0] in _NOT_NAMES:
        return None, False
    return word.title(), False


def _compiled():
    patterns = []
    for signal, noun in _NOUNS:
        # "do a facial recognition", "run a body scan on Nani", "start voice recognition for her"
        patterns.append((signal, re.compile(rf"{_START} {_ARTICLE}(?:{noun}){_FOR}{_NAME_TAIL}")))
        # "remember my face", "scan her body", "learn nani s voice"
        patterns.append((signal, re.compile(rf"{_LEARN} {_WHOSE} (?:{noun}){_NAME_TAIL}")))
        # "register nani s face" is above; "remember the face of nani" here
        patterns.append((signal, re.compile(rf"{_LEARN} the (?:{noun}) of (me|him|her|them|[a-z]+(?: [a-z]+)?)()")))
    return patterns


_PATTERNS = _compiled()
_ME = re.compile(r"(?:remember|register|enrol|enroll|learn|save|memorise|memorize) (me|him|her|them)" + _NAME_TAIL)
_NAMED = re.compile(r"(?:register|enrol|enroll) ([a-z]+(?: [a-z]+)?)")
_THIS_IS = re.compile(r"this is ([a-z]+(?: [a-z]+)?) (?:please )?(?:remember|register|enrol|enroll) (?:her|him|them)")
_MEASURE_ME = re.compile(r"(?:measure|scan) (me|him|her|them)" + _NAME_TAIL)


def ask(phrase):
    """The Ask in a request to learn or check a person, or None. `phrase` is lower case, as Ruby hears it."""
    phrase = " ".join((phrase or "").split()).removesuffix(" please").removesuffix(" too").removesuffix(" now")
    if not phrase:
        return None
    if phrase in _WHO_IS_THIS:
        return Ask(FACE, CHECK)
    for signal, pattern in _PATTERNS:
        match = pattern.fullmatch(phrase)
        if match:
            name, other = _who(match[1], match[2] if match.lastindex and match.lastindex >= 2 else None)
            return Ask(signal, LEARN, name, other)
    match = _MEASURE_ME.fullmatch(phrase)
    if match:
        return Ask(BODY, LEARN, *_who(match[1], match[2]))
    match = _ME.fullmatch(phrase)
    if match:
        return Ask(FACE, LEARN, *_who(match[1], match[2]))
    match = _THIS_IS.fullmatch(phrase) or _NAMED.fullmatch(phrase)
    if match and match[1].split()[0] not in _NOT_NAMES and match[1] not in _OTHER | _SELF:
        return Ask(FACE, LEARN, match[1].title())
    return None


# "My height is 178 centimetres", "I'm 5 foot 10", "Nani's height is 1.52 metres" (heard "1 52 metres").
# The scan's scale is checked against it (body_scan.py; owner, 8 December 2026).
_HEIGHT = re.compile(
    r"(?:remember (?:that )?)?(my|[a-z]+ s|i am|i m|[a-z]+ is) (?:height is |height s )?(?:about |around )?"
    r"(?:(\d{2,3}) (?:centimetres|centimeters|cm|cms)"
    r"|(\d)(?: point)? (\d{1,2}) (?:metres|meters|m)"
    r"|(\d) (?:foot|feet|ft)(?: (\d{1,2})(?: inches| inch| in)?)?)(?: tall)?")
_HEIGHT_RANGE = (50.0, 250.0)


def told_height(phrase):
    """(name or None for the speaker, centimetres) from a sentence telling a height, or None."""
    phrase = " ".join((phrase or "").split())
    match = _HEIGHT.fullmatch(phrase)
    if match is None:
        return None
    who, centimetres, metres, hundredths, feet, inches = match.groups()
    if centimetres is not None:
        value = float(centimetres)
    elif metres is not None:
        value = float(f"{metres}.{hundredths.ljust(2, '0')}") * 100
    else:
        value = (int(feet) * 12 + int(inches or 0)) * 2.54
    if not _HEIGHT_RANGE[0] <= value <= _HEIGHT_RANGE[1]:
        return None
    if who in ("my", "i am", "i m"):
        return None, value
    name = who.removesuffix(" s").removesuffix(" is")
    if name.split()[0] in _NOT_NAMES | _OTHER | {"he", "she", "they", "it"}:
        return None
    return name.title(), value


# "My waist is 86 centimetres", "Nani's hips are 102 cm", "my chest measures 98.5 centimetres": a tape
# measurement around the body, to check the scan against (body_check.py; owner, 8 December 2026).
_TAPE = re.compile(
    r"(?:remember (?:that )?)?(my|[a-z]+ s) (head|neck|chest|waist|hips|hip|thigh|calf)"
    r"(?: circumference| size| measurement)? (?:is|are|measures|measure) (?:about |around )?"
    r"(\d{2,3})(?: point (\d))? (?:centimetres|centimeters|cm|cms)(?: around)?")
_TAPE_RANGE = (20.0, 200.0)


def told_tape(phrase):
    """(name or None for the speaker, place, centimetres) from a sentence telling a tape measurement, or
    None. `place` as body_check.TAPED names it."""
    match = _TAPE.fullmatch(" ".join((phrase or "").split()))
    if match is None:
        return None
    who, place, whole, tenth = match.groups()
    value = float(f"{whole}.{tenth or 0}")
    if not _TAPE_RANGE[0] <= value <= _TAPE_RANGE[1]:
        return None
    if who == "my":
        return None, place, value
    name = who.removesuffix(" s")
    if name in _NOT_NAMES | _OTHER | {"he", "she", "they", "it"}:
        return None
    return name.title(), place, value

