"""Actions on the Mac (docs/mac_access/SCOPE.md, levels 2 and 3).

Level 2, 7 December 2026: she says what she will do, he says yes, and a file she moves can
be put back. Level 3, the same day: send an email or a message, delete for good, or run a
command. Each of those is printed in her Terminal and read aloud, and a yes is what sends
or deletes it. Buying, paying, sudo, and changing security or the medical alerts are never
hers.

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
from gesture_control.mac_read import allowed_file, spotlight

_NEVER = "I don't buy or pay, use sudo, or change security or the medical alerts."
_PAY = re.compile(r"^(?:buy|purchase|pay|pay for)\b|\b(?:banking|payment)\b")
_BLOCKED = re.compile(
    r"\b(?:sudo|csrutil|spctl|pfctl|nvram|diskutil|mkfs)\b|"
    r"\b(?:curl|wget)\b[^|\n]*\|\s*(?:sh|bash|zsh)\b|"
    r"\b(?:medical|promoted_rules|keychain|password)\b|"
    r"(?:^|[;&|])\s*rm\b")
_MAIL = re.compile(r"^send (?:an |a )?email to (\S+) saying (.+)$")
_TEXT = re.compile(r"^(?:send (?:a |an )?message|text|imessage) (?:to )?(\S+) saying (.+)$")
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

    def shown(self):
        """The block printed in her Terminal before a serious yes. None for a level 2 action."""
        if not self.serious:
            return None
        if self.kind == "send-mail":
            address, body = self.data
            return f"SAY YES TO SEND THIS EMAIL\nTo: {address}\n{body}\nIt will leave this Mac."
        if self.kind == "send-message":
            address, body = self.data
            return f"SAY YES TO SEND THIS MESSAGE\nTo: {address}\n{body}\nIt will leave this Mac."
        if self.kind == "destroy":
            return f"SAY YES TO DELETE FOR GOOD\n{self.data[0]}\nThis cannot be put back."
        if self.kind == "empty":
            return "SAY YES TO EMPTY THE TRASH\nEverything in the Trash will be gone."
        if self.kind == "command":
            return f"SAY YES TO RUN THIS COMMAND\n{self.data[0]}"
        return None

    def perform(self, run=None, script=None, home=None):
        run = run or _run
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
                return _trash(Path(self.data[0]), home)
            if self.kind == "undo":
                return _move(Path(self.data[0]), Path(self.data[1]), home, back=True)
            if self.kind == "send-mail":
                done = script(_mail_script(*self.data), MAC_ACT_S)
                return _done(done, "Mail accepted it. I can't tell whether it was delivered.",
                             "Mail did not accept it.")
            if self.kind == "send-message":
                done = script(_message_script(*self.data), MAC_ACT_S)
                return _done(done, "Messages accepted it. I can't tell whether it was delivered.",
                             "Messages did not accept it.")
            if self.kind == "destroy":
                return _destroy(Path(self.data[0]), home)
            if self.kind == "empty":
                return _empty(home)
            if self.kind == "command":
                return _command(self.data[0], run)
        except OSError:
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


def propose(text, *, home=None, apps=None, search=None):
    """The safe action these words ask for, or None when they are not one.

    A proposal with no action is said and not carried out: a refusal, or a request she
    cannot finish without a day and a time.
    """
    home = Path(home) if home is not None else Path.home()
    plain = _plain(text)
    if not plain or plain in _NOT:
        return None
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
    serious = _serious(plain, home, search or spotlight)
    if serious is not None:
        return serious
    return None


def _serious(plain, home, search):
    """A send, a permanent delete, or a command. Printed, then a yes. Or a refusal."""
    mailed = _MAIL.match(plain)
    if mailed:
        return _send("send-mail", mailed.group(1), mailed.group(2), "email")
    texted = _TEXT.match(plain)
    if texted:
        return _send("send-message", texted.group(1), texted.group(2), "message")
    if _EMPTY.match(plain):
        return Proposal(
            "I'll empty the Trash. Everything in it will be gone, and I can't put it back. Say yes to do that.",
            Action("empty", (), serious=True))
    forever = _FOREVER.match(plain)
    if forever and forever.group(1) not in _NOT:
        found = _files(forever.group(1), home, search)
        if isinstance(found, str):
            return Proposal(found)
        return Proposal(
            f"I'll permanently delete {found.name}. I can't put it back. Say yes to do that.",
            Action("destroy", (str(found),), serious=True))
    ran = _RUN.match(plain)
    if ran:
        command = ran.group(1).strip()
        if command in {"a command", "the command", "command"}:
            return Proposal("Tell me the command to run.")
        blocked = _command_blocked(command)
        if blocked:
            return Proposal(_NEVER if blocked != "rm" else
                            "Say delete forever and the file's name. I won't run rm.")
        return Proposal(
            f"I'll run {command}. Say yes to run it.",
            Action("command", (command,), serious=True))
    if plain.startswith(("send an email", "send a message", "text ")):
        return Proposal("Tell me the address and the words, such as send an email to name@example.com saying hello.")
    return None


def _send(kind, address, body, word):
    if not _address(address, kind):
        return Proposal(f"Tell me a real address, such as send an {word} to name@example.com saying hello."
                        if kind == "send-mail" else
                        "Tell me the phone number or email, such as text +15551212 saying hello.")
    return Proposal(
        f"I'll send this {word} to {address}: {body}. It will leave this Mac. Say yes to send it.",
        Action(kind, (address, body), serious=True))


def _address(value, kind):
    if kind == "send-mail":
        return re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", value) is not None
    return (re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", value) is not None
            or re.fullmatch(r"\+?\d[\d-]{6,}\d", value) is not None)


def _command_blocked(command):
    if _BLOCKED.search(command.casefold()):
        return "rm" if re.search(r"(?:^|[;&|])\s*rm\b", command.casefold()) else "never"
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


def _plain(text):
    """Lower case, with dots and :// kept so an address is still an address."""
    words = re.sub(r"[^a-z0-9./:@_+-]+", " ", (text or "").casefold())
    words = re.sub(r"\b(?:ruby|please|sir)\b", " ", words)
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


def _trash(src, home):
    if not src.exists() or not _inside(src, home):
        return Result("That file isn't there any more.", "missing", None)
    if src.resolve() == Path(home).resolve():
        return Result("I don't move your whole home folder.", "refused", None)
    trash = Path(home) / ".Trash"
    trash.mkdir(exist_ok=True)
    dest = trash / src.name
    if dest.exists():
        dest = trash / f"{src.stem}-{src.stat().st_ino}{src.suffix}"
    original = src.parent
    shutil.move(str(src), str(dest))
    return Result(f"I moved {src.name} to the Trash.", "trashed", (str(dest), str(original)))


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


def _as(text):
    cleaned = " ".join(text.split())[:200]
    return '"' + cleaned.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _note_script(title, body):
    return f'tell application "Notes" to make new note with properties {{name:{_as(title)}, body:{_as(body)}}}'


def _reminder_script(title):
    return f'tell application "Reminders" to make new reminder with properties {{name:{_as(title)}}}'


def _mail_script(address, body):
    return f'''
tell application "Mail"
  set theMessage to make new outgoing message with properties {{subject:"From Ruby", content:{_as(body)}, visible:true}}
  tell theMessage
    make new to recipient at end of to recipients with properties {{address:{_as(address)}}}
    send
  end tell
end tell
'''


def _message_script(address, body):
    return f'''
tell application "Messages"
  send {_as(body)} to buddy {_as(address)} of (1st service whose service type = iMessage)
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
