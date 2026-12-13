"""Find low-change setup observations in existing replays. No scale or floor inference."""

import argparse
from collections import deque
import json
from pathlib import Path

from .. import config
from .floor import FloorPlan
from .labels import identifier, require
from .site import GRID, VERSION


def candidates(camera, rows):
    """One consecutive interval in one camera reference, ending at a real frame."""
    window = deque()
    prior_tick = prior_time = -1
    length = GRID[0]*GRID[1]
    gap = config.MAX_GAP_US*1000
    for row in rows:
        t = row["time_ns"]
        tick = row["tick_ns"]
        require(row["camera"] == camera and row["version"] == VERSION, "wrong camera or version")
        require(type(t) is int and type(tick) is int and prior_tick < tick and prior_time < t <= tick,
                "unordered observation")
        if window and (t - prior_time > gap or tick - prior_tick > gap or
                       row["epoch"] != window[-1][0]["epoch"] or
                       row["baseline_ns"] != window[-1][0]["baseline_ns"]):
            window.clear()
        prior_time, prior_tick = t, tick
        if row["state"] != "observing" or row["tiles"] is None or tick - t > gap:
            window.clear()
            continue
        tiles = row["tiles"]
        excluded = set(tiles["recheck"]) | set(tiles["uncovered"]) | set(tiles["returning"])
        require(all(type(k) is int and 0 <= k < length for k in excluded), "invalid tile")
        window.append((row, excluded))
        begin = tick - config.SETUP_WINDOW_NS
        while len(window) > 1 and window[1][0]["tick_ns"] <= begin:
            window.popleft()
        if window[0][0]["tick_ns"] > begin:
            continue
        changing = set().union(*(miss for _, miss in window))
        stable = length - len(changing)
        if stable >= length*config.SETUP_MIN_STABLE:
            yield dict(camera=camera, epoch=row["epoch"], baseline_ns=row["baseline_ns"],
                       start_ns=window[0][0]["tick_ns"], tick_ns=tick, time_ns=t,
                       frame=row["frame"], stable=stable, excluded=sorted(changing))


def setup_status(report, plan=None):
    """Ask about a missing floor only when its current view has settled."""
    require(report["version"] == VERSION and tuple(report["grid"]) == GRID and
            report["clock"] == "shared_recorder_monotonic", "incompatible replay")
    streams = report["streams"]
    require(streams and all(map(identifier, streams)), "missing cameras")
    end = report["duration_ns"]
    require(type(end) is int and end >= 0, "invalid replay duration")
    floor = FloorPlan(report, plan) if plan is not None else None
    sources = floor.snapshot(end)["sources"] if floor is not None else {}
    choices = {}
    for name, rows in streams.items():
        joined, removed = floor.membership[name] if floor else (0, None)
        require(not rows or rows[-1]["tick_ns"] <= end, "sample beyond replay duration")
        installed = (r for r in rows if r["time_ns"] >= joined
                     and (removed is None or r["tick_ns"] < removed))
        choices[name] = {r["tick_ns"]: r for r in candidates(name, installed)}
    cameras = {}
    for name, options in choices.items():
        best = max(options.values(), key=lambda r: r["stable"], default=None)
        cameras[name] = dict(size=report["sizes"][name], eligible=len(options), best=best,
                             error=report.get("errors", {}).get(name))
    members = list(sources if floor is not None else choices)
    common = set.intersection(*(set(choices[c]) for c in members)) if members else set()

    def quality(tick):
        scores = [choices[c][tick]["stable"] for c in members]
        return min(scores), sum(scores), -tick

    tick = max(common, key=quality, default=None)
    joint = {c: choices[c][tick] for c in members} if common else None
    result = dict(take=report["take"], version=VERSION, cameras=cameras, shared_ticks=len(common),
                  joint=joint, geometry="unverified")
    for camera, entry in result["cameras"].items():
        source = sources.get(camera)
        if floor is not None and source is None:
            entry["next"] = "not_installed"
        elif source is not None and source["status"] == "sampled":
            entry["next"] = "ready"
        else:
            rows = report["streams"][camera]
            latest = rows[-1] if rows else None
            if latest is None or end-latest["time_ns"] > config.MAX_GAP_US*1000:
                entry["next"] = "feed_unavailable"
            elif latest["state"] != "observing":
                entry["next"] = "wait_for_stable_view"
            else:
                last = choices[camera].get(latest["tick_ns"])
                entry["next"] = "guided_floor_check" if last else "wait_for_stable_view"
                entry["current"] = last
    active = [c["next"] for c in result["cameras"].values() if c["next"] != "not_installed"]
    ready = active.count("ready")
    if ready:
        result["geometry"] = "ready" if ready == len(active) else "partial"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text()) if args.plan else None
        print(json.dumps(setup_status(json.loads(args.replay.read_text()), plan), indent=2))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
