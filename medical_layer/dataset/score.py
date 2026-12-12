"""Score a complete offline event replay against labelled camera windows."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .labels import digest, identifier, load_labels, milliseconds, require, validate


def compare(clip, alerts):
    require(isinstance(alerts, list), "an explicit alert list is required")
    remaining = list(clip["events"])
    hits, false = [], []
    previous = clip["begin_ms"]
    for alert in alerts:
        require(isinstance(alert, dict) and identifier(alert.get("person")), "invalid alert person")
        at = alert.get("at_ms")
        require(milliseconds(at) and previous <= at < clip["end_ms"], "unordered or out-of-window alert")
        previous = at
        for event in remaining:
            if event["person"] == alert["person"] and event["onset_ms"] <= at < event["until_ms"]:
                hits.append(dict(event, at_ms=at, latency_ms=at - event["onset_ms"]))
                remaining.remove(event)
                break
        else:
            false.append(alert)
    return {"id": clip["id"], "hits": hits, "misses": remaining, "false": false,
            "camera_ms": clip["end_ms"] - clip["begin_ms"], "normal": clip["kind"] == "normal"}


def summarize(rows):
    hits = [e for row in rows for e in row["hits"]]
    misses = [e for row in rows for e in row["misses"]]
    delays = [e["latency_ms"] / 1000 for e in hits]
    result = {"windows": len(rows), "caught": len(hits), "missed": len(misses),
              "mean_alert_s": mean(delays) if delays else None, "alert_s": delays}
    for kind in ("incident", "fall"):
        result[kind] = {"caught": sum(e["kind"] == kind for e in hits),
                        "total": sum(e["kind"] == kind for e in hits + misses)}
    for prefix, sample in (("", rows), ("normal_", [row for row in rows if row["normal"]])):
        hours = sum(row["camera_ms"] for row in sample) / 3_600_000
        false = sum(len(row["false"]) for row in sample)
        result[prefix + "camera_hours"] = hours
        result[prefix + "false_alerts"] = false
        result[prefix + "false_per_camera_hour"] = false / hours if hours else None
    return result


def score(labels, run, *, allow_drafts=False):
    validate(labels)
    clips = labels["clips"]
    drafts = [c["id"] for c in clips if c["review"] == "draft"]
    require(allow_drafts or not drafts, "unconfirmed labels, use --allow-drafts for review only")
    require(isinstance(run, dict) and run.get("format") == "alerts-v1", "expected alerts-v1")
    require(identifier(run.get("model_version")), "missing model version or control name")
    require(run.get("labels_sha256") == digest(labels), "run refers to different labels")
    require(isinstance(run.get("windows"), list), "missing coverage")
    pending = {c["id"]: c for c in clips}
    groups = defaultdict(list)
    for window in run["windows"]:
        require(isinstance(window, dict) and identifier(window.get("id")), "invalid window")
        clip = pending.pop(window["id"], None)
        require(clip is not None, "duplicate or unknown window")
        require(window.get("camera") == clip["camera"], "wrong camera")
        for key in ("begin_ms", "end_ms"):
            require(milliseconds(window.get(key)) and window[key] == clip[key], "incomplete window")
        row = compare(clip, window.get("alerts"))
        for split in ("all", clip["split"]):
            groups[split, None].append(row)
            groups[split, clip["place"]].append(row)
    require(not pending, f"missing coverage for {', '.join(pending)}")
    return {"model_version": run["model_version"], "labels_sha256": digest(labels),
            "drafts": drafts, "windows": groups["all", None],
            "scores": [{"split": split, "place": place, **summarize(rows)}
                       for (split, place), rows in groups.items()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--allow-drafts", action="store_true")
    parser.add_argument("--verify-media", action="store_true")
    args = parser.parse_args()
    try:
        labels = load_labels(args.labels, verify_media=args.verify_media)
        result = score(labels, json.loads(args.run.read_text(encoding="utf-8")), allow_drafts=args.allow_drafts)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
