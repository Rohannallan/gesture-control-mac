"""Which camera has gesture control, as the owner chose it, and Ruby's words for the cameras.

The choice is remembered between runs, so GestureLayer starts on the camera it was left on.
capture.py opens cameras; this module only keeps the choice and says it.
"""

import json
import os
import tempfile
from pathlib import Path

from gesture_control.config import CAMERAS, DEFAULT_CAMERA

CHOICE_PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "camera.json"


def remembered(path=None):
    """The camera gesture control was last given. DEFAULT_CAMERA when nothing usable is saved."""
    path = CHOICE_PATH if path is None else path
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_CAMERA
    control = saved.get("control") if isinstance(saved, dict) else None
    return control if control in CAMERAS else DEFAULT_CAMERA


def remember(choice, path=None):
    """Keep `choice` for the next run. A failure to save is said, and changes nothing now."""
    path = CHOICE_PATH if path is None else path
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as output:
            temporary = Path(output.name)
            json.dump({"control": choice}, output)
            output.write("\n")
        os.replace(temporary, path)
    except OSError as error:
        print(f"The camera choice was not saved: {error}", flush=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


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


def which_words(control, present, fps=None, running=True):
    """Ruby's answer to "which camera": from the camera in use and the ones connected, nothing else."""
    rate = f" at {fps} frames a second" if fps else ""
    lead = (f"Gesture control is using {spoken(control)}{rate}, sir."
            if running else f"Gesture control will use {spoken(control)} when it starts, sir.")
    return f"{lead} Connected: {listing(present)}."


def missing_words(choice, present):
    """What Ruby says when a camera asked for is not there."""
    return f"{spoken(choice)[0].upper()}{spoken(choice)[1:]} isn't connected, sir. Connected: {listing(present)}."
