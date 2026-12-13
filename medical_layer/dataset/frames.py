"""Bind annotations to source frames inside one-shot benchmark windows."""

import math
import re
from fractions import Fraction

from .labels import identifier, require, validate
from .occlusion import check_hidden


def check_box(box, canvas):
    require(isinstance(box, list) and len(box) == 4 and
            all(type(x) in (int, float) and 0 <= x <= bound
                for x, bound in zip(box, canvas * 2)), "invalid box coordinates")
    x, y, right, bottom = box
    area = (right - x) * (bottom - y)
    require(x < right and y < bottom and area > 0 and math.isfinite(area), "invalid box area")


def frame_key(frame):
    require(isinstance(frame, dict), "expected a frame")
    require(identifier(frame.get("clip")) and identifier(frame.get("camera")), "missing clip or camera")
    require(type(frame.get("pts")) is int and frame["pts"] >= 0, "invalid frame timestamp")
    base = frame.get("time_base")
    require(isinstance(base, str) and re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*", base), "invalid time base")
    return frame["clip"], frame["camera"], base, frame["pts"]


def validate_samples(windows, labels, expected_format):
    validate(windows)
    clips = {c["id"]: c for c in windows["clips"]}
    require(isinstance(labels, dict) and labels.get("format") == expected_format, f"expected {expected_format}")
    require(identifier(labels.get("annotation_version")), "missing annotation version")
    canvas = labels.get("canvas")
    require(isinstance(canvas, list) and len(canvas) == 2 and
            all(type(x) is int and x > 0 for x in canvas), "invalid canvas")
    frames = labels.get("frames")
    require(isinstance(frames, list) and frames, "empty frame labels")
    previous, drafts = {}, []
    for frame in frames:
        name, camera, base, pts = frame_key(frame)
        clip = clips.get(name)
        require(clip and all(frame.get(k) == clip[k] for k in ("camera", "sha256", "split")),
                "unknown clip or mismatched camera, hash or split")
        at = 1000 * Fraction(base) * pts
        require(clip["begin_ms"] <= at < clip["end_ms"], "frame outside clip")
        index = frame.get("index")
        require(type(index) is int and index >= 0, "invalid frame index")
        if name in previous:
            last_base, last_pts, last_index = previous[name]
            require(base == last_base and pts > last_pts and index > last_index,
                    "inconsistent or unordered frames")
        previous[name] = base, pts, index
        require(frame.get("review") in ("draft", "confirmed"), "missing frame review")
        if "draft" in (frame["review"], clip["review"]):
            drafts.append({"clip": name, "index": index})
    return clips, drafts


def validate_frames(windows, labels):
    clips, drafts = validate_samples(windows, labels, "people-v1")
    canvas = labels["canvas"]
    for frame in labels["frames"]:
        require(isinstance(frame.get("ignore"), list), "missing ignore list")
        for box in frame["ignore"]:
            check_box(box, canvas)
        require(isinstance(frame.get("people"), list), "missing people")
        seen = set()
        for person in frame["people"]:
            require(isinstance(person, dict) and identifier(person.get("person")) and
                    person["person"] not in seen, "missing or duplicate person")
            seen.add(person["person"])
            check_box(person.get("box"), canvas)
            require("posture" in person and (person["posture"] is None or identifier(person["posture"])),
                    "missing posture or explicit null")
            require(type(person.get("partial")) is bool, "missing visibility")
            require(person.get("far") is None or type(person["far"]) is bool, "invalid distance flag")
        check_hidden(frame, seen)
    return clips, drafts
