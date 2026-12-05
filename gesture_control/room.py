"""What the cameras have seen around the person, and when (owner, 6 December 2026).

Each camera's object readings and held-thing close-ups are remembered by kind: where it was last
seen (which camera), when, how sure, and whether it was in a hand. Kept for ROOM_MEMORY_S, in
memory only, never saved. People are not kept here: the object detector counts them and names
nobody. Ruby's conversation model is told these words, never a picture (owner, 6 December 2026),
so she can answer "is there a cup on my desk?" or "where did I leave my phone?".
"""

from dataclasses import dataclass

from gesture_control.config import HELD_SURE_SCORE, OBJECT_SURE_SCORE, ROOM_MEMORY_S
from gesture_control.held import SAID
from gesture_control.surroundings import SAID as OBJECT_SAID


@dataclass(frozen=True)
class Seen:
    name: str  # as Ruby says it
    camera: str
    when: float
    sure: bool
    in_hand: bool


class Room:
    """One owner: the processing loop."""

    def __init__(self):
        self._seen = {}  # name as said -> Seen
        self._last = {}  # (camera, kind) -> the last observation taken in, so each is taken once

    def take_objects(self, camera, observation, hands, now):
        """A camera's object detector reading, with that camera's hands for "in a hand"."""
        if observation is None or self._last.get((camera, "objects")) is observation:
            return
        self._last[(camera, "objects")] = observation
        points = [point for hand in hands for point in hand.image_landmarks]
        for sighting in observation.objects:
            if sighting.name == "person":
                continue
            held = any(sighting.x <= point.x <= sighting.x + sighting.width
                       and sighting.y <= point.y <= sighting.y + sighting.height for point in points)
            self._note(OBJECT_SAID.get(sighting.name, sighting.name), camera, now, sighting.score >= OBJECT_SURE_SCORE,
                       held)

    def take_held(self, observation, now):
        """A camera's held-thing close-ups: only sure ones are remembered."""
        if observation is None or self._last.get((observation.camera, "held")) is observation:
            return
        self._last[(observation.camera, "held")] = observation
        for thing in observation.things:
            if thing.score >= HELD_SURE_SCORE:
                self._note(SAID.get(thing.name, thing.name), observation.camera, now, True, True)

    def _note(self, name, camera, now, sure, in_hand):
        before = self._seen.get(name)
        if before is not None and before.when == now and (before.sure or not sure):
            return  # another camera saw it at the same moment, as sure or surer
        self._seen[name] = Seen(name, camera, now, sure, in_hand)

    def seen(self, now):
        """What was seen in the last ROOM_MEMORY_S, newest first."""
        self._seen = {name: seen for name, seen in self._seen.items() if now - seen.when <= ROOM_MEMORY_S}
        return sorted(self._seen.values(), key=lambda seen: -seen.when)

    def words(self, now, spoken):
        """Lines for Ruby's conversation model: "phone: in a hand, through the Kreo webcam, just now".

        `spoken`: camera choice -> its name in words."""
        return [f"{seen.name}{'' if seen.sure else ' (not sure)'}: {'in a hand, ' if seen.in_hand else ''}"
                f"through {spoken(seen.camera)}, {_ago(now - seen.when)}" for seen in self.seen(now)]


def _ago(seconds):
    if seconds < 10:
        return "just now"
    if seconds < 90:
        return f"{seconds:.0f} seconds ago"
    return f"{seconds / 60:.0f} minutes ago"
