"""Where each camera sits, and how a person sits upright as each camera sees them (owner, 6 December 2026).

Every pose rule (observations.py, drop.py, posture.py, hand_signs.py) was set from takes filmed
from the front. From the side a forward fall looks like a sideways tilt to them: in the side take
of 6 December "lean" fired and "drop" did not. So a rule reads only the view it was set for. From
any other view, or through a camera whose place he has not said, its inputs are unavailable,
never a reading.

The place: he tells Ruby once ("the Kreo is on my right"), and it is kept per camera, as the
camera with gesture control is. It is never guessed. A shoulder line turned VIEW_SIDE_YAW_DEG or
more from the camera looks like a side view, and Ruby asks when that disagrees with what he said.

Calibration: "Ruby, calibrate the cameras". He sits upright for CALIBRATE_S, and the camera that
reads his body keeps his middle values. The front rules then read each measurement shifted by the
difference between this upright and the upright they were set at (FRONT_UPRIGHT), so the
thresholds keep their evidence and a camera moved a little matters less. Kept in the login
Keychain, one item per enrolled person, deleted with their face. Visitors get none.

    .venv/bin/python -m gesture_control.views                 where each camera is
    .venv/bin/python -m gesture_control.views kreo right      front, left, right or high
    .venv/bin/python -m gesture_control.views kreo --clear
"""

import dataclasses
import json
import math
import statistics
import sys
import threading
from pathlib import Path

from gesture_control.cameras import CHOICE_PATH, _load, _save, spoken
from gesture_control.config import CAMERAS, FRONT_UPRIGHT, VIEW_MIN_READINGS, VIEW_SIDE_YAW_DEG
from gesture_control.face_id import keychain_delete, keychain_read, keychain_write

VIEWS_PATH = CHOICE_PATH.parent / "camera_views.json"
KEYCHAIN_SERVICE = "GestureLayer Upright"

FRONT = "front"
VIEWS = {FRONT: "in front of you", "left": "on your left", "right": "on your right", "high": "high in a corner"}
SIDES = ("left", "right")
# Recordings made before cameras were read by name (camera:0), and V1's, came from the Mac's own
# camera, the only one there was, and every take was filmed from the front at the desk.
_FRONT_SOURCES = ("camera:0", "v1-recording")


def views(path=None):
    """{camera: view} for the cameras he has placed."""
    return {camera: view for camera, view in _load(Path(path or VIEWS_PATH)).items()
            if camera in CAMERAS and view in VIEWS}


def place(camera, view, path=None):
    """Keep where `camera` is, or forget it with None."""
    placed = views(path)
    if view is None:
        placed.pop(camera, None)
    else:
        placed[camera] = view
    _save(placed, Path(path or VIEWS_PATH), "camera places")


def recorded_view(source_name):
    """The view of a recording with no place recorded: front for the Mac's camera before cameras
    were read by name, otherwise None (unknown)."""
    return FRONT if source_name in _FRONT_SOURCES else None


def shoulder_yaw(body):
    """How far the shoulder line is turned from facing the camera, 0 to 90 degrees, from the pose
    model's 3D points. None without both shoulders in 3D."""
    if body is None or not body.valid or not body.world_joints:
        return None
    joints = {joint.name: joint.landmark for joint in body.world_joints}
    left, right = joints.get("left_shoulder"), joints.get("right_shoulder")
    if left is None or right is None or left.z is None or right.z is None:
        return None
    return math.degrees(math.atan2(abs(left.z - right.z), abs(left.x - right.x)))


def looks(yaw):
    """"side" or "front" for a middle shoulder yaw, None without one."""
    if yaw is None:
        return None
    return "side" if yaw >= VIEW_SIDE_YAW_DEG else FRONT


def _up(words):
    return words[0].upper() + words[1:]


def place_words(camera, view):
    words = f"Got it, sir: {spoken(camera)} is {VIEWS[view]}."
    if view != FRONT:
        words += " My posture rules are set from the front, so I won't read your posture through it yet."
    return words


def where_words(placed, cameras=None):
    """Ruby's answer to "where is the Kreo" (one camera) or "where are the cameras" (None)."""
    asked = cameras or tuple(CAMERAS)
    said = [f"{spoken(camera)} is {VIEWS[placed[camera]]}" if camera in placed
            else f"you haven't told me where {spoken(camera)} is" for camera in asked]
    return _up("; ".join(said)) + ", sir."


def check_words(camera, view, yaw):
    """What Ruby says after looking through `camera` for a while, or None when it agrees with
    what he said. `view`: where he said it is, or None."""
    seen = looks(yaw)
    tell = (f"Tell me where it is: say, Ruby, {spoken(camera)} is in front of me, on my left, on my right, "
            "or high in the corner.")
    if view is None:
        lead = (f"I don't know where {spoken(camera)} is yet, sir" if seen is None
                else f"{_up(spoken(camera))} looks like a {'side' if seen == 'side' else 'front'} view, sir, "
                     "but you haven't told me where it is")
        return f"{lead}. {tell} Until then I won't read your posture through it."
    if seen == "side" and view == FRONT:
        return (f"{_up(spoken(camera))} looks like a side view, sir, but you told me it's in front of you. "
                f"Is it on your left or your right? {tell}")
    if seen == FRONT and view in SIDES:
        return (f"{_up(spoken(camera))} looks like a front view, sir, but you told me it's {VIEWS[view]}. "
                f"Is it in front of you? {tell}")
    return None


def view_line(camera, view, calibrated):
    """One line for the screen: where the camera is, and whether the pose rules read it."""
    if view is None:
        return f"View: {spoken(camera)}, place not told · pose rules unavailable"
    if view != FRONT:
        return f"View: {spoken(camera)} {VIEWS[view]} · front pose rules unavailable"
    return f"View: {spoken(camera)} {VIEWS[view]} · pose rules on{', calibrated' if calibrated else ''}"


class Look:
    """A camera looked at for a while: its middle shoulder yaw and, for calibration, the middle of
    each upright measurement. One owner: the camera loop."""

    def __init__(self, camera, started, *, person=None):
        self.camera, self.started, self.person = camera, started, person
        self._yaw = []
        self._upright = {field: [] for field in FRONT_UPRIGHT}

    def add(self, raw_body, derived_body):
        yaw = shoulder_yaw(raw_body)
        if yaw is not None:
            self._yaw.append(yaw)
        if derived_body is not None:
            for field, seen in self._upright.items():
                value = getattr(derived_body, field)
                if value is not None:
                    seen.append(value)

    def yaw(self):
        return statistics.median(self._yaw) if len(self._yaw) >= VIEW_MIN_READINGS else None

    def upright(self):
        """{field: middle value}, or None when a field had too few readings."""
        if any(len(seen) < VIEW_MIN_READINGS for seen in self._upright.values()):
            return None
        return {field: round(statistics.median(seen), 4) for field, seen in self._upright.items()}


def shifted(derived, upright):
    """`derived` with its body measurements moved from this upright onto FRONT_UPRIGHT. The raw
    landmarks and the recorded derived frame are untouched: this copy is for the rules only."""
    body = derived.body
    if upright is None or body is None:
        return derived
    moved = {field: getattr(body, field) - (upright[field] - FRONT_UPRIGHT[field])
             for field in FRONT_UPRIGHT if getattr(body, field) is not None and field in upright}
    return dataclasses.replace(derived, body=dataclasses.replace(body, **moved))


class KeychainUprights:
    """Each enrolled person's upright, per camera, in the login Keychain: {camera: {field: value}}."""

    def __init__(self, service=KEYCHAIN_SERVICE):
        self._service = service

    def load(self, name):
        try:
            stored = json.loads(keychain_read(self._service, name) or "{}")
        except ValueError:
            return {}
        if not isinstance(stored, dict):
            return {}
        return {camera: values for camera, values in stored.items()
                if camera in CAMERAS and isinstance(values, dict) and set(values) == set(FRONT_UPRIGHT)}

    def save(self, name, uprights):
        keychain_write(self._service, name, json.dumps(uprights, sort_keys=True))

    def forget(self, name):
        keychain_delete(self._service, name)


class Uprights:
    """Every enrolled person's uprights. Read at start, never on the camera loop; `keep` saves on a
    thread of its own."""

    def __init__(self, store, names=()):
        self._store = store
        self._lock = threading.Lock()
        self._kept = {name: store.load(name) for name in names}

    def of(self, person, camera):
        """`person`'s upright through `camera`, or None (nobody named, or not calibrated there)."""
        if person is None:
            return None
        with self._lock:
            return self._kept.get(person, {}).get(camera)

    def keep(self, person, camera, upright):
        with self._lock:
            mine = dict(self._kept.get(person, {}), **{camera: upright})
            self._kept[person] = mine
        threading.Thread(target=self._save, args=(person, mine), name="uprights", daemon=True).start()

    def _save(self, person, uprights):
        try:
            self._store.save(person, uprights)
        except OSError as error:
            print(f"The calibration was not saved: {error}", flush=True)

    def forget(self, person):
        with self._lock:
            self._kept.pop(person, None)
        self._store.forget(person)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(where_words(views()))
        return 0
    camera, rest = argv[0], argv[1:]
    if camera not in CAMERAS or len(rest) != 1 or rest[0] not in (*VIEWS, "--clear"):
        print(f"Use: python -m gesture_control.views kreo {'|'.join(VIEWS)}   or   kreo --clear")
        return 2
    place(camera, None if rest[0] == "--clear" else rest[0])
    print(where_words(views(), (camera,)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
