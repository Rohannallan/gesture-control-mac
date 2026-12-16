"""Validate one offline floor hint, then replay only subsequent evidence in that view."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import cv2
import numpy as np

from .auto_view import AutoView, version
from .floor_check import build, validate
from .labels import require
from .local_surface import LocalSurface, NAMES, VERSION
from .room_scan import confirmed
from .scene_layers import INTERVAL
from .site_replay import local_file
from .surface_marks import validate as surface_marks
from .surroundings import file_hash


def resolve(folder, mapping, replay, check, answer):
    key = json.loads((check/"key.json").read_text())
    response = json.loads(answer)
    hint = validate(key, response)
    require(hint is not None, "no floor location supplied")
    with TemporaryDirectory() as tmp:
        location = Path(tmp)/"check"
        build(folder, mapping, replay, hint["camera"], location)
        require(json.loads((location/"key.json").read_text()) == key, "floor review source changed")
    return hint


def study(folder, mapping, replay, check, answer, output, *, marks=None):
    original = answer.read_bytes()
    hint = resolve(folder, mapping, replay, check, original)
    cameras, times = confirmed(folder, mapping)
    data = json.loads((replay/"report.json").read_text())
    name = hint["camera"]
    i = next(i for i,c in enumerate(cameras) if c["label"] == name)
    camera, times = cameras[i], times[i]
    source = hint["source"]
    hints = [("floor", hint["pixel"])]
    if marks is not None:
        raw_marks = marks.read_bytes()
        hints.extend(surface_marks(hint, camera["size"], json.loads(raw_marks)))
    view = AutoView(name, folder.name, refine=True, regional=data["version"] == version(True, True, True))
    cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    last, local = -1, None
    samples, masks, states = [], [], []
    try:
        for tick, prior in enumerate(data["cases"]["clean"]["streams"][name]):
            idx = prior["picture_frame"]
            stamp = image = None
            if idx is not None:
                require(last < idx < len(times), "stale frame")
                for _ in range(idx-last):
                    require(cap.grab(), "decode gap")
                last = idx
                ok, image = cap.retrieve()
                require(ok and list(image.shape[1::-1]) == camera["size"], "bad frame")
                stamp = times[idx]-data["origin_ns"]
            row, layer, events = view.update(name, tick, stamp, image)
            digest = None if layer is None else hashlib.sha256(layer.tobytes()+events.tobytes()).hexdigest()
            require(all(row[k] == prior[k] for k in row) and digest == prior["mask_sha256"],
                    "prior evidence changed")
            if idx == source["frame"]:
                require(all(row[k] == source[k] for k in ("epoch", "generation", "time_ns", "reference_ns")),
                        "wrong anchor")
                local = LocalSurface(row, image, hints)
                continue
            if local is None:
                continue
            start = perf_counter_ns()
            record, mask = local.update(row, image, layer)
            samples.append(dict(record, frame=idx, process_ns=perf_counter_ns()-start))
            states.append(dict(row, frame=idx))
            if mask is not None:
                samples[-1]["mask_index"] = len(masks)
                if marks is not None:
                    counts = np.bincount(mask.ravel(), minlength=len(NAMES)+1)
                    samples[-1]["categories"] = dict(zip(NAMES, counts[1:].tolist()))
                masks.append(mask)
    finally:
        cap.release()
    require(local is not None, "reviewed source absent")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"answer.json").write_bytes(original)
    np.savez_compressed(output/"masks.npz", reference=local.base,
                        current=np.stack(masks) if masks else np.empty((0,*local.base.shape), np.uint8))
    # Reduce masks on the recorded grid. A missing mask is never a negative observation.
    coverage = {}
    for category, (u, v) in hints:
        code = NAMES.index(category)+1
        h, w = local.base.shape
        x, y = u*w//camera["size"][0], v*h//camera["size"][1]
        coverage[category] = dict(pixel=[u, v], cell=[x, y], reference_cells=int((local.base == code).sum()),
                              measured=len(masks), unavailable=len(samples)-len(masks),
                              point_ticks=sum(int(mask[y, x] == code) for mask in masks),
                              patch_ticks=sum(int(np.any(mask == code)) for mask in masks))
    report = dict(coverage=coverage, version=VERSION, camera=name, take=folder.name, origin_ns=data["origin_ns"],
                  source=source, pixel=hint["pixel"], categories=NAMES, interval_ns=INTERVAL,
                  answer_sha256=file_hash(output/"answer.json"), replay_sha256=file_hash(replay/"report.json"),
                  mapping_sha256=file_hash(mapping), masks_sha256=file_hash(output/"masks.npz"),
                  anchor_cells=local.total, samples=samples, observations=states)
    if marks is not None:
        (output/"marks.json").write_bytes(raw_marks)
        report["marks_sha256"] = file_hash(output/"marks.json")
    (output/"report.json").write_text(json.dumps(report, allow_nan=False))
    print(name, local.total, len(samples), sum(bool(r["visible"]) for r in samples))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "replay", "check", "answer", "output"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--marks", type=Path)
    cv2.setNumThreads(2)
    study(**vars(cli.parse_args()))
