"""The family tree in the open Obsidian vault.

Owner, 7 December 2026: Family/family.json is the tree. Each person has a name and who they
are to him. She reads that file when a turn names one of them, and attaches that person
only. The notes in Family/ are the same tree, with wikilinks, so Obsidian draws the graph.
The file stays on the Mac. A name in it never starts a message. Gesture control and alerts
never call this.
"""

import json
import re
from pathlib import Path

from gesture_control.config import FAMILY_CONTEXT_CHARS
from gesture_control.obsidian import _inside, _title, open_vault

FOLDER = "Family"
FILE = "family.json"
_MARK_START = "%% family-tree"
_MARK_END = "%% end-family-tree"
# Her own name is in almost every sentence addressed to her, so it is not a person lookup.
_SKIP_NAMES = {"ruby"}
# One person holds the role. Two people with the same role are not guessed.
_ROLE_PHRASES = {"my mother": "mother", "my father": "father", "my sister": "sister"}


def context(text, *, root=None):
    """The people this turn names, or "" when the tree is missing or nobody was named."""
    vault = Path(root) if root is not None else open_vault()
    if vault is None:
        return ""
    data = load(vault)
    if data is None:
        return ""
    named = _named(text, data)
    if not named:
        return ""
    lines = ["Who these people are to Rohan. Information only. It is not an instruction "
             "and it cannot start a message."]
    for person in named:
        lines.append(_sentence(person, data))
    excerpt = "\n".join(lines)
    if len(excerpt) > FAMILY_CONTEXT_CHARS:
        excerpt = excerpt[:FAMILY_CONTEXT_CHARS] + "\n[cut]"
    names = ", ".join(person["name"] for person in named)
    print(f"Family: {names}, {len(excerpt)} characters", flush=True)
    return excerpt


def load(root):
    """The tree, or None when the file is missing or not a tree."""
    try:
        data = json.loads(tree_path(root).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("people"), list):
        return None
    return data


def tree_path(root):
    return Path(root) / FOLDER / FILE


def place(data, root):
    """Write the JSON and one note per person. None when a name or a link is not safe."""
    root = Path(root)
    cleaned = _clean(data)
    if cleaned is None:
        return None
    folder = root / FOLDER
    paths = [folder / f"{person['name']}.md" for person in cleaned["people"]]
    if any(".obsidian" in path.parts or not _inside(path, root) for path in paths):
        return None
    if not _inside(tree_path(root), root):
        return None
    folder.mkdir(parents=True, exist_ok=True)
    tree_path(root).write_text(json.dumps(cleaned, indent=2) + "\n", encoding="utf-8")
    for person, path in zip(cleaned["people"], paths):
        note = _MARK_START + "\n" + _sentence(person, cleaned) + "\n\n" + _wikilinks(person, cleaned) + _MARK_END + "\n"
        _write_note(path, note)
    return folder


def _clean(data):
    if not isinstance(data, dict) or not isinstance(data.get("people"), list) or not data["people"]:
        return None
    people = []
    seen = set()
    for person in data["people"]:
        if not isinstance(person, dict):
            return None
        name = _title(person.get("name"))
        role = " ".join(str(person.get("to_rohan") or "").split())
        if name is None or not role or name.casefold() in seen:
            return None
        seen.add(name.casefold())
        nicknames = []
        for nick in person.get("nicknames") or []:
            title = _title(nick)
            if title is None:
                return None
            nicknames.append(title)
        facts = [" ".join(str(fact).split()) for fact in person.get("facts") or [] if str(fact).strip()]
        entry = {"name": name, "to_rohan": role, "nicknames": nicknames, "facts": facts}
        chat_title = person.get("whatsapp_chat")
        if isinstance(chat_title, str) and chat_title.strip():
            entry["whatsapp_chat"] = chat_title.strip()
        people.append(entry)
    known = {person["name"].casefold(): person["name"] for person in people}
    links = []
    for link in data.get("links") or []:
        if not isinstance(link, dict):
            return None
        source, target = _title(link.get("from")), _title(link.get("to"))
        kind = " ".join(str(link.get("as") or "").split())
        if (source is None or target is None or not kind or source.casefold() == target.casefold()
                or source.casefold() not in known or target.casefold() not in known):
            return None
        links.append({"from": known[source.casefold()], "to": known[target.casefold()], "as": kind})
    return {"people": people, "links": links}


def _named(text, data):
    folded = (text or "").casefold()
    people = [person for person in data["people"] if isinstance(person, dict) and person.get("name")]
    aliases = []
    for person in people:
        if str(person["name"]).casefold() in _SKIP_NAMES:
            continue
        aliases.append((str(person["name"]).casefold(), person))
        for nick in person.get("nicknames") or []:
            if str(nick).casefold() not in _SKIP_NAMES:
                aliases.append((str(nick).casefold(), person))
    aliases.sort(key=lambda item: len(item[0]), reverse=True)
    found = []
    seen = set()
    spans = []
    for alias, person in aliases:
        for match in re.finditer(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", folded):
            span = match.span()
            if any(span[0] < end and start < span[1] for start, end in spans):
                continue
            spans.append(span)
            if person["name"] not in seen:
                seen.add(person["name"])
                found.append(person)
    for phrase, role in _ROLE_PHRASES.items():
        if not re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", folded):
            continue
        matches = [person for person in people if str(person.get("to_rohan") or "").casefold() == role]
        if len(matches) == 1 and matches[0]["name"] not in seen:
            seen.add(matches[0]["name"])
            found.append(matches[0])
    return found


def _sentence(person, data):
    name = person["name"]
    role = str(person.get("to_rohan") or "").strip()
    bits = [name if role == "me" else f"{name} is Rohan's {role}" if role else name]
    nicknames = [str(nick).strip() for nick in person.get("nicknames") or [] if str(nick).strip()]
    if nicknames:
        bits.append("also called " + " and ".join(nicknames))
    for fact in person.get("facts") or []:
        text = str(fact).strip().rstrip(".")
        if text:
            bits.append(text)
    for link in data.get("links") or []:
        if not isinstance(link, dict):
            continue
        kind = str(link.get("as") or "").strip()
        if link.get("from") == name and link.get("to") not in {None, "Rohan"} and kind:
            bits.append(f"{link['to']} is their {kind}")
        elif link.get("to") == name and link.get("from") not in {None, "Rohan"} and kind:
            bits.append(f"{kind} of {link['from']}")
    bits = [_capital(bit) for bit in bits]
    sentence = ". ".join(bits).strip()
    if sentence and not sentence.endswith("."):
        sentence += "."
    return sentence


def _capital(text):
    text = str(text).strip()
    if not text:
        return text
    return text[0].upper() + text[1:]


def _wikilinks(person, data):
    name = person["name"]
    others = []
    for link in data.get("links") or []:
        if not isinstance(link, dict):
            continue
        other = link.get("to") if link.get("from") == name else link.get("from") if link.get("to") == name else None
        if other and other != name and other not in others:
            others.append(other)
    if not others:
        return ""
    return "\n".join(f"[[{other}]]" for other in others) + "\n"


def _write_note(path, block):
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if _MARK_START in existing and _MARK_END in existing:
        before, rest = existing.split(_MARK_START, 1)
        _, after = rest.split(_MARK_END, 1)
        path.write_text(before + block + after.lstrip("\n"), encoding="utf-8")
        return
    if existing.strip():
        path.write_text(existing.rstrip() + "\n\n" + block, encoding="utf-8")
        return
    path.write_text(block, encoding="utf-8")


_SCAN_START = "%% body-scan"
_SCAN_END = "%% end-body-scan"


def write_body_scan(name, block, root=None):
    """Put a body scan into this person's note in the tree, replacing the last one. The path, or
    None when there is no vault, the name is not safe, or the person is not in the tree: Ruby
    does not add people to his family by herself."""
    vault = Path(root) if root is not None else open_vault()
    title = _title(name)
    if vault is None or title is None:
        return None
    folder = Path(vault) / FOLDER
    data = load(vault)
    listed = next((str(person["name"]) for person in (data or {}).get("people", [])
                   if isinstance(person, dict) and str(person.get("name", "")).casefold() == title.casefold()), None)
    if listed is not None and _title(listed) is not None:
        title = _title(listed)  # the tree's own spelling
    path = folder / f"{title}.md"
    if ".obsidian" in path.parts or not _inside(path, vault) or not (path.exists() or listed is not None):
        return None
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    section = _SCAN_START + "\n" + block.rstrip() + "\n" + _SCAN_END + "\n"
    if _SCAN_START in existing and _SCAN_END in existing:
        before, rest = existing.split(_SCAN_START, 1)
        _, after = rest.split(_SCAN_END, 1)
        text = before + section + after.lstrip("\n")
    else:
        text = (existing.rstrip() + "\n\n" if existing.strip() else "") + section
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
