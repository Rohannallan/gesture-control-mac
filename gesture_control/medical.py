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
from gesture_control.posture import PostureWatcher
from gesture_control.views import FRONT, shifted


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

    def reset(self):
        self.observations.reset()
        self.signs.reset()
        self.drop.reset()
        self.posture.reset()
        self.face = None
        self.breathing.reset()
        self.activity.reset()

    def frame(self, scene, now, raw, derived, *, armed, view, upright=None, person=None):
        """Feed one frame to `scene` (a SandboxAssist). Returns what Ruby says.

        `view`: where this camera is (views.py), None when he has not said. The pose rules and the
        hand signs were set from the front, so from any other view they give nothing: their
        measurements are unavailable. `upright`: the person's calibrated upright on this camera,
        or None. `person` is the confirmed name in view, or None. `armed` is false until the lab
        has finished naming a hand.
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
        lines = list(scene.step(now, armed=armed, present=observations.in_view, collapse=collapse,
                                shaking=observations.observed("hands_fast"), arms=observations.observed("arms_up"),
                                lean=observations.observed("shoulders_tilted"), drop=dropped))
        if not front:
            return lines
        first = raw.hands[0] if raw.hands else None
        speed = next((hand.speed for hand in derived.hands if first is not None and hand.track_id == first.track_id),
                     None)
        points = raw.head.face_landmarks if raw.head is not None and raw.head.valid else None
        face = (points[FOREHEAD].y, points[CHIN].y) if points else None
        for sign in self.signs.update(now, first.image_landmarks if first is not None else None, speed, face,
                                      checking=scene.phase in ("checkin", "urgent")):
            lines.extend(scene.sign(sign, now))
        return lines
