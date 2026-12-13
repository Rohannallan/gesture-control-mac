"""Find unused recording intervals for local review. No event or normal labels are inferred."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .labels import digest, load_labels, milliseconds, require, validate


def schedule(labels, *, length_ms, gap_ms):
    """Tile unused intervals by source hash, with a gap around existing and new windows."""
    validate(labels)
    require(milliseconds(length_ms) and length_ms > 0 and milliseconds(gap_ms),
            "expected a positive length and a non-negative gap in milliseconds")
    recordings = defaultdict(list)
    for c in labels["clips"]:
        recordings[c["sha256"]].append(c)
    rows = []
    for sha, clips in sorted(recordings.items()):
        if any(c["kind"] != "normal" for c in clips):
            continue
        clips.sort(key=lambda c: c["begin_ms"])
        first = clips[0]
        duration = first["duration_ms"]
        require(all(c["duration_ms"] == duration for c in clips), "conflicting recording durations")
        start = 0
        limits = [(c["begin_ms"] - gap_ms, c["end_ms"] + gap_ms) for c in clips]
        for stop, resume in limits + [(duration, duration)]:
            while start + length_ms <= stop:
                end = start + length_ms
                rows.append(dict(id=f"{sha}-{start}-{end}", file=first["file"], sha256=sha,
                                 split=first["split"], source_clip=first["id"],
                                 begin_ms=start, end_ms=end))
                start = end + gap_ms
            start = resume
    return dict(format="review-queue-v1", labels_sha256=digest(labels),
                length_ms=length_ms, gap_ms=gap_ms, candidates=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--length-ms", type=int, required=True)
    parser.add_argument("--gap-ms", type=int, required=True)
    args = parser.parse_args()
    data = schedule(load_labels(args.labels, verify_media=True),
                    length_ms=args.length_ms, gap_ms=args.gap_ms)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
