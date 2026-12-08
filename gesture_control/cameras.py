"""Which camera has gesture control, as the owner chose it, which cameras each face was learnt
through, and Ruby's words for the cameras.

The choice is remembered between runs, so GestureLayer starts on the camera it was left on, and
with the other camera watching or not (combined mode, C3).
capture.py opens cameras; this module only keeps the choice and says it. The faces record holds
names and camera names only; the faceprints stay in the Keychain (face_id.py).
"""

import json
import os
import tempfile
from pathlib import Path

from gesture_control.config import CAMERAS, DEFAULT_CAMERA

CHOICE_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "camera.json"
FACES_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "face_cameras.json"


def _load(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def _save(data, path, what):
    """Write `data` as JSON in one step. A failure is said, and changes nothing now."""
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as output:
            temporary = Path(output.name)
            json.dump(data, output, indent=2, sort_keys=True)
            output.write("\n")
        os.replace(temporary, path)
    except OSError as error:
        print(f"The {what} was not saved: {error}", flush=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def remembered(path=None):
    """The camera gesture control was last given. DEFAULT_CAMERA when nothing usable is saved."""
    control = _load(CHOICE_PATH if path is None else path).get("control")
    return control if control in CAMERAS else DEFAULT_CAMERA


def remembered_both(path=None):
    """Whether the other camera watches (combined mode). True unless he said "use one camera": every
    connected camera opens for every vertical (owner, 8 December 2026: "use all the tools at once")."""
    return _load(CHOICE_PATH if path is None else path).get("both") is not False


def remember(choice, path=None, both=None):
    """Keep `choice`, and `both` unless it is None, for the next run. A failure to save is said,
    and changes nothing now."""
    path = CHOICE_PATH if path is None else path
    _save({"control": choice, "both": remembered_both(path) if both is None else both}, path, "camera choice")


def faces_learnt(name, path=None):
    """The cameras `name`'s face was learnt through. Faces learnt before the record began (6 December
    2026) were all learnt through the Mac's camera, the only one there was."""
    cameras = _load(FACES_PATH if path is None else path).get(name)
    return {camera for camera in cameras if camera in CAMERAS} if isinstance(cameras, list) else {DEFAULT_CAMERA}


def learnt_on(name, camera, path=None):
    """Note that a look of `name` was learnt through `camera`."""
    path = FACES_PATH if path is None else path
    record = _load(path)
    record[name] = sorted(faces_learnt(name, path) | {camera})
    _save(record, path, "faces record")


def forget_faces(name, path=None):
    """Forget which cameras `name`'s face was learnt through, as their faceprints are deleted."""
    path = FACES_PATH if path is None else path
    record = _load(path)
    if record.pop(name, None) is not None:
        _save(record, path, "faces record")


def both_words(control, on):
    """What Ruby says when combined mode starts or stops."""
    if on:
        return (f"Both cameras are on, sir: {spoken(control)} has gesture control and "
                f"{spoken(other(control))} is watching.")
    return f"One camera now, sir: {spoken(control)}."


def unlearnt_words(camera):
    """What Ruby says when the owner's face was never learnt through the camera in use."""
    return (f"I haven't learnt your face through {spoken(camera)} yet, sir, so I may not recognise you. "
            "Face it and say remember my face.")


def spoken(choice):
    """What Ruby calls a camera: "the Kreo webcam"."""
    return CAMERAS[choice][1]


def other(choice):
    """The other known camera."""
    return next(name for name in CAMERAS if name != choice)


def listing(present):
    """The connected known cameras, in words: "the Mac's camera and the Kreo webcam"."""
    names = [spoken(choice) for choice in CAMERAS if choice in present]
    if not names:
        return "no camera I know"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def which_words(control, present, fps=None, running=True, watching=None):
    """Ruby's answer to "which camera": from the cameras in use and the ones connected, nothing else.
    `watching`: the camera watching beside it in combined mode, or None."""
    rate = f" at {fps} frames a second" if fps else ""
    lead = (f"Gesture control is using {spoken(control)}{rate}, sir."
            if running else f"Gesture control will use {spoken(control)} when it starts, sir.")
    if watching is not None:
        lead += f" {spoken(watching)[0].upper()}{spoken(watching)[1:]} " + (
            "is watching." if running else "will watch.")
    return f"{lead} Connected: {listing(present)}."


def missing_words(choice, present):
    """What Ruby says when a camera asked for is not there."""
    return f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} isn't connected, sir. Connected: {listing(present)}."
