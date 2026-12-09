"""A site: its place, its cameras' rooms, who is on duty where, the central monitor, and people's contacts.

One JSON file per site (kept on the site's machines, never in git):
    {"format": "emergency-site/1", "name": "Sunrise Gym", "place": "gym",
     "address": "...", "landmark": "...",
     "cameras": {"kreo": {"room": "main floor"}, "mac": {"room": "front desk"}},
     "responders": [{"name": "Ravi", "role": "trainer", "cameras": ["kreo"] or "all",
                     "on_duty": [["06:00", "14:00"]] or "always",
                     "channels": [{"kind": "call" | "whatsapp" | "sms" | "app", "address": "..."}]}],
     "monitor": {"name": "Central monitor", "channels": [...]},
     "people": {"Asha": {"contacts": [{"name": "Kiran", "channels": [...]}]}}}

A responder covers a camera when it is in their list (or "all") and they are on duty now. The
monitor (the product's central monitoring person, SCOPE §10) watches every incident of the site.
A person's contacts are known only for people enrolled with consent; an unknown person has none.
"""

import json
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path

FORMAT = "emergency-site/1"


@dataclass(frozen=True)
class Reachable:
    name: str
    channels: tuple  # ((kind, address), ...)
    role: str = ""
    cameras: object = "all"
    on_duty: object = "always"

    def covers(self, camera):
        return self.cameras == "all" or camera in self.cameras

    def on_duty_at(self, clock):
        """True when `clock` (a datetime.time) is inside one of their shifts; a shift may pass midnight."""
        if self.on_duty == "always":
            return True
        for start, end in self.on_duty:
            begin, finish = time.fromisoformat(start), time.fromisoformat(end)
            if (begin <= clock < finish) if begin <= finish else (clock >= begin or clock < finish):
                return True
        return False


def _reachable(data, **extra):
    return Reachable(data["name"], tuple((channel["kind"], channel["address"]) for channel in data.get("channels", ())),
                     **extra)


@dataclass
class Site:
    name: str
    place: str
    address: str = ""
    landmark: str = ""
    cameras: dict = field(default_factory=dict)
    responders: list = field(default_factory=list)
    monitor: Reachable = None
    contacts: dict = field(default_factory=dict)  # person name -> [Reachable]

    def room(self, camera):
        return self.cameras.get(camera, {}).get("room") or camera

    def on_duty(self, cameras, clock):
        """The responders on duty now who cover any of `cameras`."""
        return [person for person in self.responders
                if person.on_duty_at(clock) and any(person.covers(camera) for camera in cameras)]

    def contacts_of(self, person):
        return list(self.contacts.get(person, [])) if person is not None else []


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{path} is not a {FORMAT} file")
    responders = [_reachable(item, role=item.get("role", ""), cameras=item.get("cameras", "all"),
                             on_duty=item.get("on_duty", "always")) for item in data.get("responders", ())]
    monitor = _reachable(data["monitor"], role="monitor") if data.get("monitor") else None
    contacts = {name: [_reachable(item, role="contact") for item in entry.get("contacts", ())]
                for name, entry in data.get("people", {}).items()}
    return Site(data["name"], data["place"], data.get("address", ""), data.get("landmark", ""),
                data.get("cameras", {}), responders, monitor, contacts)
