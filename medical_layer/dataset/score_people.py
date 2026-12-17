"""Score boxes and optional joints and track IDs on every sampled frame."""

import argparse
import json
from collections import defaultdict, deque
from pathlib import Path

from ..config import BOX_IOU
from . import occlusion, points, tracks
from .frames import check_box, frame_key, validate_frames
from .labels import digest, identifier, load_labels, require


def iou(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    shared = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / union


def match(candidates, *, overlaps=None):
    """Maximise pair count, then total IoU via shortest augmenting paths.

    Each new row can take a free box, displace another row, or be left out.
    A path ending in a free box always adds one pair. A path ending at a
    displaced row keeps the pair count and may improve the total overlap.
    Equal gains retain the first path in canonical traversal order.
    """
    # A common binary unit makes gains exact even around an alternating cycle.
    # Without supplied overlaps the original adjacency-list API gives equal weights.
    if overlaps is None:
        weights = [dict.fromkeys(row, 1) for row in candidates]
    else:
        unit = max((overlaps[i][j].as_integer_ratio()[1] for i, row in enumerate(candidates)
                    for j in row), default=1)
        weights = [{j: int(overlaps[i][j]*unit) for j in row} for i, row in enumerate(candidates)]
    owner, paired = {}, {}
    for start in range(len(weights)):
        # The previous optimum has no positive-gain cycle. Relax only improved paths.
        queue = deque([start])
        gain = {start: 0}
        parent = {}
        best = (False, 0)
        end, free = start, None
        while queue:
            i = queue.popleft()
            if (False, gain[i]) > best:
                best, end, free = (False, gain[i]), i, None
            for j, weight in weights[i].items():
                value = gain[i]+weight
                if j not in owner:
                    if (True, value) > best:
                        best, end, free = (True, value), i, j
                    continue
                old = owner[j]
                value -= weights[old][j]
                if old not in gain or value > gain[old]:
                    gain[old] = value
                    parent[old] = i
                    queue.append(old)
        while True:
            previous = paired.pop(end, None)
            if free is not None:
                paired[end] = free
                owner[free] = end
            if end == start:
                break
            end, free = parent[end], previous
    return paired


def compare(frame, boxes, *, tie_keys=None):
    """Use independent canonical orders, returning indices into the original input.

    Geometry determines the costs. Person names and detection metadata only
    order identical boxes. These ties are reproducible but cannot establish
    actual identity. Fully identical predictions differ only by raw index.
    """
    labels = frame["people"]
    order = sorted(range(len(labels)), key=lambda i: (labels[i]["box"], labels[i]["person"]))
    columns = sorted(range(len(boxes)), key=lambda j: (boxes[j], tie_keys[j] if tie_keys else ()))
    overlaps = []
    for i in order:
        row = {}
        for j in columns:
            value = iou(labels[i]["box"], boxes[j])
            if value >= BOX_IOU:
                row[j] = value
        overlaps.append(row)
    candidates = [sorted(row, key=row.get, reverse=True) for row in overlaps]
    pairs = {order[i]: j for i, j in match(candidates, overlaps=overlaps).items()}
    eligible = {i for row in candidates for i in row}
    ignored = [i for i, box in enumerate(boxes) if i not in eligible and
               any(iou(box, region) >= BOX_IOU for region in frame["ignore"])]
    false = sorted(set(range(len(boxes))) - set(pairs.values()) - set(ignored))
    people = []
    for i, person in enumerate(frame["people"]):
        j = pairs.get(i)
        people.append(dict(person=person["person"], prediction=j, posture=person["posture"],
                           partial=person["partial"], far=person.get("far"),
                           iou=None if j is None else iou(person["box"], boxes[j])))
    return dict(clip=frame["clip"], camera=frame["camera"], pts=frame["pts"],
                time_base=frame["time_base"], index=frame["index"], people=people,
                false=false, ignored=ignored)


def recall(people):
    found = sum(p["prediction"] is not None for p in people)
    return dict(found=found, total=len(people), recall=found / len(people) if people else None)


def summarize(rows, observations=False):
    people = [p for row in rows for p in row["people"]]
    false = sum(len(row["false"]) for row in rows)
    result = recall(people)
    predicted = result["found"] + false
    if observations:
        result.update(points=points.summarize(people), tracking=tracks.summarize(rows))
        if any("returns" in row for row in rows):
            result["tracking"]["after_occlusion"] = occlusion.summarize(rows)
    return dict(frames=len(rows), **result, false=false, false_per_100_frames=100 * false / len(rows),
                ignored=sum(len(row["ignored"]) for row in rows),
                precision=result["found"] / predicted if predicted else None,
                standing=recall([p for p in people if p["posture"] == "standing"]),
                lying=recall([p for p in people if p["posture"] == "lying"]),
                partial=recall([p for p in people if p["partial"]]),
                far=recall([p for p in people if p["far"]]),
                distance_unknown=sum(p["far"] is None for p in people))


def observations_for(frame, output, canvas):
    detections = output.get("detections")
    require(isinstance(detections, list), "explicit detection list required")
    seen = set()
    for d in detections:
        require(isinstance(d, dict) and "track" in d, "missing track or explicit null")
        check_box(d.get("box"), canvas)
        points.validate_points(d.get("points"), canvas)
        if d["track"] is not None:
            require(identifier(d["track"]) and d["track"] not in seen, "invalid or duplicate track")
            seen.add(d["track"])
    tie_keys = [(d["track"] or "", tuple(d["points"][k] or [] for k in points.JOINTS))
                for d in detections]
    row = compare(frame, [d["box"] for d in detections], tie_keys=tie_keys)
    if "hidden" in frame:
        row["hidden"] = frame["hidden"]
        # An ignored box still carries its track. Keep it for the hidden-ID
        # audit without changing box precision or assigning it to a person.
        if frame["hidden"]:
            row["unassigned_tracks"] = sorted(detections[i]["track"]
                                              for i in row["false"] + row["ignored"]
                                              if detections[i]["track"] is not None)
    for p, label in zip(row["people"], frame["people"], strict=True):
        index = p["prediction"]
        d = None if index is None else detections[index]
        p.update(points.measure(label, d, canvas))
        p.update(tracks.measure(label, d))
    return row


def score(windows, labels, run, *, allow_drafts=False):
    clips, drafts = validate_frames(windows, labels)
    require(allow_drafts or not drafts, "unconfirmed frames or clips, use --allow-drafts for review only")
    require(isinstance(run, dict) and run.get("format") in ("boxes-v1", "observations-v1"),
            "expected boxes-v1 or observations-v1")
    observations = run["format"] == "observations-v1"
    require(identifier(run.get("model_version")), "missing model version or control name")
    require(run.get("labels_sha256") == digest(labels), "run refers to different frame labels")
    require(run.get("canvas") == labels["canvas"], "wrong coordinate canvas")
    require(isinstance(run.get("frames"), list), "missing frame coverage")
    pending = {frame_key(f): f for f in labels["frames"]}
    rows = {}
    for output in run["frames"]:
        frame = pending.pop(frame_key(output), None)
        require(frame is not None, "duplicate or unknown frame")
        if "index" in output:
            require(type(output["index"]) is int and output["index"] == frame["index"],
                    "frame index disagrees with timestamp")
        if observations:
            row = observations_for(frame, output, labels["canvas"])
        else:
            boxes = output.get("boxes")
            require(isinstance(boxes, list), "explicit box list required")
            for box in boxes:
                check_box(box, labels["canvas"])
            row = compare(frame, boxes)
        rows[frame_key(frame)] = row
    require(not pending, "missing frame coverage")
    groups = defaultdict(list)
    for frame in labels["frames"]:
        row = rows[frame_key(frame)]
        clip = clips[frame["clip"]]
        for split in ("all", clip["split"]):
            groups[split, None].append(row)
            groups[split, clip["place"]].append(row)
    if observations:
        frames = groups["all", None]
        tracks.transitions(frames, clips)
        if any("hidden" in row for row in frames):
            occlusion.mark_returns(frames)
    return dict(model_version=run["model_version"], labels_sha256=digest(labels),
                windows_sha256=digest(windows), run_sha256=digest(run), box_iou=BOX_IOU,
                drafts=drafts, frames=groups["all", None],
                scores=[dict(split=s, place=p, **summarize(group, observations))
                        for (s, p), group in groups.items()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("windows", "labels", "run"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--allow-drafts", action="store_true")
    parser.add_argument("--verify-media", action="store_true")
    args = parser.parse_args()
    try:
        result = score(load_labels(args.windows, verify_media=args.verify_media),
                       json.loads(args.labels.read_text(encoding="utf-8")),
                       json.loads(args.run.read_text(encoding="utf-8")), allow_drafts=args.allow_drafts)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
