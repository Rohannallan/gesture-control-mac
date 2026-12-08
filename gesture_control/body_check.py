"""Whether a scan's sizes can be trusted (docs/identity/SCAN_SOP.md, §6; owner, 8 December 2026).

Each size goes through these checks in order; the first it fails decides its status:

1. Measured in both passes. Once only: doubtful. Never: not measured, with the reason.
2. Inside the range adults fall in, as a fraction of their height. Wide ranges: they catch a size
   that cannot be right (a 48 cm thigh), not one that is a little off.
3. In proportion: a thigh narrower than the hips, a calf than a thigh, left and right lengths
   within SCAN_SIDES_AGREE.
4. Both passes agree: lengths within SCAN_PASS of each other, widths and depths within
   SCAN_PASS_CM, circumferences within SCAN_PASS_ROUND_CM.
5. The tape: within TAPE_ROUND_CM of the person's own tape measurement ("my waist is 86
   centimetres"), where there is one.

Verified: passed all five. Consistent: passed 1-4, with no tape to check against. Doubtful: kept
apart ("doubtful_<size>_cm" in the profile), never read as a measurement. A size built from a
doubtful one (a circumference from its width or depth, an arm from its two parts) is doubtful too.
"""

from gesture_control.config import SCAN_PASS, SCAN_PASS_CM, SCAN_PASS_ROUND_CM, SCAN_SIDES_AGREE, TAPE_ROUND_CM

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
LENGTHS = ("shoulder_width", "hip_joint_width", "torso", "upper_arm", "forearm", "hand", "arm_length", "thigh",
           "shin", "leg_length")  # between joints; the rest are read on the outline
PAIRED = ("upper_arm", "forearm", "thigh", "shin")  # measured on each side
BUILT = {"arm_length": ("upper_arm", "forearm"), "leg_length": ("thigh", "shin"),
         **{f"{place}_circ": (f"{place}_width", f"{place}_depth")
            for place in ("head", "neck", "chest", "waist", "hip", "thigh", "calf")}}
TAPED = {"head": "head_circ", "neck": "neck_circ", "chest": "chest_circ", "waist": "waist_circ",
         "hips": "hip_circ", "hip": "hip_circ", "thigh": "thigh_circ", "calf": "calf_circ"}
VERIFIED, CONSISTENT, DOUBTFUL, NOT_MEASURED, SCALE = "verified", "consistent", "doubtful", "not measured", "scale"


def _passes_agree(size, first, second):
    """None when the two passes' middles agree, else why not."""
    gap = abs(first - second)
    if size in LENGTHS:
        if gap <= SCAN_PASS * max(first, second):
            return None
        return f"the two passes differ by {gap / max(first, second) * 100:.1f}%"
    allowed = SCAN_PASS_ROUND_CM if size.endswith("_circ") else SCAN_PASS_CM
    return None if gap <= allowed else f"the two passes differ by {gap:.1f} cm"


def verdicts(runs, height_cm, tapes=None, sides=None, missing=None):
    """{size: (status, why)}.

    `runs`: the two passes' {size: middle cm}; `sides`: each pass's {size: (left, right)} for the PAIRED
    sizes; `missing`: {size: why} of sizes never measured; `tapes`: {size: cm} from the tape measure.
    """
    tapes, sides = tapes or {}, sides or ({}, {})
    found = {}
    for size in dict.fromkeys(name for run in runs for name in run):
        values = [run[size] for run in runs if size in run]
        middle = sum(values) / len(values)
        low, high = _RANGES.get(size, (None, None))
        lopsided = [pair for pass_sides in sides if (pair := pass_sides.get(size)) is not None
                    and abs(pair[0] - pair[1]) > SCAN_SIDES_AGREE * max(pair)]
        if len(values) < len(runs):
            found[size] = (DOUBTFUL, "measured in one pass only")
        elif low is not None and not low * height_cm <= middle <= high * height_cm:
            found[size] = (DOUBTFUL, f"outside the usual {low * height_cm:.0f}-{high * height_cm:.0f} cm")
        elif lopsided:
            left, right = lopsided[0]
            found[size] = (DOUBTFUL, f"left and right differ by {abs(left - right) / max(left, right) * 100:.0f}%")
        elif (why := _passes_agree(size, *values) if len(values) == 2 else None) is not None:
            found[size] = (DOUBTFUL, why)
        elif size in tapes:
            off = middle - tapes[size]
            found[size] = ((VERIFIED, f"within {abs(off):.1f} cm of the tape") if abs(off) <= TAPE_ROUND_CM
                           else (DOUBTFUL, f"{abs(off):.1f} cm {'over' if off > 0 else 'under'} the tape"))
        else:
            found[size] = (CONSISTENT, "both passes agree; no tape measurement")
    middles = {size: sum(v) / len(v) for size in found if (v := [run[size] for run in runs if size in run])}
    for narrow, wide, factor in _NARROWER:
        if narrow in middles and wide in middles and middles[narrow] >= factor * middles[wide] \
                and found[narrow][0] != DOUBTFUL:
            found[narrow] = (DOUBTFUL, f"not narrower than the {wide.replace('_', ' ')}")
    for size, parts in BUILT.items():
        if size in found and found[size][0] != DOUBTFUL and any(found.get(part, (None,))[0] == DOUBTFUL
                                                                  for part in parts):
            found[size] = (DOUBTFUL, "made from a doubtful part")
    for size, why in (missing or {}).items():
        if size not in found:
            found[size] = (NOT_MEASURED, why)
    if height_cm:
        found["height"] = (SCALE, "the scale of every picture")
    return found
