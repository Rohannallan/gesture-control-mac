"""The body scan's engine (docs/identity/SCAN_SOP.md; owner, 7 and 8 December 2026).

It runs the procedure and needs no one to run it: it reads the camera's pictures and gives back
the words of each instruction. Ruby may say them, a screen may show them; the steps are the same.

The stations, in order (§4): the marker, only for someone whose height is not known; then the
front and the side; then he steps out of view and back, and the front and side again. Two passes
(owner, 8 December 2026: "always two passes"): a size is kept only if both agree (body_check.py).

One size, one job (§5): each size collects its own readings from the pictures that show what it
needs (body_measure.py), and is settled when its newest SCAN_READINGS readings agree within
SCAN_SETTLE (or SCAN_SETTLE_CM). A station ends when every size in it has settled. A size that
has not settled SCAN_STUCK_S after the last one did is given up with the reason it was refused
most, so one size never holds the scan; "skip" gives the rest up at once, "redo" starts the
station again, and "stop the scan" ends it keeping what has settled.

A problem is said only after it has held SCAN_PROBLEM_S; the same words are said again only after
SCAN_REPEAT_S, different ones after SCAN_SAY_S, and "Ruby, wait" keeps everything back for
SCAN_HUSH_S while the scan goes on measuring.

A reading counts only while the camera has the person's name: its face check named them with the
body beside the face (continuity.belongs), or a link named them, and a body has been in view since
with no gap longer than SCAN_GAP_S.

The picture each size settled on is handed to `pictures` (scan_pictures.py), which keeps it until
the scan is saved.

The sizes are estimates from the camera: a description of a body, never a health result. One
owner: the camera loop. Saving happens off it.

Replay a recorded scan: python -m gesture_control.body_scan --replay FOLDER --name NAME --height CM
"""

import argparse
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

from gesture_control.body_check import BUILT, DOUBTFUL, NOT_MEASURED, PAIRED, verdicts
from gesture_control.body_measure import PLACES, SIDES, ellipse, front, holds, look, scale_of, side, turned
from gesture_control.body_profile import summarise, values
from gesture_control.config import (SCAN_AWAY_S, SCAN_GAP_S, SCAN_HUSH_S, SCAN_PROBLEM_S, SCAN_READINGS,
                                    SCAN_REPEAT_S, SCAN_SAY_S, SCAN_SETTLE, SCAN_SETTLE_CM, SCAN_STILL, SCAN_STUCK_S,
                                    SCAN_TURN_S, SCAN_VISIBLE)
from gesture_control.continuity import belongs
from gesture_control.scale import marker_cm_per_pixel

FRONT, SIDE, SCALE, AWAY = "front", "side", "scale", "away"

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
_FRONT_JOBS = ("shoulder_width", "hip_joint_width", "torso", "shoulder_joint_h",
               *(f"{s}_{part}" for part in PAIRED for s in SIDES), "hand", "head_width", "neck_width",
               *(f"{place}_width" for place in PLACES))
_SIDE_JOBS = ("side_shoulder_h", "head_depth", "neck_depth", "foot")
_AT = {f"{place}_width": f"{place}_h" for place in PLACES}  # a line's height, read with its width
_POSE = ("arms out from your sides like an A, about a hand's width from your hips, and your feet hip-width "
         "apart. Close-fitting clothes give the truest sizes.")


@dataclass(frozen=True)
class Station:
    key: str  # FRONT, SIDE, AWAY or SCALE
    run: int  # the pass, 1 or 2; 0 for the marker
    say: str  # the instruction as the station starts


def _stations(camera, spoken, told):
    said = spoken[camera]
    stations = [] if told else [Station(SCALE, 0, (
        f"First, your height. Stand where {said} sees you from head to feet, and hold the marker card flat "
        "against your chest, the printed square facing it."))]
    stations += [
        Station(FRONT, 1, f"Stand facing {said}, far enough back that it sees you from head to feet. Hold your "
                          f"{_POSE} Then hold still."),
        Station(SIDE, 1, f"Now turn so your left side faces {said}. Keep your arms and feet as they are, and hold "
                         "still."),
        Station(AWAY, 2, "Now the second pass, to check every size. Step out of view for a moment, then come back "
                         "to the same place."),
        Station(FRONT, 2, f"Face {said} again, in the same pose, and hold still."),
        Station(SIDE, 2, f"And turn your left side to {said} again, and hold still."),
    ]
    return stations


def _capital(text):
    return text[:1].upper() + text[1:]


def advice(key, camera):
    """The words for a problem key, naming the camera as said aloud."""
    named = _capital(camera)
    return {
        "absent": f"Step into view of {camera}.",
        "sideways": f"{named}'s picture is on its side. I'm turning it upright.",
        "unnamed": f"Look at {camera} for a moment, so it can see your face.",
        "lost": f"I've lost track of you on {camera}. Look at it for a moment.",
        "head cut": f"{named} can't see the top of your head. Step back a little, or raise it, keeping it level.",
        "feet cut": f"{named} can't see your feet. Step back a little, or lower it, keeping it level.",
        "not seen": f"Make sure all of you is in view of {camera}, with nothing in front of you.",
        "pose": f"Hold your {_POSE}",
        "bent": "Keep your arms and legs straight.",
        "arms touching": "Move your arms a little further from your body.",
        "feet together": "Stand with your feet hip-width apart, so I can see between your legs.",
        "square": f"Face {camera} straight on.",
        "turn": f"{named} should see you side on. Stand with your left side to it.",
        "moving": "Good. Now hold still for a moment.",
        "unsettled": "Hold still a little longer. The readings are still changing.",
        "marker": f"I can't see the marker yet. Hold the card flat against your chest, the printed square facing "
                  f"{camera}.",
        "step out": f"Step out of view of {camera} for a moment, then come back.",
    }[key]


_WHY = {  # a reason a size was given up, as said
    "not seen": "it wasn't in view", "pose": "your arms weren't in the A-pose", "bent": "an elbow or knee was bent",
    "arms touching": "your arms touched your body", "feet together": "your legs were together",
    "head cut": "the top of your head was cut off", "feet cut": "your feet were cut off",
    "unsteady": "the readings never settled", "no line": "the front view didn't find its line",
}


@dataclass(frozen=True)
class Settled:
    """A size settled in one pass, in centimetres: its newest SCAN_READINGS readings."""

    middle: float
    low: float  # 10th percentile
    high: float  # 90th percentile
    count: int
    at: float  # the line's height above the soles, for a width found on a line; else None
    first_ns: int  # the readings' pictures, by their source timestamps
    last_ns: int


class _Job:
    """One size's readings in one station."""

    def __init__(self):
        self.readings = []  # (source ns, value, line height or None)
        self.why = Counter()  # what refused it
        self.settled = None
        self.given_up = None  # why

    @property
    def done(self):
        return self.settled is not None or self.given_up is not None

    def add(self, ns, value, at):
        """Add a reading; True when it settles the size."""
        self.readings.append((ns, value, at))
        newest = self.readings[-SCAN_READINGS:]
        if len(newest) < SCAN_READINGS:
            return False
        ordered = sorted(value for _, value, _ in newest)
        middle = statistics.median(ordered)
        low, high = ordered[int(0.1 * (len(ordered) - 1))], ordered[int(0.9 * (len(ordered) - 1))]
        if high - low > max(SCAN_SETTLE * abs(middle), SCAN_SETTLE_CM):
            return False
        lines = [line for _, _, line in newest if line is not None]
        self.settled = Settled(middle, low, high, len(newest), statistics.median(lines) if lines else None,
                               newest[0][0], newest[-1][0])
        return True

    def give_up(self):
        self.given_up = self.why.most_common(1)[0][0] if self.why else "unsteady" if self.readings else "not seen"


def _seen_joint(body, name):
    joint = next((joint for joint in body.joints if joint.name == name), None)
    return joint is not None and joint.landmark is not None and (joint.landmark.visibility or 0.0) >= SCAN_VISIBLE


@dataclass
class ScanResult:
    """What the scan measured, pass by pass."""

    name: str
    camera: str
    runs: dict  # {1: {size: Settled}, 2: {...}}; the paired lengths per side, "left_thigh"
    missing: dict  # {1: {size: why given up}, 2: {...}}
    metres: dict  # {profile field: [values]} in the pose model's metres, for the measured figure
    finished: bool
    not_done: list = field(default_factory=list)  # stations not reached, "side 1"
    height_cm: float = None
    scale: str = None  # "told" or "marker"

    def summary(self):
        """{profile field: [middle, low, high, count]} in the pose model's metres (body_profile.FIELDS)."""
        return summarise(self.metres)

    def pass_sizes(self, run):
        """({size: [middle, low, high, count]}, {paired size: (left, right)}) of one pass, in centimetres."""
        settled = self.runs.get(run, {})
        sizes = {name: [s.middle, s.low, s.high, s.count] for name, s in settled.items() if name in SAID}
        pairs = {}
        for part in PAIRED:
            found = [settled[f"{s}_{part}"] for s in SIDES if f"{s}_{part}" in settled]
            if found:
                sizes[part] = [sum(s.middle for s in found) / len(found), min(s.low for s in found),
                               max(s.high for s in found), min(s.count for s in found)]
            if len(found) == 2:
                pairs[part] = (found[0].middle, found[1].middle)
        for size, (a, b) in BUILT.items():
            if a in sizes and b in sizes:
                join = ellipse if size.endswith("_circ") else (lambda x, y: x + y)
                sizes[size] = [join(sizes[a][i], sizes[b][i]) for i in range(3)] + [min(sizes[a][3], sizes[b][3])]
        return sizes, pairs

    def agreement(self, run):
        """How far apart the front and side views put the shoulders above the soles in a pass, as a
        fraction; None without both. Information only: the pose model puts the shoulder joints higher
        side on (docs/experiments/2026-12-08-scan-view-agreement.md), and each picture has its own scale."""
        settled = self.runs.get(run, {})
        if "shoulder_joint_h" not in settled or "side_shoulder_h" not in settled:
            return None
        a, b = settled["shoulder_joint_h"].middle, settled["side_shoulder_h"].middle
        return abs(a - b) / max(a, b)

    def sizes(self):
        """{size: [middle, low, high, count]} in centimetres, the passes together. Empty without a scale."""
        if not self.height_cm:
            return {}
        passes = [self.pass_sizes(run)[0] for run in (1, 2)]
        found = {}
        for size in SIZES:
            entries = [sizes[size] for sizes in passes if size in sizes]
            if entries:
                found[size] = [sum(e[0] for e in entries) / len(entries), min(e[1] for e in entries),
                               max(e[2] for e in entries), sum(e[3] for e in entries)]
        return {"height": [self.height_cm] * 3 + [1], **found} if found else {}

    def verdicts(self, tapes=None):
        """{size: (status, why)}: body_check.verdicts over both passes."""
        runs, sides = [], []
        for run in (1, 2):
            sizes, pairs = self.pass_sizes(run)
            runs.append({size: entry[0] for size, entry in sizes.items()})
            sides.append(pairs)
        missing = {}
        for run in (1, 2):
            for name, why in self.missing.get(run, {}).items():
                missing.setdefault(name.removeprefix("left_").removeprefix("right_"), _WHY.get(why, why))
        for size, parts in BUILT.items():
            if not any(size in run for run in runs) and any(part in missing for part in parts):
                missing.setdefault(size, "a part of it was not measured")
        return verdicts(runs, self.height_cm, tapes, sides, {size: why for size, why in missing.items() if size in SAID})

    def scale_words(self):
        if self.scale == "marker":
            return f"the printed marker, which gave a height of {self.height_cm:.0f} cm"
        if self.scale == "told":
            return f"the told height, {self.height_cm:.0f} cm, top of the head to the soles"
        return None


def kept(result, tapes=None):
    """(sizes kept as measurements, doubtful sizes), each {size: [middle, low, high, count]} in cm."""
    sizes = result.sizes()
    found = result.verdicts(tapes) if sizes else {}
    trusted = {name: entry for name, entry in sizes.items() if found[name][0] not in (DOUBTFUL, NOT_MEASURED)}
    return trusted, {name: entry for name, entry in sizes.items() if found[name][0] == DOUBTFUL}


class BodyScan:
    """One person's scan on `camera`, the one that sees the whole body. `spoken`: how each camera is
    said aloud. `told_height_cm`: the height they told Ruby, or None. `pictures`: where the picture
    each size settled on is kept (scan_pictures.ScanPictures), or None."""

    def __init__(self, name, camera, spoken, now, told_height_cm=None, pictures=None):
        self.name = name
        self.camera = camera
        self._spoken = spoken
        self._pictures = pictures
        self._stations = _stations(camera, spoken, told_height_cm)
        self._at = 0
        self._named = self._ever_named = False
        self._seen_at = None  # when a body was last in view
        self._upright_at = now  # when an upright body was last in view
        self._last = None  # the newest picture counted
        self.height_cm = told_height_cm
        self._scale_kind = "told" if told_height_cm else None
        self.runs, self.missing, self.metres = {1: {}, 2: {}}, {1: {}, 2: {}}, defaultdict(list)
        self._said = (None, float("-inf"))
        self._hushed_until = float("-inf")
        self._pending = [f"Let's measure you, {name}. I'll use {spoken[camera]}, and I need all of you in view. "
                         f"{self.station.say}"]
        self.result = None
        self._open(now)

    @property
    def station(self):
        return self._stations[self._at]

    def _open(self, now):
        """Start the current station."""
        station = self.station
        self._jobs = {}
        self._scale = None  # the last whole picture's scale, held a moment (body_measure.holds)
        self._progress_at = now
        self._problem = (None, now)
        self._gone_at, self._back = None, False
        if station.key == SCALE:
            self._jobs = {"height_cm": _Job()}
        elif station.key == FRONT:
            self._jobs = {name: _Job() for name in _FRONT_JOBS}
        elif station.key == SIDE:
            self._jobs = {name: _Job() for name in _SIDE_JOBS}
            lines = self._lines()
            for place in PLACES:
                if place in lines:
                    self._jobs[f"{place}_depth"] = _Job()
                else:
                    self.missing[station.run][f"{place}_depth"] = "no line"

    def _lines(self):
        """{place: height above the soles} of the lines this pass's front found."""
        settled = self.runs[self.station.run]
        return {place: settled[f"{place}_width"].at for place in PLACES if f"{place}_width" in settled}

    def needs_turn(self, camera, now):
        """Whether `camera` is the scan's and has shown no upright body for SCAN_TURN_S: perhaps it
        stands on its side."""
        return self.result is None and camera == self.camera and now - self._upright_at >= SCAN_TURN_S

    def turned(self, now):
        """The picture was just turned upright: give it SCAN_TURN_S before trying again."""
        self._upright_at = now

    def _follow(self, now, raw, face_name, linked):
        """Whether the camera has the name now: named by its own face check, or linked, then a body
        followed since."""
        confirmed = face_name == self.name and (linked or belongs(raw))
        if face_name is not None and face_name != self.name:
            self._named = False
        elif confirmed:
            self._named = self._ever_named = True
        if raw.body is not None and any(_seen_joint(raw.body, f"{s}_{j}") for s in SIDES for j in ("shoulder", "hip")):
            if self._seen_at is not None and now - self._seen_at > SCAN_GAP_S and not confirmed:
                self._named = False
            self._seen_at = now
        elif self._seen_at is None or now - self._seen_at > SCAN_GAP_S:
            self._named = False
        return self._named

    def see(self, camera, now, raw, derived_body, face_name, frame=None, linked=False):
        """One fresh reading from `camera`; any camera but the scan's is ignored. `face_name`: whom its
        face check names now, or None; `linked`: that name came from another camera or the voice.
        `frame`: the picture, for the marker and for the pictures kept."""
        if self.result is not None or camera != self.camera:
            return
        view, problem = look(raw)
        if view is not None:
            self._upright_at = now
        named = self._follow(now, raw, face_name, linked)
        if self.station.key == AWAY:
            problem = self._away(now, view)
        elif problem is None and not named:
            problem = "lost" if self._ever_named else "unnamed"
        elif problem is None and derived_body is not None and derived_body.shoulder_speed is not None \
                and derived_body.shoulder_speed > SCAN_STILL:
            problem = "moving"
        elif problem is None and raw.body.source_timestamp_ns != self._last:
            self._last = raw.body.source_timestamp_ns
            problem = self._measure(now, raw, view, derived_body, frame)
        self._show(problem, now)

    def _away(self, now, view):
        """Between the passes: out of view for SCAN_AWAY_S, then back."""
        if self._back:
            return None
        if view is None:
            self._gone_at = now if self._gone_at is None else self._gone_at
            return None
        if self._gone_at is not None and now - self._gone_at >= SCAN_AWAY_S:
            self._back = True
            return None
        self._gone_at = None
        return "step out"

    def _measure(self, now, raw, view, derived_body, frame):
        """This picture's readings for the station's sizes; the problem to say, or None."""
        key = self.station.key
        if key == SCALE:
            _, problem = scale_of(view, 1.0, now)
            if problem is not None:
                return problem
            per = marker_cm_per_pixel(frame) if frame is not None else None
            if per is None:
                return "marker"
            return self._record(now, raw, {"height_cm": (view.shape.bottom - view.shape.top) * per}, {}, frame)
        if (key == FRONT) == turned(view):
            return "square" if key == FRONT else "turn"
        scale, problem = scale_of(view, self.height_cm, now)
        if scale is not None:
            self._scale = scale
        elif holds(self._scale, view, now):
            scale = self._scale
        else:
            return problem
        if key == FRONT:
            sizes, refused = front(view, scale)
            if derived_body is not None:
                for name, value in values(derived_body).items():
                    self.metres[name].append(value)
        else:
            sizes, refused = side(view, scale, self._lines())
        return self._record(now, raw, sizes, refused, frame)

    def _record(self, now, raw, sizes, refused, frame):
        ns, why = raw.body.source_timestamp_ns, Counter()
        for name, job in self._jobs.items():
            if job.done:
                continue
            if name in sizes:
                if job.add(ns, sizes[name], sizes.get(_AT.get(name))):
                    self._progress_at = now
                    if frame is not None and self._pictures is not None:
                        self._pictures.keep(f"{self.station.key} {self.station.run} {name}", frame)
            elif name in refused:
                job.why[refused[name]] += 1
                why[refused[name]] += 1
        if why:
            return why.most_common(1)[0][0]
        if any(not job.done and len(job.readings) >= SCAN_READINGS for job in self._jobs.values()):
            return "unsettled"
        return None

    def _show(self, problem, now):
        """Say a problem once it has held SCAN_PROBLEM_S."""
        key, since = self._problem
        if problem != key:
            self._problem = (problem, now)
        elif problem is not None and now - since >= SCAN_PROBLEM_S:
            self._advise(advice(problem, self._spoken[self.camera]), now)

    def _advise(self, text, now):
        said, when = self._said
        if now < self._hushed_until:
            return
        if text != said and now - when >= SCAN_SAY_S or now - when >= SCAN_REPEAT_S:
            self._said = (text, now)
            self._pending.append(text)

    def hush(self, now):
        """"Ruby, wait": nothing said for SCAN_HUSH_S. The scan goes on measuring."""
        self._hushed_until = now + SCAN_HUSH_S
        self._pending = []

    def _station_done(self, now):
        if self.station.key == AWAY:
            return self._back
        open_jobs = [job for job in self._jobs.values() if not job.done]
        if not open_jobs:
            return True
        if len(open_jobs) < len(self._jobs) and now - self._progress_at >= SCAN_STUCK_S:
            for job in open_jobs:
                job.give_up()
            return True
        return False

    def skip(self):
        """Give up the station's sizes not yet settled; the station ends at the next tick."""
        for job in self._jobs.values():
            if not job.done:
                job.give_up()
        if self.station.key == AWAY:
            self._back = True

    def redo(self, now):
        """Start the station again."""
        self._open(now)

    def _close(self):
        """Keep what the station measured; what is said of it."""
        station = self.station
        if station.key == SCALE:
            self.height_cm, self._scale_kind = self._jobs["height_cm"].settled.middle, "marker"
            return (f"I've got your height from the marker: {self.height_cm:.0f} centimetres. Tell me your height "
                    "some time, say, my height is, and the centimetres, and I'll use that instead of the card.")
        if station.key == AWAY:
            return "Welcome back."
        for name, job in self._jobs.items():
            if job.settled is not None:
                self.runs[station.run][name] = job.settled
            else:
                self.missing[station.run][name] = job.given_up
        missed = {SAID[size]: _WHY.get(job.given_up, job.given_up) for name, job in self._jobs.items()
                  if job.given_up and (size := name.removeprefix("left_").removeprefix("right_")) in SAID}
        text = f"{_capital(station.key)} done."
        if missed:
            text += " I couldn't get " + "; ".join(f"your {size}: {why}" for size, why in missed.items()) + "."
        return text

    def tick(self, now):
        """Move on when the station is done. Returns what to say."""
        if self.result is None and self._station_done(now):
            text = self._close()
            self._said = (None, float("-inf"))
            if self._at + 1 < len(self._stations):
                self._at += 1
                self._open(now)
                text += f" {self.station.say}"
            else:
                self._finish(True)
            self._pending.append(text)
        if now < self._hushed_until:
            return []
        said, self._pending = self._pending, []
        return said

    def stop(self):
        """End early, keeping what has settled."""
        if self.result is None:
            if self.station.key in (FRONT, SIDE):
                for name, job in self._jobs.items():
                    if job.settled is not None:
                        self.runs[self.station.run][name] = job.settled
            self._finish(False)

    def _finish(self, finished):
        not_done = [] if finished else [f"{s.key} {s.run}" if s.run else s.key for s in self._stations[self._at:]]
        self.result = ScanResult(self.name, self.camera, self.runs, self.missing, dict(self.metres), finished,
                                 not_done, self.height_cm, self._scale_kind)


def closing_words(result, saved_where, tapes=None):
    """What is said at the end: the main sizes, what did not pass, and where it is kept."""
    sizes = result.sizes()
    if not result.finished:
        return (f"We stopped before the second pass was done, {result.name}, so no size was measured twice. "
                "I haven't saved anything, and your last scan stays as it was.")
    if not sizes:
        return (f"I couldn't measure you this time, {result.name}. Nothing was saved. We can try again: "
                "say do a body scan.")
    text = f"Done, {result.name}. "
    trusted, doubtful = kept(result, tapes)
    main = [f"{SAID[name]} {trusted[name][0]:.0f} centimetres" for name in ("height", "chest_circ", "waist_circ",
                                                                            "hip_circ") if name in trusted]
    if main:
        text += "Your " + ", ".join(main) + ". "
    if doubtful:
        text += (f"{len(doubtful)} {'size' if len(doubtful) == 1 else 'sizes'} didn't pass the checks, so I kept "
                 f"{'it' if len(doubtful) == 1 else 'them'} apart. ")
    if not tapes:
        text += ("Nothing is checked against a tape measure yet: tell me yours, such as, my waist is 86 "
                 "centimetres, and I'll check every scan against it. ")
    return text + saved_where


def note_block(result, spoken, day, tapes=None):
    """The Markdown for the person's note in the Family tree: every size, both passes, and its check."""
    lines = [f"## Body scan, {day}", "",
             "Measured with a camera, front then side, twice. Estimates: a description of a body, not a "
             "health result. Circumferences are ellipses around a width and a depth; clothes add to them.", "",
             f"Camera: {spoken[result.camera]}."]
    if result.scale_words():
        lines.append(f"Scale: {result.scale_words()}.")
    for run in (1, 2):
        gap = result.agreement(run)
        if gap is not None:
            lines.append(f"Pass {run}: the front and side views put the shoulders within {gap * 100:.1f}% of each "
                         "other.")
    if result.not_done:
        lines.append(f"Not done: {', '.join(result.not_done)}.")
    sizes = result.sizes()
    lines.append("")
    if not sizes:
        lines.append("No scale this time: no centimetres were kept.")
        return "\n".join(lines) + "\n"
    found = result.verdicts(tapes)
    passes = [result.pass_sizes(run)[0] for run in (1, 2)]
    lines += ["| Measurement | Pass 1 | Pass 2 | Kept | Check |", "| --- | --- | --- | --- | --- |"]
    for name in SIZES:
        if name not in found:
            continue
        status, why = found[name]
        cells = [f"{p[name][0]:.1f} cm" if name in p else "–" for p in passes]
        if name == "height":
            cells = [f"{result.height_cm:.1f} cm"] * 2
        kept_cell = f"{sizes[name][0]:.1f} cm" if name in sizes and status != NOT_MEASURED else "–"
        lines.append(f"| {SAID[name]} | {cells[0]} | {cells[1]} | {kept_cell} | {status}: {why} |")
    return "\n".join(lines) + "\n"


def replay(folder, name, height_cm, camera="camera"):
    """Run a recorded scan's camera through the engine, trusting the recorded face check. Returns
    (the scan, [(seconds in, words said)])."""
    from gesture_control.recording import Frame, Seen, load
    folder = Path(folder)
    recording = load(folder / "watch" if (folder / "watch").exists() else folder)
    scan, said, face, start = None, [], None, None
    for event in recording.events:
        if isinstance(event, Seen):
            face = event.name
            continue
        if not isinstance(event, Frame) or event.raw.body is None:
            continue
        now = event.raw.camera.source_timestamp_ns / 1e9
        if scan is None:
            start, scan = now, BodyScan(name, camera, {camera: "the camera"}, now, height_cm)
        derived = (event.recorded or {}).get("derived", {}).get("body")
        scan.see(camera, now, event.raw, SimpleNamespace(**derived) if derived else None, face)
        said += [(now - start, words) for words in scan.tick(now)]
        if scan.result is not None:
            break
    if scan is not None:
        scan.stop()
    return scan, said


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay a recorded body scan through the scan's engine.")
    parser.add_argument("--replay", required=True, help="the recording's folder")
    parser.add_argument("--name", required=True, help="whose scan it was, as the face check names them")
    parser.add_argument("--height", required=True, type=float, help="their told height in centimetres")
    args = parser.parse_args(argv)
    scan, said = replay(args.replay, args.name, args.height)
    if scan is None:
        print("No body in that recording.")
        return
    for seconds, words in said:
        print(f"{seconds:7.1f} s  {words}")
    result = scan.result
    found = result.verdicts()
    passes = [result.pass_sizes(run)[0] for run in (1, 2)]
    print(f"\nNot done: {', '.join(result.not_done) or 'nothing'}.")
    for run in (1, 2):
        if result.agreement(run) is not None:
            print(f"Pass {run}: the front and side put the shoulders {result.agreement(run) * 100:.1f}% apart.")
    print(f"  {'':34s}{'pass 1':>8s}{'pass 2':>8s}")
    for size in SIZES:
        if size in found:
            cells = "".join(f"{(result.height_cm if size == 'height' else p[size][0]):8.1f}"
                            if size in p or size == "height" else f"{'–':>8s}" for p in passes)
            print(f"  {SAID[size]:34s}{cells}   {found[size][0]}: {found[size][1]}")


if __name__ == "__main__":
    main()
