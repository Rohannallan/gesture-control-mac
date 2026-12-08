"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 and 8 December 2026).

Ruby starts it on request ("do a body scan", "scan Nani's body") and guides the person through
it one part at a time, from the head down: head, neck and shoulders, arms, torso and hips, legs.
She does not move on from a part until the camera they face has steady readings for every
measurement of it, and then says what she got ("I've got your head: ...") and what comes next.
There is no time limit (owner, 8 December 2026): moving a camera may take several tries. Only
"stop the scan" ends it early, keeping what was measured.

The Mac's camera faces the person and the Kreo stands to a side. The cameras take turns, and no
camera names anyone from another camera's face: first the person faces the first camera and it
goes through every part, then they turn to the second and it goes through them again. Meanwhile
the camera at their side adds the lengths of the same part, which a side view does not spoil, but
only once it has the name itself, and it never holds the scan up. A reading counts only while that
camera has the name: its face check named the person with the body beside the face, and the body
has stayed in view since (continuity.py). Ruby says one thing at a time: look at the camera, step
back, raise or lower a camera, arms out, hold still.

The sizes are the pose model's 3D estimates, as in body_profile.py: a description of a body,
never a health result. One owner: the camera loop. Saving happens off it.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from gesture_control.body_profile import FIELDS, summarise, values
from gesture_control.config import SCAN_ARM_DEG, SCAN_READINGS, SCAN_SAY_S, SCAN_SPREAD, SCAN_STILL, SCAN_VISIBLE
from gesture_control.continuity import BodyContinuity, belongs

FRONT, SIDE = "front", "side"
_SHOULDERS = ("left_shoulder", "right_shoulder")
_HIPS = ("left_hip", "right_hip")
_KNEES = ("left_knee", "right_knee")
_FEET = ("left_ankle", "right_ankle")
_ARMS = ("left_wrist", "right_wrist", "left_elbow", "right_elbow")
_EDGE = 0.02  # a point this close to the top of the picture may be cut off
# Lengths a side view measures as well as a front one. Widths need the person facing the camera.
_SIDE_FIELDS = {"torso_m", "upper_arm_m", "forearm_m", "thigh_m", "shin_m"}

# How each measurement is said, and whether it is metres or the person's own shoulder-widths.
SAID = {
    "shoulder_width_m": "shoulder width", "hip_width_m": "hip width", "ear_width_m": "head width at the ears",
    "torso_m": "torso", "upper_arm_m": "upper arm", "forearm_m": "forearm", "thigh_m": "thigh", "shin_m": "shin",
    "head_width_widths": "head width", "neck_width_widths": "neck width", "chest_width_widths": "chest width",
    "head_top_widths": "head height above the shoulders",
}


@dataclass(frozen=True)
class Part:
    key: str
    said: str  # "your head"
    fields: tuple  # the measurements it needs, all steady, before the scan moves on
    points: tuple  # the joints it needs in view, besides both shoulders
    say: str  # what Ruby says as it starts; {camera} is the camera faced
    arms_out: bool = False


PARTS = (
    Part("head", "your head", ("ear_width_m", "head_width_widths", "head_top_widths"), ("nose", "left_ear", "right_ear"),
         "Stand facing {camera}, so it sees your whole head and your shoulders. Look straight at it, arms down, "
         "and hold still."),
    Part("shoulders", "your neck and shoulders", ("neck_width_widths", "shoulder_width_m", "chest_width_widths"),
         ("left_ear", "right_ear"),
         "Keep facing {camera}, with your arms hanging a little away from your sides, so it sees your neck, shoulders "
         "and chest."),
    Part("arms", "your arms", ("upper_arm_m", "forearm_m"), _ARMS,
         "Hold both arms straight out to the sides. {camera} needs to see both hands, so step back if it can't.", True),
    Part("torso", "your torso and hips", ("torso_m", "hip_width_m"), _HIPS,
         "Arms down again, a little away from your sides. {camera} needs to see you down to your hips."),
    Part("legs", "your legs", ("thigh_m", "shin_m"), _HIPS + _KNEES + _FEET,
         "Stand with your feet a little apart. {camera} needs to see you down to your feet."),
)


def _capital(text):
    return text[:1].upper() + text[1:]


def _instruction(part, camera):
    return part.say.format(camera=camera).replace(f". {camera}", f". {_capital(camera)}")


@dataclass
class ScanResult:
    """What the scan measured: per camera and view, and all together."""

    name: str
    readings: dict  # (camera, view) -> {field: [values]}
    finished: bool  # every part done on every camera, or stopped early
    missing: list = field(default_factory=list)  # (camera, part key) not done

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


def framing(body, derived, part):
    """What is wrong with how the camera faced sees `part`, as a short key, or None when all is well."""
    seen = _points(body)
    if not seen or not all(name in seen for name in _SHOULDERS):
        return "absent"
    missing = {name for name in part.points if name not in seen}
    if "nose" in part.points and "nose" in seen and seen["nose"].y <= _EDGE:
        missing.add("nose")
    for joints, key in ((("nose", "left_ear", "right_ear"), "head cut"), (_HIPS, "hips cut"), (_KNEES, "knees cut"),
                        (_FEET, "feet cut"), (_ARMS, "arms")):
        if missing & set(joints):
            return key
    if part.arms_out:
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
    named = _capital(camera)
    return {
        "absent": f"Step into view of {camera}, so it can see your shoulders.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face. If it's tilted away from your face, "
                   "tilt it back until it sees you, then move it again, keeping your shoulders in view.",
        "head cut": f"{named} can't see your whole head. Raise it a little, or step back.",
        "hips cut": f"{named} can't see your hips. Lower it a little, or tilt it down, or step back.",
        "knees cut": f"{named} can't see your knees. Lower it a little, or tilt it down, or step back.",
        "feet cut": f"{named} can't see your feet. Lower it a little, or tilt it down, or step back.",
        "arms": "Hold both arms straight out to the sides, with both hands in view.",
        "moving": "Good. Now hold still for a moment.",
        "square": f"Face {camera} straight on, and hold still.",
        "unsettled": "Hold still a little longer. The readings are still changing.",
    }[key]


def _steady(found):
    """Whether the newest SCAN_READINGS values agree, within SCAN_SPREAD of their middle."""
    if len(found) < SCAN_READINGS:
        return False
    newest = sorted(found[-SCAN_READINGS:])
    middle = statistics.median(newest)
    low, high = newest[int(0.1 * (len(newest) - 1))], newest[int(0.9 * (len(newest) - 1))]
    return high - low <= SCAN_SPREAD * abs(middle)


def _value(name, value):
    if name.endswith("_m"):
        return f"{SAID[name]} {value * 100:.0f} centimetres"
    return f"{SAID[name]} {value:.2f} of your shoulder width"


class BodyScan:
    """One person's guided scan. `cameras`: the cameras on, the one in front first. `spoken`: how
    each camera is said aloud."""

    def __init__(self, name, cameras, spoken, now):
        self.name = name
        self._spoken = spoken
        self._cameras = list(cameras)
        self._round = 0  # which camera the person faces: self._cameras[self._round]
        self._part = 0
        self._named = {camera: False for camera in cameras}  # the camera has the name, by face and body
        self._chains = {camera: BodyContinuity() for camera in cameras}
        self._last = {camera: None for camera in cameras}  # the newest body reading counted per camera
        self.readings = {}
        self._said = (None, float("-inf"))
        first = spoken[self._cameras[0]]
        start = (f"Let's scan your body, {name}, one part at a time, starting from your head. I won't move on from a "
                 "part until I have steady readings for it, so take as long as you need to move the cameras. "
                 "Say stop the scan to end it early.")
        if len(self._cameras) > 1:
            start += f" First with {first}, then with {spoken[self._cameras[1]]}."
        self._pending = [f"{start} {_instruction(PARTS[0], first)}"]
        self.result = None

    @property
    def facing(self):
        return self._cameras[self._round]

    def see(self, camera, now, raw, derived_body, face_name):
        """One fresh reading from `camera`. `face_name`: whom its face check names now, or None."""
        if self.result is not None or camera not in self._named:
            return
        holds = self._chains[camera].update(now, raw)
        if face_name == self.name and belongs(raw):
            self._named[camera] = True
        elif not holds:
            self._named[camera] = False
        part = PARTS[self._part]
        if camera != self.facing:
            self._side(camera, raw, derived_body, part)
            return
        problem = "unnamed" if not self._named[camera] else framing(raw.body, derived_body, part)
        found = values(derived_body) if derived_body is not None and problem is None else {}
        if problem is None and not all(name in found for name in part.fields):
            problem = "head cut" if "head_top_widths" in part.fields and "head_top_widths" not in found else "square"
        if problem is None and raw.body.source_timestamp_ns != self._last[camera]:
            self._last[camera] = raw.body.source_timestamp_ns
            kept = self.readings.setdefault((camera, FRONT), {})
            for name in part.fields:
                kept.setdefault(name, []).append(found[name])
            if all(len(kept[name]) >= SCAN_READINGS for name in part.fields) and not self._done(part):
                problem = "unsettled"
        if problem is not None:
            self._advise(advice(problem, self._spoken[camera]), now)

    def _side(self, camera, raw, derived_body, part):
        """The camera at their side adds the part's lengths once it has the name. It never holds the scan up."""
        wanted = _SIDE_FIELDS.intersection(part.fields)
        if not wanted or not self._named[camera] or derived_body is None:
            return
        if raw.body.source_timestamp_ns == self._last[camera]:
            return
        self._last[camera] = raw.body.source_timestamp_ns
        found = values(derived_body)
        kept = self.readings.setdefault((camera, SIDE), {})
        for name in wanted & found.keys():
            kept.setdefault(name, []).append(found[name])

    def _done(self, part):
        kept = self.readings.get((self.facing, FRONT), {})
        return all(_steady(kept.get(name, [])) for name in part.fields)

    def _advise(self, text, now):
        said, when = self._said
        if text != said and now - when >= SCAN_SAY_S or now - when >= 2 * SCAN_SAY_S:
            self._said = (text, now)
            self._pending.append(text)

    def confirmation(self, part):
        """"I've got your head: ..." with the middle of the steady readings it moved on with."""
        kept = self.readings.get((self.facing, FRONT), {})
        sizes = [_value(name, statistics.median(kept[name][-SCAN_READINGS:])) for name in part.fields]
        return f"I've got {part.said}, on {self._spoken[self.facing]}: " + ", ".join(sizes) + "."

    def tick(self, now):
        """Move on when the part has steady readings. Returns what Ruby should say."""
        if self.result is None and self._done(PARTS[self._part]):
            text = self.confirmation(PARTS[self._part])
            self._said = (None, float("-inf"))
            if self._part + 1 < len(PARTS):
                self._part += 1
                part = PARTS[self._part]
                text += f" Now moving on to {part.said}. {_instruction(part, self._spoken[self.facing])}"
            elif self._round + 1 < len(self._cameras):
                done_on, self._round, self._part = self._spoken[self.facing], self._round + 1, 0
                facing = self._spoken[self.facing]
                text += (f" That's every part on {done_on}. Now turn to face {facing}, and we'll go through it "
                         f"again from your head. {_instruction(PARTS[0], facing)}")
            else:
                self._finish(True)
            self._pending.append(text)
        said, self._pending = self._pending, []
        return said

    def stop(self):
        """End early, keeping what was measured."""
        if self.result is None:
            self._finish(False)

    def _finish(self, finished):
        missing = []
        if not finished:
            for at, camera in enumerate(self._cameras):
                if at > self._round:
                    missing += [(camera, part.key) for part in PARTS]
                elif at == self._round:
                    missing += [(camera, part.key) for part in PARTS[self._part:]]
        self.result = ScanResult(self.name, self.readings, finished, missing)


def _missing_words(result, spoken):
    by_camera = defaultdict(list)
    for camera, key in result.missing:
        by_camera[camera].append(next(part.said for part in PARTS if part.key == key))
    return [f"{', '.join(parts)} on {spoken[camera]}" for camera, parts in by_camera.items()]


def closing_words(result, spoken, saved_where):
    """What Ruby says at the end: from which cameras, what was not done, and where it is kept."""
    if not result.readings or not any(result.readings.values()):
        return (f"I couldn't measure you this time, {result.name}. Nothing was saved. We can try again: "
                "say do a body scan.")
    views = sorted({f"{spoken[camera]} from the {view}" for camera, view in result.readings
                    if result.readings[(camera, view)]})
    text = f"Done, {result.name}. I measured you with " + " and ".join(views) + ". "
    if result.missing:
        text += "We stopped before " + "; and ".join(_missing_words(result, spoken)) + ". "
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
        lines.append("Not done: " + "; ".join(_missing_words(result, spoken)) + ".")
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
