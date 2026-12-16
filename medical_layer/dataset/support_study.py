"""Replay camera-local surface support against a frozen, reviewed visibility study."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time

import cv2
import numpy as np

from .. import config
from .labels import require
from .point_review import review_data, score
from .room_scan import VERSION, confirmed
from .surface_study import evaluate
from .surroundings import file_hash


def classify(choice, proposed):
    if choice is None:
        return "pending"
    if choice == "Unclear":
        return "unclear"
    if choice == "Floor":
        return "hit" if proposed else "miss"
    return "false_floor" if proposed else "withheld"


def observations(key, response, stream, masks, *, refine=False):
    """Join by camera, frame, source time and epoch. Keep unscored answers explicit."""
    index = {(s["frame"], s["time_ns"], s["epoch"]): j for j, s in enumerate(stream["samples"])}
    results = []
    for answer in response["answers"]:
        point, choice = answer["point"], answer["choice"]
        if point["camera"] != stream["camera"]:
            continue
        j = index.get((point["frame"], point["time_ns"], point["epoch"]))
        require(j is not None, "reviewed frame missing")
        x, y = point["cell"]
        bits = int(masks[j, y, x])
        group = key["groups"][point["id"]]
        if not refine:
            require(bool(bits & 12) == (group != "nearby"), "review group disagrees with mask")
        results.append(dict(id=point["id"], index=j, group=group, choice=choice,
                            prior=classify(choice, bits & 12), trial=classify(choice, bits & (20 if refine else 4))))
    return results


def run(folder, mapping, original, study, answers, output, *, refine=False):
    key = json.loads((study/"point-key.json").read_text())
    raw = answers.read_bytes()
    response = json.loads(raw)
    score(key, response)
    require(key["version"] in ("point-review-01", "point-review-02")
            and key["take"] == folder.name
            and key["evidence_sha256"] == file_hash(study/"report.json"), "wrong evidence")
    # Regenerate the blinded sample and image hashes directly from the original recording.
    points, hidden, prior = review_data(folder, mapping, original, study)
    for point in points:
        point.pop("jpg")
    require(key["points"] == points and key["groups"] == hidden, "review key changed")
    cameras, times = confirmed(folder, mapping)
    base = json.loads((original/"scan.json").read_text())
    require(prior["version"] == "visibility-study-01" and prior["take"] == folder.name
            and base["version"] == VERSION and base["reference_tick"] == config.ROOM_REFERENCE_TICK
            and [s["source"] for s in base["streams"]] == cameras
            and key["origin_ns"] == prior["origin_ns"] == base["origin_ns"] == min(t[0] for t in times)
            and prior["hz"] == base["hz"] == config.ROOM_HZ
            and prior["duration_ns"] == base["duration_ns"], "requires full matched replay")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    start = time.perf_counter()
    with np.load(original/"layers.npz", allow_pickle=False) as source, \
            np.load(study/"evidence.npz", allow_pickle=False) as archive, ThreadPoolExecutor(2) as pool:
        jobs = []
        for i, name in enumerate(("left", "right")):
            comparison = archive[name]
            before = source[name]
            require(comparison.shape == before.shape, "wrong comparison size")
            jobs.append(pool.submit(evaluate, folder, base["streams"][i], times[i], before,
                                    base["origin_ns"], base["duration_ns"], comparison=comparison, refine=refine))
        left, right = [job.result() for job in jobs]
    elapsed = time.perf_counter()-start
    for (stream, masks), original_stream in zip((left, right), prior["streams"]):
        require(len(stream["samples"]) == len(original_stream["samples"]), "incomplete replay")
        for a, b in zip(stream["samples"], original_stream["samples"]):
            require(all(a[k] == b[k] for k in ("frame", "tick", "time_ns", "epoch"))
                    and a["original" if refine else "prior"] == b["trial"], "mismatched sample")
        stream["review"] = observations(key, response, stream, masks, refine=refine)
        print(stream["camera"], {k:sum(s[k] for s in stream["samples"]) for k in ("prior", "trial")})
    (output/"answers.json").write_bytes(raw)
    np.savez_compressed(output/"evidence.npz", left=left[1], right=right[1])
    bits = dict(persisting=1, returned=2, retained=4, withdrawn=8)
    if refine:
        bits["added"] = 16
    report = dict(version="boundary-study-01" if refine else "support-study-01",
                  take=folder.name, origin_ns=base["origin_ns"],
                  hz=base["hz"], duration_ns=base["duration_ns"], replay_s=elapsed,
                  review_sha256=file_hash(study/"point-key.json"), evidence_sha256=key["evidence_sha256"],
                  answers_sha256=hashlib.sha256(raw).hexdigest(), mask_sha256=file_hash(output/"evidence.npz"),
                  bits=bits,
                  streams=[left[0], right[0]])
    (output/"report.json").write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "original", "study", "answers", "output"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--refine", action="store_true")
    cv2.setNumThreads(2)
    run(**vars(cli.parse_args()))
