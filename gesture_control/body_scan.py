"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 and 8 December 2026).

Ruby starts it on request ("do a body scan", "scan Nani's body") and guides the person through
the whole body, one step at a time:

  1. The scale, once per scan. With the height they told Ruby (owner, 8 December 2026: "I am 5
     feet 10, so that should act as a reference"), they stand straight, head to feet in view, and
     their height in the picture becomes that many centimetres. Without one, they hold the printed
     marker flat at their side (scale.py). Either gives their shoulder span in centimetres, which
     every other size is in proportion to, on any camera, at any distance.
  2. Facing a camera: the whole height (with a told height, this is step 1), then from the head
     down: head; neck, shoulders and chest; arms (out to the sides, with the arm span); torso,
     waist and hips; legs.
  3. Side on to the same camera: the depths of the head, neck, chest, waist, hips and thigh, so
     each of those also gets a circumference.

She does not move on from a step until the camera has steady readings for every size of it
(SCAN_READINGS readings within SCAN_SPREAD), and then says what she got, in centimetres, and what
comes next. There is no time limit: moving a camera may take several tries. Only "stop the scan"
ends it early, keeping what was measured. With a second camera, the person goes through steps 2
and 3 again facing it, and its height says how well the two cameras agree.

No camera names anyone from another camera's face. A reading counts only while that camera has
the name: its face check named the person with the body beside the face (continuity.belongs), and
a body has stayed in view since, with no gap longer than CONTINUITY_GAP_S. Within the scan one
shoulder is enough to follow, so the name holds while they turn side on. Ruby says one thing at a
time: look at the camera, step back, raise or lower a camera, arms out, turn, hold still.

The sizes are estimates from the cameras, scaled by the marker: a description of a body, never a
health result. One owner: the camera loop. Saving happens off it.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from gesture_control.body_measure import ellipse, front, side, skeleton
from gesture_control.body_profile import FIELDS, summarise, values
from gesture_control.config import (CONTINUITY_GAP_S, SCAN_ARM_DEG, SCAN_READINGS, SCAN_SAY_S,
                                    SCAN_SPREAD, SCAN_STILL, SCAN_VISIBLE)
from gesture_control.continuity import belongs
from gesture_control.scale import marker_cm_per_pixel

FRONT, SIDE, SCALE = "front", "side", "scale"
_SHOULDERS = ("left_shoulder", "right_shoulder")
_HEAD = ("nose", "left_ear", "right_ear")
_HIPS = ("left_hip", "right_hip")
_KNEES = ("left_knee", "right_knee")
_FEET = ("left_ankle", "right_ankle")
_ARMS = ("left_wrist", "right_wrist", "left_elbow", "right_elbow")
_EDGE = 0.02  # a point this close to the top of the picture may be cut off
_TURNED = 0.45  # side on, the shoulders' span in the picture is at most this many torso lengths

# Each reading's size, the centimetre size it becomes, and how that is said.
_CM = {
    "shoulder_cm": "shoulder_width", "ear_width_m": "ear_width", "shoulder_width_m": "shoulder_width",
    "hip_width_m": "hip_joint_width", "torso_m": "torso", "upper_arm_m": "upper_arm", "forearm_m": "forearm",
    "hand_m": "hand", "thigh_m": "thigh", "shin_m": "shin", "foot_m": "foot",
    "head_w": "head_width", "neck_w": "neck_width", "chest_w": "chest_width", "waist_w": "waist_width",
    "hips_w": "hip_width", "thigh_w": "thigh_width", "calf_w": "calf_width", "head_top": "head_top",
    "height": "height", "span": "arm_span",
    "head_d": "head_depth", "neck_d": "neck_depth", "chest_d": "chest_depth", "waist_d": "waist_depth",
    "hips_d": "hip_depth", "thigh_d": "thigh_depth",
}
SAID = {
    "height": "height", "arm_span": "arm span", "head_width": "head width", "head_depth": "head depth",
    "head_circ": "head circumference", "head_top": "head height above the shoulders",
    "ear_width": "width between the ears", "neck_width": "neck width", "neck_depth": "neck depth",
    "neck_circ": "neck circumference", "shoulder_width": "shoulder width, joint to joint",
    "chest_width": "chest width", "chest_depth": "chest depth", "chest_circ": "chest circumference",
    "upper_arm": "upper arm", "forearm": "forearm", "hand": "hand length", "arm_length": "arm length, shoulder to wrist",
    "torso": "torso, shoulders to hips", "waist_width": "waist width", "waist_depth": "waist depth",
    "waist_circ": "waist circumference", "hip_width": "hip width", "hip_depth": "hip depth",
    "hip_circ": "hip circumference", "hip_joint_width": "hip joint width", "thigh": "thigh length",
    "shin": "shin length", "foot": "foot length", "leg_length": "leg length, hip to ankle",
    "thigh_width": "thigh width", "thigh_depth": "thigh depth", "thigh_circ": "thigh circumference",
    "calf_width": "calf width",
}
SIZES = tuple(SAID)  # the order they are written in
_ROUNDS = {"head": ("width", "depth"), "neck": ("width", "depth"), "chest": ("width", "depth"),
           "waist": ("width", "depth"), "hip": ("width", "depth"), "thigh": ("width", "depth")}


@dataclass(frozen=True)
class Step:
    key: str
    said: str  # "your head"
    kind: str  # SCALE, FRONT or SIDE
    fields: tuple  # the sizes it needs, all steady, before the scan moves on
    say: str  # what Ruby says as it starts; {camera} is the camera faced
    points: tuple = ()  # the joints it needs in view, besides both shoulders (FRONT)
    extra: tuple = ()  # sizes kept when seen, which never hold the scan up
    arms_out: bool = False


SCALE_STEP = Step(
    "scale", "the scale", SCALE, ("shoulder_cm",),
    "First, the scale. Hold the marker card flat in one hand, with that arm hanging straight down at your side, "
    "the printed square facing {camera}, and your shoulders in view.")
_WHOLE_SAY = ("stand straight, barefoot if you can, feet together, arms at your sides. {camera} needs to see you "
              "from the top of your head to your feet.")
WHOLE = Step("whole", "your height", FRONT, ("height",), "Now " + _WHOLE_SAY, ("nose",) + _FEET)
HEIGHT_SCALE_STEP = Step("whole", "your height", FRONT, ("height",),
                         "First, your height, which sets the scale: " + _WHOLE_SAY, ("nose",) + _FEET)
PARTS = (
    WHOLE,
    Step("head", "your head", FRONT, ("ear_width_m", "head_w", "head_top"),
         "Stand facing {camera}, so it sees your whole head and your shoulders. Look straight at it, arms down, "
         "and hold still.", _HEAD),
    Step("shoulders", "your neck, shoulders and chest", FRONT, ("neck_w", "shoulder_width_m", "chest_w"),
         "Keep facing {camera}, with your arms hanging a little away from your sides, so it sees you from your head "
         "down to your hips.", ("left_ear", "right_ear") + _HIPS),
    Step("arms", "your arms", FRONT, ("upper_arm_m", "forearm_m"),
         "Hold both arms straight out to the sides, fingers straight. {camera} needs to see both hands, so step back "
         "if it can't.", _ARMS, ("hand_m", "span"), True),
    Step("torso", "your torso, waist and hips", FRONT, ("torso_m", "waist_w", "hips_w", "hip_width_m"),
         "Arms down again, a little away from your sides. {camera} needs to see you down to below your hips.", _HIPS),
    Step("legs", "your legs", FRONT, ("thigh_m", "shin_m", "thigh_w", "calf_w"),
         "Stand with your feet a little apart. {camera} needs to see you down to your feet.",
         _HIPS + _KNEES + _FEET, ("foot_m",)),
    Step("side", "your depths, side on", SIDE, ("head_d", "neck_d", "chest_d", "waist_d", "hips_d", "thigh_d"),
         "Last on this camera: turn so your left side faces {camera}, arms down by your sides, and hold still. It "
         "needs to see you from your head to your knees."),
)
_EVERY_FRONT = ("shoulder_width_m", "torso_m")  # kept with every front reading: each camera's own scale


def _capital(text):
    return text[:1].upper() + text[1:]


def _instruction(step, camera):
    return step.say.format(camera=camera).replace(f". {camera}", f". {_capital(camera)}")


def _points(body):
    if body is None or not body.valid:
        return {}
    return {joint.name: joint.landmark for joint in body.joints
            if joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE}


def framing(body, derived, step):
    """What is wrong with how the camera faced sees a front `step`, as a short key, or None when all is well."""
    seen = _points(body)
    if not seen or not all(name in seen for name in _SHOULDERS):
        return "absent"
    missing = {name for name in step.points if name not in seen}
    if "nose" in step.points and "nose" in seen and seen["nose"].y <= _EDGE:
        missing.add("nose")
    for joints, key in ((_HEAD, "head cut"), (_HIPS, "hips cut"), (_KNEES, "knees cut"), (_FEET, "feet cut"),
                        (_ARMS, "arms")):
        if missing & set(joints):
            return key
    if step.arms_out:
        elbows = (derived.left_elbow_deg, derived.right_elbow_deg) if derived is not None else (None, None)
        span = abs(seen["left_shoulder"].x - seen["right_shoulder"].x)
        middle = (seen["left_shoulder"].x + seen["right_shoulder"].x) / 2
        out = all(abs(seen[w].x - middle) > span for w in ("left_wrist", "right_wrist"))
        if not out or any(angle is None or angle < SCAN_ARM_DEG for angle in elbows):
            return "arms"
    if derived is not None and derived.shoulder_speed is not None and derived.shoulder_speed > SCAN_STILL:
        return "moving"
    return None


def _turned(body):
    """Whether the person stands side on: their shoulders close together in the picture, against the torso."""
    seen = _points(body)
    shoulders = [seen[name] for name in _SHOULDERS if name in seen]
    hips = [seen[name] for name in _HIPS if name in seen]
    if not shoulders or not hips:
        return None
    if len(shoulders) < 2:
        return True
    torso = abs(sum(h.y for h in hips) / len(hips) - (shoulders[0].y + shoulders[1].y) / 2)
    return torso > 0 and abs(shoulders[0].x - shoulders[1].x) / torso <= _TURNED


def advice(key, camera):
    """What Ruby says for a key, naming the camera as said aloud."""
    named = _capital(camera)
    return {
        "absent": f"Step into view of {camera}, so it can see your shoulders.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face. If it's tilted away from your face, "
                   "tilt it back until it sees you, then move it again, keeping your shoulders in view.",
        "head cut": f"{named} can't see your whole head. Raise it a little, or step back.",
        "hips cut": f"{named} can't see your hips. Lower it a little, or tilt it down, or step back.",
        "knees cut": f"{named} can't see your knees. Lower it a little, or tilt it down, or step back.",
        "feet cut": f"{named} can't see your feet. Lower it a little, or tilt it down, or step back.",
        "whole cut": f"{named} needs to see all of you at once, from the top of your head to your feet. Step back, "
                     "or move it further away.",
        "arms": "Hold both arms straight out to the sides, with both hands in view.",
        "moving": "Good. Now hold still for a moment.",
        "square": f"Face {camera} straight on, arms a little away from your sides, and hold still.",
        "unsettled": "Hold still a little longer. The readings are still changing.",
        "marker": f"I can't see the marker yet. Hold the card flat, the printed square facing {camera}, in one hand, "
                  "with that arm straight down at your side. Step closer if it's far.",
        "turn": f"Turn so your left side faces {camera}, arms down by your sides.",
        "side cut": f"{named} needs to see you side on from your head to your knees. Step back, or move it.",
    }[key]


def _steady(found):
    """Whether the newest SCAN_READINGS values agree, within SCAN_SPREAD of their middle."""
    if len(found) < SCAN_READINGS:
        return False
    newest = sorted(found[-SCAN_READINGS:])
    middle = statistics.median(newest)
    low, high = newest[int(0.1 * (len(newest) - 1))], newest[int(0.9 * (len(newest) - 1))]
    return high - low <= SCAN_SPREAD * abs(middle)


def _said(name, centimetres):
    return f"{SAID[name]} {centimetres:.0f} centimetres"


@dataclass
class ScanResult:
    """What the scan measured: per camera and view, and all together."""

    name: str
    readings: dict  # (camera, view) -> {size: [values]}; views FRONT, SIDE and SCALE
    finished: bool  # every step done on every camera, or stopped early
    missing: list = field(default_factory=list)  # (camera, step key) not done
    told_height_cm: float = None  # the height they told Ruby: the scale, when there is no marker reading
    scale_camera: str = None  # the camera whose height reading the told height scales

    def summary(self):
        """{profile field: [middle, low, high, count]} in the pose model's own metres (body_profile.FIELDS)."""
        merged = defaultdict(list)
        for (_, view), seen in self.readings.items():
            if view == FRONT:
                for name, found in seen.items():
                    if name in FIELDS:
                        merged[name].extend(found)
        return summarise(merged)

    def shoulder_cm(self):
        """The shoulder span in centimetres, from the marker or else from the told height, or None: no scale."""
        found = [value for (_, view), seen in self.readings.items() if view == SCALE
                 for value in seen.get("shoulder_cm", [])]
        if found:
            return statistics.median(found)
        heights = self.readings.get((self.scale_camera, FRONT), {}).get("height")
        if self.told_height_cm and heights:
            return self.told_height_cm / statistics.median(heights)  # the height in shoulder spans
        return None

    def scale_words(self):
        """How the scale was set, for the note."""
        if any(seen.get("shoulder_cm") for (_, view), seen in self.readings.items() if view == SCALE):
            return "the printed marker"
        if self.shoulder_cm() is not None:
            return f"the told height, {self.told_height_cm:.0f} cm"
        return None

    def factors(self, camera):
        """(centimetres per model metre, cm per shoulder span, cm per torso length) for one camera, each or None."""
        shoulder = self.shoulder_cm()
        seen = self.readings.get((camera, FRONT), {})
        if shoulder is None or not seen.get("shoulder_width_m"):
            return None, shoulder, None
        per_metre = shoulder / statistics.median(seen["shoulder_width_m"])
        torso = statistics.median(seen["torso_m"]) * per_metre if seen.get("torso_m") else None
        return per_metre, shoulder, torso

    def to_cm(self, camera, view, name, found):
        """The values of one size in centimetres, or None when there is no scale for it yet."""
        per_metre, per_span, per_torso = self.factors(camera)
        if view == SCALE:
            return list(found)
        if view == SIDE:
            factor = per_torso
        elif name.endswith("_m"):
            factor = per_metre
        else:
            factor = per_span
        return None if factor is None else [value * factor for value in found]

    def sizes(self):
        """{size: [middle, low, high, count]} in centimetres, from every camera, with arm and leg lengths and
        circumferences. Empty without the scale."""
        if self.shoulder_cm() is None:
            return {}
        merged = defaultdict(list)
        for (camera, view), seen in self.readings.items():
            for name, found in seen.items():
                converted = self.to_cm(camera, view, name, found) if name in _CM else None
                if converted:
                    merged[_CM[name]].extend(converted)
        sizes = summarise(merged)
        for total, parts in (("arm_length", ("upper_arm", "forearm")), ("leg_length", ("thigh", "shin"))):
            if all(part in sizes for part in parts):
                sizes[total] = [sum(sizes[part][i] for part in parts) for i in range(3)] + \
                    [min(sizes[part][3] for part in parts)]
        for place in _ROUNDS:
            width, depth = sizes.get(f"{place}_width"), sizes.get(f"{place}_depth")
            if width and depth:
                sizes[f"{place}_circ"] = [ellipse(width[i], depth[i]) for i in range(3)] + [min(width[3], depth[3])]
        return {name: sizes[name] for name in SIZES if name in sizes}

class BodyScan:
    """One person's guided scan. `cameras`: the cameras on, the one in front first. `spoken`: how
    each camera is said aloud. `told_height_cm`: the height they told Ruby, or None."""

    def __init__(self, name, cameras, spoken, now, told_height_cm=None):
        self.name = name
        self._spoken = spoken
        # A told height sets the scale with the first camera's height step; without one, the marker comes first.
        self._steps = [] if told_height_cm else [(cameras[0], SCALE_STEP)]
        self._steps += [(camera, HEIGHT_SCALE_STEP if told_height_cm and at == 0 and step is WHOLE else step)
                        for at, camera in enumerate(cameras) for step in PARTS]
        self._at = 0
        self._named = {camera: False for camera in cameras}
        self._seen_at = {camera: None for camera in cameras}  # when a body was last in view, per camera
        self._last = {camera: None for camera in cameras}  # the newest body reading counted per camera
        self.readings = {}
        self.told_height_cm = told_height_cm
        self._said = (None, float("-inf"))
        start = (f"Let's scan your whole body, {name}, one part at a time, from your head down. I won't move on from "
                 "a part until I have steady readings for it, so take as long as you need to move the cameras. "
                 "Say stop the scan to end it early.")
        if told_height_cm:
            start += f" I'll use your height, {told_height_cm:.0f} centimetres, as the scale."
        if len(cameras) > 1:
            start += f" First with {spoken[cameras[0]]}, then with {spoken[cameras[1]]}."
        self._pending = [f"{start} {_instruction(self._steps[0][1], spoken[cameras[0]])}"]
        self.result = None

    @property
    def facing(self):
        return self._steps[self._at][0]

    def _follow(self, camera, now, raw, face_name):
        """Whether `camera` has the name now: named by its own face check, then a body followed since."""
        if face_name is not None and face_name != self.name:
            self._named[camera] = False  # someone else is named here: whose body this is, is not known
        elif face_name == self.name and belongs(raw):
            self._named[camera] = True
        seen = _points(raw.body)
        last = self._seen_at[camera]
        if any(name in seen for name in _SHOULDERS):
            if last is not None and now - last > CONTINUITY_GAP_S and not (face_name == self.name and belongs(raw)):
                self._named[camera] = False
            self._seen_at[camera] = now
        elif last is None or now - last > CONTINUITY_GAP_S:
            self._named[camera] = False
        return self._named[camera]

    def see(self, camera, now, raw, derived_body, face_name, frame=None):
        """One fresh reading from `camera`. `face_name`: whom its face check names now, or None. `frame`:
        the picture, needed only while the scale is being read."""
        if self.result is not None or camera not in self._named:
            return
        named = self._follow(camera, now, raw, face_name)
        if camera != self.facing:
            return
        step = self._steps[self._at][1]
        found, problem = {}, None
        if not named:
            problem = "unnamed"
        elif step.kind == SCALE:
            problem = framing(raw.body, derived_body, step)
            per_pixel = marker_cm_per_pixel(frame) if problem is None and frame is not None else None
            if problem is None and per_pixel is None:
                problem = "marker"
            elif problem is None:
                seen = _points(raw.body)
                left, right = seen["left_shoulder"], seen["right_shoulder"]
                span = ((left.x - right.x) * raw.camera.width) ** 2 + ((left.y - right.y) * raw.camera.height) ** 2
                found = {"shoulder_cm": span ** 0.5 * per_pixel}
        elif step.kind == SIDE:
            turned = _turned(raw.body)
            problem = "absent" if turned is None else None if turned else "turn"
            if problem is None:
                found = side(raw)
                if not all(name in found for name in step.fields):
                    problem = "side cut"
        else:
            problem = framing(raw.body, derived_body, step)
            if problem is None:
                found = {**(values(derived_body) if derived_body is not None else {}), **skeleton(raw), **front(raw)}
                lacking = [name for name in step.fields if name not in found]
                if lacking:
                    problem = "head cut" if "head_top" in lacking else "whole cut" if "height" in lacking else "square"
        if problem is None and raw.body.source_timestamp_ns != self._last[camera]:
            self._last[camera] = raw.body.source_timestamp_ns
            kept = self.readings.setdefault((camera, step.kind), {})
            wanted = step.fields + step.extra + (_EVERY_FRONT if step.kind == FRONT else ())
            for name in wanted:
                if name in found:
                    kept.setdefault(name, []).append(found[name])
            if all(len(kept[name]) >= SCAN_READINGS for name in step.fields) and not self._done():
                problem = "unsettled"
        if problem is not None:
            self._advise(advice(problem, self._spoken[camera]), now)

    def _done(self):
        camera, step = self._steps[self._at]
        kept = self.readings.get((camera, step.kind), {})
        return all(_steady(kept.get(name, [])) for name in step.fields)

    def _advise(self, text, now):
        said, when = self._said
        if text != said and now - when >= SCAN_SAY_S or now - when >= 2 * SCAN_SAY_S:
            self._said = (text, now)
            self._pending.append(text)

    def confirmation(self):
        """"I've got your head, on the Mac's camera: ..." with the middle of the steady readings, in centimetres."""
        camera, step = self._steps[self._at]
        result = self._result(False)
        kept = self.readings.get((camera, step.kind), {})
        sizes = []
        for name in step.fields + step.extra:
            if not kept.get(name):
                continue
            converted = result.to_cm(camera, step.kind, name, [statistics.median(kept[name][-SCAN_READINGS:])])
            if converted:
                sizes.append(_said(_CM[name], converted[0]))
        if step.kind == SIDE:
            whole = result.sizes()
            sizes += [_said(f"{place}_circ", whole[f"{place}_circ"][0]) for place in _ROUNDS
                      if f"{place}_circ" in whole]
        text = f"I've got {step.said}, on {self._spoken[camera]}: " + ", ".join(sizes) + "."
        lacking = [SAID[_CM[name]] for name in step.extra if not kept.get(name)]
        if lacking:
            text += f" I couldn't see your {' or '.join(lacking)}."
        if step is HEIGHT_SCALE_STEP:
            text += f" That's the {self.told_height_cm:.0f} you told me, and every size from here is measured from it."
        elif step is SCALE_STEP:
            text += (" Tell me your height some time, say, my height is, and the centimetres, and I'll use that "
                     "instead of the card.")
        return text

    def _result(self, finished, missing=()):
        return ScanResult(self.name, self.readings, finished, list(missing), self.told_height_cm, self._steps[0][0])

    def tick(self, now):
        """Move on when the step has steady readings. Returns what Ruby should say."""
        if self.result is None and self._done():
            text = self.confirmation()
            self._said = (None, float("-inf"))
            camera = self.facing
            if self._at + 1 < len(self._steps):
                self._at += 1
                following, step = self._steps[self._at]
                if following != camera:
                    text += (f" That's every part on {self._spoken[camera]}. Now turn to face "
                             f"{self._spoken[following]}, and we'll go through it again from your head.")
                else:
                    text += f" Now moving on to {step.said}."
                text += " " + _instruction(step, self._spoken[following])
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
        missing = [] if finished else [(camera, step.key) for camera, step in self._steps[self._at:]]
        self.result = self._result(finished, missing)


def _missing_words(result, spoken):
    said = {step.key: step.said for step in (SCALE_STEP,) + PARTS}
    by_camera = defaultdict(list)
    for camera, key in result.missing:
        by_camera[camera].append(said[key])
    return [f"{', '.join(parts)} on {spoken[camera]}" for camera, parts in by_camera.items()]


def closing_words(result, spoken, saved_where):
    """What Ruby says at the end: the main sizes, what was not done, and where it is kept."""
    if not result.readings or not any(result.readings.values()):
        return (f"I couldn't measure you this time, {result.name}. Nothing was saved. We can try again: "
                "say do a body scan.")
    text = f"Done, {result.name}. "
    sizes = result.sizes()
    if sizes:
        main = [_said(name, sizes[name][0]) for name in ("height", "chest_circ", "waist_circ", "hip_circ")
                if name in sizes]
        if main:
            text += "Your " + ", ".join(main) + ". "
        text += "Every size is in your note. "
    else:
        text += "I didn't get the scale, so these are only the camera's own estimates, not centimetres I trust. "
    if result.missing:
        text += "We stopped before " + "; and ".join(_missing_words(result, spoken)) + ". "
    return text + saved_where


def note_block(result, spoken, day):
    """The Markdown for the person's note in the Family tree: every size, in centimetres."""
    lines = [f"## Body scan, {day}", "",
             "Measured by Ruby with the cameras. Estimates: a description of a "
             "body, not a health result. Circumferences are ellipses around a width and a depth; clothes add to "
             "them.", ""]
    views = [f"{spoken[camera]} ({view})" for (camera, view), seen in result.readings.items() if seen]
    lines.append("Cameras: " + ", ".join(views) + ".")
    if result.scale_words():
        lines.append(f"Scale: {result.scale_words()}.")
    if result.missing:
        lines.append("Not done: " + "; ".join(_missing_words(result, spoken)) + ".")
    sizes = result.sizes()
    lines += [""]
    if sizes:
        lines += ["| Measurement | Middle | Range | Readings |", "| --- | --- | --- | --- |"]
        for name, (middle, low, high, count) in sizes.items():
            lines.append(f"| {SAID[name]} | {middle:.1f} cm | {low:.1f}–{high:.1f} cm | {count} |")
    else:
        lines.append("No scale this time: no centimetres were kept.")
    return "\n".join(lines) + "\n"
