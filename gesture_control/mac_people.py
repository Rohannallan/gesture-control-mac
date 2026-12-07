"""Who a name means, for a send (docs/mac_access/PLAN.md, level 3).

Owner, 7 December 2026: he says a name, never a number or a whole address. The name is looked
up here, on the Mac, read-only: his WhatsApp chats (a chat with a person carries that person's
number) and his Contacts. Nothing here is sent anywhere. A name that fits more than one person or
number is a question for him, never a guess. A number or an address that only appears inside a
message she read is never a recipient: only these stores are.
"""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

_WHATSAPP = Path("Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite")
_CONTACTS = Path("Library/Application Support/AddressBook")

_WHATSAPP_SQL = """
SELECT COALESCE(ZPARTNERNAME, ''), ZCONTACTJID FROM ZWACHATSESSION
WHERE ZCONTACTJID LIKE '%@s.whatsapp.net' AND COALESCE(ZPARTNERNAME, '') != ''
  AND COALESCE(ZREMOVED, 0) = 0
"""
_NAMES_SQL = "SELECT Z_PK, ZFIRSTNAME, ZLASTNAME, ZNICKNAME FROM ZABCDRECORD"
_PHONES_SQL = "SELECT ZOWNER, ZFULLNUMBER FROM ZABCDPHONENUMBER WHERE ZFULLNUMBER IS NOT NULL"
_EMAILS_SQL = "SELECT ZOWNER, ZADDRESS FROM ZABCDEMAILADDRESS WHERE ZADDRESS IS NOT NULL"


@dataclass(frozen=True)
class Person:
    """One way to reach one person: the name as saved, and a number (digits) or an address."""

    name: str
    address: str

    def label(self, others):
        """How she says this person when `others` share the name: the number's last four digits."""
        if any(other.name.casefold() == self.name.casefold() and other != self for other in others):
            if "@" in self.address:
                return f"{self.name} at {self.address}"
            return f"{self.name}, number ending {self.address[-4:]}"
        return self.name


def find(name, channel, home=None):
    """Everyone `name` can mean on `channel` ("whatsapp", "email" or "imessage"), best first.

    An exact name wins over a first name or a nickname, so "Priya Sharma" is one person even when
    there are three Priyas. None when no store could be read.
    """
    home = Path(home) if home is not None else Path.home()
    wanted = _norm(name)
    if not wanted:
        return []
    if channel == "whatsapp":
        rows = _whatsapp(home)
        contacts = _contacts(home, phones=True)
        if rows is None and contacts is None:
            return None
        people = [Person(saved, digits) for saved, digits in rows or []]
        people += [Person(saved, digits) for saved, digits in contacts or [] if digits]
    else:
        contacts = _contacts(home, phones=channel == "imessage", emails=True)
        if contacts is None:
            return None
        people = [Person(saved, address) for saved, address in contacts]
    exact = _unique(person for person in people if _norm(person.name) == wanted)
    if exact:
        return exact
    return _unique(person for person in people if _loose(wanted, person.name))


def _loose(wanted, saved):
    """His word is the saved first name, last name, or the start of the name ("priya s")."""
    words = _norm(saved).split()
    if not words:
        return False
    return wanted in words or " ".join(words).startswith(wanted + " ")


def _unique(people):
    seen = {}
    for person in people:
        key = person.address.casefold()
        if key not in seen:
            seen[key] = person
    return list(seen.values())


def _whatsapp(home):
    rows = _query(home / _WHATSAPP, _WHATSAPP_SQL)
    if rows is None:
        return None
    found = []
    for saved, jid in rows:
        digits = jid.split("@", 1)[0]
        if digits.isdigit():
            found.append((saved.strip(), digits))
    return found


def _contacts(home, *, phones=False, emails=False):
    """(name, address) from every Contacts store on the Mac. A phone is kept only when it carries
    its country code (+ or 00), because a local number cannot be turned into a WhatsApp number."""
    stores = [path for path in (home / _CONTACTS).glob("**/AddressBook-v22.abcddb")]
    if not stores:
        return None
    found, read = [], False
    for store in stores:
        names = _query(store, _NAMES_SQL)
        if names is None:
            continue
        read = True
        saved = {}
        for pk, first, last, nick in names:
            full = " ".join(part for part in (first, last) if part).strip()
            for shown in {full, (nick or "").strip()} - {""}:
                saved.setdefault(pk, []).append(shown)
        if phones:
            for owner, number in _query(store, _PHONES_SQL) or []:
                digits = _international(number)
                for shown in saved.get(owner, []):
                    found.append((shown, digits))
        if emails:
            for owner, address in _query(store, _EMAILS_SQL) or []:
                address = address.strip()
                if re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", address, re.IGNORECASE):
                    for shown in saved.get(owner, []):
                        found.append((shown, address))
    return found if read else None


def _international(number):
    text = str(number or "").strip()
    digits = re.sub(r"\D", "", text)
    if text.startswith("+"):
        return digits
    if digits.startswith("00"):
        return digits[2:]
    return ""


def _norm(name):
    return " ".join(re.findall(r"[a-z0-9]+", str(name or "").casefold()))


def _query(path, sql):
    if not path.is_file():
        return None
    uri = "file:" + quote(str(path), safe="/") + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=1)
    except sqlite3.Error:
        return None
    try:
        connection.execute("PRAGMA query_only = ON")
        return connection.execute(sql).fetchall()
    except sqlite3.Error:
        return None
    finally:
        connection.close()
