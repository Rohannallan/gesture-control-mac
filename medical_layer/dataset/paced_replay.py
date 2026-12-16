"""Pace audited local recordings at receipt speed. Drop overdue work per camera."""

import argparse
import re
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns, sleep

import cv2

from .. import config
from .auto_view import AutoView
from .labels import require
from .scene_layers import INTERVAL
from .site_replay import load_times, local_file
from .surroundings import file_hash


def due(next_tick, elapsed, final):
    """One slot only, even when decoding another camera stalls."""
    return min(final, max(next_tick, elapsed//INTERVAL))


def replay_camera(folder, camera, times, origin, last_tick, start, regional):
    cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    label = camera["label"]
    view = AutoView(label, folder.name, refine=True, regional=regional)
    rows = []
    last = -1
    next_tick = 0
    try:
        require(cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(times),
                "bad frame count")
        while next_tick <= last_tick:
            target = start+next_tick*INTERVAL
            wait = target-perf_counter_ns()
            if wait > 0:
                sleep(wait/1e9)
            tick = due(next_tick, perf_counter_ns()-start, last_tick)
            deadline = start+tick*INTERVAL
            idx = bisect_right(times, origin+tick*INTERVAL)-1
            image = stamp = frame = None
            if idx > last:
                for _ in range(idx-last):
                    require(cap.grab(), "decode gap")
                last = idx
                ok, image = cap.retrieve()
                require(ok and list(image.shape[1::-1]) == camera["size"], "source mismatch")
                frame, stamp = idx, times[idx]-origin
            begin = perf_counter_ns()
            row, layer, events = view.update(label, tick, stamp, image)
            elapsed = perf_counter_ns()-begin
            digest = None if layer is None else hashlib.sha256(layer.tobytes()+events.tobytes()).hexdigest()
            rows.append(dict(row, frame=frame, skipped=tick-next_tick, process_ns=elapsed,
                             mask_sha256=digest, finish_ns=perf_counter_ns()-deadline))
            next_tick = tick+1
    finally:
        cap.release()
    return rows


def run(folder, audit, output, seconds=None, *, regional=False):
    manifest = json.loads((folder/"manifest.json").read_text())
    audit_digest = file_hash(audit)
    records = json.loads(audit.read_text())["recordings"]
    cameras = manifest["cameras"]
    # Legacy manifests omit the leading date. The intake audit binds the full folder and hashes.
    short = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", folder.name)
    require(manifest["take"] in (folder.name, short) and len(cameras) >= 2 and
            len({c["label"] for c in cameras}) == len(cameras), "invalid camera set")
    timing = {}
    for c in cameras:
        match = [r for r in records if r["take"] == folder.name and r["camera"] == c["label"]]
        require(len(match) == 1 and match[0]["permission"] == "everyone_consented", "missing audit")
        r = match[0]
        for field, key in (("video", "sha256"), ("frame_times", "frame_times_sha256")):
            require(file_hash(local_file(folder, c[field])) == r[key], "source changed")
        timing[c["label"]] = load_times(folder, c)
    origin = min(ts[0] for ts in timing.values())
    duration = max(ts[-1] for ts in timing.values())-origin
    if seconds is not None:
        require(seconds > 0, "invalid length")
        duration = min(duration, round(seconds*1e9))
    last = duration//INTERVAL
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    start = perf_counter_ns()+config.SETUP_WINDOW_NS
    with ThreadPoolExecutor(len(cameras)) as pool:
        jobs = {c["label"]:pool.submit(replay_camera, folder, c, timing[c["label"]], origin,
                                       last, start, regional) for c in cameras}
        streams, errors = {}, {}
        for name, job in jobs.items():
            try:
                streams[name] = job.result()
            except (ValueError, OSError, cv2.error) as exc:
                # A failed decoder cannot invalidate another camera's recorded measurements.
                errors[name] = str(exc)
    require(file_hash(audit) == audit_digest, "audit changed during replay")
    for name, rows in streams.items():
        require(len(rows)+sum(r["skipped"] for r in rows) == last+1, "unaccounted tick")
        print(name, len(rows), sum(r["state"] == "observed" for r in rows),
              sum(r["finish_ns"] >= INTERVAL for r in rows))
    report = dict(version="paced-replay-01", regional=regional, take=folder.name, origin_ns=origin, hz=config.ROOM_HZ,
                  audit_sha256=audit_digest, duration_ns=duration, streams=streams,
                  complete=not errors, errors=errors)
    (output/"report.json").write_text(json.dumps(report, allow_nan=False))
    require(not errors, "incomplete replay, see report for failed cameras")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "audit", "output"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--seconds", type=float)
    cli.add_argument("--regional", action="store_true")
    cv2.setNumThreads(2)
    run(**vars(cli.parse_args()))
