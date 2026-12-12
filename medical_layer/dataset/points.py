"""Measure named joints only where the reviewer supplied a reference."""

from math import dist
from statistics import mean

from .labels import require

JOINTS = ("nose", "left_eye", "right_eye", "left_ear", "right_ear") + tuple(
    f"{side}_{joint}" for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
    for side in ("left", "right")
)


def validate_points(points, canvas):
    require(isinstance(points, dict) and points.keys() == set(JOINTS), "expected 17 named joints")
    for name, xy in points.items():
        if xy is not None:
            require(isinstance(xy, list) and len(xy) == 2 and
                    all(type(x) in (int, float) and 0 <= x < bound for x, bound in zip(xy, canvas)),
                    f"invalid {name} location")


def measure(label, detection, canvas):
    reference = label.get("points")
    validate_points(reference, canvas)
    floor = label.get("on_floor")
    require(floor is None or type(floor) is bool, "invalid floor flag")
    x, y, right, bottom = label["box"]
    scale = max(right - x, bottom - y)
    predicted = detection["points"] if detection is not None else {}
    errors = {}
    for joint, xy in reference.items():
        if xy is None:
            continue
        point = predicted.get(joint)
        errors[joint] = None if point is None else dist(xy, point)
    return dict(on_floor=floor, scale_px=scale, errors_px=errors,
                unverified=sum(xy is not None and reference[k] is None for k, xy in predicted.items()))


def summary(people):
    """A missed box or absent joint costs coverage. Only paired joints have a distance."""
    references = sum(len(p["errors_px"]) for p in people)
    pairs = [(v, p["scale_px"]) for p in people for v in p["errors_px"].values() if v is not None]
    return dict(person_frames=len(people), without_reference=sum(not p["errors_px"] for p in people),
                with_output_on_reference=sum(any(v is not None for v in p["errors_px"].values())
                                             for p in people),
                labelled=references, supplied=len(pairs), missing=references - len(pairs),
                coverage=len(pairs) / references if references else None,
                mean_error_px=mean(v for v, _ in pairs) if pairs else None,
                mean_error_fraction=mean(v / scale for v, scale in pairs) if pairs else None,
                unverified=sum(p["unverified"] for p in people))


def summarize(people):
    return dict(all=summary(people),
                standing=summary([p for p in people if p["posture"] == "standing"]),
                lying=summary([p for p in people if p["posture"] == "lying"]),
                on_floor=summary([p for p in people if p["on_floor"] is True]),
                floor_unknown=sum(p["on_floor"] is None for p in people))
