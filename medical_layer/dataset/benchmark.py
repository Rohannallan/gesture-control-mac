"""Verify the Phase 0 benchmark and score complete local replays in one pass."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from time import perf_counter

from . import event_controls, foundation_audit, people_controls, score, score_people, source_clock
from .labels import digest, load_labels, require
from .score_surface import read_image
from .surroundings import file_hash


def partitions(rows, clips, review, summarize):
    """Never average a draft into a confirmed score, or a development result into held-out."""
    groups = defaultdict(list)
    for row in rows:
        name = row.get("clip", row.get("id"))
        clip = clips[name]
        for place in (None, clip["place"]):
            groups[review[name], clip["split"], place].append(row)
    return [dict(review=state, split=split, place=place, **summarize(group))
            for (state, split, place), group in groups.items()]


def evaluate(windows, people, alerts=None, observations=None, *, allow_drafts=False):
    """Score exported predictions only. A missing stream supplies no measurements."""
    clips = {c["id"]: c for c in windows["clips"]}
    reviews = {k:c["review"] for k,c in clips.items()}
    result = dict(events=None, people=None)
    if alerts is not None and observations is not None:
        require(alerts.get("model_version") == observations.get("model_version"), "mixed model versions")
    if alerts is not None:
        report = score.score(windows, alerts, allow_drafts=allow_drafts)
        result["events"] = dict(model_version=report["model_version"], run_sha256=digest(alerts),
                                scores=partitions(report["windows"], clips, reviews, score.summarize),
                                windows=report["windows"])
    if observations is not None:
        require(observations.get("format") == "observations-v1", "expected observations-v1")
        require(observations.get("windows_sha256") == digest(windows), "wrong parent windows")
        report = score_people.score(windows, people, observations, allow_drafts=allow_drafts)
        # Transitions depend on neighbouring annotations. A shot with any draft
        # frame must stay entirely in review, including its labelled neighbours.
        for frame in report["drafts"]:
            reviews[frame["clip"]] = "draft"
        result["people"] = dict(model_version=report["model_version"], run_sha256=report["run_sha256"],
                                scores=partitions(report["frames"], clips, reviews,
                                                  lambda rows:score_people.summarize(rows, True)),
                                frames=report["frames"])
    return result


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run(benchmark, output, *, phase0=None, alerts=None, observations=None, allow_drafts=False):
    started = perf_counter()
    require(not output.exists(), "choose a new result path")
    windows = load_labels(benchmark/"labels.json", verify_media=True)
    people = load(benchmark/"people.json")
    categories = []
    queue = None
    if phase0 is not None:
        for folder in ("level1", "surface"):
            path = phase0/folder/"categories.json"
            data = load(path)
            for frame in data["frames"]:
                if "image_sha256" in frame:
                    image = read_image(path.parent, frame)
                    require(list(image.shape[1::-1]) == data["canvas"], "wrong annotation canvas")
            categories.append(data)
        queue = load(phase0/"surface/queue.json")
    inventory = foundation_audit.count(windows, people, categories, queue)
    clocks = source_clock.verify(benchmark, windows, [people, *categories])
    dev_frames = [f for f in people["frames"] if f["split"] == "development"]
    dev = dict(people, frames=dev_frames)
    checks = dict(events=event_controls.controls(windows),
                  people=people_controls.controls(windows, dev) if dev_frames else None)
    results = evaluate(windows, people, load(alerts) if alerts else None,
                       load(observations) if observations else None, allow_drafts=allow_drafts)
    package = Path(__file__).resolve().parent
    code = {p.name:file_hash(p) for p in [package.parent/"config.py", *sorted(package.glob("*.py"))]}
    report = dict(format="benchmark-01", source_code_sha256=digest(code), inventory=inventory,
                  source_clocks=clocks, synthetic_controls=checks, predictions=results,
                  elapsed_s=perf_counter()-started)
    encoded = json.dumps(report, indent=2, allow_nan=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        f.write(encoded)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("benchmark", type=Path)
    cli.add_argument("output", type=Path)
    for field in ("phase0", "alerts", "observations"):
        cli.add_argument("--"+field, type=Path)
    cli.add_argument("--allow-drafts", action="store_true", help="include review scores separately")
    result = run(**vars(cli.parse_args()))
    print(json.dumps(dict(sources=result["inventory"]["sources"],
                          minimum_gaps=result["inventory"]["minimum_count_gaps"],
                          scored_inputs=[k for k,v in result["predictions"].items() if v is not None],
                          elapsed_s=round(result["elapsed_s"], 3)), indent=2))
