"""Actions on the Mac (docs/mac_access/SCOPE.md, levels 2 and 3).

Level 2, 7 December 2026: she says what she will do, he says yes, and a file she moves can
be put back. Level 3, the same day: send an email or a message, delete for good, or run a
command. Each of those is printed in her Terminal and read aloud, and only his own words for
it, said to her ("Ruby, send the message"), carry it out: a plain yes or okay from the room does
not. Buying, paying, sudo, and changing security or the medical alerts are never hers.

A send names a person, never a number (owner, 7 December 2026). Every message she sends is signed
as Ruby (introduce.signed; owner, 8 December 2026). The name is looked up on the
Mac (mac_people.py). When he names the app she uses it; when he does not and the person can be
reached more than one way, she asks which. WhatsApp is sent the way the emergency alerts are.

The words decide the action. The model does not, and nothing she read can. A yes carries
out only the action she just showed. It runs on her conversation thread, never the camera
loop, and is cut at MAC_ACT_S.
"""

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from gesture_control.config import MAC_ACT_CONFIRM_S, MAC_ACT_S
from gesture_control.introduce import resolve, render, signed
from gesture_control.obsidian import link_notes, write_note
from gesture_control.mac_people import find as find_people
from gesture_control.mac_read import allowed_file, spotlight
from gesture_control.sender import Route, send_whatsapp, send_whatsapp_group

_NEVER = "I don't buy or pay, use sudo, or change security or the medical alerts."
_PAY = re.compile(r"^(?:buy|purchase|pay|pay for)\b|\b(?:banking|payment)\b")
# A speed bump, not the guard: the guard is the command printed and his own words for it.
_BLOCKED = re.compile(
    r"\b(?:sudo|csrutil|spctl|pfctl|nvram|diskutil|mkfs|dd|osascript|eval)\b|"
    r"\b(?:curl|wget)\b[^|\n]*\|\s*(?:sh|bash|zsh)\b|\|\s*(?:sh|bash|zsh|python3?)\b|"
    r"\b(?:sh|bash|zsh|python3?|perl|node|php)\s+-[a-z]*[ce]\b|"
    r"\b(?:medical|promoted_rules|keychain|password)\b|"
    r"\b(?:rm|rmdir|unlink|shred|srm)\b|\s-delete\b")
_DELETES = re.compile(r"\b(?:rm|rmdir|unlink|shred|srm)\b|\s-delete\b")
# A send in any order (owner, 7 December 2026): the words, the person and the app may come in any
# order. Each reading of the sentence is checked against his WhatsApp chats and Contacts, and the
# first one whose person is found is the send.
_APP_WORD = r"whatsapp|e-mail|e mail|email|mail|imessage"
_VERB = re.compile(rf"^(?:send|text|message|tell|ping|{_APP_WORD})\b")
_TRAIL_APP = re.compile(rf"\s(?:on|via|by|over|through|using|in|with)\s(?:an? )?(?P<app>{_APP_WORD})(?: message)?$")
_HEAD_APP = re.compile(
    rf"(?:^|\s)(?:(?:on|via|by|over|through|using)\s)?(?:an?\s)?(?P<app>{_APP_WORD}|message|text)(?: message)?(?=\s|$)")
_SEPARATOR = re.compile(r"(?:^|\s)(?:saying|that says|to say)(?:\s|$)")
_LATER = re.compile(
    rf"^(?P<body>.+?) (?:and )?(?:send|text|message|{_APP_WORD}) (?:it|that|this)(?: to)? (?P<who>.+)$")
_NOT_WHO = {"me", "us", "you", "yourself", "myself", "him", "her", "them", "it", "that", "this",
            "everyone", "everybody", "someone", "somebody"}
_CHANNEL = {"whatsapp": "whatsapp", "e-mail": "email", "e mail": "email", "email": "email", "mail": "email",
            "imessage": "imessage"}
_THING = {"whatsapp": "WhatsApp", "email": "email", "imessage": "iMessage"}
_KIND = {"whatsapp": "send-whatsapp", "email": "send-mail", "imessage": "send-message"}
# His own words for a serious action, said to her. Not "send it": that confirms a medical alert.
_CONFIRM = {
    "send-whatsapp": ("send the message", "yes send the message", "send message"),
    "send-whatsapp-group": ("send the message", "yes send the message", "send message"),
    "whatsapp-draft": ("send the message", "yes send the message", "send message"),
    "whatsapp-session": ("start replying", "start the conversation"),
    "send-message": ("send the message", "yes send the message", "send message"),
    "send-mail": ("send the email", "yes send the email", "send email"),
    "destroy": ("delete it", "yes delete it"),
    "empty": ("empty it", "yes empty it"),
    "command": ("run it", "yes run it"),
}
_ORDINAL = {"first": 0, "1": 0, "one": 0, "second": 1, "2": 1, "two": 1, "third": 2, "3": 2, "three": 2,
            "fourth": 3, "4": 3, "four": 3}
_MOST = 4  # the most people she lists for him to choose from
_EMPTY = re.compile(r"^empty the trash$")
_FOREVER = re.compile(r"^(?:permanently delete|delete forever|delete for good) (?:the |my )?(.+)$")
_RUN = re.compile(r"^(?:run|in the terminal) (.+)$")
_UNDO = re.compile(r"^(?:undo that|put it back|put that back)$")
_OPEN = re.compile(r"^(?:open|launch|go to|take me to) (?:the |my |a )?(?:app |website |site |file )?(.+)$")
_NOTE = re.compile(r"^(?:make|create|write) (?:a |me )?note (?:that |saying )?(.+)$")
_REMIND = re.compile(r"^remind me (?:to |that )?(.+?)(?: tomorrow at (\d{1,2})(?::(\d{2}))? ?(am|pm)?| today at (\d{1,2})(?::(\d{2}))? ?(am|pm)?)?$")
_EVENT = re.compile(
    r"^(?:add|create|make|put) (?:an |a )?event (.+?) (today|tomorrow) at (\d{1,2})(?::(\d{2}))? ?(am|pm)?$")
_MOVE = re.compile(r"^(?:move|put) (?:the |my )?(.+?) (?:to|into|in) (?:the |my )?(.+)$")
_TRASH = re.compile(r"^(?:trash|throw away|throw out|delete|remove) (?:the |my )?(.+)$")
_OBSIDIAN_SAVE = re.compile(
    r"^(?:save|write|keep) (?:this |it )?to (?:obsidian|my notes|the vault)[:,]? (.+)$")
_OBSIDIAN_LINK = re.compile(
    r"^(?:link|connect) (.+?) (?:to|and|with) (.+?) in (?:obsidian|my notes|the vault)$")
_INTRO_APP = r"whatsapp|instagram|insta|e-mail|e mail|email|mail|imessage"
_INTRO = re.compile(
    rf"^introduce yourself(?: to (?P<who>.+?))?(?: (?:on|via|by|over|through|in) (?:an? )?(?P<app>{_INTRO_APP}))?$")
_INTRO_APP_FIRST = re.compile(
    rf"^introduce yourself (?:on|via|by|over|through|in) (?:an? )?(?P<app>{_INTRO_APP})(?: to (?P<who>.+))?$")
_INTRO_CHANNEL = {"whatsapp": "whatsapp", "instagram": "instagram", "insta": "instagram",
                  "e-mail": "email", "e mail": "email", "email": "email", "mail": "email",
                  "imessage": "imessage"}
_NOT = {"lab", "labs", "the lab", "medical layer", "gesture control", "gesture layer", "my face", "the lab"}
_FOLDERS = {"documents": "Documents", "desktop": "Desktop", "downloads": "Downloads",
            "pictures": "Pictures", "movies": "Movies", "music": "Music"}
_SITES = {"instagram": "https://www.instagram.com/", "youtube": "https://www.youtube.com/",
          "google": "https://www.google.com/", "gmail": "https://mail.google.com/",
          "netflix": "https://www.netflix.com/", "maps": "https://maps.google.com/"}
_DOMAIN = re.compile(r"^(?:https?://)?([a-z0-9.-]+\.[a-z]{2,})(/[^\s]*)?$")
_APP_ROOTS = (Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications")


@dataclass(frozen=True)
class Action:
    """One confirmed action. She has already asked, and a yes is what runs it."""

    kind: str
    data: tuple
    serious: bool = False

    def words(self):
        """What he says to her to carry out a serious action, as she says it."""
        return f"Ruby, {_CONFIRM[self.kind][0]}"

    def shown(self):
        """The block printed in her Terminal before a serious yes. None for a level 2 action."""
        if not self.serious:
            return None
        say = f"SAY \"{self.words().upper()}\""
        if self.kind == "send-mail":
            name, address, subject, body = self.data
            return f"{say} TO SEND THIS EMAIL\nTo: {name} <{address}>\nSubject: {subject}\n{body}\nIt will leave this Mac."
        if self.kind == "send-whatsapp":
            name, digits, body = self.data
            return f"{say} TO SEND THIS WHATSAPP\nTo: {name} (+{digits})\n{body}\nIt will leave this Mac."
        if self.kind == "send-whatsapp-group":
            name, _search, body = self.data
            return f"{say} TO SEND THIS WHATSAPP\nTo: {name}\n{body}\nIt will leave this Mac."
        if self.kind == "whatsapp-draft":
            chat, body, _ = self.data
            return f"{say} TO SEND THIS WHATSAPP\nTo: {chat.name}\n{body}\nIt will leave this Mac."
        if self.kind == "send-message":
            name, address, body = self.data
            return f"{say} TO SEND THIS IMESSAGE\nTo: {name} ({address})\n{body}\nIt will leave this Mac."
        if self.kind == "destroy":
            return f"{say} TO DELETE FOR GOOD\n{self.data[0]}\nThis cannot be put back."
        if self.kind == "empty":
            return f"{say} TO EMPTY THE TRASH\nEverything in the Trash will be gone."
        if self.kind == "command":
            return f"{say} TO RUN THIS COMMAND\n{self.data[0]}"
        return None

    def perform(self, run=None, script=None, home=None, whatsapp=None, group=None):
        run = run or _run
        whatsapp = whatsapp or send_whatsapp
        group = group or send_whatsapp_group
        script = script or _script
        home = Path(home) if home is not None else Path.home()
        try:
            if self.kind == "open":
                done = run(["/usr/bin/open", self.data[0]], MAC_ACT_S)
                return _done(done, f"{self.data[1]} is open.", f"I couldn't open {self.data[1]}.")
            if self.kind == "note":
                done = script(_note_script(*self.data), MAC_ACT_S)
                return _done(done, "The note is in Notes.", "I couldn't make the note.")
            if self.kind == "reminder":
                done = script(_reminder_script(self.data[0]), MAC_ACT_S)
                return _done(done, "The reminder is set.", "I couldn't set the reminder.")
            if self.kind == "event":
                done = script(_event_script(*self.data), MAC_ACT_S)
                return _done(done, "The event is on your calendar.", "I couldn't add the event.")
            if self.kind == "move":
                return _move(Path(self.data[0]), Path(self.data[1]), home)
            if self.kind == "trash":
                return _trash(Path(self.data[0]), home, run)
            if self.kind == "undo":
                return _move(Path(self.data[0]), Path(self.data[1]), home, back=True)
            if self.kind == "send-mail":
                done = script(_mail_script(*self.data[1:]), MAC_ACT_S)
                return _done(done, "Mail accepted it. I can't tell whether it was delivered.",
                             "Mail did not accept it.")
            if self.kind == "send-whatsapp":
                return _whatsapp(self.data, whatsapp)
            if self.kind == "send-whatsapp-group":
                return _whatsapp_group(self.data, group)
            if self.kind == "send-message":
                done = script(_message_script(*self.data[1:]), MAC_ACT_S)
                return _done(done, "Messages accepted it. I can't tell whether it was delivered.",
                             "Messages did not accept it.")
            if self.kind == "destroy":
                return _destroy(Path(self.data[0]), home)
            if self.kind == "empty":
                return _empty(home)
            if self.kind == "command":
                return _command(self.data[0], run)
            if self.kind == "obsidian-note":
                path = write_note(self.data[0], self.data[1], self.data[2])
                if path is None:
                    return Result("I couldn't save that in Obsidian.", "failed", None)
                return Result(f"I saved {path.stem} in Obsidian.", "obsidian", None)
            if self.kind == "obsidian-link":
                path = link_notes(self.data[0], self.data[1])
                if path is None:
                    return Result("I couldn't link those notes.", "failed", None)
                return Result(f"I linked {self.data[0]} and {self.data[1]} in Obsidian.", "obsidian", None)
        except (OSError, subprocess.TimeoutExpired):
            return Result("I couldn't do that.", "failed", None)
        return Result("I couldn't do that.", "unknown", None)


@dataclass(frozen=True)
class Result:
    speech: str
    report: str
    undo: tuple | None  # (current path, original folder) after a move or a trash


@dataclass(frozen=True)
class Proposal:
    """A question waiting for yes, or a sentence she says with nothing waiting."""

    speech: str
    action: Action | None = None


def confirms(action, phrase):
    """Whether `phrase` is his own words for this serious action.

    "the" is often heard as "this" or "that", so those count as the same words.
    """
    accepted = _CONFIRM.get(action.kind, ())
    if phrase in accepted:
        return True
    heard = re.sub(r"\b(?:this|that)\b", "the", phrase or "")
    return heard in accepted


def pick(action, phrase):
    """The proposal his answer chooses from a "choose" action, or None when it chooses nothing.

    He may say the option ("WhatsApp", "Priya Sharma"), its place ("the first one"), or the end of
    a number ("ending 7425"). An answer that fits more than one option chooses nothing.
    """
    words = re.sub(r"^(?:the |on |by |in |to )+|(?: one| please)+$", "", _plain(phrase)).strip()
    words = re.sub(r"^(?:number )?ending ", "", words)
    options = action.data[1]
    if words in _ORDINAL and _ORDINAL[words] < len(options):
        return options[_ORDINAL[words]][1]
    exact = [proposal for keys, proposal in options if words in keys]
    if len(exact) == 1:
        return exact[0]
    if words.isdigit() and len(words) >= 3:
        ending = [proposal for keys, proposal in options if any(key.endswith(words) for key in keys)]
        if len(ending) == 1:
            return ending[0]
    return None


def propose(text, *, raw=None, home=None, apps=None, search=None, people=None,
            family_root=None, groups=None):
    """The safe action these words ask for, or None when they are not one.

    A proposal with no action is said and not carried out: a refusal, or a request she
    cannot finish without a day and a time. `raw` is the sentence as heard, before the
    words were lowered and stripped, so a message keeps his own capitals and apostrophes.
    """
    home = Path(home) if home is not None else Path.home()
    plain = _plain(text)
    if not plain or plain in _NOT:
        return None
    introduced = _introduce(plain, home, people or find_people, family_root, groups)
    if introduced is not None:
        return introduced
    sent = _send_request(_plain(text, keep_please=True), raw, home, people or find_people)
    if sent is not None:  # first, so a message that mentions a payment is still a message
        return sent
    if _PAY.search(plain):
        return Proposal(_NEVER)
    if _UNDO.match(plain):
        return Proposal("", Action("undo-ask", ()))
    opened = _OPEN.match(plain)
    if opened and opened.group(1) not in _NOT:
        return _open(opened.group(1), home, apps or find_apps, search or spotlight)
    noted = _NOTE.match(plain)
    if noted:
        title = noted.group(1).strip()
        if title:
            return Proposal(f"I'll make a note, {title}. Shall I?", Action("note", (title, title)))
    reminded = _REMIND.match(plain)
    if reminded and reminded.group(1).strip():
        return Proposal(f"I'll remind you to {reminded.group(1).strip()}. Shall I?",
                        Action("reminder", (reminded.group(1).strip(),)))
    event = _EVENT.match(plain)
    if event:
        when = _clock(event.group(3), event.group(4), event.group(5))
        if when is None:
            return Proposal("Tell me morning or afternoon, such as tomorrow at 3 pm.")
        hour, minute = when
        title = event.group(1).strip()
        day = event.group(2)
        return Proposal(f"I'll put {title} on your calendar {day} at {hour}:{minute:02d}. Shall I?",
                        Action("event", (title, hour, minute, day == "tomorrow")))
    moved = _MOVE.match(plain)
    if moved and moved.group(2) not in {"trash", "bin", "wastebasket"}:
        return _relocate(moved.group(1), moved.group(2), home, search or spotlight, trash=False)
    if moved and moved.group(2) in {"trash", "bin", "wastebasket"}:
        return _relocate(moved.group(1), "", home, search or spotlight, trash=True)
    trashed = _TRASH.match(plain)
    if trashed and trashed.group(1) not in _NOT:
        return _relocate(trashed.group(1), "", home, search or spotlight, trash=True)
    saved = _OBSIDIAN_SAVE.match(plain)
    if saved and saved.group(1).strip():
        body = saved.group(1).strip()
        title = " ".join(body.split()[:6])
        return Proposal(f"I'll save this in Obsidian as {title}. Shall I?",
                        Action("obsidian-note", (title, body, ())))
    linked = _OBSIDIAN_LINK.match(plain)
    if linked:
        source, target = linked.group(1).strip(), linked.group(2).strip()
        return Proposal(f"I'll link {source} and {target} in Obsidian. Shall I?",
                        Action("obsidian-link", (source, target)))
    serious = _serious(plain, home, search or spotlight)
    if serious is not None:
        return serious
    return None


def _serious(plain, home, search):
    """A permanent delete or a command. Printed, then his words. Or a refusal."""
    if _EMPTY.match(plain):
        action = Action("empty", (), serious=True)
        return Proposal(
            f"I'll empty the Trash. Everything in it will be gone, and I can't put it back. Say {action.words()} to do that.",
            action)
    forever = _FOREVER.match(plain)
    if forever and forever.group(1) not in _NOT:
        found = _files(forever.group(1), home, search)
        if isinstance(found, str):
            return Proposal(found)
        action = Action("destroy", (str(found),), serious=True)
        return Proposal(
            f"I'll permanently delete {found.name}. I can't put it back. Say {action.words()} to do that.", action)
    ran = _RUN.match(plain)
    if ran:
        command = ran.group(1).strip()
        if command in {"a command", "the command", "command"}:
            return Proposal("Tell me the command to run.")
        blocked = _command_blocked(command)
        if blocked:
            return Proposal(_NEVER if blocked != "rm" else
                            "Say delete forever and the file's name. I won't run a delete as a command.")
        action = Action("command", (command,), serious=True)
        return Proposal(f"I'll run {command}. Say {action.words()} to run it.", action)
    if _VERB.match(plain) and re.search(rf"\b(?:{_APP_WORD}|message|text)\b", plain):
        return Proposal("Tell me who and the words, such as send a WhatsApp to Mom saying hello.")
    return None


@dataclass(frozen=True)
class _Reading:
    """One way to read his sentence as a send. `sure` when its shape names the person (a "saying",
    a "to <name>", or "send it to <name>"), so a name that is not found is worth saying."""

    who: str
    body: str
    app: str | None
    subject: str = ""
    sure: bool = False


def _send_request(plain, raw, home, people):
    """A send in whatever order he said it, or None when the sentence is not a send.

    A reading whose person is not in his WhatsApp or Contacts is passed over. When none is found,
    she says so only for a sentence that is plainly a send; otherwise it is conversation.
    """
    readings = _readings(plain)
    for reading in readings:
        found = {channel: _reach(reading.who, channel, home, people)
                 for channel in ((reading.app,) if reading.app else ("whatsapp", "email"))}
        if any(not isinstance(result, str) for result in found.values()):
            return _send(reading, found, raw)
    plain_send = next((reading for reading in readings if reading.sure or reading.app), None)
    if plain_send is None:
        return None
    if plain_send.app:
        return Proposal(_reach(plain_send.who, plain_send.app, home, people))
    return Proposal(f"I can't find {plain_send.who} on WhatsApp or in your Contacts.")


def _readings(plain):
    """Every way to read the sentence as (who, words, app), the plainest first."""
    text, app = plain, None
    trail = _TRAIL_APP.search(text)
    if trail:
        app, text = _CHANNEL[trail.group("app")], text[:trail.start()].strip()
    readings = []
    verb = _VERB.match(text)
    later = _LATER.match(text)
    if later and verb is None:
        readings.append(_Reading(later.group("who"), later.group("body"), app, sure=True))
    if verb is None:
        return _kept(readings)
    app = app or _CHANNEL.get(verb.group(0))
    rest = text[verb.end():].strip()
    sep = _SEPARATOR.search(rest)
    if sep:
        head, body = rest[:sep.start()], rest[sep.end():].strip()
        for named in _HEAD_APP.finditer(head):
            app = app or _CHANNEL.get(named.group("app"))
        head = _HEAD_APP.sub(" ", head).strip().removeprefix("to ").strip()
        who, _, subject = head.partition(" about ")
        readings.append(_Reading(who, body, app, subject.strip(), sure=True))
        return _kept(readings)
    named = _HEAD_APP.search(rest)
    if named and len(rest[:named.start()].split()) <= 3:
        app = app or _CHANNEL.get(named.group("app"))
        rest = (rest[:named.start()] + " " + rest[named.end():]).strip()
    rest = rest.removeprefix("to ").strip()
    if " to " in rest:
        body, who = rest.rsplit(" to ", 1)
        if len(who.split()) <= 3:
            readings.append(_Reading(who, body, app, sure=True))
    words = rest.split()
    for size in (3, 2, 1):  # the longest name that is found wins: "priya sharma" over "priya"
        if len(words) > size:
            body = " ".join(words[size:]).removeprefix("that ").strip()
            readings.append(_Reading(" ".join(words[:size]), body, app))
    return _kept(readings)


def _kept(readings):
    kept = []
    for reading in readings:
        who = reading.who.strip().removeprefix("my ").removesuffix(" please").strip()
        if not who or not reading.body.strip() or who.split()[0] in _NOT_WHO:
            continue
        kept.append(_Reading(who, reading.body.strip(), reading.app, reading.subject, reading.sure))
    return kept


def _send(reading, found, raw):
    """One person on one app, or a question: which app, or which person."""
    body = _body(raw, reading.body) or reading.body
    reached = {channel: _to_people(people, channel, body, reading.subject)
               for channel, people in found.items() if not isinstance(people, str)}
    if reading.app is not None:
        return reached[reading.app]
    if len(reached) == 1:
        return next(iter(reached.values()))
    question = "On WhatsApp or by email?"
    options = tuple(((channel, _THING[channel].casefold(), *(("mail", "e mail") if channel == "email" else ())),
                     proposal) for channel, proposal in reached.items())
    return Proposal(question, Action("choose", (question, options)))


def _reach(who, channel, home, people):
    """The people `who` can mean on `channel`, or what she says when there are none."""
    address = who.replace(" at ", "@").replace(" dot ", ".")
    if channel == "email" and re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", address):
        return [_Person(address, address)]
    digits = re.sub(r"[\s+-]", "", who)
    if channel != "email" and digits.isdigit() and len(digits) >= 8:
        return [_Person(f"+{digits}", digits)]
    found = people(who, channel, home)
    if found is None:
        return ("I can't read your WhatsApp or Contacts on this Mac, so I can't find that name."
                if channel == "whatsapp" else "I can't read your Contacts on this Mac, so I can't find that name.")
    if not found:
        where = "WhatsApp" if channel == "whatsapp" else "your Contacts with an email"
        return f"I can't find {who} on {where}."
    return found


@dataclass(frozen=True)
class _Person:
    name: str
    address: str

    def label(self, others):
        return self.name


def _to_people(found, channel, body, subject):
    """One person is the send. More than one is a question, by name or by the number's end."""
    if len(found) > _MOST:
        names = ", ".join(person.name for person in found[:_MOST])
        return Proposal(f"I found {len(found)} people with that name, such as {names}. Say the full name.")
    proposals = [_send_to(person, channel, body, subject) for person in found]
    if len(found) == 1:
        return proposals[0]
    labels = [person.label(found) for person in found]
    question = "Which one: " + ", ".join(labels[:-1]) + " or " + labels[-1] + "?"
    options = tuple(((_plain(label), _plain(person.name), person.address.casefold()), proposal)
                    for label, person, proposal in zip(labels, found, proposals))
    return Proposal(question, Action("choose", (question, options)))


def _send_to(person, channel, body, subject):
    thing = _THING[channel]
    if channel == "email":
        subject = subject or " ".join(body.split()[:6])
        action = Action("send-mail", (person.name, person.address, subject, signed(body)), serious=True)
    else:
        action = Action(_KIND[channel], (person.name, person.address, signed(body)), serious=True)
    return Proposal(f"I'll send this {thing} to {person.name}: {body}. I'll sign it as Ruby. "
                    f"It will leave this Mac. Say {action.words()} to send it.", action)


def _body(raw, words):
    """The message as he said it, with his capitals and apostrophes: the part of the sentence as
    heard that holds `words` in order. A word or two dropped on the way ("please") is kept. The
    latest place they fit wins, so a name said before the message is not part of it."""
    wanted = re.findall(r"[a-z0-9]+", words.casefold())
    if not raw or not wanted:
        return ""
    tokens = [(match.group(0).casefold(), match.start(), match.end())
              for match in re.finditer(r"[A-Za-z0-9]+", raw)]
    for start in range(len(tokens) - 1, -1, -1):
        if tokens[start][0] != wanted[0]:
            continue
        at, end = start, tokens[start][2]
        for word in wanted[1:]:
            ahead = [index for index in range(at + 1, min(at + 4, len(tokens))) if tokens[index][0] == word]
            if not ahead:
                break
            at, end = ahead[0], tokens[ahead[0]][2]
        else:
            tail = re.match(r"[.!?]+", raw[end:])
            return raw[tokens[start][1]:end + (tail.end() if tail else 0)].strip()
    return ""


def _command_blocked(command):
    lowered = command.casefold()
    if _BLOCKED.search(lowered):
        return "rm" if _DELETES.search(lowered) else "never"
    return None


def confirm_until(now):
    """When a yes stops counting, from the moment she asked."""
    return now + MAC_ACT_CONFIRM_S


def find_apps(name):
    """Application bundles whose name is exactly this, in the usual application folders."""
    wanted = name.casefold()
    found = []
    for root in _APP_ROOTS:
        if not root.is_dir():
            continue
        for path in list(root.glob("*.app")) + list(root.glob("*/*.app")):
            if path.stem.casefold() == wanted and path not in found:
                found.append(path)
    return found


def _open(target, home, apps, search):
    if "://" in target and not target.startswith(("http://", "https://")):
        return Proposal("I only open an http or https address.")
    # Hearing drops the dot, so "instagram com" is instagram.com.
    parts = target.split()
    if len(parts) >= 2 and parts[1] in {"com", "org", "net", "io", "app"}:
        target = parts[0] + "." + parts[1] + ("" if len(parts) == 2 else "/" + "/".join(parts[2:]))
    domain = _DOMAIN.match(target)
    if domain:
        url = _https(domain)
        if url is None:
            return Proposal("I only open an http or https address.")
        return Proposal(f"I'll open {url}. Shall I?", Action("open", (url, url)))
    found = apps(target)
    if len(found) > 1:
        return Proposal(f"I found more than one app called {target}.")
    if len(found) == 1:
        return Proposal(f"I'll open {found[0].stem}. Shall I?",
                        Action("open", (str(found[0]), found[0].stem)))
    if target in _SITES and not found:
        url = _SITES[target]
        return Proposal(f"I'll open {url}. Shall I?", Action("open", (url, url)))
    return _one_file(target, home, search, opening=True)


def _relocate(name, folder, home, search, *, trash):
    source = _files(name, home, search)
    if isinstance(source, str):
        return Proposal(source)
    if trash:
        return Proposal(f"I'll move {source.name} to the Trash. I can put it back. Shall I?",
                        Action("trash", (str(source),)))
    dest = _folder(folder, home)
    if dest is None:
        return Proposal(f"I don't see a folder called {folder}.")
    if not allowed_file(source, home):
        return Proposal("I don't move passwords, the keychain, or payments.")
    return Proposal(f"I'll move {source.name} to {dest.name}. Shall I?",
                    Action("move", (str(source), str(dest))))


def _one_file(name, home, search, *, opening):
    found = _files(name, home, search)
    if isinstance(found, str):
        return Proposal(found)
    if not opening:
        return None
    return Proposal(f"I'll open {found.name}. Shall I?", Action("open", (str(found), found.name)))


def _files(name, home, search):
    words = tuple(word for word in name.split() if len(word) >= 3)
    if not words:
        return "Which file?"
    try:
        matches = search(words, home, MAC_ACT_S)
    except OSError:
        matches = []
    if matches is None:
        return "The search took too long."
    kept = [path for path in matches if allowed_file(path, home)][:5]
    if not kept:
        return f"I couldn't find {name}."
    if len(kept) > 1:
        return "I found more than one: " + ", ".join(path.name for path in kept) + "."
    return kept[0]


def _folder(name, home):
    mapped = _FOLDERS.get(name.casefold())
    path = home / (mapped or name)
    return path if path.is_dir() and not path.is_symlink() else None


def _https(match):
    host, path = match.group(1), match.group(2) or ""
    whole = match.group(0)
    if whole.startswith("http://"):
        scheme = "http"
    elif "://" in whole and not whole.startswith("https://"):
        return None
    else:
        scheme = "https"
    if ".." in host or host.startswith("."):
        return None
    return f"{scheme}://{host}{path}"


def _clock(hour, minute, suffix):
    try:
        hour = int(hour)
        minute = int(minute or 0)
    except ValueError:
        return None
    if suffix == "pm" and hour < 12:
        hour += 12
    if suffix == "am" and hour == 12:
        hour = 0
    if suffix is None and hour < 13:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour, minute


def _plain(text, keep_please=False):
    """Lower case, with dots and :// kept so an address is still an address. A message keeps
    "please", because it can be part of what he wants sent."""
    words = re.sub(r"[^a-z0-9./:@_+-]+", " ", (text or "").casefold()).replace("whats app", "whatsapp")
    words = re.sub(r"\bruby\b" if keep_please else r"\b(?:ruby|please|sir)\b", " ", words)
    return " ".join(words.split())


def _inside(path, home):
    try:
        path.resolve().relative_to(Path(home).resolve())
    except (OSError, ValueError):
        return False
    return True


def _move(src, dest, home, *, back=False):
    if not src.exists() or not _inside(src, home):
        return Result("That file isn't there any more.", "missing", None)
    if not dest.is_dir() or dest.is_symlink() or not _inside(dest, home):
        return Result("That folder isn't there.", "missing", None)
    target = dest / src.name
    if target.exists():
        return Result(f"{target.name} is already there.", "exists", None)
    shutil.move(str(src), str(target))
    speech = f"I put {src.name} back." if back else f"I moved {src.name} to {dest.name}."
    return Result(speech, "moved", (str(target), str(src.parent)))


def _trash(src, home, run):
    """Finder moves it to the Trash, so Finder's Put Back knows it, and so does her undo."""
    if not src.exists() or not _inside(src, home):
        return Result("That file isn't there any more.", "missing", None)
    if src.resolve() == Path(home).resolve():
        return Result("I don't move your whole home folder.", "refused", None)
    original = src.parent
    try:
        done = run(["/usr/bin/osascript", "-e", _TRASH_SCRIPT, str(src)], MAC_ACT_S)
    except subprocess.TimeoutExpired:
        return Result("Finder took too long, so I stopped.", "slow", None)
    out = getattr(done, "stdout", b"") or b""
    trashed = (out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)).strip()
    if getattr(done, "returncode", 1) != 0 or not trashed or src.exists():
        return Result("Finder did not move it to the Trash.", "failed", None)
    return Result(f"I moved {src.name} to the Trash.", "trashed", (trashed.rstrip("/"), str(original)))


_TRASH_SCRIPT = """
on run argv
    tell application "Finder" to set trashed to delete (POSIX file (item 1 of argv) as alias)
    return POSIX path of (trashed as alias)
end run
"""


def _introduce(plain, home, people, family_root, groups):
    """An introduction, filled from who the person is to him. None when he did not ask for one."""
    heard = _INTRO.match(plain) or _INTRO_APP_FIRST.match(plain)
    if heard is None:
        return None
    who = (heard.group("who") or "").strip()
    app = _INTRO_CHANNEL.get(heard.group("app") or "")
    if app == "instagram":
        return Proposal("I can't send a message on Instagram. I can introduce myself on WhatsApp, "
                        "by email, or on iMessage.")
    if not who or who in _NOT_WHO:
        return Proposal("Tell me who to introduce myself to.")
    intro = resolve(who, root=family_root, groups=groups)
    if intro.kind == "missing":
        return Proposal("I don't know which group you mean.")
    if intro.kind == "many":
        return Proposal("Say one name.")
    if intro.kind == "self":
        return Proposal("That's me." if intro.lookup == "me" else "That's you.")
    if intro.kind == "group":
        if app not in (None, "whatsapp"):
            return Proposal("I introduce myself to that group on WhatsApp.")
        body = render("", intro.role, root=family_root)
        action = Action("send-whatsapp-group", (intro.name, intro.search, body), serious=True)
        return Proposal(_intro_speech(intro.name, "on WhatsApp", body, action), action)
    found = _reach(intro.lookup, app or "whatsapp", home, people)
    if isinstance(found, str):
        return Proposal(found)
    return _introduce_people(found, app or "whatsapp", intro.role, family_root)


def _introduce_people(found, channel, role, family_root):
    if len(found) > _MOST:
        names = ", ".join(person.name for person in found[:_MOST])
        return Proposal(f"I found {len(found)} people with that name, such as {names}. Say the full name.")
    proposals = [_introduce_one(person, channel, role, family_root) for person in found]
    if len(found) == 1:
        return proposals[0]
    labels = [person.label(found) for person in found]
    question = "Which one: " + ", ".join(labels[:-1]) + " or " + labels[-1] + "?"
    options = tuple(((_plain(label), _plain(person.name), person.address.casefold()), proposal)
                    for label, person, proposal in zip(labels, found, proposals))
    return Proposal(question, Action("choose", (question, options)))


def _introduce_one(person, channel, role, family_root):
    body = render(person.name, role, root=family_root)
    where = {"whatsapp": "on WhatsApp", "email": "by email", "imessage": "on iMessage"}[channel]
    if channel == "email":
        action = Action("send-mail", (person.name, person.address, "Hello from Ruby", body), serious=True)
    else:
        action = Action(_KIND[channel], (person.name, person.address, body), serious=True)
    return Proposal(_intro_speech(person.name, where, body, action), action)


def _intro_speech(name, where, body, action):
    return (f"I'll introduce myself to {name} {where}. It will leave this Mac. "
            f"Say {action.words()} to send it.\n\n{body}")


def _whatsapp(data, send):
    """Through the emergency alerts' own WhatsApp step. It waits for no alert: when an alert is
    typing into WhatsApp, she says so and sends nothing."""
    name, digits, body = data
    status, _detail = send(Route("whatsapp", digits), body, wait=False)
    if status == "sent":
        return Result(f"WhatsApp accepted it for {name}. I can't tell whether it was delivered.", "sent", None)
    if status == "busy":
        return Result("WhatsApp is busy sending an alert. Ask me again in a moment.", "busy", None)
    return Result(f"WhatsApp did not send it to {name}.", "failed", None)


def _whatsapp_group(data, send):
    name, search, body = data
    status, _detail = send(Route("whatsapp_group", name, search), body, wait=False)
    if status == "sent":
        return Result(f"WhatsApp accepted it for {name}. I can't tell whether it was delivered.", "sent", None)
    if status == "busy":
        return Result("WhatsApp is busy sending an alert. Ask me again in a moment.", "busy", None)
    return Result(f"WhatsApp did not send it to {name}.", "failed", None)


def _destroy(path, home):
    if not path.is_file() or path.is_symlink() or not _inside(path, home) or not allowed_file(path, home):
        return Result("I don't permanently delete that.", "refused", None)
    path.unlink()
    return Result(f"I permanently deleted {path.name}. It cannot be put back.", "destroyed", None)


def _empty(home):
    trash = Path(home) / ".Trash"
    if not trash.is_dir():
        return Result("The Trash is already empty.", "empty", None)
    removed = 0
    for child in list(trash.iterdir()):
        if child.parent.resolve() != trash.resolve():
            continue
        if child.is_symlink() or child.is_file():
            child.unlink()
        elif child.is_dir() and _inside(child, trash):
            shutil.rmtree(child)
        else:
            continue
        removed += 1
    return Result(f"I permanently deleted {removed} items from the Trash. They cannot be put back.",
                  "destroyed", None)


def _command(command, run):
    if _command_blocked(command):
        return Result("I don't run that.", "refused", None)
    try:
        done = run(["/bin/zsh", "-c", command], MAC_ACT_S)
    except subprocess.TimeoutExpired:
        return Result("The command took too long, so I stopped it.", "slow", None)
    out = ""
    if getattr(done, "stdout", None):
        out = done.stdout.decode("utf-8", "replace") if isinstance(done.stdout, bytes) else str(done.stdout)
    report = f"command {getattr(done, 'returncode', 1)}: {out[:400]}"
    if getattr(done, "returncode", 1) == 0:
        return Result("The command finished. Its output is in the terminal.", report, None)
    return Result("The command failed. Its output is in the terminal.", report, None)


def _done(done, ok, failed):
    if getattr(done, "returncode", 1) == 0:
        return Result(ok, "opened", None)
    return Result(failed, "failed", None)


def _run(args, timeout):
    return subprocess.run(args, capture_output=True, timeout=timeout)


def _script(source, timeout):
    return subprocess.run(["/usr/bin/osascript", "-e", source], capture_output=True, timeout=timeout)


def _as(text, limit=200):
    """An AppleScript string. A message's words are never cut: what was shown is what is sent."""
    cleaned = " ".join(text.split())
    cleaned = cleaned[:limit] if limit else cleaned
    return '"' + cleaned.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _note_script(title, body):
    return f'tell application "Notes" to make new note with properties {{name:{_as(title)}, body:{_as(body)}}}'


def _reminder_script(title):
    return f'tell application "Reminders" to make new reminder with properties {{name:{_as(title)}}}'


def _mail_script(address, subject, body):
    return f'''
tell application "Mail"
  set theMessage to make new outgoing message with properties {{subject:{_as(subject)}, content:{_as(body, None)}, visible:true}}
  tell theMessage
    make new to recipient at end of to recipients with properties {{address:{_as(address)}}}
    send
  end tell
end tell
'''


def _message_script(address, body):
    return f'''
tell application "Messages"
  send {_as(body, None)} to buddy {_as(address)} of (1st service whose service type = iMessage)
end tell
'''


def _event_script(title, hour, minute, tomorrow):
    day = 1 if tomorrow else 0
    return f'''
tell application "Calendar"
  set startDate to (current date) + ({int(day)} * days)
  set hours of startDate to {int(hour)}
  set minutes of startDate to {int(minute)}
  set seconds of startDate to 0
  set endDate to startDate + (60 * minutes)
  tell (first calendar whose writable is true)
    make new event at end with properties {{summary:{_as(title)}, start date:startDate, end date:endDate}}
  end tell
end tell
'''
