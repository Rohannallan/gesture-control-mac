"""Incidents: one per person and event, many open at once, each with its own check-in (plan P4).

Signs come in from every camera: "down" (down.py) and "help", an explicit request for help. Each
sign is about one tracked person on one camera, or, for a call heard by a microphone, about that
microphone's room (`heard`, with track 0). The engine turns them into incidents:

- One incident per person and event. A sign already part of an incident only refreshes it.
- One event seen by two cameras is one incident. A named person (identity confirmed on that
  camera) joins their own incident and never anyone else's. An unnamed sign joins an incident on
  another camera only when it is the one such sign on its camera and that incident is the one
  candidate: the same kind, started within INCIDENT_SAME_START_S, by a person who looks alike
  (reid.py, INCIDENT_SAME_LOOK or more). Otherwise it is an incident of its own. Two incidents for
  one person are a duplicate a responder can close; one incident for two people hides one, so a
  doubt always splits.
- Down opens a check-in: ask, ask again, say the alert is coming, then alert, on the person's own
  timings (risk.py: sooner for a named person whose shared profile matches; the usual waits for
  anyone else). An explicit request for help alerts at once and needs no pose.
- "I'm okay" ends a check-in. Getting up (every camera's sign ended) ends a check-in too, but not
  an incident that has alerted: that one stays open until a responder closes it, with "up again"
  noted. Out of view is not an answer and changes nothing.
- Order when several are open (`open_incidents`): no answer, then down, then help asked, then
  other; within one rank, the oldest first.

The engine decides; it sends nothing. Its actions ("ask", "ask again", "alert coming", "alert",
"up again", "okay after alert", "closed") are for the alert manager (P5), which says the words and
reaches people, and never claims a message was delivered unless it was. An incident is an
observation of what was seen and said, not a diagnosis (scope §26). No global "current
emergency": every incident is its own.

    .venv/bin/python -m emergency.incidents datasets/2026-12-09-living-down-01
"""

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from emergency.risk import timings
from gesture_control.config import INCIDENT_SAME_LOOK, INCIDENT_SAME_START_S

DOWN, HELP = "down", "help"
_NOTICED = {DOWN: "fall", HELP: None}  # what risk.py calls the event, for the sooner waits
_RANK = {"no answer": 0, DOWN: 1, HELP: 2}


@dataclass
class Evidence:
    camera: str
    track: int
    start: float
    seen_at: float
    look: object = None
    active: bool = True


@dataclass
class Incident:
    number: int
    kind: str
    opened: float
    timings: tuple
    person: str = None
    evidence: list = field(default_factory=list)
    phase: str = "checking"  # checking, alerted, closed
    stage: int = 0  # 0 asked, 1 asked again, 2 said the alert is coming
    asked_at: float = None
    alerted_because: str = None  # "no answer" or "asked"
    closed: tuple = None  # (time, how)
    history: list = field(default_factory=list)

    @property
    def rank(self):
        unanswered = self.alerted_because == "no answer" or (self.phase == "checking" and self.stage >= 1)
        return _RANK["no answer"] if unanswered else _RANK.get(self.kind, 3)

    def start(self):
        return min(item.start for item in self.evidence)

    def on(self, camera, track):
        return any(item.camera == camera and item.track == track for item in self.evidence)


def _alike(a, b):
    if a is None or b is None:
        return None
    return float((a * b).sum())


class Incidents:
    """Every open incident of a site. One owner: the site's engine loop. `profiles` maps a
    confirmed name to their HealthProfile; nobody else's waits are changed."""

    def __init__(self, profiles=None):
        self.profiles = profiles or {}
        self.incidents = []
        self._next = 1

    def _act(self, incident, now, what):
        incident.history.append((now, what))
        return [(incident.number, what)]

    def open_incidents(self):
        """Open incidents, most urgent first."""
        live = [incident for incident in self.incidents if incident.phase != "closed"]
        return sorted(live, key=lambda incident: (incident.rank, incident.opened))

    def _owner(self, camera, track, kind):
        for incident in self.incidents:
            if incident.phase != "closed" and incident.kind == kind and incident.on(camera, track):
                return incident
        return None

    def _joins(self, now, camera, kind, start, person, look):
        live = [incident for incident in self.incidents if incident.phase != "closed" and incident.kind == kind]
        if person is not None:
            named = [incident for incident in live if incident.person == person]
            if named:
                return named[0]
        near = [incident for incident in live if abs(incident.start() - start) <= INCIDENT_SAME_START_S]
        here = [incident for incident in near if any(item.camera == camera for item in incident.evidence)]
        if here:
            return None  # another sign of this kind on this camera at this time: which is which is a doubt
        candidates = []
        for incident in near:
            if person is not None and incident.person is not None:
                continue  # two names: two people
            similar = max((_alike(item.look, look) or -1.0 for item in incident.evidence), default=-1.0)
            if similar >= INCIDENT_SAME_LOOK:
                candidates.append(incident)
        return candidates[0] if len(candidates) == 1 else None

    def sign(self, now, camera, track, kind, *, start=None, person=None, look=None):
        """A sign seen: `kind` on `camera`'s `track`, begun at `start`. `person` is a confirmed name
        or None. Returns the actions it causes."""
        start = now if start is None else start
        incident = self._owner(camera, track, kind)
        if incident is not None:
            for item in incident.evidence:
                if item.camera == camera and item.track == track:
                    item.seen_at, item.active = now, True
            if person is not None and incident.person is None:
                incident.person = person
            return []
        incident = self._joins(now, camera, kind, start, person, look)
        if incident is not None:
            incident.evidence.append(Evidence(camera, track, start, now, look))
            if person is not None and incident.person is None:
                incident.person = person
            return []
        profile = self.profiles.get(person) if person is not None else None
        noticed = _NOTICED.get(kind)
        incident = Incident(self._next, kind, now, timings(profile, noticed) if noticed else timings(None, "fall"),
                            person, [Evidence(camera, track, start, now, look)])
        self._next += 1
        self.incidents.append(incident)
        if kind == HELP:
            return self._alert(incident, now, "asked")
        incident.asked_at = now
        return self._act(incident, now, "ask")

    def ended(self, now, camera, track, kind):
        """The sign ended on that camera's track (the person got up)."""
        incident = self._owner(camera, track, kind)
        if incident is None:
            return []
        for item in incident.evidence:
            if item.camera == camera and item.track == track:
                item.active = False
        if any(item.active for item in incident.evidence):
            return []
        if incident.phase == "checking":
            return self._close(incident, now, "up again")
        return self._act(incident, now, "up again")

    def answer(self, now, number, kind):
        """`okay` or `help` from the person of incident `number`."""
        incident = self._find(number)
        if incident is None or incident.phase == "closed":
            return []
        if kind == "help":
            return [] if incident.phase == "alerted" else self._alert(incident, now, "asked")
        if kind == "okay":
            if incident.phase == "alerted":
                return self._act(incident, now, "okay after alert") + self._close(incident, now, "okay")
            return self._close(incident, now, "okay")
        return []

    def heard(self, now, microphone, cameras, kind, *, people_in_view):
        """A microphone that covers `cameras` heard `kind` ("help" or "okay", help_words.py). One
        microphone cannot tell who spoke, so:
        - help is from anyone: the answer of the one check-in running on those cameras, if there is
          exactly one; otherwise a new call for help from that microphone's room.
        - okay ends a check-in only when it is the one running there and that person is the only
          one in view (`people_in_view`): a bystander's "I'm fine" must not end someone else's."""
        checking = [incident for incident in self.incidents if incident.phase == "checking"
                    and any(item.camera in cameras for item in incident.evidence)]
        if kind == "help":
            if len(checking) == 1:
                return self.answer(now, checking[0].number, "help")
            return self.sign(now, microphone, 0, HELP)
        if kind == "okay" and len(checking) == 1 and people_in_view == 1:
            return self.answer(now, checking[0].number, "okay")
        return []

    def close(self, now, number, by):
        """A responder closes an incident."""
        incident = self._find(number)
        if incident is None or incident.phase == "closed":
            return []
        return self._close(incident, now, f"closed by {by}")

    def tick(self, now):
        """The check-ins' timers: ask again, say the alert is coming, alert."""
        actions = []
        for incident in self.incidents:
            if incident.phase != "checking":
                continue
            reask, announce, send = incident.timings
            waited = now - incident.asked_at
            if incident.stage == 0 and waited >= reask - 1e-6:
                incident.stage = 1
                actions += self._act(incident, now, "ask again")
            if incident.stage == 1 and waited >= announce - 1e-6:
                incident.stage = 2
                actions += self._act(incident, now, "alert coming")
            if incident.stage == 2 and waited >= send - 1e-6:
                actions += self._alert(incident, now, "no answer")
        return actions

    def _find(self, number):
        return next((incident for incident in self.incidents if incident.number == number), None)

    def _alert(self, incident, now, because):
        incident.phase, incident.alerted_because = "alerted", because
        return self._act(incident, now, "alert")

    def _close(self, incident, now, how):
        incident.phase, incident.closed = "closed", (now, how)
        return self._act(incident, now, "closed")


def replay_take(folder, step=0.5):
    """Run a take's down episodes, from every camera, through the engine on the take's own clock,
    with nobody answering. Returns (engine, take start)."""
    from emergency.down import take_start
    from emergency.reid import Looks
    from emergency.track_take import read_tracks
    import cv2

    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    looks, events = None, []
    for camera in manifest["cameras"]:
        label = camera["label"]
        path = folder / f"down-{label}.json"
        if not path.exists():
            continue
        episodes = json.loads(path.read_text(encoding="utf-8"))["episodes"]
        if not episodes:
            continue
        looks = looks or Looks()
        _, frames = read_tracks(folder / f"tracks-{label}.jsonl")
        video = cv2.VideoCapture(str(folder / camera["video"]))
        for episode in episodes:
            look = None
            for frame in frames:
                person = next((p for p in frame["people"] if p["track"] == episode["track"]), None)
                if person is not None and frame["timestamp_ns"] / 1e9 >= episode["opened"]:
                    video.set(cv2.CAP_PROP_POS_FRAMES, frame["frame"])
                    ok, picture = video.read()
                    look = looks(picture, person["box"]) if ok else None
                    break
            events.append((episode["opened"], "sign", label, episode, look))
            if episode["end"] is not None:
                events.append((episode["end"], "ended", label, episode, None))
        video.release()
    engine, start = Incidents(), take_start(folder)
    if not events:
        return engine, start
    events.sort(key=lambda event: event[0])
    now, last = events[0][0], events[-1][0] + 60
    while now <= last:
        while events and events[0][0] <= now:
            _, what, label, episode, look = events.pop(0)
            if what == "sign":
                engine.sign(now, label, episode["track"], DOWN, start=episode["start"], look=look)
            else:
                engine.ended(now, label, episode["track"], DOWN)
        engine.tick(now)
        now += step
    return engine, start


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    args = parser.parse_args(argv)
    engine, start = replay_take(args.take)
    print(f"{len(engine.incidents)} incidents (nobody answering, as in a recording)")
    for incident in engine.incidents:
        seen = ", ".join(f"{item.camera} track {item.track}" for item in incident.evidence)
        steps = "; ".join(f"{when - start:.1f} s {what}" for when, what in incident.history)
        print(f"  {incident.number}: {incident.kind}, seen by {seen}: {steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
