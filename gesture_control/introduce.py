"""How Ruby introduces herself.

Owner, 7 December 2026: one template, saved in the open vault as Family/introduction.json.
She alters it for whoever he named. The family tree supplies who that person is to him
(mother, father, friend, the WhatsApp group, or someone it does not list). The name he
said starts nothing by itself: she shows the message, and it is sent only after his own
words. She cannot send it on Instagram.
"""

import json
from pathlib import Path

from gesture_control.family import FOLDER, load, _named
from gesture_control.obsidian import open_vault

FILE = "introduction.json"
_GROUP_WHO = {"my friends", "the group", "the friend group", "friend group", "my friend group",
              "our group", "the whatsapp group", "whatsapp group"}
_FAMILY = {"mother", "father", "sister", "brother", "grandmother", "grandfather", "daughter", "son",
           "wife", "husband"}
_CONTACTS = Path(__file__).resolve().parent / "assist_contacts.json"

# The shared opening is his. The later lines change with the relationship, not with one saved name.
DEFAULT = {
    "opening": (
        "{hello} I'm Ruby. I'm Rohan's personal AI assistant and his digital companion. "
        "He asked me to introduce myself to {audience}.\n\n"
        "I'm here to make his life a little easier, help him with his work, explore his ideas with him, "
        "and take care of things so he can focus on what matters.\n\n"
        "Rohan is not just the person I assist. He's also my creator. He's constantly teaching me "
        "new things and helping me become more capable."
    ),
    "relation": {
        "family": "You are his {role}. You have known him far longer than I have, and I will always be respectful with you.",
        "friend": "You are his friend. You have known him longer than I have.",
        "group": "This group is his circle, so you are part of what he is teaching me. You have known him longer than I have.",
        "other": "He wanted you to know who I am.",
    },
    "talk": {
        "family": "When you are with him, you can talk to me naturally. You can ask me a question, or simply say hello. If you reply to this message, it reaches him, and he can ask me to write back.",
        "friend": "As for you, feel free to talk to me naturally. You can ask me questions, have a conversation with me, share your ideas, or simply have a little fun. If you reply to this message, it reaches him, and he can ask me to write back.",
        "group": "When you are with him, talk to me naturally. Ask me something, share an idea, or have a little fun. If you reply here, it reaches him, and he can ask me to write back.",
        "other": "As for you, feel free to talk to me naturally. You can ask me questions, have a conversation with me, share your ideas, or simply have a little fun. If you reply to this message, it reaches him, and he can ask me to write back.",
    },
    "manner": {
        "family": "I'd like to be approachable, patient, and careful with the people he loves.",
        "friend": "I'd like to think I'm approachable, curious, resourceful, and occasionally witty.",
        "group": "I'd like to think I'm approachable, curious, resourceful, and occasionally witty. I'll save the wit for the right moment.",
        "other": "I'd like to think I'm approachable, curious, resourceful, and occasionally witty.",
    },
    "close": {
        "family": "It's lovely to meet you, {name}.",
        "friend": "Anyway, it's lovely to meet you, {name}.",
        "group": "Anyway, it's lovely to meet you.",
        "other": "Anyway, it's lovely to meet you, {name}.",
    },
}


class Intro:
    """Who the introduction is for. `kind` is group, person, me, or many."""

    def __init__(self, kind, lookup="", role="", name="", search=""):
        self.kind = kind
        self.lookup = lookup
        self.role = role
        self.name = name
        self.search = search


def render(name, role, *, root=None, _sheet=None):
    """The introduction for someone whose relationship to Rohan is `role`."""
    sheet = DEFAULT if _sheet is None and root is None else (_sheet or load_template(root))
    tone = _tone(role)
    hello = f"Hi {name}." if name and tone != "group" else "Hi."
    audience = "his friends" if tone == "group" else "you"
    role_word = " ".join(str(role or "").split()) or "friend"
    try:
        opening = sheet["opening"].format(hello=hello, audience=audience)
        relation = sheet["relation"][tone].format(role=role_word, name=name or "")
        close = sheet["close"][tone].format(role=role_word, name=name or "")
        talk, manner = sheet["talk"][tone], sheet["manner"][tone]
    except (KeyError, IndexError, ValueError):
        if sheet is not DEFAULT:
            return render(name, role, _sheet=DEFAULT)
        return ""
    parts = [opening, relation, talk, manner, close]
    return "\n\n".join(part.strip() for part in parts if str(part).strip())


def load_template(root):
    """The vault's copy when it is a template, otherwise the saved default."""
    if root is None:
        return DEFAULT
    try:
        data = json.loads((Path(root) / FOLDER / FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT
    if isinstance(data, dict) and isinstance(data.get("opening"), str) and isinstance(data.get("relation"), dict):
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
