"""Count benchmark evidence, keeping drafts, partial labels and unreviewed time separate."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path

from ..config import FOUNDATION_TARGETS
from .candidates import schedule
from .categories import rasterize
from .frames import frame_key, validate_frames, validate_samples
from .labels import digest, load_labels, require
from .points import validate_points
from .score_surface import read_image


def count(windows, people, categories, queue=None):
    clips, _ = validate_frames(windows, people)
    window_id, people_id = digest(windows), digest(people)
    groups = defaultdict(Counter)
    total = Counter()
    seen = set()

    def add(clip, review, key, amount=1):
        effective = "confirmed" if review == clip["review"] == "confirmed" else "draft"
        groups[clip["split"], clip["place"], effective][key] += amount
        total[effective, key] += amount

    for c in clips.values():
        add(c, c["review"], "unknown_camera_height", int(c.get("camera_height_m") is None))
        add(c, c["review"], "unknown_people_count", int(c.get("people_count") is None))
        if c["kind"] == "normal":
            add(c, c["review"], "normal_windows")
            add(c, c["review"], "normal_ms", c["end_ms"] - c["begin_ms"])
        else:
            add(c, c["review"], "event_windows")
            add(c, c["review"], "events", len(c["events"]))
            add(c, c["review"], "falls", sum(e["kind"] == "fall" for e in c["events"]))

    references = {}
    for f in people["frames"]:
        c = clips[f["clip"]]
        references[frame_key(f)] = f
        add(c, f["review"], "people_frames")
        for person in f["people"]:
            points = person.get("points")
            validate_points(points, people["canvas"])
            add(c, f["review"], "boxes")
            add(c, f["review"], "unknown_postures", int(person["posture"] is None))
            add(c, f["review"], "visible_joints", sum(v is not None for v in points.values()))

    for data in categories:
        validate_samples(windows, data, "categories-v1")
        parent = data.get("source_labels_sha256")
        require(parent in (window_id, people_id), "unrecognized category parent")
        for f in data["frames"]:
            c = clips[f["clip"]]
            key = (c["sha256"], f["pts"] * Fraction(f["time_base"]))
            require(key not in seen, "duplicate category frame")
            seen.add(key)
            review = f["review"]
            if parent == people_id:
                source = references.get(frame_key(f))
                require(source and source["index"] == f["index"] and data["canvas"] == people["canvas"]
                        and source.get("source_size") == f.get("source_size"), "different parent frame")
                if source["review"] == "draft":
                    review = "draft"
            mask = rasterize(data["canvas"], data["categories"], f["regions"])
            require(mask.any(), "empty category draft")
            add(c, review, "category_frames")
            add(c, review, "marked_pixels", int((mask != 0).sum()))
            add(c, review, "unmarked_pixels", int((mask == 0).sum()))

    pending = None
    if queue is not None:
        require(queue == schedule(windows, length_ms=queue["length_ms"], gap_ms=queue["gap_ms"]),
                "stale or altered review queue")
        pending = dict(windows=len(queue["candidates"]),
                       ms=sum(r["end_ms"]-r["begin_ms"] for r in queue["candidates"]))
    fields = sorted({key for _, key in total} | FOUNDATION_TARGETS.keys())
    gaps = {k: max(0, goal-total["confirmed", k]) for k, goal in FOUNDATION_TARGETS.items()}
    return dict(format="foundation-audit-v1", windows_sha256=window_id, people_sha256=people_id,
                collection_targets=FOUNDATION_TARGETS, minimum_count_gaps=gaps,
                categories_sha256=[digest(d) for d in categories],
                sources=len({c["sha256"] for c in clips.values()}),
                by_review={state: {k: total[state, k] for k in fields} for state in ("confirmed", "draft")},
                by_place=[dict(split=s, place=p, review=r, **row)
                          for (s, p, r), row in sorted(groups.items())], unreviewed_queue=pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--categories", type=Path, action="append", default=[])
    parser.add_argument("--queue", type=Path)
    args = parser.parse_args()
    windows = load_labels(args.benchmark/"labels.json", verify_media=True)
    people = json.loads((args.benchmark/"people.json").read_text())
    categories = []
    for path in args.categories:
        data = json.loads(path.read_text())
        for f in data["frames"]:
            if "image_sha256" in f:
                image = read_image(path.parent, f)
                require(list(image.shape[1::-1]) == data["canvas"], "different source image size")
        categories.append(data)
    queue = json.loads(args.queue.read_text()) if args.queue else None
    result = count(windows, people, categories, queue)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result["by_review"], indent=2))


if __name__ == "__main__":
    main()
