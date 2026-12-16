"""Run a two-camera offline fault matrix on the 14 December development recording."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns

import cv2
import numpy as np

from .. import config
from .auto_view import AutoView, version
from .labels import require
from .room_scan import confirmed
from .scene_layers import INTERVAL
from .site_replay import local_file, schedule
from .surroundings import file_hash

# Development windows include rapid successive interruptions. Stop is exclusive.
TRIALS = [(47, 52, "drop"), (115, 120, "small_shift"), (174, 179, "freeze"),
          (218, 223, "compressed"), (240, 245, "black"), (423, 428, "black"),
          (470, 495, "shift"), (576, 581, "small_zoom"), (733, 738, "zoom")]


def perturb(image, kind, previous, tick):
    if kind == "drop":
        return None
    if kind == "freeze":
        require(previous is not None, "no picture to freeze")
        return previous
    if kind == "compressed":
        require(previous is not None, "no picture to recompress")
        ok, raw = cv2.imencode(".jpg", previous, [cv2.IMWRITE_JPEG_QUALITY, 93+tick%3])
        require(ok, "cannot simulate compressed repeat")
        restored = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        require(restored is not None, "cannot decode compressed repeat")
        return restored
    if kind == "black":
        return np.zeros_like(image)
    h, w = image.shape[:2]
    if kind in ("shift", "small_shift"):
        shift = 3 if kind == "small_shift" else 48
        return cv2.warpAffine(image, np.float32([[1, 0, shift], [0, 1, 0]]), (w, h))
    if kind in ("zoom", "small_zoom"):
        ratio = 1.01 if kind == "small_zoom" else 1.05
        return cv2.warpAffine(image, cv2.getRotationMatrix2D((w/2, h/2), 0, ratio), (w, h))
    require(kind is None, "unknown fault")
    return image


def run_camera(folder, camera, times, origin, end, faults, *, check_support=False, refine=False, regional=False):
    name = camera["label"]
    view = AutoView(name, folder.name, check_support=check_support, refine=refine or regional, regional=regional)
    samples = {(at-origin)//INTERVAL: i for i, at in schedule(times, origin, config.ROOM_HZ, end)}
    rows, last, previous, prior_index = [], -1, None, None
    cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    try:
        require(cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(times),
                "source frame count mismatch")
        for tick in range((end-origin)//INTERVAL+1):
            idx = samples.get(tick)
            image = stamp = None
            if idx is not None:
                for _ in range(idx-last):
                    require(cap.grab(), "decode gap")
                last = idx
                ok, image = cap.retrieve()
                require(ok and list(image.shape[1::-1]) == camera["size"], "bad source frame")
                stamp = times[idx]-origin
            kind = next((k for a, b, k in faults if a <= tick < b), None)
            if kind:
                require(image is not None, "fault overlaps a missing input")
                image = perturb(image, kind, previous, tick)
            if image is None:
                stamp = None
            frozen = kind in ("freeze", "compressed")
            actual = prior_index if frozen else idx if image is not None else None
            start = perf_counter_ns()
            row, layer, events = view.update(name, tick, stamp, image)
            elapsed = perf_counter_ns()-start
            digest = None
            if layer is not None:
                digest = hashlib.sha256(layer.tobytes()+events.tobytes()).hexdigest()
            row.update(fault=kind, scheduled_frame=idx, picture_frame=actual,
                       mask_sha256=digest, process_ns=elapsed)
            rows.append(row)
            if not frozen:
                previous, prior_index = image, actual
    finally:
        cap.release()
    return rows


def audit(base, trial, faults):
    """Fail any old evidence, including an old appearance history without a ground draft."""
    require(len(base) == len(trial), "incomplete run")
    if not faults:
        def fields(row):
            return {k: v for k, v in row.items() if k != "process_ns"}

        require(all(fields(x) == fields(y) for x, y in zip(base, trial)), "unaffected view changed")
    checks = []
    for i, (start, stop, kind) in enumerate(faults):
        window = trial[start:stop]
        require(len(window) == stop-start and all(r["fault"] == kind for r in window), "bad injection")
        require(all(r["mask_sha256"] is None and r["ground_cells"] is None
                    and not r["evidence_ns"] for r in window), "evidence leaked during fault")
        limit = faults[i+1][0] if i+1 < len(faults) else len(trial)
        after = trial[stop:limit]
        available = next((r for r in after if r["time_ns"] is not None), None)
        recovered = next((r for r in after if r["mask_sha256"] is not None), None)
        ground = next((r for r in after if r["ground_cells"]), None)
        if available:
            require(all(t >= available["time_ns"] for r in after for t in r["evidence_ns"]),
                    "history crossed interruption")
        if recovered:
            require(recovered["tick"] >= stop+config.ROOM_HZ-1, "recovered before fresh history")
            require(recovered["generation"] > trial[start-1]["generation"],
                    "missing reset after interruption")
        if ground:
            require(ground["tick"] >= stop+config.ROOM_HZ+config.MATCH_FRAMES-2,
                    "ground before fresh confirmation")
        checks.append(dict(start=start, stop=stop, kind=kind, prior_cells=trial[start-1]["ground_cells"],
                           first_state=window[0]["state"],
                           observed_tick=None if recovered is None else recovered["tick"],
                           ground_tick=None if ground is None else ground["tick"]))
    return checks


def replay(folder, mapping, out, seconds=None, *, check_support=False, refine=False, regional=False):
    cameras, times = confirmed(folder, mapping)
    origin = min(ts[0] for ts in times)
    end = max(ts[-1] for ts in times)
    if seconds is not None:
        require(seconds > 0, "invalid duration")
        end = min(end, origin+round(seconds*1e9))
    trials = [f for f in TRIALS if f[1]*INTERVAL <= end-origin]
    require(trials, "no fault window in replay")
    names = [c["label"] for c in cameras]
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    baseline, results = {}, {}
    with ThreadPoolExecutor(2) as pool:
        for case, affected in (("clean", []), ("left", names[:1]), ("right", names[1:]), ("both", names)):
            start = perf_counter_ns()
            jobs = {c["label"]: pool.submit(run_camera, folder, c, ts, origin, end,
                                            trials if c["label"] in affected else [],
                                            check_support=check_support, refine=refine or regional, regional=regional)
                    for c, ts in zip(cameras, times)}
            streams = {name:job.result() for name, job in jobs.items()}
            elapsed = perf_counter_ns()-start
            if not affected:
                baseline = streams
            checks = {name:audit(baseline[name], rows, trials if name in affected else [])
                      for name, rows in streams.items()}
            if case == "both":
                for name, separate in zip(names, ("left", "right")):
                    audit(results[separate]["streams"][name], streams[name], [])
            results[case] = dict(affected=affected, checks=checks, streams=streams, elapsed_ns=elapsed)
            print(case, {name:sum(bool(r["ground_cells"]) for r in rows)
                         for name, rows in streams.items()}, flush=True)
    report = dict(version=version(check_support, refine, regional), take=folder.name, mapping_sha256=file_hash(mapping),
                  origin_ns=origin, duration_ns=end-origin, hz=config.ROOM_HZ,
                  cameras=names, trials=trials, cases=results)
    (out/"report.json").write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--check-support", action="store_true")
    parser.add_argument("--refine", action="store_true", help="include support and boundary checks")
    parser.add_argument("--regional", action="store_true", help="require distributed stable reference tiles")
    cv2.setNumThreads(2)
    replay(**vars(parser.parse_args()))
