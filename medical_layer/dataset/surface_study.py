"""Paired, read-only comparison against a verified phase 0 room scan."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

import cv2
import numpy as np

from .. import config
from .appearance_history import AppearanceHistory, PERSISTING, RETURNED
from .epipolar import screen
from .labels import require
from .room_scan import VERSION, confirmed
from .scene_layers import GROUND, INTERVAL, Layers, QUIET, RECENT
from .site_replay import local_file, schedule
from .surface import SIZE
from .surroundings import file_hash
from .temporal_surface import GroundWatch


def evaluate(folder, stream, times, source, origin, end, *, comparison=None, refine=False):
    camera = stream["source"]
    name = camera["label"]
    require(not refine or comparison is not None, "boundary needs comparison")
    candidate = GroundWatch(name, complementary=True, check_support=comparison is not None, refine=refine)
    layers, history = Layers(refine=refine), AppearanceHistory(name)
    cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    last = -1
    rows, maps = [], []
    try:
        require(len(source) == len(stream["observations"]), "baseline mask count mismatch")
        require(cap.isOpened(), "cannot open source")
        samples = schedule(times, origin, config.ROOM_HZ, end+origin)
        for idx, at in samples:
            if at-times[idx] > config.MAX_GAP_US*1000:
                continue
            require(len(rows) < len(source) and len(rows) < len(stream["observations"]),
                    "missing baseline sample")
            obs = stream["observations"][len(rows)]
            t = times[idx]-origin
            require(obs["frame"] == idx and obs["tick_ns"] == at-origin and
                    obs["ground"]["time_ns"] == t, "unmatched source sample")
            for _ in range(idx-last):
                require(cap.grab(), "missing frame")
            last = idx
            ok, im = cap.retrieve()
            require(ok and list(im.shape[1::-1]) == camera["size"], "decode or size failure")
            before = source[len(rows)]
            tick = (at-origin)//INTERVAL
            small = cv2.resize(im, SIZE, interpolation=cv2.INTER_AREA)
            recent = None if stream["frames"][idx]["recent"] is None else before == RECENT
            start = time.perf_counter_ns()
            record, ground = candidate.update(name, folder.name, t, im)
            alignment = record["alignment"]
            current = layers.update(tick, small, recent, alignment, ground, obs["check"], im,
                                    passage=candidate.passage)
            events = history.update(tick, current, alignment, obs["check"])
            elapsed = time.perf_counter_ns()-start
            old, new = before == GROUND, current == GROUND
            bits = events.copy()
            if comparison is None:
                require(not (old & ~new).any(), "lost baseline draft")
                require(np.array_equal(before[~new], current[~new]), "non-ground evidence changed")
                require(np.all(before[new & ~old] == QUIET), "ineligible new draft")
                first, delta = old, new & ~old
                counts = dict(base=int(old.sum()), added=int(delta.sum()))
            else:
                prior = comparison[len(rows)]
                proposed = (prior & 12) != 0
                require(np.array_equal(old, (prior & 4) != 0), "baseline draft mismatch")
                require(np.array_equal(events, prior & 3), "appearance history changed")
                if refine:
                    raw = layers.raw_ground
                    proposed = np.zeros_like(new) if raw is None else raw
                    require(not (proposed & ((prior & 12) == 0)).any(), "support added cells")
                require(np.array_equal(np.where(old, QUIET, before), np.where(new, QUIET, current)),
                        "non-ground evidence changed")
                first, delta = new & proposed, proposed & ~new
                counts = dict(prior=int(proposed.sum()), withdrawn=int(delta.sum()))
                if refine:
                    extra = new & ~proposed
                    counts.update(added=int(extra.sum()), original=int(np.count_nonzero(prior & 12)))
                    bits[extra] |= 16
                else:
                    require(not (new & ~proposed).any(), "support added cells")
            rows.append(dict(tick=tick, frame=idx, time_ns=t, epoch=alignment["epoch"],
                             trial=int(new.sum()), **counts,
                             persisting=int((events == PERSISTING).sum()),
                             returns=int((events == RETURNED).sum()), process_ns=elapsed))
            maps.append(bits | (first.astype(np.uint8) << 2) | (delta.astype(np.uint8) << 3))
    finally:
        cap.release()
    require(len(rows) > 0, "no samples")
    return dict(camera=name, samples=rows), np.stack(maps)


def study(folder, mapping, original, output, seconds=None):
    start = time.perf_counter()
    cameras, times = confirmed(folder, mapping)
    data = json.loads((original/"scan.json").read_text())
    require(data["version"] == VERSION and data["camera_map_sha256"] == file_hash(mapping)
            and [s["source"] for s in data["streams"]] == cameras
            and data["origin_ns"] == min(t[0] for t in times)
            and data["hz"] == config.ROOM_HZ and data["reference_tick"] == config.ROOM_REFERENCE_TICK
            and data["mask_sha256"] == file_hash(original/"layers.npz"), "incompatible baseline")
    end = data["duration_ns"]
    if seconds is not None:
        require(seconds > 0, "invalid duration")
        end = min(end, int(seconds*1e9))
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with np.load(original/"layers.npz", allow_pickle=False) as archive, ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(evaluate, folder, s, ts, archive[key], data["origin_ns"], end)
                for s, ts, key in zip(data["streams"], times, ("left", "right"))]
        left, right = [j.result() for j in jobs]
    geometry = data["geometry"]
    looks = [row for row in geometry["looks"] if row["tick_ns"] <= end]
    test = screen(looks, end//2)
    np.savez_compressed(output/"evidence.npz", left=left[1], right=right[1])
    report = dict(version="visibility-study-01", take=folder.name, hz=config.ROOM_HZ,
                  origin_ns=data["origin_ns"], duration_ns=end,
                  source_sha256=file_hash(original/"scan.json"),
                  mask_sha256=file_hash(output/"evidence.npz"),
                  bits=dict(persisting=1, returned=2, original=4, added=8),
                  streams=[left[0], right[0]], epipolar=test, elapsed_s=time.perf_counter()-start)
    (output/"report.json").write_text(json.dumps(report, allow_nan=False))
    for s in report["streams"]:
        print(s["camera"], len(s["samples"]), {key:sum(i[key] > 0 for i in s["samples"])
              for key in ("base", "trial", "added", "persisting", "returns")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "original", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--seconds", type=float)
    cv2.setNumThreads(2)
    study(**vars(parser.parse_args()))
