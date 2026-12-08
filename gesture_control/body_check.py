"""Whether a scan's sizes can be trusted (docs/identity/MEASURE_PLAN.md, S3; owner, 8 December 2026).

Two checks, both before a size is kept as a measurement:

1. Sense: each size against the range adults fall in, as a fraction of their height, and a few
   relations (a thigh is narrower than the hips, a calf than a thigh). Wide ranges: they catch a
   size that cannot be right (a 48 cm thigh), not one that is a little off.
2. The tape: the person said their tape measurements to Ruby once ("my waist is 86 centimetres").
   A circumference within TAPE_ROUND_CM of the tape is checked; outside it, doubtful.

A doubtful size is kept apart ("doubtful_<size>_cm" in the profile) and never used as a
measurement. A size with no tape and no sense problem is unchecked: kept, and said to be so.
"""

from gesture_control.config import TAPE_ROUND_CM

# Adults' sizes as a fraction of their height: (lowest, highest). Broad, from anthropometric
# tables; the camera's joints are not anatomical landmarks, so lengths between them get room too.
_RANGES = {
    "shoulder_width": (0.15, 0.28), "hip_joint_width": (0.07, 0.16), "torso": (0.22, 0.36),
    "upper_arm": (0.13, 0.22), "forearm": (0.11, 0.19), "hand": (0.03, 0.12), "arm_length": (0.26, 0.40),
    "thigh": (0.18, 0.29), "shin": (0.18, 0.29), "leg_length": (0.38, 0.56), "foot": (0.12, 0.18),
    "head_width": (0.07, 0.12), "head_depth": (0.09, 0.14), "head_circ": (0.28, 0.37),
    "neck_width": (0.05, 0.10), "neck_depth": (0.05, 0.10), "neck_circ": (0.17, 0.28),
    "chest_width": (0.14, 0.26), "chest_depth": (0.10, 0.20), "chest_circ": (0.44, 0.80),
    "waist_width": (0.12, 0.26), "waist_depth": (0.09, 0.22), "waist_circ": (0.37, 0.80),
    "hip_width": (0.16, 0.27), "hip_depth": (0.10, 0.20), "hip_circ": (0.47, 0.80),
    "thigh_width": (0.06, 0.14), "thigh_depth": (0.07, 0.15), "thigh_circ": (0.24, 0.43),
    "calf_width": (0.045, 0.09), "calf_depth": (0.05, 0.10), "calf_circ": (0.16, 0.28),
}
_NARROWER = (("thigh_width", "hip_width", 0.6), ("calf_width", "thigh_width", 1.0))  # a < b x factor
TAPED = {"head": "head_circ", "neck": "neck_circ", "chest": "chest_circ", "waist": "waist_circ",
         "hips": "hip_circ", "hip": "hip_circ", "thigh": "thigh_circ", "calf": "calf_circ"}
CHECKED, UNCHECKED, DOUBTFUL, SCALE = "checked", "not checked", "doubtful", "scale"


def checks(sizes, height_cm, tapes=None):
    """{size: (CHECKED, UNCHECKED, DOUBTFUL or SCALE, why)} for {size: [middle, low, high, count]} in cm.

    `tapes`: {size: centimetres} from the tape measure, by size name (`waist_circ`).
    """
    tapes = tapes or {}
    found = {}
    for size, entry in sizes.items():
        middle = entry[0]
        if size == "height":
            found[size] = (SCALE, "the scale of every picture")
            continue
        low, high = _RANGES.get(size, (None, None))
        if low is not None and not low * height_cm <= middle <= high * height_cm:
            found[size] = (DOUBTFUL, f"outside the usual {low * height_cm:.0f}-{high * height_cm:.0f} cm")
        elif size in tapes:
            off = middle - tapes[size]
            found[size] = ((CHECKED, f"within {abs(off):.1f} cm of the tape") if abs(off) <= TAPE_ROUND_CM
                           else (DOUBTFUL, f"{abs(off):.1f} cm {'over' if off > 0 else 'under'} the tape"))
        else:
            found[size] = (UNCHECKED, "no tape measurement")
    for narrow, wide, factor in _NARROWER:
        if narrow in sizes and wide in sizes and sizes[narrow][0] >= factor * sizes[wide][0] \
                and found[narrow][0] != DOUBTFUL:
            found[narrow] = (DOUBTFUL, f"not narrower than the {wide.replace('_', ' ')}")
    for size in list(found):  # a circumference made from a doubtful width or depth is doubtful too
        if size.endswith("_circ") and found[size][0] != DOUBTFUL:
            place = size.removesuffix("_circ")
            parts = [f"{place}_width", f"{place}_depth"]
            if any(found.get(part, (None,))[0] == DOUBTFUL for part in parts):
                found[size] = (DOUBTFUL, "made from a doubtful width or depth")
    return found
