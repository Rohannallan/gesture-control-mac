"""The guided body scan (docs/identity/MEASURE_PLAN.md; owner, 7 and 8 December 2026).

Ruby starts it on request ("do a body scan", "scan Nani's body"). The method combines what
accurate body-measurement systems do (owner, 8 December 2026):

  - The whole body in each picture, head to soles, so the height the person told Ruby sets the
    scale inside that picture (body_measure.py). Nothing is added up across pictures.
  - A front view and a side view at the same moment: the camera in front, and the one at their
    side, which may stand on its side for a taller picture (the scan turns it upright, app.py).
    With one camera, the front first, then they turn.
  - One pose for both: the A-pose, arms about 30 degrees out, feet hip-width apart.
  - The two cameras must agree on the shoulders' and hip joints' heights above the soles within
    SCAN_AGREE, or one is tilted or not level and both views are taken again.
  - Sizes checked against the range adults fall in and against the person's own tape measure
    (body_check.py) before they are kept as measurements.

Someone whose height is not known holds the printed marker at the chest first (scale.py), which
gives their height from the same kind of picture.

She does not move on from a step until every camera in it has steady readings for every size it
needs (SCAN_READINGS readings within SCAN_SPREAD), then says what she got. No time limit. Only
"stop the scan" ends it early, keeping what was measured.

No camera names anyone from another camera's face unless the session linked them (one person in
each camera's view; face_id.linked_person). A reading counts only while that camera has the name:
its face check named the person with the body beside the face (continuity.belongs), or a link
named them, and a body has been in view since with no gap longer than SCAN_GAP_S. Ruby says one
thing at a time.

The sizes are estimates from the cameras: a description of a body, never a health result. One
owner: the camera loop. Saving happens off it.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from gesture_control.body_check import DOUBTFUL, checks
from gesture_control.body_measure import depth_at, ellipse, framing, front, side
from gesture_control.body_profile import FIELDS, summarise, values
from gesture_control.config import (SCAN_AGREE, SCAN_GAP_S, SCAN_READINGS, SCAN_REPEAT_S, SCAN_SAY_S, SCAN_SPREAD,
                                    SCAN_STILL, SCAN_TURN_S, SCAN_VISIBLE)
from gesture_control.continuity import belongs
from gesture_control.scale import marker_cm_per_pixel

FRONT, SIDE, SCALE = "front", "side", "scale"
_BODY = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")

SAID = {
    "height": "height", "shoulder_width": "shoulder width, joint to joint", "hip_joint_width": "hip joint width",
    "torso": "torso, shoulders to hips", "upper_arm": "upper arm", "forearm": "forearm",
    "arm_length": "arm length, shoulder to wrist", "hand": "hand, wrist to index finger", "thigh": "thigh length",
    "shin": "shin length", "leg_length": "leg length, hip to ankle", "foot": "foot length",
    "head_width": "head width", "head_depth": "head depth", "head_circ": "head circumference",
    "neck_width": "neck width", "neck_depth": "neck depth", "neck_circ": "neck circumference",
    "chest_width": "chest width", "chest_depth": "chest depth", "chest_circ": "chest circumference",
    "waist_width": "waist width", "waist_depth": "waist depth", "waist_circ": "waist circumference",
    "hip_width": "hip width", "hip_depth": "hip depth", "hip_circ": "hip circumference",
    "thigh_width": "thigh width", "thigh_depth": "thigh depth", "thigh_circ": "thigh circumference",
    "calf_width": "calf width", "calf_depth": "calf depth", "calf_circ": "calf circumference",
}
SIZES = tuple(SAID)  # the order they are written in
_FRONT_SIZES = ("shoulder_width", "hip_joint_width", "torso", "upper_arm", "forearm", "hand", "thigh", "shin",
                "head_width", "neck_width", "chest_width", "waist_width", "hip_width", "thigh_width", "calf_width")
_ROUNDS = ("head", "neck", "chest", "waist", "hip", "thigh", "calf")  # width and depth make a circumference
_AT_HEIGHT = ("chest", "waist", "hip", "thigh", "calf")  # depths read at the front's line heights
_NEEDS = {  # the sizes each view needs steady before the scan moves on
    FRONT: ("shoulder_width", "chest_width", "waist_width", "hip_width", "thigh_width", "shoulder_joint_h",
            "hip_joint_h"),
    SIDE: ("head_depth", "neck_depth", "d50", "d60", "d72", "shoulder_joint_h", "hip_joint_h"),
    SCALE: ("height_cm",),
}
_POSE = ("arms out from your sides like an A, about a hand's width from your hips, and your feet hip-width "
         "apart. Close-fitting clothes give the truest sizes.")


@dataclass(frozen=True)
class Step:
    key: str
    said: str  # "you from the front"
    views: tuple  # ((camera, FRONT, SIDE or SCALE), ...)
    say: str  # what Ruby says as it starts


def _steps(cameras, spoken, told):
    front_camera = cameras[0]
    steps = [] if told else [Step(
        "scale", "your height", ((front_camera, SCALE),),
        f"First, your height. Stand where {spoken[front_camera]} sees you from the top of your head to your "
        "feet, and hold the marker card flat against your chest, the printed square facing it.")]
    if len(cameras) > 1:
        side_camera = cameras[1]
        steps.append(Step(
            "both", "you from the front and the side", ((front_camera, FRONT), (side_camera, SIDE)),
            f"Stand facing {spoken[front_camera]}, far enough back that it sees you from the top of your head to "
            f"your feet, with {spoken[side_camera]} at your side seeing you the same way. If "
            f"{spoken[side_camera]} is standing on its side, that's fine: I'll turn its picture. Hold your "
            f"{_POSE} Then hold still."))
    else:
        camera = front_camera
        steps.append(Step("front", "you from the front", ((camera, FRONT),),
                          f"Stand facing {spoken[camera]}, far enough back that it sees you from the top of your head "
                          f"to your feet. Hold your {_POSE} Then hold still."))
        steps.append(Step("side", "you from the side", ((camera, SIDE),),
                          f"Now turn so your left side faces {spoken[camera]}, keeping your arms and feet as they "
                          "are, and hold still."))
    return steps


def _capital(text):
    return text[:1].upper() + text[1:]


def advice(key, camera):
    """What Ruby says for a key, naming the camera as said aloud."""
    named = _capital(camera)
    return {
        "absent": f"Step into view of {camera}.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face.",
        "lost": f"I've lost track of you on {camera}. Look at it for a moment.",
        "head cut": f"{named} can't see the top of your head. Step back, or raise it, keeping it level.",
        "feet cut": f"{named} can't see your feet. Step back, or lower it, keeping it level.",
        "pose": f"Hold your {_POSE}",
        "feet together": "Stand with your feet hip-width apart, so I can see between your legs.",
        "tilted": f"You look slanted in {camera}'s picture. Make sure it's level, not tilted, and stand up straight.",
        "square": f"Face {camera} straight on.",
        "turn": f"{named} should see you side on. Stand with your left side to it.",
        "moving": "Good. Now hold still for a moment.",
        "unsettled": "Hold still a little longer. The readings are still changing.",
        "marker": f"I can't see the marker yet. Hold the card flat against your chest, the printed square facing "
                  f"{camera}.",
        "disagree": "The two cameras don't agree on your proportions, so one of them is tilted or not level. Make "
                    "sure both are level and see you from head to toe, and I'll measure again.",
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


def _seen(body, name):
    joint = next((joint for joint in body.joints if joint.name == name), None) if body is not None else None
    return joint is not None and joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE


@dataclass
class ScanResult:
    """What the scan measured: per camera and view, and all together."""

    name: str
    readings: dict  # (camera, view) -> {size: [values]}; views FRONT, SIDE and SCALE
    finished: bool  # every step done, or stopped early
    missing: list = field(default_factory=list)  # step keys not done
    height_cm: float = None  # the scale: the told height, or the marker's
    scale: str = None  # "told" or "marker"

    def summary(self):
        """{profile field: [middle, low, high, count]} in the pose model's own metres (body_profile.FIELDS)."""
        merged = defaultdict(list)
        for (_, view), seen in self.readings.items():
            if view == FRONT:
                for name, found in seen.items():
                    if name in FIELDS:
                        merged[name].extend(found)
        return summarise(merged)

    def _merged(self, view):
        merged = defaultdict(list)
        for (_, kind), seen in self.readings.items():
            if kind == view:
                for name, found in seen.items():
                    merged[name].extend(found)
        return merged

    def sizes(self):
        """{size: [middle, low, high, count]} in centimetres. Empty without the scale."""
        if not self.height_cm:
            return {}
        front_seen, side_seen = self._merged(FRONT), self._merged(SIDE)
        sizes = summarise({name: front_seen[name] for name in _FRONT_SIZES if front_seen.get(name)})
        sizes.update(summarise({name: side_seen[name] for name in ("head_depth", "neck_depth", "foot")
                                if side_seen.get(name)}))
        if front_seen or side_seen:
            sizes["height"] = [self.height_cm, self.height_cm, self.height_cm, 1]
        for place in _AT_HEIGHT:
            heights = front_seen.get(f"{place}_h")
            if heights and side_seen.get("profile"):
                at = statistics.median(heights)
                depths = [d for profile in side_seen["profile"] if (d := depth_at(profile, at)) is not None]
                sizes.update(summarise({f"{place}_depth": depths}))
        for total, parts in (("arm_length", ("upper_arm", "forearm")), ("leg_length", ("thigh", "shin"))):
            if all(part in sizes for part in parts):
                sizes[total] = [sum(sizes[part][i] for part in parts) for i in range(3)] + \
                    [min(sizes[part][3] for part in parts)]
        for place in _ROUNDS:
            width, depth = sizes.get(f"{place}_width"), sizes.get(f"{place}_depth")
            if width and depth:
                sizes[f"{place}_circ"] = [ellipse(width[i], depth[i]) for i in range(3)] + [min(width[3], depth[3])]
        return {name: sizes[name] for name in SIZES if name in sizes}

    def agreement(self):
        """How far apart the two views' heights of the shoulders and hip joints are, the larger as a
        fraction; None without both views."""
        front_seen, side_seen = self._merged(FRONT), self._merged(SIDE)
        gaps = []
        for name in ("shoulder_joint_h", "hip_joint_h"):
            if front_seen.get(name) and side_seen.get(name):
                a, b = statistics.median(front_seen[name]), statistics.median(side_seen[name])
                gaps.append(abs(a - b) / max(a, b))
        return max(gaps) if gaps else None

    def scale_words(self):
        if self.scale == "marker":
            return f"the printed marker, which gave a height of {self.height_cm:.0f} cm"
        if self.scale == "told":
            return f"the told height, {self.height_cm:.0f} cm, top of the head to the soles in each picture"
        return None


def kept(result, tapes=None):
    """(sizes kept as measurements, doubtful sizes), each {size: [middle, low, high, count]} in cm."""
    sizes = result.sizes()
    found = checks(sizes, result.height_cm, tapes) if sizes else {}
    trusted = {name: entry for name, entry in sizes.items() if found[name][0] != DOUBTFUL}
    return trusted, {name: entry for name, entry in sizes.items() if found[name][0] == DOUBTFUL}


class BodyScan:
    """One person's guided scan. `cameras`: the cameras on, the one in front first. `spoken`: how
    each camera is said aloud. `told_height_cm`: the height they told Ruby, or None."""

    def __init__(self, name, cameras, spoken, now, told_height_cm=None):
        self.name = name
        self._spoken = spoken
        self._steps = _steps(cameras, spoken, told_height_cm)
        self._at = 0
        self._named = {camera: False for camera in cameras}
        self._ever_named = set()
        self._seen_at = {camera: None for camera in cameras}  # when a body was last in view, per camera
        self._upright_at = {camera: now for camera in cameras}  # when an upright body was last in view
        self._last = {camera: None for camera in cameras}  # the newest body reading counted per camera
        self.readings = {}
        self.height_cm = told_height_cm
        self._scale = "told" if told_height_cm else None
        self._said = (None, float("-inf"))
        start = (f"Let's measure your whole body, {name}. I need to see all of you at once, from the top of your "
                 "head to your feet, so you'll stand further back than for gesture control. I won't move on until "
                 "I have steady readings, so take as long as you need. Say stop the scan to end it early.")
        self._pending = [f"{start} {self._steps[0].say}"]
        self.result = None

    @property
    def step(self):
        return self._steps[self._at]

    def needs_turn(self, camera, now):
        """Whether `camera` is in this step and has shown no upright body for SCAN_TURN_S: perhaps it
        stands on its side."""
        return self.result is None and camera in dict(self.step.views) and \
            now - self._upright_at[camera] >= SCAN_TURN_S

    def turned(self, camera, now):
        """`camera`'s picture was just turned upright: give it SCAN_TURN_S before trying again."""
        self._upright_at[camera] = now

    def _follow(self, camera, now, raw, face_name, linked):
        """Whether `camera` has the name now: named by its own face check, or linked, then a body
        followed since."""
        confirmed = face_name == self.name and (linked or belongs(raw))
        if face_name is not None and face_name != self.name:
            self._named[camera] = False
        elif confirmed:
            self._named[camera] = True
            self._ever_named.add(camera)
        last = self._seen_at[camera]
        if raw.body is not None and any(_seen(raw.body, name) for name in _BODY):
            if last is not None and now - last > SCAN_GAP_S and not confirmed:
                self._named[camera] = False
            self._seen_at[camera] = now
        elif last is None or now - last > SCAN_GAP_S:
            self._named[camera] = False
        return self._named[camera]

    def see(self, camera, now, raw, derived_body, face_name, frame=None, linked=False):
        """One fresh reading from `camera`. `face_name`: whom its face check names now, or None;
        `linked`: that name came from the other camera or the voice, not this camera's face. `frame`:
        the picture, needed only while the marker is read."""
        if self.result is not None or camera not in self._named:
            return
        body = raw.body
        if body is not None and body.valid and _seen(body, "nose") and any(
                _seen(body, f"{s}_ankle") for s in ("left", "right")):
            self._upright_at[camera] = now
        named = self._follow(camera, now, raw, face_name, linked)
        kind = dict(self.step.views).get(camera)
        if kind is None:
            return
        found, problem = {}, None
        if not named:
            problem = "lost" if camera in self._ever_named else "unnamed"
        elif derived_body is not None and derived_body.shoulder_speed is not None \
                and derived_body.shoulder_speed > SCAN_STILL:
            problem = "moving"
        elif kind == SCALE:
            problem = framing(raw)
            per_pixel = marker_cm_per_pixel(frame) if problem is None and frame is not None else None
            if problem is None and per_pixel is None:
                problem = "marker"
            elif problem is None:
                outline = [y * raw.camera.height for _, y in body.outline]
                found = {"height_cm": (max(outline) - min(outline)) * per_pixel}
                problem = front(raw, found["height_cm"])[1]  # standing as for the scan
        elif kind == FRONT:
            found, problem = front(raw, self.height_cm)
            if problem is None and derived_body is not None:
                found.update(values(derived_body))
        else:
            found, problem = side(raw, self.height_cm)
        if problem is None and body.source_timestamp_ns != self._last[camera]:
            self._last[camera] = body.source_timestamp_ns
            store = self.readings.setdefault((camera, kind), {})
            for name, value in found.items():
                store.setdefault(name, []).append(value)
            if all(len(store.get(name, [])) >= SCAN_READINGS for name in _NEEDS[kind]) \
                    and not self._steady(camera, kind):
                problem = "unsettled"
        if problem is not None:
            self._advise(advice(problem, self._spoken[camera]), now)

    def _steady(self, camera, kind):
        store = self.readings.get((camera, kind), {})
        return all(_steady(store.get(name, [])) for name in _NEEDS[kind])

    def _done(self, now):
        """Every camera in the step steady, and two views agreeing; on disagreement both start again."""
        if not all(self._steady(camera, kind) for camera, kind in self.step.views):
            return False
        if {FRONT, SIDE} <= {kind for _, kind in self.step.views}:
            gap = self._result(False).agreement()
            if gap is not None and gap > SCAN_AGREE:
                for view in self.step.views:
                    self.readings.pop(view, None)
                self._advise(advice("disagree", ""), now)
                return False
        return True

    def _advise(self, text, now):
        said, when = self._said
        if text != said and now - when >= SCAN_SAY_S or now - when >= SCAN_REPEAT_S:
            self._said = (text, now)
            self._pending.append(text)

    def _result(self, finished, missing=()):
        return ScanResult(self.name, self.readings, finished, list(missing), self.height_cm, self._scale)

    def confirmation(self):
        """What she got in the step just done, in centimetres."""
        step = self.step
        if step.key == "scale":
            camera = step.views[0][0]
            return (f"I've got your height from the marker on {self._spoken[camera]}: {self.height_cm:.0f} "
                    "centimetres. Tell me your height some time, say, my height is, and the centimetres, and "
                    "I'll use that instead of the card.")
        result = self._result(False)
        sizes = result.sizes()
        names = ("shoulder_width", "chest_width", "waist_width", "hip_width") if step.key == "front" else \
            ("shoulder_width", "chest_circ", "waist_circ", "hip_circ", "thigh_circ")
        said = [_said(name, sizes[name][0]) for name in names if name in sizes]
        cameras = " and ".join(self._spoken[camera] for camera, _ in step.views)
        text = f"I've got {step.said}, on {cameras}" + (": " + ", ".join(said) if said else "") + "."
        gap = result.agreement()
        if step.key == "both" and gap is not None:
            text += f" The two cameras agreed within {gap * 100:.1f}%."
        return text

    def tick(self, now):
        """Move on when the step is done. Returns what Ruby should say."""
        if self.result is None and self._done(now):
            if self.step.key == "scale":
                found = self.readings.get((self.step.views[0][0], SCALE), {}).get("height_cm", [])
                self.height_cm, self._scale = statistics.median(found[-SCAN_READINGS:]), "marker"
            text = self.confirmation()
            self._said = (None, float("-inf"))
            if self._at + 1 < len(self._steps):
                self._at += 1
                text += f" {self.step.say}"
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
        missing = [] if finished else [step.key for step in self._steps[self._at:]]
        self.result = self._result(finished, missing)


def _missing_words(result):
    said = {"scale": "your height", "both": "the front and side views", "front": "the front view",
            "side": "the side view"}
    return ", ".join(said[key] for key in result.missing)


def closing_words(result, saved_where, tapes=None):
    """What Ruby says at the end: the main sizes, what is doubtful or not done, and where it is kept."""
    sizes = result.sizes()
    if not sizes:
        return (f"I couldn't measure you this time, {result.name}. Nothing was saved. We can try again: "
                "say do a body scan.")
    text = f"Done, {result.name}. "
    trusted, doubtful = kept(result, tapes)
    main = [_said(name, trusted[name][0]) for name in ("height", "chest_circ", "waist_circ", "hip_circ")
            if name in trusted]
    if main:
        text += "Your " + ", ".join(main) + ". "
    if doubtful:
        text += (f"{len(doubtful)} {'size looks' if len(doubtful) == 1 else 'sizes look'} wrong, so I kept "
                 f"{'it' if len(doubtful) == 1 else 'them'} apart: " + ", ".join(SAID[name] for name in doubtful)
                 + ". ")
    if not tapes:
        text += ("Nothing is checked against a tape measure yet: tell me yours, such as, my waist is 86 "
                 "centimetres, and I'll check every scan against it. ")
    if result.missing:
        text += f"We stopped before {_missing_words(result)}. "
    return text + saved_where


def note_block(result, spoken, day, tapes=None):
    """The Markdown for the person's note in the Family tree: every size in centimetres, with its check."""
    lines = [f"## Body scan, {day}", "",
             "Measured by Ruby with the cameras: the whole body in each picture, front and side at once. Estimates: "
             "a description of a body, not a health result. Circumferences are ellipses around a width and a "
             "depth; clothes add to them.", ""]
    views = [f"{spoken[camera]} ({view})" for (camera, view), seen in result.readings.items() if seen]
    lines.append("Cameras: " + ", ".join(views) + ".")
    if result.scale_words():
        lines.append(f"Scale: {result.scale_words()}.")
    gap = result.agreement()
    if gap is not None:
        lines.append(f"The two cameras agreed within {gap * 100:.1f}%.")
    if result.missing:
        lines.append(f"Not done: {_missing_words(result)}.")
    sizes = result.sizes()
    lines += [""]
    if sizes:
        found = checks(sizes, result.height_cm, tapes)
        lines += ["| Measurement | Middle | Range | Readings | Check |", "| --- | --- | --- | --- | --- |"]
        for name, (middle, low, high, count) in sizes.items():
            status, why = found[name]
            lines.append(f"| {SAID[name]} | {middle:.1f} cm | {low:.1f}–{high:.1f} cm | {count} | {status}: {why} |")
    else:
        lines.append("No scale this time: no centimetres were kept.")
    return "\n".join(lines) + "\n"
