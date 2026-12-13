"""Offline, opt-in calibration of a single flat target. Never extend scale past its hull."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from .. import config
from .floor import calibrate, check_geometry, project
from .labels import identifier, require
from .renewal import suggest_points
from .setup_scan import setup_status
from .site import GRID
from .surface import interior, proposal
from .site_replay import load_times, local_file
from .target import POINTS, VERSION, locate


def observe(image, camera, row, take):
    """Find the seven points in a setup observation. Always return a draft."""
    require(identifier(take) and identifier(camera) and row["camera"] == camera, "camera mismatch")
    require(row["state"] == "observing" and row.get("tiles") is not None, "unstable view")
    marks = locate(image)
    if marks["reason"]:
        return marks
    points = [[x/1000, y/1000, u, v] for (x, y), (u, v) in zip(POINTS, marks["points"], strict=True)]
    view = dict(take=take, camera=camera, size=list(image.shape[1::-1]), epoch=row["epoch"],
                baseline_ns=row["baseline_ns"], frame=row["frame"], time_ns=row["time_ns"],
                tick_ns=row["tick_ns"], target=VERSION, fit=points[:4], check=points[4:],
                complete=False, review="draft")
    try:
        _, _, error = check_geometry(view, view["size"])
    except (ValueError, cv2.error, np.linalg.LinAlgError) as exc:
        return dict(reason="failed_geometry", detail=str(exc), points=marks["points"])
    return dict(reason=None, view=view, error=error)


def confirm(view, *, rulers_mm, flat, placement, confirmed_ns):
    """Bind a local metric patch only after the two measured axes and placement are checked."""
    require(view["review"] == "draft" and view["target"] == VERSION, "expected a target draft")
    require(flat is True and identifier(placement), "unconfirmed placement")
    require(type(confirmed_ns) is int and confirmed_ns >= view["tick_ns"] >= view["time_ns"]
            >= view["baseline_ns"] >= 0, "invalid confirmation time")
    measured = np.asarray(rulers_mm, dtype=float)
    require(measured.shape == (2,) and np.isfinite(measured).all()
            and np.max(np.abs(measured-[160, 180])) <= config.TARGET_PRINT_ERROR_MM,
            "check print dimensions")
    scale = measured / [160, 180]
    points = view["fit"] + view["check"]
    require(len(view["fit"]) == 4 and len(points) == len(POINTS), "wrong target layout")
    for p, (x, y) in zip(points, POINTS):
        require(p[:2] == [x/1000, y/1000], "wrong target layout")
    corrected = [[p[0]*float(scale[0]), p[1]*float(scale[1]), *p[2:]] for p in points]
    confirmed = dict(view, review="confirmed", valid_from_ns=confirmed_ns,
                     placement=placement, complete=False, rulers_mm=measured.tolist(),
                     fit=corrected[:4], check=corrected[4:])
    calibrate(confirmed, confirmed["size"])
    return confirmed


def distance(view, observation, endpoints, take):
    """Metres between two independently verified coplanar points in this exact source frame."""
    require(view.get("target") == VERSION and identifier(view.get("placement"))
            and view["take"] == take, "missing placement or wrong recording")
    require(observation["state"] == "observing" and all(
        observation[k] == view[k] for k in ("camera", "frame", "epoch", "baseline_ns", "time_ns", "tick_ns")
    ), "wrong observation")
    matrix, _, _ = calibrate(view, view["size"])
    xy = np.asarray(endpoints, np.float64)
    require(xy.shape == (2, 2) and np.isfinite(xy).all(), "expected two image points")
    bounds = np.float32([p[2:] for p in view["fit"]])
    require(all(cv2.pointPolygonTest(bounds, tuple(p), False) >= 0 for p in xy),
            "outside checked area")
    coords = project(np.linalg.inv(matrix), xy)
    return dict(metres=float(np.linalg.norm(coords[1]-coords[0])), xy_m=coords.tolist(),
                points=xy.tolist(), source_frame=view["frame"], camera=view["camera"],
                placement=view["placement"], time_ns=view["time_ns"], version=VERSION,
                take=take, confirmed_ns=view["valid_from_ns"])


def inspect_take(folder, data, camera, plan=None):
    """Load the exact last eligible frame. Never use a historical best for current scale."""
    require(folder.resolve().name == data["take"], "wrong recording")
    entry = setup_status(data, plan)["cameras"][camera]
    if entry["next"] != "guided_floor_check":
        return dict(action=entry["next"])
    row = data["streams"][camera][-1]
    manifest = json.loads((folder/"manifest.json").read_text())
    sources = [c for c in manifest["cameras"] if c["label"] == camera]
    require(len(sources) == 1, "missing or duplicate camera")
    source = sources[0]
    index = row["frame"]
    times = load_times(folder, source)
    require(type(index) is int and 0 <= index < len(times), "frame absent")
    first = data["streams"][camera][0]
    require(type(first["frame"]) is int and 0 <= first["frame"] <= index, "invalid initial frame")
    require(times[index] - times[first["frame"]] == row["time_ns"] - first["time_ns"],
            "frame time mismatch")
    video = cv2.VideoCapture(str(local_file(folder, source["video"])))
    try:
        require(video.isOpened() and int(video.get(cv2.CAP_PROP_FRAME_COUNT)) == len(times),
                "recording does not match frame log")
        for _ in range(index+1):
            require(video.grab(), "missing frame")
        ok, image = video.retrieve()
        require(ok and list(image.shape[1::-1]) == entry["size"] == source["size"], "wrong dimensions")
    finally:
        video.release()
    result = observe(image, camera, row, data["take"])
    if result["reason"] == "missing_marks" and len(result["missing"]) == len(POINTS):
        # Provide a conservative reference area for guidance when no sheet is present.
        blocked = np.zeros(GRID, dtype=np.uint8)
        blocked.flat[entry["current"]["excluded"]] = 255
        mask = proposal(image, cv2.resize(blocked, tuple(entry["size"]), interpolation=cv2.INTER_NEAREST))
        area = interior(mask)
        result.update(action="guided_floor_check", boundary_draft=area,
                      proposed_pixels=int(np.count_nonzero(mask)),
                      landmarks=suggest_points(image, area) if area else None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("replay", type=Path)
    parser.add_argument("camera")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--rulers-mm", nargs=2, type=float, metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--flat", action="store_true", help="Confirm sheet is flat on the measured plane")
    parser.add_argument("--placement", help="ID for this placement of this sheet")
    parser.add_argument("--confirmed-ns", type=int)
    parser.add_argument("--points", nargs=4, type=float, metavar=("U1", "V1", "U2", "V2"))
    args = parser.parse_args()
    try:
        data = json.loads(args.replay.read_text())
        plan = json.loads(args.plan.read_text()) if args.plan else None
        result = inspect_take(args.folder, data, args.camera, plan)
        if args.points and result.get("view"):
            require(args.rulers_mm and args.confirmed_ns is not None, "need ruler readings and confirmation time")
            view = confirm(result["view"], rulers_mm=args.rulers_mm, flat=args.flat,
                           placement=args.placement, confirmed_ns=args.confirmed_ns)
            row = data["streams"][args.camera][-1]
            result["measurement"] = distance(view, row, np.reshape(args.points, (2, 2)), data["take"])
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, TypeError, cv2.error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
