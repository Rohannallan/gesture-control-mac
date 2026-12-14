"""Local offline review of a confirmed two-camera take. Never modifies input files."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .. import config
from .labels import require
from .repeat_geometry import compare_views
from .scene_layers import FrameChange, INTERVAL, KEY, Layers, MAX_GAP, bursts
from .site_replay import SECOND, load_times, local_file, schedule
from .surface import SIZE
from .surroundings import file_hash
from .target import locate
from .temporal_surface import GroundWatch
from .view_check import features
from .view_watch import ViewWatch, reference_size

VERSION = "room-scan-01"


def confirmed(folder, mapping):
    data = json.loads(local_file(folder, "manifest.json").read_text())
    verified = json.loads(mapping.read_text())
    cameras = data["cameras"]
    require(data["clock"] == "shared_recorder_monotonic" and
            data["take"] == verified["take"] == folder.resolve().name, "wrong take or clock")
    require(len(cameras) == len(verified["streams"]) == 2, "expected two streams")
    times = []
    for camera, stream in zip(cameras, verified["streams"]):
        for field, other in (("label", "camera"), ("name", "device"), ("position", "position"),
                             ("video", "source"), ("frame_times", "frame_times"),
                             ("size", "size"), ("frames", "frames")):
            require(camera[field] == stream[other], "camera map mismatch")
        for key, digest in (("video", "sha256"), ("frame_times", "timing_sha256")):
            path = local_file(folder, camera[key])
            require(path.is_file() and file_hash(path) == stream[digest], "source hash mismatch")
        times.append(load_times(folder, camera))
    a, b = verified["streams"]
    require(a["camera"] != b["camera"] and a["sha256"] != b["sha256"], "duplicate view")
    return cameras, times


def scan_camera(folder, camera, times, origin, until):
    name = camera["label"]
    motion, layers, ground = FrameChange(), Layers(), GroundWatch(name)
    ticks = dict(schedule(times, origin, config.ROOM_HZ, until))
    frames, observations, masks, landmarks = [], [], [], {}
    fixed = None
    cap = cv2.VideoCapture(str(local_file(folder, camera["video"])))
    try:
        require(cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(times),
                "source frame count mismatch")
        for i, timestamp in enumerate(times):
            if timestamp > until:
                break
            ok, image = cap.read()
            require(ok and list(image.shape[1::-1]) == camera["size"], "decode or size failure")
            small = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)
            t = timestamp-origin
            record, recent = motion.update(t, small)
            frames.append(dict(frame=i, **record))
            if i not in ticks or ticks[i]-timestamp > MAX_GAP:
                continue
            tick_ns = ticks[i]-origin
            tick = tick_ns // INTERVAL
            sample, draft = ground.update(name, folder.name, t, image)
            check = None
            if tick == config.ROOM_REFERENCE_TICK:
                fixed = ViewWatch(image)
            if fixed is not None and (tick-config.ROOM_REFERENCE_TICK) % config.ROOM_HZ == 0:
                desc = fixed.features if tick == config.ROOM_REFERENCE_TICK else features(reference_size(image))
                check = fixed.compare_features(desc, measure=True)
                check["target"] = locate(image)["reason"] or "complete"
                landmarks[tick_ns] = (check["state"], desc)
            layer = layers.update(tick, small, recent, sample["alignment"], draft, check, image)
            counts = np.bincount(layer.ravel(), minlength=len(KEY)).tolist()
            observations.append(dict(frame=i, tick_ns=tick_ns, check=check, ground=sample,
                                     counts=dict(zip(KEY, counts))))
            masks.append(layer)
        if until >= times[-1]:
            require(not cap.grab(), "unlogged frame")
    finally:
        cap.release()
    require(masks, "no review samples")
    return dict(source=camera, frames=frames, observations=observations, bursts=bursts(frames),
                reference_available=layers.reference is not None), np.stack(masks), landmarks


def scan(folder, mapping, out, seconds=None):
    start = perf_counter()
    cameras, times = confirmed(folder, mapping)
    origin = min(ts[0] for ts in times)
    until = max(ts[-1] for ts in times)
    if seconds is not None:
        require(seconds > 0, "invalid duration")
        until = min(until, origin+round(seconds*SECOND))
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(scan_camera, folder, c, ts, origin, until) for c, ts in zip(cameras, times)]
        a, b = [job.result() for job in jobs]
    geometry = compare_views(a[2], b[2], (until-origin)//2)
    np.savez_compressed(out/"layers.npz", left=a[1], right=b[1])
    report = dict(version=VERSION, take=folder.name, camera_map_sha256=file_hash(mapping),
                  mask_sha256=file_hash(out/"layers.npz"), origin_ns=origin,
                  duration_ns=until-origin, hz=config.ROOM_HZ,
                  reference_tick=config.ROOM_REFERENCE_TICK, key=KEY, streams=[a[0], b[0]],
                  geometry=geometry, elapsed_s=perf_counter()-start)
    (out/"scan.json").write_text(json.dumps(report, allow_nan=False))
    print([(s["source"]["label"], len(s["frames"]), len(s["observations"]),
            s["reference_available"]) for s in report["streams"]], report["elapsed_s"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    scan(args.take, args.mapping, args.out, args.seconds)
