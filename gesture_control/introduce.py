"""How Ruby introduces herself, and how she signs.

Owner, 7 December 2026: one template, saved in the open vault as Family/introduction.json.
She alters it for whoever he named. The family tree supplies who that person is to him
(mother, father, friend, the WhatsApp group, or someone it does not list). The name he
said starts nothing by itself: she shows the message, and it is sent only after his own
words. She cannot send it on Instagram.

Owner, 8 December 2026: she introduces herself the way a chief of staff would, as the one who
takes care of things when he is busy or away, and every message she sends is signed, so no one
mistakes her words for his.
"""

import json
from pathlib import Path

from gesture_control.family import FOLDER, load, _named
from gesture_control.obsidian import open_vault

FILE = "introduction.json"
SIGNATURE = "Ruby\nPersonal Assistant to Rohan"
_GROUP_WHO = {"my friends", "the group", "the friend group", "friend group", "my friend group",
              "our group", "the whatsapp group", "whatsapp group"}
_FAMILY = {"mother", "father", "sister", "brother", "grandmother", "grandfather", "daughter", "son",
           "wife", "husband"}
_CONTACTS = Path(__file__).resolve().parent / "assist_contacts.json"
_PARTS = ("greeting", "opening", "work", "creator", "signing", "close")

# The lines change with the relationship, not with one saved name. The creator line is his own.
DEFAULT = {
    "greeting": {
        "family": "Dear {name},",
        "friend": "Hi {name},",
        "group": "Hello everyone,",
        "other": "Hello {name},",
    },
    "opening": {
        "family": "I'm Ruby, Rohan's personal AI assistant. You're one of the most important people in his "
                  "life, so I wanted to introduce myself to you myself.",
        "friend": "I'm Ruby, Rohan's personal AI assistant. He asked me to introduce myself, since you're "
                  "someone he wants me to know.",
        "group": "I'm Ruby, Rohan's personal AI assistant. Rohan asked me to introduce myself here.",
        "other": "I'm Ruby, Rohan's personal AI assistant. He asked me to introduce myself to you.",
    },
    "work": {
        "family": "I work alongside Rohan every day. I keep his work and his days running, look after his "
                  "messages and plans, and make sure nothing important slips past him. When he's busy or "
                  "away, I'm here to take care of things in his place.",
        "friend": "I look after his plans, his messages and the many small things in his day. When Rohan's "
                  "busy, I'm the one keeping things moving for him.",
        "group": "I work with him every day on his plans, his messages and his commitments. When he's busy "
                 "or away, I'll be keeping things moving for him.",
        "other": "I look after his plans, his messages and the many small things in his day. When Rohan's "
                 "busy, I'm the one keeping things moving for him.",
    },
    "creator": "Rohan isn't only the person I assist. He's also my creator, and he keeps teaching me to be "
               "more capable.",
    "signing": {
        "family": "From now on you may hear from me on his behalf. I'll always sign my messages as Ruby, so "
                  "you'll know it's me and not Rohan. If you reply, it reaches him, and he can ask me to "
                  "write back.",
        "friend": "If you hear from me, it's on his behalf, and I'll always sign as Ruby so you know it's me. "
                  "If you reply, it reaches him, and he can ask me to write back.",
        "group": "From time to time I may post here on his behalf. Every message from me will be signed Ruby, "
                 "so it's always clear when it's me and not Rohan. If you reply here, it reaches him, and he "
                 "can ask me to write back.",
        "other": "If you hear from me, it's on his behalf, and I'll always sign as Ruby so you know it's me. "
                 "If you reply, it reaches him, and he can ask me to write back.",
    },
    "close": {
        "family": "It's a real pleasure to meet you, {name}. I'll take good care of him.\n\nWarm regards,",
        "friend": "Good to meet you.",
        "group": "Looking forward to being part of the group.",
        "other": "Good to meet you.",
    },
}


def signed(body):
    """`body` with her signature under it, once. A line ending in a comma ("Warm regards,") takes
    the signature on the next line; anything else leaves a blank line before it."""
    text = str(body or "").rstrip()
    if not text or text.endswith(SIGNATURE):
        return text
    return text + ("\n" if text.endswith(",") else "\n\n") + SIGNATURE


class Intro:
    """Who the introduction is for. `kind` is group, person, me, or many."""

    def __init__(self, kind, lookup="", role="", name="", search=""):
        self.kind = kind
        self.lookup = lookup
        self.role = role
        self.name = name
        self.search = search


def render(name, role, *, root=None, _sheet=None):
    """The signed introduction for someone whose relationship to Rohan is `role`."""
    sheet = DEFAULT if _sheet is None and root is None else (_sheet or load_template(root))
    tone = _tone(role)
    values = {"name": name or ("everyone" if tone == "group" else "there"),
              "role": " ".join(str(role or "").split()) or "friend"}
    try:
        parts = [sheet[part] if isinstance(sheet[part], str) else sheet[part][tone] for part in _PARTS]
        parts = [str(part).format(**values) for part in parts]
    except (KeyError, IndexError, ValueError, TypeError):
        if sheet is not DEFAULT:
            return render(name, role, _sheet=DEFAULT)
        return ""
    return signed("\n\n".join(part.strip() for part in parts if part.strip()))


def load_template(root):
    """The vault's copy when it is a template, otherwise the saved default."""
    if root is None:
        return DEFAULT
    try:
        data = json.loads((Path(root) / FOLDER / FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT
    if isinstance(data, dict) and all(part in data for part in _PARTS):
        return data
    return DEFAULT


def save(root):
    """Write the default template into the vault. A later edit of that file is what she reads."""
    folder = Path(root) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / FILE
    path.write_text(json.dumps(DEFAULT, indent=2) + "\n", encoding="utf-8")
    return path


def resolve(who, *, root=None, groups=None):
    """The person or group `who` means, or an Intro that asks him to say one name."""
    data = _tree(root)
    if who in _GROUP_WHO and data is None:
        return Intro("missing")
    group = _as_group(who, data)
    if group == "missing":
        return Intro("missing")
    if group == "many":
        return Intro("many")
    if group is not None:
        name, search = _route(group, _groups(groups))
        return Intro("group", name=name, search=search, role="WhatsApp group")
    if data is None:
        return Intro("person", lookup=who, role="")
    named = [person for person in _named(who, data)
             if str(person.get("to_rohan") or "").casefold() != "whatsapp group"]
    if len(named) > 1:
        return Intro("many")
    if len(named) == 1:
        person = named[0]
        role = str(person.get("to_rohan") or "")
        if role.casefold() == "me":
            return Intro("self", lookup="you")
        if role.casefold() == "personal assistant":
            return Intro("self", lookup="me")
        return Intro("person", lookup=person["name"], role=role)
    return Intro("person", lookup=who, role="")


def _tree(root):
    vault = Path(root) if root is not None else open_vault()
    if vault is None:
        return None
    return load(vault)


def _as_group(who, data):
    if data is None:
        return None
    groups = [person for person in data.get("people") or []
              if isinstance(person, dict) and str(person.get("to_rohan") or "").casefold() == "whatsapp group"]
    if who in _GROUP_WHO:
        if len(groups) == 1:
            return groups[0]
        return "many" if groups else "missing"
    named = [person for person in _named(who, data)
             if str(person.get("to_rohan") or "").casefold() == "whatsapp group"]
    if len(named) == 1:
        return named[0]
    return None


def _route(group, groups):
    name = str(group.get("name") or "")
    aliases = {name.casefold(), *(str(nick).casefold() for nick in group.get("nicknames") or [])}
    for saved in groups:
        label = str(saved.get("name") or "")
        search = str(saved.get("search") or label)
        if label.casefold() in aliases or search.casefold() in aliases:
            return label, search or label
    return name, name


def _groups(groups):
    if groups is not None:
        return groups
    try:
        data = json.loads(_CONTACTS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    found = []
    for row in data.get("groups") or []:
        if isinstance(row, dict) and str(row.get("name") or "").strip():
            found.append({"name": str(row["name"]).strip(), "search": str(row.get("search") or row["name"]).strip()})
    return found


def _tone(role):
    key = " ".join(str(role or "").split()).casefold()
    if key == "whatsapp group":
        return "group"
    if key == "friend":
        return "friend"
    if key in _FAMILY:
        return "family"
    return "other"
