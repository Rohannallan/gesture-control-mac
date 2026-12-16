"""Make a small offline, blinded review of camera-specific ground proposals."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .. import config
from .labels import require
from .room_scan import confirmed
from .scene_layers import QUIET
from .site_replay import local_file
from .surroundings import file_hash

LEGACY = ("Floor", "Person", "Other", "Unclear")
CHOICES = LEGACY + ("Wall",)


def select(samples, masks, before):
    """Two distinct locations per group where available. Deliberately non-random."""
    require(len(samples) == len(masks) == len(before), "unaligned review inputs")
    selected = []
    used = np.zeros(masks.shape[1:], np.uint8)
    for kind in ("added", "base", "nearby"):
        chosen = []
        for j in sorted(range(len(samples)), key=lambda j: -samples[j]["base" if kind == "base" else "added"]):
            if any(abs(samples[j]["time_ns"]-t) < config.SETUP_WINDOW_NS for t in chosen):
                continue
            if kind == "nearby":
                area = ((masks[j] & 8) != 0).astype(np.uint8)
                band = cv2.dilate(area, np.ones((config.CHANGE_CORE_PX,)*2, np.uint8),
                                  iterations=config.SURFACE_MARGIN)
                allowed = (band != 0) & (before[j] == QUIET) & ((masks[j] & 12) == 0)
            else:
                allowed = masks[j] & (4 if kind == "base" else 8) != 0
            valid = (allowed & (used == 0)).astype(np.uint8)
            if not valid.any():
                continue
            dist = cv2.distanceTransform(cv2.copyMakeBorder(valid, 1, 1, 1, 1, cv2.BORDER_CONSTANT),
                                         cv2.DIST_C, 3)
            _, _, _, (x, y) = cv2.minMaxLoc(dist)
            x, y = x-1, y-1
            selected.append(dict(index=j, group=kind, cell=[x, y]))
            cv2.circle(used, (x, y), config.SETUP_RADIUS, 1, -1)
            chosen.append(samples[j]["time_ns"])
            if len(chosen) == 2:
                break
    return selected


def review_data(folder, mapping, original, study):
    cameras, times = confirmed(folder, mapping)
    report = json.loads((study/"report.json").read_text())
    baseline = json.loads((original/"scan.json").read_text())
    require(report["source_sha256"] == file_hash(original/"scan.json")
            and baseline["camera_map_sha256"] == file_hash(mapping)
            and baseline["mask_sha256"] == file_hash(original/"layers.npz")
            and report["mask_sha256"] == file_hash(study/"evidence.npz"), "unverified evidence")
    points, hidden = [], {}
    with np.load(study/"evidence.npz", allow_pickle=False) as trial, \
            np.load(original/"layers.npz", allow_pickle=False) as prior:
        for i, key in enumerate(("left", "right")):
            camera, stream = cameras[i], report["streams"][i]
            require(camera["label"] == stream["camera"], "wrong camera")
            rows = stream["samples"]
            masks = trial[key]
            selected = select(rows, masks, prior[key][:len(rows)])
            cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
            last = -1
            try:
                for choice in sorted(selected, key=lambda entry: entry["index"]):
                    row = rows[choice["index"]]
                    frame = row["frame"]
                    old = baseline["streams"][i]["observations"][choice["index"]]
                    require(old["frame"] == frame and old["tick_ns"] == row["tick"]*10**9//report["hz"],
                            "wrong baseline frame")
                    require(times[i][frame] == report["origin_ns"]+row["time_ns"], "wrong source frame")
                    for _ in range(frame-last):
                        require(cap.grab(), "missing frame")
                    last = frame
                    ok, image = cap.retrieve()
                    require(ok, "decode failed")
                    ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    require(ok, "cannot encode review")
                    raw = jpg.tobytes()
                    point = dict(camera=stream["camera"], device=camera["name"], frame=frame,
                                 time_ns=row["time_ns"], epoch=row["epoch"], cell=choice["cell"],
                                 grid=[masks.shape[2], masks.shape[1]], image_sha256=hashlib.sha256(raw).hexdigest())
                    uid = hashlib.sha256(json.dumps(point, sort_keys=True).encode()).hexdigest()
                    hidden[uid] = choice["group"]
                    points.append(dict(point, id=uid, jpg=base64.b64encode(raw).decode("ascii")))
            finally:
                cap.release()
    require(points and len(hidden) == len(points), "no distinct samples")
    points.sort(key=lambda point: point["id"])
    return points, hidden, report


def build(folder, mapping, original, study):
    points, hidden, report = review_data(folder, mapping, original, study)
    header = dict(version="point-review-02", take=folder.name, origin_ns=report["origin_ns"],
                  evidence_sha256=file_hash(study/"report.json"), choices=CHOICES)
    template = Path(__file__).with_name("point_review.html").read_text()
    payload = json.dumps(dict(header, points=points)).replace("<", "\\u003c")
    with (study/"points.html").open("x") as output:
        output.write(template.replace("/*DATA*/", payload))
    manifest = [{k: v for k, v in p.items() if k != "jpg"} for p in points]
    with (study/"point-key.json").open("x") as output:
        json.dump(dict(header, points=manifest, groups=hidden), output)


def score(key, response):
    """Only count reviewed points. Unknowns and unanswered questions stay separate."""
    points = key["points"]
    require(all(response.get(k) == key[k] for k in ("version", "take", "origin_ns", "evidence_sha256")),
            "wrong study")
    choices = LEGACY if key["version"] == "point-review-01" else CHOICES
    if "choices" in key:
        require(tuple(key["choices"]) == choices and response.get("choices") == key["choices"],
                "wrong review choices")
    answers = response["answers"]
    require(len(answers) == len(points), "missing answers")
    result = {}
    for point, answer in zip(points, answers):
        require(answer["point"] == point, "wrong review point")
        value = answer["choice"]
        require(value is None or value in choices, "invalid answer")
        group = key["groups"][point["id"]]
        counts = result.setdefault(point["camera"], {}).setdefault(group, dict.fromkeys((*choices, "Pending"), 0))
        counts[value or "Pending"] += 1
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    make = sub.add_parser("build")
    for field in ("folder", "mapping", "original", "study"):
        make.add_argument(field, type=Path)
    check = sub.add_parser("score")
    check.add_argument("key", type=Path)
    check.add_argument("response", type=Path)
    args = cli.parse_args()
    if args.action == "build":
        build(args.folder, args.mapping, args.original, args.study)
    else:
        print(json.dumps(score(json.loads(args.key.read_text()), json.loads(args.response.read_text())), indent=2))
