"""Resolve one WhatsApp chat and read its local history by ID."""

import json
import re
import subprocess
import tempfile
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from gesture_control.family import load as load_family
from gesture_control.mac_read import _WHATSAPP, _query
from gesture_control.obsidian import open_vault
from gesture_control.sender import whatsapp_turn

_SCRIPT = Path(__file__).with_name("whatsapp_chat.applescript")
_BINDINGS = Path("Library/Application Support/GestureLayer/whatsapp-chats.json")
_CHATS = """
SELECT ZCONTACTJID, COALESCE(NULLIF(ZPARTNERNAME, ''), ZCONTACTJID)
FROM ZWACHATSESSION
WHERE COALESCE(ZREMOVED, 0) = 0 AND COALESCE(ZCONTACTJID, '') != ''
ORDER BY ZLASTMESSAGEDATE DESC, Z_PK DESC
"""
_MESSAGES = """
SELECT m.Z_PK, m.ZISFROMME,
       COALESCE(NULLIF(g.ZCONTACTNAME, ''), NULLIF(m.ZPUSHNAME, ''), NULLIF(g.ZFIRSTNAME, ''), ''), m.ZTEXT
FROM ZWAMESSAGE m
JOIN ZWACHATSESSION s ON m.ZCHATSESSION = s.Z_PK
LEFT JOIN ZWAGROUPMEMBER g ON m.ZGROUPMEMBER = g.Z_PK
WHERE s.ZCONTACTJID = ? AND COALESCE(s.ZREMOVED, 0) = 0
"""
_HISTORY_ORDER = " ORDER BY m.ZMESSAGEDATE DESC, m.Z_PK DESC LIMIT ?"
_NEW = _MESSAGES + " AND m.Z_PK > ? ORDER BY m.Z_PK LIMIT ?"
_CURSOR = """
SELECT COALESCE(MAX(m.Z_PK), 0) FROM ZWACHATSESSION s
LEFT JOIN ZWAMESSAGE m ON m.ZCHATSESSION = s.Z_PK
WHERE s.ZCONTACTJID = ? AND COALESCE(s.ZREMOVED, 0) = 0
GROUP BY s.ZCONTACTJID
"""
GROUP_ALIASES = {"my friend group", "my friends group", "friend group", "friends group",
                  "the friend group", "the friends group", "my friends", "our group",
                  "my whatsapp group", "the whatsapp group", "whatsapp group"}


@dataclass(frozen=True)
class Chat:
    jid: str
    title: str

    @property
    def group(self):
        return self.jid.endswith("@g.us")

    @property
    def name(self):
        # Number-only chats use their number as a display label.
        return self.jid.split("@", 1)[0] if self.title == self.jid else self.title


@dataclass(frozen=True)
class Message:
    row: int
    outgoing: bool
    author: str
    text: str


def words(text):
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", text))


class WhatsApp:
    """WhatsApp's read-only store, plus UI actions through the shared WhatsApp lock."""

    def __init__(self, home=None, vault=None):
        self.home = Path(home) if home is not None else Path.home()
        self.vault = Path(vault) if vault is not None else None
        self.database = self.home / _WHATSAPP
        self.bindings = self.home / _BINDINGS

    def chats(self):
        rows = _query(self.database, _CHATS, ())
        if rows is None:
            return None
        chats = {}
        for jid, title in rows:
            chats.setdefault(jid, Chat(jid, title))
        return list(chats.values())

    def resolve(self, name):
        """Exact title or saved alias first; voice variations can narrow to a list of candidates."""
        chats = self.chats()
        if chats is None:
            return None
        key = re.sub(r"^(?:the )?chat (?:with|for|called|named) ", "", words(name))
        if not key:
            return []
        bindings = self._bindings()
        if key in bindings:
            return [chat for chat in chats if chat.jid == bindings[key]]
        exact = [chat for chat in chats if words(chat.name) == key]
        vault = self.vault or open_vault()
        data = (load_family(vault) if vault is not None else None) or {}
        matches = list(exact)
        group_fallback = []
        for person in data.get("people", ()):
            if not isinstance(person, dict):
                continue
            role = words(person.get("to_rohan"))
            group = role == "whatsapp group"
            aliases = {words(person.get("name")), *(words(alias) for alias in person.get("nicknames") or ())}
            named = key in aliases or key.removeprefix("my ") in aliases or key == f"my {role}"
            if not named and not (group and key in GROUP_ALIASES):
                continue
            title = words(person.get("whatsapp_chat"))
            title_keys = {title} if title else aliases
            candidates = matches if named else group_fallback
            candidates.extend(chat for chat in chats if chat.group == group and words(chat.name) in title_keys)
        if matches or group_fallback or key in GROUP_ALIASES:
            return list(dict.fromkeys(matches or group_fallback))
        return [chat for chat in chats if f" {key} " in f" {words(chat.name)} "]

    def remember(self, alias, chat):
        key = words(alias)
        if not key:
            return False
        bindings = self._bindings()
        bindings[key] = chat.jid
        try:
            self.bindings.parent.mkdir(parents=True, exist_ok=True)
            path = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.bindings.parent,
                                                 delete=False) as pending:
                    path = Path(pending.name)
                    json.dump(bindings, pending, ensure_ascii=False)
                path.replace(self.bindings)
            finally:
                if path is not None:
                    path.unlink(missing_ok=True)
        except OSError:
            return False
        return True

    def _bindings(self):
        try:
            data = json.loads(self.bindings.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def history(self, chat, count, *, incoming=False, text_only=False):
        query = _MESSAGES
        if incoming:
            query += " AND COALESCE(m.ZISFROMME, 0) = 0"
        if text_only:
            query += " AND LENGTH(TRIM(m.ZTEXT)) > 0"
        rows = _query(self.database, query + _HISTORY_ORDER, (chat.jid, count))
        return None if rows is None else [_message(row, chat) for row in reversed(rows)]

    def cursor(self, chat):
        rows = _query(self.database, _CURSOR, (chat.jid,))
        return rows[0][0] if rows else None

    def after(self, chat, cursor, count):
        rows = _query(self.database, _NEW, (chat.jid, cursor, count))
        return None if rows is None else [_message(row, chat) for row in rows]

    def open(self, chat, *, stopped=lambda: False):
        return self._ui(chat, "", None, stopped)

    def send(self, chat, text, *, expected, stopped=lambda: False):
        if not text.strip():
            return False
        return self._ui(chat, text, expected, stopped)

    def _ui(self, chat, text, expected, stopped):
        try:
            with whatsapp_turn(False) as acquired:
                if not acquired or stopped() or (text and self.cursor(chat) != expected):
                    return False
                current = self.chats() or []
                target = next((candidate for candidate in current if candidate.jid == chat.jid), None)
                if target is None or sum(words(candidate.name) == words(target.name) for candidate in current) != 1:
                    return False
                deadline = time.monotonic() + 25

                def expired():
                    return stopped() or time.monotonic() >= deadline

                opened = _run_ui("open", target.name, "", expired)
                if opened == "search":
                    with _pasteboard(target.name) as ready:
                        opened = _run_ui("search", target.name, "", expired) if ready else ""
                if opened != "open":
                    return False
                if not text:
                    return True
                # Navigation can take several seconds. Recheck the turn before touching the composer.
                if expired() or self.cursor(chat) != expected or target not in (self.chats() or []):
                    return False
                with _pasteboard(text) as ready:
                    return ready and _run_ui("send", target.name, text, expired) == "send"
        except OSError:
            return False


def _run_ui(action, title, text, stopped):
    if stopped():
        return ""
    with subprocess.Popen(["/usr/bin/osascript", str(_SCRIPT), action, title, text],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as script:
        while not stopped():
            try:
                output, _ = script.communicate(timeout=0.1)
            except subprocess.TimeoutExpired:
                continue
            return output.strip() if script.returncode == 0 else ""
        script.kill()
    return ""


@contextmanager
def _pasteboard(text):
    """Restore the user's clipboard unless it changed again while WhatsApp was using it."""
    from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString

    board = NSPasteboard.generalPasteboard()
    if board is None:
        yield False
        return
    initial = board.changeCount()
    items = []
    for original in board.pasteboardItems() or ():
        item = NSPasteboardItem.alloc().init()
        for kind in original.types():
            data = original.dataForType_(kind)
            if data is not None:
                item.setData_forType_(data, kind)
        items.append(item)
    if board.changeCount() != initial:
        yield False
        return
    board.clearContents()
    ready = board.setString_forType_(text, NSPasteboardTypeString)
    written = board.changeCount()
    try:
        yield ready
    finally:
        if board.changeCount() == written:
            board.clearContents()
            if items:
                board.writeObjects_(items)


def _message(row, chat):
    mid, outgoing, name, text = row
    author = "You" if outgoing else name or ("A group member" if chat.group else chat.name)
    return Message(mid, bool(outgoing), author, text or "")
