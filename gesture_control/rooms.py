"""Rooms (owner, 6 December 2026; docs/rooms/PLAN.md, R1): the medical layer for each camera's room.

"Put one camera in my grandmother's room, and I can also use my Mac... Ruby can then work for
both of us." A camera given a room name is that room's camera: in combined mode it no longer
watches the owner from a second angle, but whoever is in that room. Each room keeps its own
medical watch, lab scene, medical scene, face check and person, so two rooms can each have an
incident at once and evidence is never merged between them. The room whose camera has gesture
control is the owner's, and keeps the app's own scenes and Ruby's microphone; another room's
words are said on the Mac with the room's name first (R2 gives each room its own speaker).

    .venv/bin/python -m gesture_control.rooms                      which camera is in which room
    .venv/bin/python -m gesture_control.rooms kreo "Grandmother's room"
    .venv/bin/python -m gesture_control.rooms kreo --clear          back to a second angle on you

Names are kept in ~/Library/Application Support/GestureLayer/rooms.json.
"""

import sys
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.cameras import CHOICE_PATH, _load, _save, spoken
from gesture_control.continuity import BodyContinuity
from gesture_control.medical import MedicalWatch
from gesture_control.sender import SimulatedSender
from gesture_control.skeleton import LabNarration

ROOMS_PATH = CHOICE_PATH.parent / "rooms.json"
NAME_MAX = 40


def room_names(path=None):
    """{camera: room name} for the cameras given one."""
    return {camera: name for camera, name in _load(Path(path or ROOMS_PATH)).items()
            if isinstance(name, str) and name.strip()}


def name_room(camera, name, path=None):
    """Give `camera` a room name, or take it away with None."""
    names = room_names(path)
    if name:
        names[camera] = name.strip()[:NAME_MAX]
    else:
        names.pop(camera, None)
    _save(names, Path(path or ROOMS_PATH), "room names")


def _first_up(words):
    return words[0].upper() + words[1:]


class RoomWatch:
    """One room's medical layer, fed by its own camera's readings. One owner: the camera loop.

    `identity` is a face_id.LatestIdentity of its own, or None with face recognition off; it is
    closed with the room."""

    def __init__(self, camera, name, agent, log_dir, contacts_path, places, *, health=None, identity=None):
        self.camera, self.name = camera, name
        self.medical = MedicalWatch()
        self.live = SandboxAssist(agent, log_dir, contacts_path, places, lab=False, health=health)
        self.lab = SandboxAssist(SimulatedSender(), log_dir, contacts_path, places, lab=True, health=health)
        self.live.observations = self.lab.observations = self.medical.observations
        self.narration = LabNarration()
        self.continuity = BodyContinuity()
        self.identity = identity
        self.person = None
        self.seeing = True  # false from when its camera stops until it is back

    def scene(self, lab):
        return self.lab if lab else self.live

    def open_scenes(self):
        return [scene for scene in (self.live, self.lab) if scene.phase != "idle"]

    def frame(self, now, raw, derived, picture, *, lab, view, uprights=None):
        """Feed one of the room's camera readings. Returns what Ruby says for this room.

        `view`: where the room's camera is (views.py), None when not said. `uprights`: the
        enrolled people's calibrations (views.Uprights), or None."""
        self.seeing = True
        scene = self.scene(lab)
        if self.identity is not None:
            holds = self.continuity.update(now, raw)
            self.identity.offer(picture, now, raw.head.valid if raw.head is not None else False, body_holds=holds)
            self.person = self.identity.person()
            if self.person is not None:
                self.live.see(self.person)
                self.lab.see(self.person)
        self.narration.update(now, raw.hands, derived, head_enabled=raw.head is not None, advise=False)
        named = self.person.name if self.person is not None and self.person.state == "named" else None
        upright = uprights.of(named, self.camera) if uprights is not None else None
        return self.medical.frame(scene, now, raw, derived, armed=self.narration.watching, view=view,
                                  upright=upright, person=named)

    def blind(self, now, *, lab):
        """Its camera has stopped. An open check-in keeps counting, the person unavailable, never "fine"."""
        self.seeing = False
        scene = self.scene(lab)
        if scene.phase == "idle":
            return []
        return list(scene.step(now, armed=True, present=False, collapse=False, shaking=False))

    def reset_lab(self):
        self.lab.reset()

    def summary(self, lab):
        """For Ruby's conversation: the room, whether it can see, and its open incident in words."""
        incident = self.scene(lab).summary()
        found = {"room": self.name, "camera": spoken(self.camera), "seeing": self.seeing}
        if incident is not None:
            found["incident"] = incident
        return found

    def status(self, lab):
        """One line for the screen."""
        scene = self.scene(lab)
        if not self.seeing:
            return f"{self.name}: CAN'T SEE ({spoken(self.camera)} stopped)"
        who = (self.person.name if self.person is not None and self.person.state == "named"
               else "someone" if self.person is not None and self.person.state != "no_face" else "nobody named")
        return f"{self.name}: {scene.phase if scene.phase != 'idle' else 'watching'} · {who}"

    def close(self):
        if self.identity is not None:
            self.identity.close()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        names = room_names()
        print("\n".join(f"{spoken(camera)}: {name}" for camera, name in sorted(names.items()))
              or "No camera has a room name: a second camera watches you from another angle.")
        return 0
    camera, rest = argv[0], argv[1:]
    if camera not in ("mac", "kreo") or not rest:
        print('Use: python -m gesture_control.rooms kreo "Grandmother\'s room"   or   kreo --clear')
        return 2
    if rest == ["--clear"]:
        name_room(camera, None)
        print(f"{_first_up(spoken(camera))} has no room name now.")
    else:
        name_room(camera, " ".join(rest))
        print(f"{_first_up(spoken(camera))} watches: {room_names()[camera]}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
