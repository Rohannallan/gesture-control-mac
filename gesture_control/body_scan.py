"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 December 2026).

Ruby starts it on request ("do a body scan", "scan Nani's body") and guides the person through
it, with every camera that is on. The Mac's camera faces the person and the Kreo stands to a
side. The cameras split the work by turns, and no camera names anyone from another camera's face:

  1. The person faces the first camera. It confirms their face and measures the front.
  2. They turn to the second camera. It confirms their face and measures the front, while the
     first camera, which keeps the name by following the body, measures the side.
  3. They turn back to the first camera, and the second measures the other side.

With one camera, step 2 turns their side to it. A reading counts only while that camera has
the name: its face check named the person with the body beside the face, and the body has
stayed in view since (continuity.py). Ruby says one thing at a time: step into view, look at
the camera, step back, raise or lower a camera, arms out, hold still. A step that cannot finish
in SCAN_STEP_S is left, and the end says what was measured and what was not.

The sizes are the pose model's 3D estimates, as in body_profile.py: a description of a body,
never a health result. One owner: the camera loop. Saving happens off it.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from gesture_control.body_profile import FIELDS, summarise, values
from gesture_control.config import (SCAN_ARM_DEG, SCAN_READINGS, SCAN_SAY_S, SCAN_STEP_S, SCAN_STILL,
                                    SCAN_TIMEOUT_S, SCAN_VISIBLE)
from gesture_control.continuity import BodyContinuity, belongs

FRONT, SIDE = "front", "side"
_HEAD = ("nose", "left_ear", "right_ear")
_FEET = ("left_ankle", "right_ankle")
_MIDDLE = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")
_ARMS = ("left_wrist", "right_wrist", "left_elbow", "right_elbow")
_EDGE = 0.02  # a point this close to the top or bottom of the picture may be cut off

# How each measurement is said, and whether it is metres or the person's own shoulder-widths.
SAID = {
    "shoulder_width_m": "shoulder width", "hip_width_m": "hip width", "ear_width_m": "head width at the ears",
    "torso_m": "torso", "upper_arm_m": "upper arm", "forearm_m": "forearm", "thigh_m": "thigh", "shin_m": "shin",
    "head_width_widths": "head width", "neck_width_widths": "neck width", "chest_width_widths": "chest width",
    "head_top_widths": "head height above the shoulders",
}


@dataclass
class _Step:
    facing: str  # the camera the person faces
    sides: tuple  # the cameras that see their side meanwhile
    say: str  # what Ruby says as the step starts


@dataclass
class ScanResult:
    """What the scan measured: per camera and view, and all together."""

    name: str
    readings: dict  # (camera, view) -> {field: [values]}
    finished: bool  # all steps done, or stopped early
    missing: list = field(default_factory=list)  # (camera, view) that got no readings

    def summary(self):
        """{field: [middle, low, high, count]} of every reading, from every camera."""
        merged = defaultdict(list)
        for seen in self.readings.values():
            for name, found in seen.items():
                merged[name].extend(found)
        return summarise(merged)

    def per_view(self):
        return {key: summarise(seen) for key, seen in self.readings.items() if seen}


def _points(body):
    if body is None or not body.valid:
        return {}
    return {joint.name: joint.landmark for joint in body.joints
            if joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE}


def framing(body, derived, front):
    """What is wrong with how a camera sees the person, as a short key, or None when all is well.
    `front`: they face this camera, so their arms should be out to the sides."""
    seen = _points(body)
    if not seen or not all(name in seen for name in _MIDDLE[:2]):
        return "absent"
    head = all(name in seen for name in _HEAD[:1]) and seen["nose"].y > _EDGE
    feet = any(name in seen and seen[name].y < 1 - _EDGE for name in _FEET)
    if not head and not feet:
        return "too close"
    if not head:
        return "head cut"
    if not feet:
        return "feet cut"
    if not all(name in seen for name in _MIDDLE):
        return "too close"
    if front:
        if not all(name in seen for name in _ARMS):
            return "arms"
        elbows = (derived.left_elbow_deg, derived.right_elbow_deg) if derived is not None else (None, None)
        span = abs(seen["left_shoulder"].x - seen["right_shoulder"].x)
        middle = (seen["left_shoulder"].x + seen["right_shoulder"].x) / 2
        out = all(abs(seen[w].x - middle) > span for w in ("left_wrist", "right_wrist"))
        if not out or any(angle is None or angle < SCAN_ARM_DEG for angle in elbows):
            return "arms"
    if derived is not None and derived.shoulder_speed is not None and derived.shoulder_speed > SCAN_STILL:
        return "moving"
    return None


def advice(key, camera):
    """What Ruby says for a framing key, naming the camera as said aloud."""
    return {
        "absent": f"Step into view of {camera}, so it can see all of you.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face.",
        "too close": f"Step back from {camera} until it can see you from head to feet.",
        "head cut": f"{camera[0].upper()}{camera[1:]} can't see your head. Raise it a little, or step back.",
        "feet cut": f"{camera[0].upper()}{camera[1:]} can't see your feet. Lower it a little, or tilt it down, "
                    "or step back.",
        "arms": "Hold both arms straight out to the sides.",
        "moving": "Good. Now hold still for a moment.",
    }[key]


class BodyScan:
    """One person's guided scan. `cameras`: the cameras on, the one in front first. `spoken`: how
    each camera is said aloud."""

    def __init__(self, name, cameras, spoken, now):
        self.name = name
        self._spoken = spoken
        self._started = now
        first = cameras[0]
        if len(cameras) > 1:
            second = cameras[1]
            self._steps = [
                _Step(first, (), f"Let's scan your body, {name}. Stand facing {spoken[first]}, far enough back "
                                 "that it sees you from head to feet, with your arms straight out to the sides."),
                _Step(second, (first,), f"Now turn to face {spoken[second]}, arms still out."),
                _Step(first, (second,), f"Now turn back to face {spoken[first]}."),
            ]
        else:
            self._steps = [
                _Step(first, (), f"Let's scan your body, {name}. Stand facing {spoken[first]}, far enough back "
                                 "that it sees you from head to feet, with your arms straight out to the sides."),
                _Step(None, (first,), f"Now turn so your side faces {spoken[first]}, arms down."),
            ]
        self._step = 0
        self._step_started = now
        self._named = {camera: False for camera in cameras}  # the camera has the name, by face and body
        self._chains = {camera: BodyContinuity() for camera in cameras}
        self._last = {camera: None for camera in cameras}  # the newest body reading counted per camera
        self.readings = {}
        self._said = (None, float("-inf"))
        self._pending = [self._steps[0].say]
        self.result = None

    def see(self, camera, now, raw, derived_body, face_name):
        """One fresh reading from `camera`. `face_name`: whom its face check names now, or None."""
        if self.result is not None or camera not in self._named:
            return
        holds = self._chains[camera].update(now, raw)
        if face_name == self.name and belongs(raw):
            self._named[camera] = True
        elif not holds:
            self._named[camera] = False
        step = self._steps[self._step]
        view = FRONT if camera == step.facing else SIDE if camera in step.sides else None
        if view is None:
            return
        problem = "unnamed" if not self._named[camera] else framing(raw.body, derived_body, view == FRONT)
        if view == SIDE and problem in ("arms", "moving"):
            problem = None  # from the side, arms and a little sway do not spoil the lengths
        if problem is None and raw.body.source_timestamp_ns != self._last[camera]:
            self._last[camera] = raw.body.source_timestamp_ns
            found = values(derived_body) if derived_body is not None else {}
            kept = self.readings.setdefault((camera, view), {})
            for name, value in found.items():
                kept.setdefault(name, []).append(value)
        if problem is not None and (view == FRONT or self._done((step.facing,), FRONT)):
            self._advise(advice(problem, self._spoken[camera]), now)

    def _count(self, camera, view):
        seen = self.readings.get((camera, view), {})
        return max((len(found) for found in seen.values()), default=0)

    def _done(self, cameras, view):
        return all(camera is None or self._count(camera, view) >= SCAN_READINGS for camera in cameras)

    def _advise(self, text, now):
        said, when = self._said
        if text != said and now - when >= SCAN_SAY_S or now - when >= 2 * SCAN_SAY_S:
            self._said = (text, now)
            self._pending.append(text)

    def tick(self, now):
        """Move on when a step is done or has run out of time. Returns what Ruby should say."""
        if self.result is None:
            step = self._steps[self._step]
            done = self._done((step.facing,), FRONT) and self._done(step.sides, SIDE)
            if now - self._started >= SCAN_TIMEOUT_S:
                self.stop()
            elif done or now - self._step_started >= SCAN_STEP_S:
                if self._step + 1 < len(self._steps):
                    self._step += 1
                    self._step_started = now
                    self._said = (None, float("-inf"))
                    self._pending.append(("Got it. " if done else "Let's move on. ") + self._steps[self._step].say)
                else:
                    self._finish(True)
        said, self._pending = self._pending, []
        return said

    def stop(self):
        """End early, keeping what was measured."""
        if self.result is None:
            self._finish(False)

    def _finish(self, finished):
        wanted = []
        for step in self._steps:
            if step.facing is not None:
                wanted.append((step.facing, FRONT))
            wanted.extend((camera, SIDE) for camera in step.sides)
        missing = [key for key in dict.fromkeys(wanted) if not self.readings.get(key)]
        self.result = ScanResult(self.name, self.readings, finished, missing)


def closing_words(result, spoken, saved_where):
    """What Ruby says at the end: what was measured, from which cameras, what was not, and where it is."""
    if not result.readings or not any(result.readings.values()):
        return (f"I couldn't measure you this time, {result.name}. Nothing was saved. We can try again: "
                "say do a body scan.")
    summary = result.summary()
    sizes = [f"{SAID[name]} {summary[name][0] * 100:.0f} centimetres" for name in
             ("shoulder_width_m", "torso_m", "upper_arm_m", "forearm_m", "thigh_m", "shin_m") if name in summary]
    views = sorted({f"{spoken[camera]} from the {view}" for camera, view in result.readings
                    if result.readings[(camera, view)]})
    text = f"Done, {result.name}. I measured you with " + " and ".join(views) + ". "
    if sizes:
        text += "Roughly: " + ", ".join(sizes[:4]) + ". "
    if result.missing:
        text += "I didn't get " + " or ".join(f"{spoken[camera]} from the {view}" for camera, view in result.missing) \
            + ". "
    not_seen = [SAID[name] for name in FIELDS if name not in summary]
    if not_seen:
        text += "Not measured: " + ", ".join(not_seen[:3]) + ". "
    return text + saved_where


def note_block(result, spoken, day):
    """The Markdown for the person's note in the Family tree: every size, every camera."""
    summary = result.summary()
    lines = [f"## Body scan, {day}", "",
             "Estimates from the cameras' pose model, kept by Ruby. A description of a body, not a health result.",
             ""]
    views = [f"{spoken[camera]} ({view})" for (camera, view), seen in result.readings.items() if seen]
    lines.append("Cameras: " + ", ".join(views) + ".")
    if result.missing:
        lines.append("Not seen: " + ", ".join(f"{spoken[camera]} ({view})" for camera, view in result.missing) + ".")
    lines += ["", "| Measurement | Middle | Range | Readings |", "| --- | --- | --- | --- |"]
    for name in FIELDS:
        if name not in summary:
            continue
        middle, low, high, count = summary[name]
        if name.endswith("_m"):
            lines.append(f"| {SAID[name]} | {middle * 100:.1f} cm | {low * 100:.1f}–{high * 100:.1f} cm | {count} |")
        else:
            lines.append(f"| {SAID[name]} | {middle:.2f} shoulder-widths | {low:.2f}–{high:.2f} | {count} |")
    return "\n".join(lines) + "\n"
