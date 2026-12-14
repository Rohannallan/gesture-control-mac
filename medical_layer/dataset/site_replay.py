"""Run independent per-camera probes concurrently on one recorded take."""

import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

import cv2
import numpy as np

from .labels import identifier, require
from .site import CameraMap, SiteHistory, GRID, VERSION
from .temporal_surface import GroundWatch

SECOND = 1_000_000_000


def local_file(folder, name):
    require(identifier(name), "missing recording file")
    path = (folder/name).resolve()
    require(path.is_relative_to(folder.resolve()), "recording outside take")
    return path


def load_times(folder, camera):
    times = []
    with local_file(folder, camera["frame_times"]).open(encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            row = json.loads(line)
            t = row["timestamp_ns"]
            require(type(row["frame"]) is int and row["frame"] == i, "missing or duplicate frame")
            require(type(t) is int and t >= 0 and (not times or t > times[-1]), "invalid capture time")
            times.append(t)
    require(times and len(times) == camera["frames"], "timing count differs from manifest")
    return times


def schedule(times, origin, hz, until):
    """Keep only the latest sample available at each tick. Never replay a stale backlog."""
    require(type(hz) is int and 0 < hz <= SECOND and times and origin <= times[0], "invalid clock")
    previous = -1
    tick = ((times[0]-origin)*hz + SECOND-1)//SECOND
    while previous < len(times)-1:
        at = origin + tick*SECOND//hz
        if at > until:
            return
        index = bisect_right(times, at) - 1
        if index > previous:
            yield index, at
            previous = index
        tick += 1
        if previous+1 < len(times):
            tick = max(tick, ((times[previous+1]-origin)*hz + SECOND-1)//SECOND)


def replay_camera(folder, camera, times, origin, hz, until, ground=False):
    name = camera["label"]
    probe = GroundWatch(name) if ground else CameraMap(name)
    view = folder.resolve().name
    video = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    rows = []
    last = -1
    try:
        require(video.isOpened(), "cannot open video")
        require(int(video.get(cv2.CAP_PROP_FRAME_COUNT)) == len(times), "video count differs from timing log")
        for index, tick in schedule(times, origin, hz, until):
            for _ in range(index-last):
                require(video.grab(), "missing video frame")
            ok, im = video.retrieve()
            require(ok and list(im.shape[1::-1]) == camera["size"], "decode or size failure")
            start = time.perf_counter_ns()
            if ground:
                evidence, _ = probe.update(name, view, times[index]-origin, im)
                row = evidence.pop("alignment")
                row["ground"] = evidence
            else:
                row = probe.update(times[index]-origin, im)
            row.update(process_ms=(time.perf_counter_ns()-start)/1e6, frame=index, tick_ns=tick-origin)
            rows.append(row)
            last = index
    finally:
        video.release()
    return rows


def replay(folder, hz=15, seconds=None, *, ground=False):
    """Use a single recorder clock. Independent devices need an established clock mapping."""
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    cameras = manifest["cameras"]
    names = [c["label"] for c in cameras]
    require(names and all(map(identifier, names)) and len(set(names)) == len(names), "invalid camera IDs")
    require(type(hz) is int and hz > 0, "invalid sample rate")
    require(seconds is None or seconds > 0, "invalid duration")
    errors, timing = {}, {}
    for c in cameras:
        try:
            timing[c["label"]] = load_times(folder, c)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors[c["label"]] = str(exc)
    require(timing, "no cameras with usable capture times")
    origin = min(ts[0] for ts in timing.values())
    end = max(ts[-1] for ts in timing.values())-origin
    if seconds is not None:
        end = min(end, round(seconds*SECOND))
    until = origin + end
    streams = {name: [] for name in names}
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(timing)) as pool:
        jobs = {c["label"]:pool.submit(replay_camera,folder,c,timing[c["label"]],origin,hz,until,ground)
                for c in cameras if c["label"] in timing}
        for name, job in jobs.items():
            try:
                streams[name] = job.result()
            except (OSError, ValueError, KeyError, TypeError, cv2.error) as exc:
                errors[name] = str(exc)
    elapsed = time.perf_counter()-started
    require(any(streams.values()), "no decodable camera streams")
    history = SiteHistory(streams)
    return dict(version=VERSION, take=folder.resolve().name,
                sizes={c["label"]: c.get("size") for c in cameras},
                clock="shared_recorder_monotonic", duration_ns=end, hz=hz,
                grid=GRID, errors=errors, elapsed_s=elapsed, streams=streams,
                final=history.snapshot(end))


def summary(report):
    cameras = {}
    for name, rows in report["streams"].items():
        ms = [r["process_ms"] for r in rows]
        cameras[name] = dict(samples=len(rows), with_map=sum(r["tiles"] is not None for r in rows),
                             aligned=sum(r["state"]=="aligned" for r in rows),
                             epochs=rows[-1]["epoch"] if rows else None,
                             median_ms=float(np.median(ms)) if ms else None,
                             p95_ms=float(np.percentile(ms,95)) if ms else None)
        if rows and "ground" in rows[0]:
            cameras[name].update(with_ground_draft=sum(r["ground"]["state"] == "draft" for r in rows),
                                 ground_checked=sum(r["ground"]["pixels"] is not None for r in rows))
    return dict(cameras=cameras, errors=report["errors"], elapsed_s=report["elapsed_s"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--hz", type=int, default=15)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--ground", action="store_true", help="include visible ground draft counts")
    args = parser.parse_args()
    try:
        report = replay(args.take, args.hz, args.seconds, ground=args.ground)
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(report, out, allow_nan=False)
        print(json.dumps(summary(report),indent=2))
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
