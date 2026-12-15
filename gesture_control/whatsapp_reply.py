"""Spoken commands and bounded, one-chat WhatsApp reply sessions."""

import re
import time
from dataclasses import dataclass

from gesture_control.whatsapp_chat import GROUP_ALIASES, words

NOTICE = "I'll send only the relevant text from that chat to OpenAI to write replies."
MAX_REPLIES = 5
_HISTORY = 8
_BATCH = 12
_NUMBERS = {name: value for value, name in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split(), 1)}
_NUMBERS.update(twenty=20, thirty=30, forty=40, fifty=50, sixty=60)
_APP = r"(?:on|in|via|over) (?:my )?whats ?app"
_CHAT_LOCATION = r"(?:in|on|from|for)"
_APP_END = re.compile(rf" {_APP}$")
_OPEN = re.compile(r"(?:open|show|go to|take me to) (.+)$")
_MESSAGE = r"(?:messages?|repl(?:y|ies)|texts?)"
_READ = re.compile(rf"(?P<verb>read(?: me| out)?|tell me|check|look (?:for|up|at)) (?:the )?"
                   rf"(?:(?P<latest>latest|last|recent) )?(?:(?P<count>\w+) )?(?P<item>{_MESSAGE})"
                   rf"(?: (?P<received>i (?:got|received)|they sent me))?"
                   rf"(?: {_CHAT_LOCATION} (?P<name>.+))?$")
_DRAFT = re.compile(r"(?:draft|write|prepare) (?:me )?(?:(?:a|the) )?(?:whatsapp )?reply(?: (?:to|in|for) (.+))?$")
_DRAFT_REFERENCE = re.compile(rf"(?:(?:the|a) )?(?:(?:latest|last|recent) )?(?P<item>{_MESSAGE})"
                              rf"(?: (?P<received>i (?:got|received)|they sent me))?"
                              rf"(?: {_CHAT_LOCATION} (?P<name>.+))?$")
_COURTESY = re.compile(r"^(?:(?:please|i need you to|i want you to|can you|could you|would you) )+")
_SESSION = re.compile(rf"(talk to|keep talking to|reply to|keep replying to) (.+?)(?: {_APP})? about (.+?)"
                      r"(?: for ((?:\w+ ){0,2}\w+) minutes?)?$")
_SUMMARY = re.compile(rf"summari[sz]e (?:the (?:latest |recent )?messages (?:in|from) )?(.+?) {_APP}$")
_REMEMBER = re.compile(r"remember (?:this|that) chat as (.+)$")


@dataclass(frozen=True)
class Request:
    kind: str
    name: str = ""
    count: int = 0
    topic: str = ""
    minutes: int = 15
    greet: bool = False
    incoming: bool = False


def requested(phrase):
    """Parse targeted chat commands. Generic inbox questions keep their existing route."""
    phrase = _COURTESY.sub("", words(phrase).replace("what s app", "whatsapp"))
    if phrase in {"stop replying", "stop replying on whatsapp", "end the whatsapp conversation"}:
        return Request("stop")
    if match := _REMEMBER.fullmatch(phrase):
        return Request("remember", match[1])
    if re.search(r"\b(?:on|via|in|by) (?:email|i message|imessage|instagram|slack)\b", phrase):
        return None
    if match := _SESSION.fullmatch(phrase):
        minutes = _number(match[4], 15)
        if not 1 <= minutes <= 60:
            return Request("duration")
        return Request("session", match[2], topic=match[3][:200], minutes=minutes, greet="talk" in match[1])
    if match := _SUMMARY.fullmatch(phrase):
        return Request("summary", match[1])
    if phrase in {"summarize this chat", "summarise this chat"}:
        return Request("summary")
    for conjunction in re.finditer(r" and ", phrase):
        head, tail = phrase[:conjunction.start()], phrase[conjunction.end():]
        followed = _draft_request(tail)
        if followed is not None and not followed.name:
            reading = _read_request(head)
            if reading is not None:
                return Request("draft", reading.name, count=reading.count, topic=followed.topic,
                               incoming=True)
        reading = _read_request(tail)
        opening = _open_request(head, implicit=reading is not None and not reading.name)
        if opening is not None and reading is not None and not reading.name:
            return Request("open", opening.name, count=reading.count, incoming=reading.incoming)
    return _open_request(phrase) or _read_request(phrase) or _draft_request(phrase)


def _open_request(phrase, *, implicit=False):
    target = _APP_END.sub("", phrase)
    match = _OPEN.fullmatch(target)
    if match and (implicit or target != phrase or match[1] in GROUP_ALIASES):
        return Request("open", match[1])
    return None


def _read_request(phrase):
    target = _APP_END.sub("", phrase)
    match = _READ.fullmatch(target)
    if match is None:
        return None
    name = match["name"] or ""
    if name in {"this chat", "that chat", "this conversation", "that conversation"}:
        name = ""
    if target == phrase:
        if name and name not in GROUP_ALIASES:
            return None
        if not match["name"] and not match["latest"] and not match["verb"].startswith("read"):
            return None
    count = _number(match["count"], 1)
    if count < 1:
        return None
    return Request("read", name, count=min(10, count), incoming=_incoming(match))


def _draft_request(phrase):
    target, _, topic = phrase.partition(" about ")
    target = _APP_END.sub("", target)
    match = _DRAFT.fullmatch(target)
    if match is None:
        return None
    reference = match[1] or ""
    if message := _DRAFT_REFERENCE.fullmatch(reference):
        return Request("draft", message["name"] or "", topic=topic, incoming=True)
    return Request("draft", reference, topic=topic, incoming=True)


def _incoming(match):
    return bool(match["received"]) or match["item"] in {"reply", "replies"}


def _number(value, default):
    if not value:
        return default
    if value.isdecimal():
        return int(value) if len(value) <= 3 else 0
    if value in _NUMBERS:
        return _NUMBERS[value]
    tens, _, units = value.partition(" ")
    if tens in {"twenty", "thirty", "forty", "fifty"} and 1 <= _NUMBERS.get(units, 0) <= 9:
        return _NUMBERS[tens] + _NUMBERS[units]
    return 0


def read_aloud(chat, history, earlier=None, *, incoming=False):
    if not history:
        return f"I couldn't find any messages to read in {chat.name}."
    if len(history) == 1 and not history[0].text.strip():
        item = "reply" if incoming else "message"
        notice = f"The latest {item} in {chat.name} has no readable text."
        return f"{notice} The previous text message was from {earlier.author}: {earlier.text}" if earlier else notice
    lines = [f"{message.author}: {message.text if message.text.strip() else 'No readable text.'}" for message in history]
    return f"From {chat.name}. " + "\n".join(lines)


def draft(whatsapp, chat, request, model, source):
    history = whatsapp.history(chat, _HISTORY)
    if not history:
        return None
    answer = model.whatsapp_reply(request.topic, history, source, delegated=False)
    return answer[1] if answer and answer[0] == "reply" else None


def run_session(whatsapp, chat, request, model, cancel, *, clock=time.monotonic, tick=2):
    """Poll a single chat from its starting cursor. An uncertain send ends the session."""
    until = clock() + request.minutes * 60
    cursor = whatsapp.cursor(chat)
    if cursor is None:
        return "I couldn't start the WhatsApp session because the chat is unavailable."
    sent = 0
    pending = None

    def stopped():
        return cancel.is_set() or clock() >= until

    def send(text, expected):
        if stopped() or not whatsapp.send(chat, text, expected=expected, stopped=stopped):
            return None
        print(f"Ruby in WhatsApp ({chat.name}): {text}", flush=True)
        return text, clock() + 20

    if request.greet:
        pending = send(f"Hi, Ruby here, Rohan's assistant. He asked me to talk with you about {request.topic}.",
                       cursor)
        if pending is None:
            return "The opening message couldn't be verified. I paused the WhatsApp conversation."
        sent += 1
    acknowledged = None
    while not stopped() and sent < MAX_REPLIES:
        if cancel.wait(min(tick, max(0, until - clock()))) or stopped():
            break
        new = whatsapp.after(chat, cursor, _BATCH + 1)
        if new is None or len(new) > _BATCH:
            return "I paused the WhatsApp conversation because I couldn't verify the new messages."
        if not new:
            if pending and clock() >= pending[1]:
                return "I couldn't verify my last reply in WhatsApp, so I paused the conversation."
            continue
        newest = new[-1].row
        if pending:
            outgoing = next((message for message in new if message.outgoing), None)
            if outgoing and outgoing.text != pending[0]:
                return "I paused the WhatsApp conversation because you replied in that chat."
            if outgoing:
                acknowledged = outgoing.row
                pending = None
            elif clock() >= pending[1]:
                return "I couldn't verify my last reply in WhatsApp, so I paused the conversation."
            else:
                continue
        new = [message for message in new if message.row != acknowledged]
        if any(message.outgoing for message in new):
            return "I paused the WhatsApp conversation because you replied in that chat."
        if not new:
            cursor = newest
            continue
        if any(not message.text.strip() for message in new):
            return "I paused the WhatsApp conversation because a new message had no readable text."
        context = whatsapp.history(chat, _HISTORY)
        if context is None:
            return "I couldn't read the WhatsApp conversation, so I paused it."
        answer = model.whatsapp_reply(request.topic, context, new, delegated=True)
        if stopped():
            break
        if whatsapp.cursor(chat) != newest:
            continue
        if answer is None or answer[0] == "pause":
            return "I paused the WhatsApp conversation for you to take over."
        cursor = newest
        if answer[0] == "skip":
            continue
        body = answer[1] if sent else f"Ruby here, Rohan's assistant. {answer[1]}"
        pending = send(body, cursor)
        if pending is None:
            return "I couldn't verify the WhatsApp send, so I paused the conversation."
        sent += 1
    if cancel.is_set():
        return ""
    if sent >= MAX_REPLIES:
        return "The WhatsApp session reached its message limit."
    return "The WhatsApp session ended."
