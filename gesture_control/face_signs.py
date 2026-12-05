"""The face in detail, for the medical layer only (medical F1).

From the face's outlines (perception.FACE_MESH_POINTS) and the model's expression scores:
how open each eye is, how open the mouth is, and how level the mouth is against the eyes. In
the picture, so proportions are the same near or far from the camera. "Left" is the person's own.

These are measurements, never conclusions (scope §26): eyes closed is not sleep or
unconsciousness, a tilted mouth is not a stroke. The cursor and control never read them, and no
rule acts on them until recordings show it should.
"""

import math
from dataclasses import dataclass
from typing import Optional

from gesture_control.perception import BLENDSHAPES, MESH

_SCORES = {name: BLENDSHAPES.index(name) for name in ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen")}


@dataclass(frozen=True)
class FaceSigns:
    """One face reading. Each value is None when what it needs was not seen."""

    left_eye_open: Optional[float] = None  # lid gap over eye width; about 0.25 to 0.35 open, near 0 closed
    right_eye_open: Optional[float] = None
    mouth_open: Optional[float] = None  # lip gap over mouth width
    mouth_tilt_deg: Optional[float] = None  # the mouth corners' line against the eye corners' line; 0 level
    left_blink: Optional[float] = None  # the model's eyeBlinkLeft score, 0 to 1
    right_blink: Optional[float] = None
    jaw_open: Optional[float] = None


def face_signs(head, width, height):
    """The FaceSigns of one head observation, or None without a face or its outlines."""
    if head is None or not head.valid or head.face_mesh is None:
        return None
    mesh = head.face_mesh

    def at(name):
        point = mesh[MESH[name]]
        return point.x * width, point.y * height

    def gap(top, bottom, one, other):
        across = math.dist(at(one), at(other))
        return math.dist(at(top), at(bottom)) / across if across > 1e-6 else None

    def angle(one, other):
        (x1, y1), (x2, y2) = at(one), at(other)
        return math.degrees(math.atan2(y2 - y1, x2 - x1))

    eyes, mouth = angle("right_eye_outer", "left_eye_outer"), angle("mouth_right", "mouth_left")
    tilt = (mouth - eyes + 180) % 360 - 180
    scores = head.blendshapes or ()

    def score(name):
        index = _SCORES[name]
        return scores[index] if index < len(scores) else None

    return FaceSigns(
        left_eye_open=gap("left_eye_top", "left_eye_bottom", "left_eye_outer", "left_eye_inner"),
        right_eye_open=gap("right_eye_top", "right_eye_bottom", "right_eye_outer", "right_eye_inner"),
        mouth_open=gap("lip_top", "lip_bottom", "mouth_left", "mouth_right"),
        mouth_tilt_deg=tilt,
        left_blink=score("eyeBlinkLeft"), right_blink=score("eyeBlinkRight"), jaw_open=score("jawOpen"),
    )


def describe(signs):
    """One line for the lab."""
    if signs is None:
        return "Face: not seen"

    def number(value, text):
        return f"{text} {value:.2f}" if value is not None else f"{text} -"

    return "Face: " + ", ".join((number(signs.left_eye_open, "left eye"), number(signs.right_eye_open, "right eye"),
                                 number(signs.mouth_open, "mouth"),
                                 f"mouth tilt {signs.mouth_tilt_deg:+.0f} deg" if signs.mouth_tilt_deg is not None
                                 else "mouth tilt -"))
