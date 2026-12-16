"""Offer one local floor hint only for an observed view without a reliable patch."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import cv2

from .. import config
from .auto_view import version
from .labels import require
from .room_scan import confirmed
from .scene_layers import INTERVAL
from .site_replay import local_file
from .surroundings import file_hash

VERSION = "floor-check-01"


def select(rows):
    """Show the quietest usable observation from each third of the clean replay."""
    require(rows and all(row["tick"] == i and row["fault"] is None for i, row in enumerate(rows)),
            "only complete clean replays are eligible")
    seen = [r for r in rows if r["state"] == "observed"]
    if not seen or any(r["ground_cells"] for r in seen):
        return []
    result = []
    for third in range(3):
        part = [r for r in seen if 3*r["tick"]//len(rows) == third and r["quiet_cells"] > 0]
        if part:
            result.append(max(part, key=lambda r: r["quiet_cells"]))
    return result


def validate(key, response):
    """Return one source-bound hint or an explicit statement about the displayed views."""
    require(key["version"] == VERSION and response["review"] == key, "wrong floor review")
    point = response["point"]
    if response["choice"] in ("not_visible", "unclear"):
        require(point is None, "unexpected location")
        return None
    require(response["choice"] == "floor" and isinstance(point, dict), "wrong answer")
    index = point["index"]
    require(type(index) is int and 0 <= index < len(key["frames"]), "wrong frame")
    x, y = point["pixel"]
    w, h = key["size"]
    require(all(type(v) is int for v in (x, y)) and 0 <= x < w and 0 <= y < h, "invalid pixel")
    return dict(camera=key["camera"], take=key["take"], source=key["frames"][index], pixel=[x, y])


def build(folder, mapping, replay, camera, output):
    cameras, times = confirmed(folder, mapping)
    data = json.loads((replay/"report.json").read_text())
    origin = min(t[0] for t in times)
    require(data["version"] in (version(True, True), version(True, True, True))
            and data["take"] == folder.name
            and data["mapping_sha256"] == file_hash(mapping) and data["origin_ns"] == origin
            and data["duration_ns"] == max(t[-1] for t in times)-origin
            and data["hz"] == config.ROOM_HZ, "requires a full boundary replay")
    require(camera in [c["label"] for c in cameras], "unknown camera")
    i = next(i for i, c in enumerate(cameras) if c["label"] == camera)
    source = cameras[i]
    rows = data["cases"]["clean"]["streams"][camera]
    require(len(rows) == data["duration_ns"]//INTERVAL+1, "incomplete replay")
    chosen = select(rows)
    require(chosen, "view has a patch or lacks usable observations")
    frames, images = [], []
    cap = cv2.VideoCapture(str(local_file(folder, source["video"])))
    last = -1
    try:
        for row in chosen:
            frame = row["picture_frame"]
            require(row["camera"] == camera and row["view"] == folder.name
                    and row["version"] == data["version"] and last < frame < len(times[i])
                    and frame == row["scheduled_frame"] and times[i][frame]-origin == row["time_ns"],
                    "unmatched source sample")
            for _ in range(frame-last):
                require(cap.grab(), "missing image")
            last = frame
            ok, image = cap.retrieve()
            require(ok and list(image.shape[1::-1]) == source["size"], "invalid image")
            ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
            require(ok, "cannot encode")
            raw = jpeg.tobytes()
            frames.append(dict(frame=frame, time_ns=row["time_ns"], epoch=row["epoch"],
                               generation=row["generation"], reference_ns=row["reference_ns"],
                               jpg_sha256=hashlib.sha256(raw).hexdigest()))
            images.append(base64.b64encode(raw).decode("ascii"))
    finally:
        cap.release()
    key = dict(version=VERSION, camera=camera, device=source["name"], take=folder.name,
               size=source["size"], frames=frames, origin_ns=origin,
               replay_sha256=file_hash(replay/"report.json"))
    template = Path(__file__).with_name("floor_check.html").read_text()
    payload = json.dumps(dict(review=key, images=images)).replace("<", "\\u003c")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"key.json").write_text(json.dumps(key))
    (output/"index.html").write_text(template.replace("/*DATA*/", payload))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    make = sub.add_parser("build")
    for field in ("folder", "mapping", "replay", "output"):
        make.add_argument(field, type=Path)
    make.add_argument("camera")
    check = sub.add_parser("check")
    check.add_argument("key", type=Path)
    check.add_argument("answer", type=Path)
    args = cli.parse_args()
    if args.action == "build":
        build(args.folder, args.mapping, args.replay, args.camera, args.output)
    else:
        response = json.loads(args.answer.read_text())
        hint = validate(json.loads(args.key.read_text()), response)
        print(json.dumps(dict(choice=response["choice"], hint=hint)))
