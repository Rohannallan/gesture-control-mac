"""The medical engine for one camera frame: the same code in the live app and the lab runner.

Measurements become observations (observations.py), observations and hand signs drive the
scene (assist.py). The scene decides; this module only feeds it. Nothing here posts input.
"""

from gesture_control.activity import ActivityWatcher
from gesture_control.breathing import BreathingWatcher
from gesture_control.drop import DropWatcher
from gesture_control.face_signs import face_signs
from gesture_control.hand_signs import SignWatcher
from gesture_control.observations import ObservationTracker, measure
from gesture_control.perception import CHIN, FOREHEAD
from gesture_control.posture import SITTING, UP, PostureWatcher
from gesture_control.views import FRONT, shifted


# How long a camera's last reading may still count. Longer than one pose-model interval, so a
# camera that reads slower than the other does not flicker out between its frames.
_READING_AGE_S = 0.5

_FLAGS = ("present", "collapse", "shaking", "arms", "lean", "drop", "recovered")


def combine(readings):
    """One decision from each camera's own reading. None is a camera that is not this person, or
    has gone quiet: it does not vote. A normal reading from one camera never clears what another
    camera's own rule sees, and present is true when any voting camera can still see him."""
    voting = [reading for reading in readings if reading is not None]
    if not voting:
        return {name: False for name in _FLAGS}
    return {name: any(reading[name] for reading in voting) for name in _FLAGS}


def linked_flags(flags, person, owner):
    """`flags` from a second camera, or None unless that camera has confirmed `owner` by name.
    An unnamed face, or a different person, never adds to his check-in."""
    if flags is None or owner is None or person is None or person.state != "named" or person.name != owner:
        return None
    return flags


class MedicalWatch:
    """The signs of the person in view. One owner: the camera loop, or the lab runner."""

    def __init__(self):
        self.observations = ObservationTracker()
        self.signs = SignWatcher()
        self.drop = DropWatcher()
        self.posture = PostureWatcher()  # named, shown; no rule acts on it yet
        self.face = None  # the newest FaceSigns, shown; no rule acts on them yet
        self.breathing = BreathingWatcher()  # unproven: shown in the lab only (BREATHING_PROVEN)
        self.activity = ActivityWatcher()  # unproven: shown in the lab only (ACTIVITY_PROVEN)
        self._flags = None
        self._flags_at = None

    def reset(self):
        self.observations.reset()
        self.signs.reset()
        self.drop.reset()
        self.posture.reset()
        self.face = None
        self.breathing.reset()
        self.activity.reset()

    def frame(self, scene, now, raw, derived, *, armed, view, upright=None, person=None, also=None):
        """Feed one frame to `scene` (a SandboxAssist). Returns what Ruby says.

        `view`: where this camera is (views.py), None when he has not said. The pose rules and the
        hand signs were set from the front, so from any other view they give nothing: their
        measurements are unavailable. `upright`: the person's calibrated upright on this camera,
        or None. `person` is the confirmed name in view, or None. `armed` is false until the lab
        has finished naming a hand. `also`: another camera's flags for the same person (combine).
        """
        flags = combine([self.reading(now, raw, derived, view=view, upright=upright, person=person), also])
        lines = list(scene.step(now, armed=armed, **flags))
        if view != FRONT:
            return lines
        speeds = {hand.track_id: hand.speed for hand in derived.hands}
        points = raw.head.face_landmarks if raw.head is not None and raw.head.valid else None
        face = (points[FOREHEAD].y, points[CHIN].y) if points else None
        hands = [(hand.track_id, hand.image_landmarks, speeds.get(hand.track_id)) for hand in raw.hands]
        for sign in self.signs.update_all(now, hands, face, checking=scene.phase in ("checkin", "urgent")):
            lines.extend(scene.sign(sign, now))
        return lines

    def reading(self, now, raw, derived, *, view, upright=None, person=None):
        """Update this camera's own signs and return its flags. Does not step the scene.

        From a view other than the front, the pose flags are false: those rules were not set for
        it, so it reports nothing rather than a reading. Whether he is in view still counts.
        """
        front = view == FRONT
        derived = shifted(derived, upright) if front else derived
        observations = self.observations
        observations.follow(person)
        observations.update(measure(derived, front=front), now)
        # A chin-down check needs the hands still, or out of view: the note then says which.
        hands = observations.state("hands_still").state
        collapse = observations.observed("chin_down") and hands not in ("clear", "ended")
        face_visible = raw.head is not None and raw.head.valid
        if front:
            dropped = self.drop.update(now, raw, face_visible)
            self.posture.update(now, raw.body is not None, derived.body)
        else:
            self.drop.reset()
            self.posture.reset()
            self.signs.reset()
            dropped = False
        self.face = face_signs(raw.head, raw.camera.width, raw.camera.height)
        self.breathing.update(now, raw)
        self.activity.update(now, raw)
        self._flags = {"present": observations.in_view, "collapse": collapse,
                       "shaking": observations.observed("hands_fast"), "arms": observations.observed("arms_up"),
                       "lean": observations.observed("shoulders_tilted"), "drop": dropped,
                       # back to normal, seen from the front: the face, and sitting or standing
                       "recovered": front and face_visible and self.posture.posture in (SITTING, UP)}
        self._flags_at = now
        return self._flags

    def held(self, now):
        """This camera's last flags, or None once they are older than one reading may be."""
        if self._flags is None or now - self._flags_at > _READING_AGE_S:
            return None
        return self._flags
