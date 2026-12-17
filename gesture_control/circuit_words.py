"""What a sentence asks of the electronics bench: "connect the battery's plus to the resistor", "flip the LED",
"switch it on".

Plain requests only, worked out on the Mac. The view of the board ("make it bigger", "undo") is asked for as with any
model, in workshop_words.py, and what neither knows goes to Ruby's conversation model.
"""

import re

from gesture_control.circuit_parts import BOARD

_SAME = (  # what is heard -> what it is called here
    (r"\bl\.? ?e\.? ?d\.?\b|\blead light\b", "led"),
    (r"\b(?:four seventy|four hundred (?:and )?seventy|470)(?: ohms?)?\b", "470 ohm"),
    (r"\b(?:a hundred|one hundred|100)(?: ohms?)?\b", "100 ohm"),
    (r"\b(?:ten k|10 k|10k|ten thousand|10 ?000|10 kilo|ten kilo)(?: ?ohms?)?\b", "10k"),
    (r"(?<!let)['’]s\b", ""),
    (r"\b(?:positive|plus side|plus lead|red lead)\b", "plus"),
    (r"\b(?:negative|minus side|minus lead|black lead|ground)\b", "minus"),
    (r"\b(470 ohm|100 ohm|10k) one\b", r"\1"),
    (r"\b(470 ohm|100 ohm|10k)\b(?! resistor)", r"\1 resistor"),
    (r"\blight\b", "led"),
    (r"\blong (?:side|lead|pin)\b", "long leg"),
    (r"\bshort (?:side|lead|pin)\b", "short leg"),
    (r"\b(?:bread ?)?board\b", BOARD),
)
_FILLER = re.compile(
    r"\b(?:the|a|an|please|can you|could you|would you|now|just|my|me|one of|okay|ok|so|then|first|up)\b"
)
_KIND = r"(?:red |green )?led|(?:470 ohm |100 ohm |10k )?resistor|switch|(?:yellow |blue |white |orange )?wire|battery"
_END = r"long leg|short leg|left leg|right leg|left pin|middle pin|right pin|plus|minus|one end|other end"
_THING = rf"(?:(?:{_END}) (?:end )?(?:of |on |from )?(?:{_KIND})|(?:{_KIND})(?: (?:{_END}))?|plus|minus|{BOARD})"
_IT = r"(?:it|this|that|this one|that one)"
_WAYS = [
    (re.compile(way), command)
    for way, command in (
        (r"next(?: step)?|go on|continue|carry on|got it|i understand|i am ready|i m ready|ready", "next"),
        (r"go back(?: a step| to last step)?|step back|previous(?: step)?|last step", "back"),
        (r"do (?:it|this|that|this one|this step|this bit|that one)(?: for)?|show how(?: to do it)?", "help"),
        (r"say (?:that|it) again|repeat(?: that| it)?|again|why|why is that|why do i need (?:it|that|this)", "again"),
        (
            r"(?:(?:start|begin|open|go to|switch to|back to|turn on|restart|do) )?"
            r"(?:(?:learner|learning|lesson|guided|beginner) ?mode|lesson)|teach me|guide me",
            "lesson",
        ),
        (
            r"(?:(?:go to|switch to|turn on|open) )?(?:expert|expertise|free|pro) ?mode"
            r"|(?:skip|end|stop|close|leave) lesson",
            "expert",
        ),
        (
            rf"(?:turn on |turn off |show )?x ?ray(?: (?:on|off|vision|mode|{BOARD}))?"
            rf"|(?:look|show|see)(?: what is)? inside(?: of)?(?: {BOARD}| it)?|(?:open|close) {BOARD}",
            "inside",
        ),
        (
            r"(?:(?:answer|option|number|i think|i say|i think it is|it is|choose|pick) )?"
            r"(1|2|3|one|two|three|second|third)(?: one)?",
            "answer",
        ),
        (
            rf"(?:connect|join|wire|hook|link|attach|plug|put|run|take)(?: (?:it|from))? ({_THING}) (?:to"
            rf"|and|with|into|in|onto|on"
            rf"|next to) ({_THING})(?: together)?",
            "connect",
        ),
        (rf"({_THING}) (?:goes )?(?:to|into) ({_THING})", "connect"),
        (rf"(?:swap|replace|change|switch|exchange) ({_THING}) (?:for|with|to|by|and) ({_THING})", "swap"),
        (rf"(?:use|try|put in) ({_THING}) instead of ({_THING})", "swap"),
        (
            rf"(?:flip|reverse|turn round|turn around|rotate|swap round)(?: ({_THING})| {_IT})?(?: (?:round"
            rf"|around|over|the other"
            rf" way|other way)(?: round| around)?)?",
            "flip",
        ),
        (rf"turn ({_THING}) (?:round|around|the other way|other way)(?: round| around)?", "flip"),
        (rf"put ({_THING}) (?:in )?(?:the other way|other way|backwards|the wrong way)(?: round| around)?", "flip"),
        (rf"(?:give|get|bring|i need) (?:new|another|fresh) ({_THING})|(?:replace|renew|fix) ({_THING})", "on"),
        (
            rf"(?:take|pull|lift|get) (?:(?:out|off|away) ({_THING})|({_THING}|{_IT}) (?:out|off|away))(?: of {BOARD})?"
            rf"|(?:remove|unplug|disconnect) ({_THING}|{_IT})",
            "off",
        ),
        (
            rf"(?:put|plug|place|add|push|stick|insert) (?:in )?({_THING}|{_IT})(?: (?:in|on|there|back"
            rf"|back in|in {BOARD}"
            rf"|on {BOARD}|into {BOARD}))?",
            "put",
        ),
        (
            r"(?:switch|turn|power) (?:(?:it|this|battery|power|circuit|everything) )?on|power on|(?:give"
            r"|apply) (?:it )?power"
            r"|switch on|turn on (?:battery|power|circuit)|switch on (?:battery|power|circuit|it)|run it|try it",
            "run",
        ),
        (
            r"(?:switch|turn|power|shut) (?:(?:it|this|battery|power|circuit|everything) )?(?:off|down)"
            r"|power off|cut power"
            r"|(?:switch|turn) off (?:battery|power|circuit|it)",
            "stop",
        ),
        (r"(?:flick|press|throw|push|slide|toggle|use|hit) (switch)|(?:close|open) (switch)", "throw"),
        (rf"(?:where is|find|which is|which one is|show me where) ({_THING})(?: is)?", "find"),
        (rf"(?:what is|what does|explain|describe|tell about|what are) ({_THING})s?(?: (?:do|for))?", "what"),
        (
            rf"(?:zoom|zoom in|zoom into|zoom in on|zoom in to|look at|show|go) (?:to |on |into "
            rf"|closer to )?({_THING})",
            "zoom",
        ),
        (
            r"(?:check|look at) (?:it|this|circuit|my circuit)|what next|what is next"
            r"|what do i do(?: next)?|what is wrong"
            r"|why does not it work|hint|give hint",
            "hint",
        ),
    )
]
_NUMBERS = {"one": "1", "two": "2", "second": "2", "three": "3", "third": "3"}
BENCH = "electronics bench"
_OPEN = re.compile(
    r"(?:open|show|start|load|bring|go to|let us do|let s do|lets do|let do|switch to|get)(?: me)? "
    r"(?:electronics|electronic bench|electronics bench|circuits?|breadboard|electronics workshop|circuit bench)"
)


def opens(text):
    """Whether a sentence asks for the electronics bench."""
    return _OPEN.fullmatch(_plain(text)) is not None


def understood(text):
    """(command, what or None) for a sentence that asks for one thing on the bench, or None. `what`: a name, "red led
    long
    leg" for an end of one, or a list of two."""
    said = _plain(text)
    for way, command in _WAYS:
        if (found := way.fullmatch(said)) is not None:
            what = [_name(thing) for thing in found.groups() if thing and not re.fullmatch(_IT, thing)] if (
                command != "answer"
            ) else []
            if command in ("connect", "swap"):
                if command == "connect" and BOARD == what[1]:
                    return "put", what[0]
                return command, what
            if command == "answer":
                return command, _NUMBERS.get(found[1], found[1])
            return command, what[0] if what else None
    return None


def _plain(text):
    said = re.sub(r"[^a-z0-9'’. ]+", " ", text.lower())
    said = re.sub(r"^\W*ruby\b", " ", said)
    for heard, name in _SAME:
        said = re.sub(heard, name, said)
    return " ".join(_FILLER.sub(" ", said.replace(".", " ").replace("'", " ")).split())


def _name(thing):
    """ "long leg of red led" -> "red led long leg"; "plus" -> "battery plus"; "led" -> "led", for the shop to
    choose."""
    end = re.search(rf"\b(?:{_END})\b", thing)
    kind = re.search(rf"\b(?:{_KIND}|{BOARD})\b", thing)
    if end is None:
        return kind[0]
    name = kind[0] if kind is not None else "battery"
    return f"{name} {end[0]}"
