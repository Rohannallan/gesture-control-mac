"""The guided body scan (docs/identity/PLAN.md, I2; owner, 7 and 8 December 2026).

Ruby starts it on request ("do a body scan", "scan Nani's body") and guides the person through
the whole body. He has two cameras, and neither sees him from head to feet at once (owner, 8
December 2026), so the scan starts at the head and he moves the camera down, keeping it level:

  1. Facing the camera, from the head down: head; neck and shoulders; arms (out to the sides,
     with the arm span); chest, waist and hips; legs, to the soles. Each step needs only what
     the camera can see from where it is: nothing below the shoulders until it is lowered.
  2. Side on, from the legs back up: the thigh's depth, then the head, neck, chest, waist and hips,
     so each of those also gets a circumference.

body_measure.py links the pictures, so his height adds up from the head, the torso and the legs.
The scale is the height he told Ruby ("I am 5 feet 10, so that should act as a reference"): once
the legs are measured, his height in the pictures becomes that many centimetres. Until then Ruby
says the sizes as the camera's own estimate, "about", and once the scale is set she says how far
off that estimate was. Someone whose height is not known holds the printed marker first instead
(scale.py), which sets the scale from the start.

She does not move on from a step until the camera has steady readings for every size of it
(SCAN_READINGS readings within SCAN_SPREAD), then says what she got and what comes next. There is
no time limit. Only "stop the scan" ends it early, keeping what was measured. With a second
camera, the person goes through it all again facing that one.

No camera names anyone from another camera's face. A reading counts only while that camera has
the name: its face check named the person with the body beside the face (continuity.belongs), and
a body (a shoulder or a hip) has been in view since, with no gap longer than SCAN_GAP_S, which
leaves time to move the camera, and no other face named there. Ruby says one thing at a time:
move the camera, look at it, step back, arms out, turn, hold still.

The sizes are estimates from the cameras: a description of a body, never a health result. One
owner: the camera loop. Saving happens off it.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from gesture_control.body_measure import HIP_SPANS, ellipse, front, side, skeleton
from gesture_control.body_profile import FIELDS, summarise, values
from gesture_control.config import (SCAN_ARM_DEG, SCAN_GAP_S, SCAN_READINGS, SCAN_REPEAT_S, SCAN_SAY_S, SCAN_SPREAD,
                                    SCAN_STILL, SCAN_VISIBLE)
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
_TURNED_HIPS = 0.3  # and the hips' span at most this many thigh lengths

# Each reading's size and the centimetre size it becomes. Sizes not here only link the pictures.
_CM = {
    "shoulder_cm": "shoulder_width", "ear_width_m": "ear_width", "shoulder_width_m": "shoulder_width",
    "hip_width_m": "hip_joint_width", "torso_m": "torso", "upper_arm_m": "upper_arm", "forearm_m": "forearm",
    "hand_m": "hand", "thigh_m": "thigh", "shin_m": "shin", "foot_m": "foot",
    "head_w": "head_width", "neck_w": "neck_width", "chest_w": "chest_width", "waist_w": "waist_width",
    "hips_w": "hip_width", "thigh_w": "thigh_width", "calf_w": "calf_width", "head_top": "head_top",
    "span": "arm_span",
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
_ROUNDS = ("head", "neck", "chest", "waist", "hip", "thigh")  # width and depth make a circumference


@dataclass(frozen=True)
class Step:
    key: str
    said: str  # "your head"
    kind: str  # SCALE, FRONT or SIDE
    fields: tuple  # the sizes it needs, all steady, before the scan moves on
    say: str  # what Ruby says as it starts; {camera} is the camera faced
    points: tuple = ()  # the joints it needs in view, besides its anchor (FRONT)
    extra: tuple = ()  # sizes kept when seen, which never hold the scan up
    arms_out: bool = False
    anchor: tuple = _SHOULDERS  # what must be in view for the step at all


SCALE_STEP = Step(
    "scale", "the scale", SCALE, ("shoulder_cm",),
    "First, the scale. Put {camera} level with your chest. Hold the marker card flat in one hand, with that arm "
    "hanging straight down at your side, the printed square facing {camera}, and your shoulders in view.")
PARTS = (
    Step("head", "your head", FRONT, ("ear_width_m", "head_w", "head_top"),
         "Put {camera} level with your face, so it sees your whole head and your shoulders. Look straight at it, "
         "arms down, and hold still.", _HEAD),
    Step("shoulders", "your neck and shoulders", FRONT, ("neck_w", "shoulder_width_m"),
         "Keep {camera} where it is, so it sees you from your ears down to your shoulders, with your arms a little "
         "away from your sides.", ("left_ear", "right_ear")),
    Step("arms", "your arms", FRONT, ("upper_arm_m", "forearm_m"),
         "Keep {camera} there. Hold both arms straight out to the sides, fingers straight. It needs to see both "
         "hands, so step back if it can't.", _ARMS, ("hand_m", "span"), True),
    Step("torso", "your chest, waist and hips", FRONT,
         ("torso_m", "torso_v", "hips_span", "chest_w", "waist_w", "hips_w", "hip_width_m"),
         "Arms down again, a little away from your sides. Now lower {camera} to the level of your chest, keeping it "
         "level, so it sees you from your shoulders to below your hips.", _HIPS),
    Step("legs", "your legs", FRONT, ("thigh_m", "shin_m", "thigh_w", "calf_w", "leg_v"),
         "Now lower {camera} to about knee height, keeping it level, not tilted. It needs to see you from your hips "
         "down to the soles of your feet. Stand with your feet a little apart.", _KNEES + _FEET, ("foot_m",),
         anchor=_HIPS),
)
SIDE_PARTS = (
    Step("side legs", "your legs side on", SIDE, ("thigh_d",),
         "Keep {camera} there. Turn so your left side faces it, arms down by your sides, and hold still.",
         anchor=_HIPS),
    Step("side upper", "your head and body side on", SIDE, ("head_d", "neck_d", "chest_d", "waist_d", "hips_d"),
         "Stay side on. Raise {camera} back to the level of your chest, keeping it level, so it sees you from your "
         "head to your hips."),
)
_EVERY_FRONT = ("shoulder_width_m", "torso_m", "hips_span", "thigh_m")  # kept with every front reading seen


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
    if not seen or not all(name in seen for name in step.anchor):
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
    """Whether the person stands side on, or None when it cannot be told: the shoulders close together
    against the torso, or the hips against the thighs."""
    seen = _points(body)
    shoulders = [seen[name] for name in _SHOULDERS if name in seen]
    hips = [seen[name] for name in _HIPS if name in seen]
    if shoulders and hips:
        if len(shoulders) < 2:
            return True
        torso = abs(sum(h.y for h in hips) / len(hips) - (shoulders[0].y + shoulders[1].y) / 2)
        return torso > 0 and abs(shoulders[0].x - shoulders[1].x) / torso <= _TURNED
    knees = [seen[name] for name in _KNEES if name in seen]
    if hips and knees:
        if len(hips) < 2:
            return True
        thigh = abs(sum(k.y for k in knees) / len(knees) - (hips[0].y + hips[1].y) / 2)
        return thigh > 0 and abs(hips[0].x - hips[1].x) / thigh <= _TURNED_HIPS
    return None


def advice(key, camera):
    """What Ruby says for a key, naming the camera as said aloud."""
    named = _capital(camera)
    return {
        "absent": f"Step into view of {camera}.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face.",
        "lost": f"I've lost track of you on {camera}. Move it up until it sees your face for a moment, then back "
                "to where it was.",
        "head cut": f"{named} can't see your whole head. Raise it a little, or step back.",
        "hips cut": f"{named} can't see your hips. Lower it a little, keeping it level, or step back.",
        "knees cut": f"{named} can't see your knees. Lower it a little, keeping it level, or step back.",
        "feet cut": f"{named} can't see your feet. Lower it a little, keeping it level, or step back.",
        "arms": "Hold both arms straight out to the sides, with both hands in view.",
        "moving": "Good. Now hold still for a moment.",
        "square": f"Face {camera} straight on, arms a little away from your sides, and hold still.",
        "unsettled": "Hold still a little longer. The readings are still changing.",
        "marker": f"I can't see the marker yet. Hold the card flat, the printed square facing {camera}, in one hand, "
                  "with that arm straight down at your side. Step closer if it's far.",
        "turn": f"Turn so your left side faces {camera}, arms down by your sides.",
        "side cut": f"{named} needs to see that part of you side on. Step back a little, or move it.",
    }[key]


def _steady(found):
    """Whether the newest SCAN_READINGS values agree, within SCAN_SPREAD of their middle."""
    if len(found) < SCAN_READINGS:
        return False
    newest = sorted(found[-SCAN_READINGS:])
    middle = statistics.median(newest)
    low, high = newest[int(0.1 * (len(newest) - 1))], newest[int(0.9 * (len(newest) - 1))]
    return high - low <= SCAN_SPREAD * abs(middle)


def _said(name, centimetres, about=False):
    return f"{SAID[name]} {'about ' if about else ''}{centimetres:.0f} centimetres"


@dataclass
class ScanResult:
    """What the scan measured: per camera and view, and all together."""

    name: str
    readings: dict  # (camera, view) -> {size: [values]}; views FRONT, SIDE and SCALE
    finished: bool  # every step done on every camera, or stopped early
    missing: list = field(default_factory=list)  # (camera, step key) not done
    told_height_cm: float = None  # the height they told Ruby: the scale, when there is no marker reading
    scale_camera: str = None  # the camera whose pictures the told height scales

    def summary(self):
        """{profile field: [middle, low, high, count]} in the pose model's own metres (body_profile.FIELDS)."""
        merged = defaultdict(list)
        for (_, view), seen in self.readings.items():
            if view == FRONT:
                for name, found in seen.items():
                    if name in FIELDS:
                        merged[name].extend(found)
        return summarise(merged)

    def _middle(self, camera, name):
        found = self.readings.get((camera, FRONT), {}).get(name)
        return statistics.median(found) if found else None

    def height_spans(self, camera):
        """The person's height in shoulder spans, added up from that camera's pictures, or None."""
        parts = [self._middle(camera, name) for name in ("head_top", "torso_v", "leg_v", "hips_span")]
        if any(part is None for part in parts):
            return None
        head, torso, legs, hips = parts
        return head + torso + legs * hips

    def marker(self):
        return any(seen.get("shoulder_cm") for (_, view), seen in self.readings.items() if view == SCALE)

    def shoulder_cm(self):
        """The shoulder span in centimetres, from the marker or else from the told height, or None: no scale yet."""
        found = [value for (_, view), seen in self.readings.items() if view == SCALE
                 for value in seen.get("shoulder_cm", [])]
        if found:
            return statistics.median(found)
        spans = self.height_spans(self.scale_camera)
        return self.told_height_cm / spans if self.told_height_cm and spans else None

    def model_shoulder_cm(self, camera):
        """The camera's own estimate of the shoulder span, from the pose model's metres, or None."""
        metres = self._middle(camera, "shoulder_width_m")
        return metres * 100 if metres is not None else None

    def to_cm(self, camera, view, name, found, estimate=False):
        """The values of one size in centimetres, or None without a scale for it. `estimate`: until the scale is
        set, use the camera's own estimate."""
        if view == SCALE:
            return list(found)
        shoulder = self.shoulder_cm() or (self.model_shoulder_cm(camera) if estimate else None)
        model = self._middle(camera, "shoulder_width_m")
        if shoulder is None or not model:
            return None
        per_metre = shoulder / model
        if view == SIDE:
            base = self._middle(camera, "thigh_m" if name == "thigh_d" else "torso_m")
            factor = base * per_metre if base is not None else None
        elif name.endswith("_m"):
            factor = per_metre
        elif name in HIP_SPANS:
            hips = self._middle(camera, "hips_span")
            factor = hips * shoulder if hips is not None else None
        else:
            factor = shoulder
        return None if factor is None else [value * factor for value in found]

    def sizes(self):
        """{size: [middle, low, high, count]} in centimetres, from every camera, with the height, arm and leg
        lengths and circumferences. Empty without the scale."""
        shoulder = self.shoulder_cm()
        if shoulder is None:
            return {}
        merged = defaultdict(list)
        for (camera, view), seen in self.readings.items():
            for name, found in seen.items():
                converted = self.to_cm(camera, view, name, found) if name in _CM else None
                if converted:
                    merged[_CM[name]].extend(converted)
        sizes = summarise(merged)
        heights = [spans * shoulder for camera in dict.fromkeys(camera for camera, _ in self.readings)
                   if (spans := self.height_spans(camera)) is not None]
        if heights:
            sizes["height"] = [statistics.median(heights), min(heights), max(heights), len(heights)]
        for total, parts in (("arm_length", ("upper_arm", "forearm")), ("leg_length", ("thigh", "shin"))):
            if all(part in sizes for part in parts):
                sizes[total] = [sum(sizes[part][i] for part in parts) for i in range(3)] + \
                    [min(sizes[part][3] for part in parts)]
        for place in _ROUNDS:
            width, depth = sizes.get(f"{place}_width"), sizes.get(f"{place}_depth")
            if width and depth:
                sizes[f"{place}_circ"] = [ellipse(width[i], depth[i]) for i in range(3)] + [min(width[3], depth[3])]
        return {name: sizes[name] for name in SIZES if name in sizes}

    def scale_words(self):
        """How the scale was set, for the note."""
        if self.marker():
            return "the printed marker"
        if self.shoulder_cm() is not None:
            return f"the told height, {self.told_height_cm:.0f} cm"
        return None


class BodyScan:
    """One person's guided scan. `cameras`: the cameras on, the one in front first. `spoken`: how
    each camera is said aloud. `told_height_cm`: the height they told Ruby, or None."""

    def __init__(self, name, cameras, spoken, now, told_height_cm=None):
        self.name = name
        self._spoken = spoken
        self._steps = [] if told_height_cm else [(cameras[0], SCALE_STEP)]
        self._steps += [(camera, step) for camera in cameras for step in PARTS + SIDE_PARTS]
        self._at = 0
        self._named = {camera: False for camera in cameras}
        self._ever_named = set()  # the cameras that have named the person in this scan
        self._seen_at = {camera: None for camera in cameras}  # when a body was last in view, per camera
        self._last = {camera: None for camera in cameras}  # the newest body reading counted per camera
        self.readings = {}
        self.told_height_cm = told_height_cm
        self._said = (None, float("-inf"))
        start = (f"Let's scan your whole body, {name}, starting from your head, and you'll move the camera down as "
                 "we go. I won't move on from a part until I have steady readings for it, so take as long as you "
                 "need. Say stop the scan to end it early.")
        if told_height_cm:
            start += (f" Your height, {told_height_cm:.0f} centimetres, sets the scale once I've measured you down to "
                      "your feet. Until then the sizes are the camera's own estimate.")
        if len(cameras) > 1:
            start += f" First with {spoken[cameras[0]]}, then with {spoken[cameras[1]]}."
        self._pending = [f"{start} {_instruction(self._steps[0][1], spoken[cameras[0]])}"]
        self.result = None

    @property
    def facing(self):
        return self._steps[self._at][0]

    def _follow(self, camera, now, raw, face_name):
        """Whether `camera` has the name now: named by its own face check, then a body followed since."""
        confirmed = face_name == self.name and belongs(raw)
        if face_name is not None and face_name != self.name:
            self._named[camera] = False  # someone else is named here: whose body this is, is not known
        elif confirmed:
            self._named[camera] = True
            self._ever_named.add(camera)
        seen = _points(raw.body)
        last = self._seen_at[camera]
        if any(name in seen for name in _SHOULDERS + _HIPS):
            if last is not None and now - last > SCAN_GAP_S and not confirmed:
                self._named[camera] = False
            self._seen_at[camera] = now
        elif last is None or now - last > SCAN_GAP_S:
            self._named[camera] = False
        return self._named[camera]

    def see(self, camera, now, raw, derived_body, face_name, frame=None):
        """One fresh reading from `camera`. `face_name`: whom its face check names now, or None. `frame`:
        the picture, needed only while the marker is being read."""
        if self.result is not None or camera not in self._named:
            return
        named = self._follow(camera, now, raw, face_name)
        if camera != self.facing:
            return
        step = self._steps[self._at][1]
        found, problem = {}, None
        if not named:
            problem = "lost" if camera in self._ever_named else "unnamed"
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
                    problem = "head cut" if "head_top" in lacking else "feet cut" if "leg_v" in lacking else "square"
        if problem is None and raw.body.source_timestamp_ns != self._last[camera]:
            self._last[camera] = raw.body.source_timestamp_ns
            kept = self.readings.setdefault((camera, step.kind), {})
            wanted = dict.fromkeys(step.fields + step.extra + (_EVERY_FRONT if step.kind == FRONT else ()))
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
        if text != said and now - when >= SCAN_SAY_S or now - when >= SCAN_REPEAT_S:
            self._said = (text, now)
            self._pending.append(text)

    def _result(self, finished, missing=()):
        return ScanResult(self.name, self.readings, finished, list(missing), self.told_height_cm,
                          next(camera for camera, step in self._steps if step.kind != SCALE))

    def confirmation(self):
        """"I've got your head, on the Mac's camera: ..." with the middle of the steady readings, in centimetres."""
        camera, step = self._steps[self._at]
        result = self._result(False)
        scaled = result.shoulder_cm() is not None
        kept = self.readings.get((camera, step.kind), {})
        sizes = []
        for name in step.fields + step.extra:
            if name not in _CM or not kept.get(name):
                continue
            converted = result.to_cm(camera, step.kind, name, [statistics.median(kept[name][-SCAN_READINGS:])],
                                     estimate=True)
            if converted:
                sizes.append(_said(_CM[name], converted[0], about=not scaled))
        if step.kind == SIDE and scaled:
            whole = result.sizes()
            depths = [_CM[name] for name in step.fields]
            sizes += [_said(f"{place}_circ", whole[f"{place}_circ"][0]) for place in _ROUNDS
                      if f"{place}_circ" in whole and f"{place}_depth" in depths]
        text = f"I've got {step.said}, on {self._spoken[camera]}: " + ", ".join(sizes) + "."
        lacking = [SAID[_CM[name]] for name in step.extra if not kept.get(name)]
        if lacking:
            text += f" I couldn't see your {' or '.join(lacking)}."
        if step.key == "legs" and camera == result.scale_camera and self.told_height_cm and not result.marker():
            text += " " + self._scale_words(result, camera)
        elif step.kind == SCALE:
            text += (" Tell me your height some time, say, my height is, and the centimetres, and I'll use that "
                     "instead of the card.")
        return text

    def _scale_words(self, result, camera):
        estimate = result.model_shoulder_cm(camera)
        if result.shoulder_cm() is None or not estimate:
            return ""
        off = estimate / result.shoulder_cm() - 1
        return (f"That's all of your height, so your {self.told_height_cm:.0f} centimetres now sets the scale. The "
                f"camera's own estimate was {abs(off) * 100:.0f}% too {'big' if off > 0 else 'small'}, and every size "
                "from here, and in your note, is corrected.")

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
    said = {step.key: step.said for step in (SCALE_STEP,) + PARTS + SIDE_PARTS}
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
        text += ("I didn't get down to your feet, so there's no scale: I kept only the camera's own estimates, not "
                 "centimetres I trust. ")
    if result.missing:
        text += "We stopped before " + "; and ".join(_missing_words(result, spoken)) + ". "
    return text + saved_where


def note_block(result, spoken, day):
    """The Markdown for the person's note in the Family tree: every size, in centimetres."""
    lines = [f"## Body scan, {day}", "",
             "Measured by Ruby with the cameras, a part at a time. Estimates: a description of a body, not a health "
             "result. Circumferences are ellipses around a width and a depth; clothes add to them.", ""]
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
