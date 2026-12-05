"""Each enrolled person's health profile (medical H1), entered in a local form, never by OpenAI.

    .venv/bin/python -m gesture_control.health_profile edit Rohan     # enter or change, question by question
    .venv/bin/python -m gesture_control.health_profile show Rohan
    .venv/bin/python -m gesture_control.health_profile delete Rohan

Only for someone whose face Ruby knows (face_id), and only after they agree. A visitor gets
none. The profile stays on this Mac, in the login Keychain (encrypted), and is deleted with the
person's face. Each part is shared in an emergency alert only if the person said yes to it.

What Ruby does with it is decided by fixed rules (risk.py), never by the conversation model:
age and history can only make her more careful, never less. Nothing here is a diagnosis: the
profile is what the person told Ruby, kept as they said it.
"""

import argparse
import json
import shlex
import subprocess
import sys
import threading
from pathlib import Path
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from typing import Optional

from gesture_control.face_id import KeychainFaces, keychain_delete, keychain_read, keychain_write

KEYCHAIN_SERVICE = "GestureLayer Health"
_CHUNK = 2000  # characters per Keychain item: `security -i` keeps no more than about 2.7 KB

# The conditions the fixed rules know, by key. Anything else goes in `other_conditions`, as said.
CONDITIONS = {
    "heart": "Heart disease, or a past heart attack",
    "stroke": "A past stroke or mini-stroke (TIA)",
    "epilepsy": "Epilepsy or past seizures",
    "diabetes_insulin": "Diabetes treated with insulin",
    "diabetes": "Diabetes, not on insulin",
    "breathing": "Asthma, COPD or another lung condition",
    "falls": "A fall in the last year",
    "blood_thinner": "Takes a blood thinner (for example warfarin, apixaban, clopidogrel)",
}
# The parts of the profile, as the alert can share them. Consent is asked per part.
PARTS = {
    "age": "Age",
    "conditions": "Conditions and past events",
    "medicines": "Medicines",
    "allergies": "Allergies",
    "doctor": "Doctor, blood group and hospital",
    "needs": "Needs and notes for whoever helps",
}


@dataclass
class HealthProfile:
    name: str
    consented_on: Optional[str] = None  # the day the person agreed, ISO; no profile is kept without it
    born: Optional[str] = None  # ISO date of birth
    conditions: list = field(default_factory=list)  # keys of CONDITIONS
    other_conditions: str = ""
    medicines: str = ""
    allergies: str = ""
    doctor: str = ""
    doctor_phone: str = ""
    blood_group: str = ""
    hospital: str = ""
    needs: str = ""  # mobility or hearing aids, language
    notes: str = ""  # for responders: "lives alone", where the key is
    share: list = field(default_factory=list)  # keys of PARTS the person agreed to put in alerts

    def age(self, today=None):
        """Whole years, or None without a date of birth."""
        if not self.born:
            return None
        born, today = date.fromisoformat(self.born), today or date.today()
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))

    def lines(self, parts=None, today=None):
        """The profile as short lines, for the alert (`parts`: only those) or for showing."""
        parts = PARTS if parts is None else parts
        age = self.age(today)
        found = []
        if "age" in parts and age is not None:
            found.append(f"Age: {age}")
        conditions = [CONDITIONS[key] for key in self.conditions if key in CONDITIONS]
        if self.other_conditions:
            conditions.append(self.other_conditions)
        if "conditions" in parts and conditions:
            found.append("Conditions: " + "; ".join(conditions))
        for part, label, value in (("medicines", "Medicines", self.medicines), ("allergies", "Allergies", self.allergies)):
            if part in parts and value:
                found.append(f"{label}: {value}")
        if "doctor" in parts:
            doctor = " ".join(value for value in (self.doctor, self.doctor_phone) if value)
            if doctor:
                found.append(f"Doctor: {doctor}")
            if self.blood_group:
                found.append(f"Blood group: {self.blood_group}")
            if self.hospital:
                found.append(f"Preferred hospital: {self.hospital}")
        if "needs" in parts:
            found += [f"{label}: {value}" for label, value in (("Needs", self.needs), ("Notes", self.notes)) if value]
        return found


class OnFile:
    """Whether each person has a health profile, for the profile card, read beside the camera loop.

    `get` answers from what was last read and asks the Keychain again, on its own thread, once the
    answer is older than RECHECK_S, so a profile saved in the form shows within that time."""

    RECHECK_S = 30.0

    def __init__(self, store=None):
        self._store = store or KeychainHealth()
        self._known = {}  # name -> (on file, when read)
        self._asking = set()
        self._lock = threading.Lock()

    def get(self, name, now):
        """True, False, or None before the first answer."""
        with self._lock:
            known = self._known.get(name)
            if (known is None or now - known[1] >= self.RECHECK_S) and name not in self._asking:
                self._asking.add(name)
                threading.Thread(target=self._ask, args=(name, now), daemon=True).start()
            return known[0] if known else None

    def _ask(self, name, now):
        found = self._store.has(name)
        with self._lock:
            self._known[name] = (found, now)
            self._asking.discard(name)


class KeychainHealth:
    """Health profiles in the login Keychain: each person's JSON in items of _CHUNK characters,
    "Name#1", "Name#2"..., with the count in the item named after them."""

    def __init__(self, service=KEYCHAIN_SERVICE):
        self._service = service

    def load(self, name):
        try:
            count = int(keychain_read(self._service, name) or 0)
            text = "".join(keychain_read(self._service, f"{name}#{n}") or "" for n in range(1, count + 1))
            data = json.loads(text) if text else None
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        known = {item.name for item in fields(HealthProfile)}
        return HealthProfile(**{key: value for key, value in data.items() if key in known})

    def has(self, name):
        """Whether a profile is kept for `name`, without reading it."""
        return keychain_read(self._service, name) is not None

    def save(self, profile):
        if not profile.consented_on:
            raise ValueError("no health profile is kept without the person's agreement")
        text = json.dumps(asdict(profile), sort_keys=True)
        chunks = [text[start:start + _CHUNK] for start in range(0, len(text), _CHUNK)]
        old = int(keychain_read(self._service, profile.name) or 0)
        for number, chunk in enumerate(chunks, 1):
            keychain_write(self._service, f"{profile.name}#{number}", chunk)
        keychain_write(self._service, profile.name, str(len(chunks)))
        for number in range(len(chunks) + 1, old + 1):
            keychain_delete(self._service, f"{profile.name}#{number}")

    def forget(self, name):
        count = int(keychain_read(self._service, name) or 0)
        for number in range(1, count + 1):
            keychain_delete(self._service, f"{name}#{number}")
        keychain_delete(self._service, name)


def open_form(name):
    """Open the form for `name` in a new Terminal window, for "Ruby, update my health profile".

    True once Terminal took it. The answers are typed there, on this Mac; Ruby never hears them."""
    root = Path(__file__).resolve().parent.parent
    command = shlex.join(["cd", str(root)]) + " && " + shlex.join(
        [sys.executable, "-m", "gesture_control.health_profile", "edit", name])
    script = f'tell application id "com.apple.Terminal"\n  do script {json.dumps(command)}\n  activate\nend tell\n'
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script], check=True, timeout=20, capture_output=True)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False
    return True


# --- The form -----------------------------------------------------------------------------
def _ask(prompt, current="", ask=input):
    shown = f" [{current}]" if current else ""
    answer = ask(f"{prompt}{shown}: ").strip()
    if answer == "-":
        return ""
    return answer or current


def _yes(prompt, current=None, ask=input):
    default = {True: "Y/n", False: "y/N", None: "y/n"}[current]
    while True:
        answer = ask(f"{prompt} ({default}): ").strip().lower()
        if not answer and current is not None:
            return current
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")


def form(name, existing=None, ask=input, today=None):
    """Ask each question in turn; Enter keeps what is there, "-" clears it. None if they decline."""
    today = today or date.today()
    profile = existing or HealthProfile(name)
    print(f"\nHealth profile for {name}. Press Enter to keep an answer, type - to clear it.\n")
    print("Ruby keeps this on this Mac only, encrypted in the Keychain. She uses it in an emergency: to")
    print("check in and alert sooner when the risk is higher, to pick the right advice, and, for the parts")
    print("you agree to, to tell your emergency contacts. It is not sent anywhere else, except to Ruby's")
    print("conversation model while an emergency is open. Say \"forget my face\" or use delete to remove it.\n")
    if not _yes("Do you agree to Ruby keeping this", True if profile.consented_on else None, ask):
        return None
    profile.consented_on = profile.consented_on or today.isoformat()
    while True:
        born = _ask("Date of birth (YYYY-MM-DD)", profile.born or "", ask)
        try:
            if born and not date(1900, 1, 1) <= date.fromisoformat(born) <= today:
                raise ValueError
            profile.born = born or None
            break
        except ValueError:
            print("Please give a date like 1958-03-21.")
    print("\nConditions: answer each with y or n.")
    profile.conditions = [key for key, words in CONDITIONS.items() if _yes(f"  {words}", key in profile.conditions, ask)]
    profile.other_conditions = _ask("Any other condition or past event", profile.other_conditions, ask)
    profile.medicines = _ask("Medicines, with doses if you know them", profile.medicines, ask)
    profile.allergies = _ask("Allergies", profile.allergies, ask)
    profile.doctor = _ask("Doctor's name", profile.doctor, ask)
    profile.doctor_phone = _ask("Doctor's phone", profile.doctor_phone, ask)
    profile.blood_group = _ask("Blood group", profile.blood_group, ask)
    profile.hospital = _ask("Preferred hospital", profile.hospital, ask)
    profile.needs = _ask("Needs (mobility or hearing aid, language)", profile.needs, ask)
    profile.notes = _ask("Notes for whoever comes to help", profile.notes, ask)
    print("\nWhich parts may Ruby put in an emergency alert to your contacts?")
    profile.share = [part for part, words in PARTS.items() if _yes(f"  {words}", part in profile.share, ask)]
    return profile


def main(argv=None, store=None, faces=None, ask=input):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("edit", "show", "delete"))
    parser.add_argument("name")
    args = parser.parse_args(argv)
    store = store or KeychainHealth()
    enrolled = (faces or KeychainFaces()).load()
    if args.action == "delete":
        store.forget(args.name)
        print(f"Deleted {args.name}'s health profile.")
        return 0
    if args.name not in enrolled:
        print(f"Ruby doesn't know {args.name}'s face. Say \"Ruby, remember my face\" first: profiles are only "
              "for people who have enrolled.")
        return 1
    existing = store.load(args.name)
    if args.action == "show":
        print("\n".join(existing.lines()) if existing else f"{args.name} has no health profile.")
        if existing:
            print("Shared in alerts: " + (", ".join(PARTS[part] for part in existing.share) or "nothing"))
        return 0
    profile = form(args.name, existing, ask)
    if profile is None:
        if existing is not None:  # agreement withdrawn: what was kept goes
            store.forget(args.name)
            print(f"Deleted {args.name}'s health profile.")
        else:
            print("Nothing was kept.")
        return 0
    store.save(profile)
    print(f"\nSaved {args.name}'s health profile on this Mac.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
