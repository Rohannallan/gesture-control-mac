"""Render the injected inputs with measured, independent recovery timelines."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from .auto_view import VERSION, version
from .fault_replay import perturb
from .labels import require
from .room_review import INK, MUTED, label
from .room_scan import confirmed
from .site_replay import local_file
from .surroundings import file_hash

GREEN = (169, 223, 89)
BLUE = (240, 165, 105)
AMBER = (71, 191, 248)
RED = (110, 106, 244)
TRIAL_LABELS = {"drop": "Missing frames", "freeze": "Frozen picture",
                "compressed": "Recompressed frozen picture", "black": "Black picture",
                "shift": "48 px shift", "small_shift": "3 px shift",
                "zoom": "5% zoom", "small_zoom": "1% zoom"}


def color(row):
    if row["ground_cells"]:
        return GREEN
    if row["state"] == "observed":
        return BLUE
    if row["state"] in ("setup", "settling"):
        return AMBER
    return RED


def clips(report):
    """Show single outages on alternating cameras and two simultaneous examples."""
    hz = report["hz"]
    length = len(report["cases"]["clean"]["streams"][report["cameras"][0]])
    for i, (a, b, kind) in enumerate(report["trials"]):
        case = "both" if i in (4, 8) else ("right" if i % 2 else "left")
        next_clip = report["trials"][i+1][0]-hz if i+1 < len(report["trials"]) else length
        yield case, max(0, a-hz), min(length, next_clip, b+3*hz), a, kind


def frame(report, cameras, clip, tick, images):
    case, start, end, injection, kind = clip
    canvas = np.full((800, 1408, 3), (28, 20, 16), np.uint8)
    hz = report["hz"]
    label(canvas, "OFFLINE TEST   /   "+TRIAL_LABELS[kind], 24, 42, INK, .84, 2)
    label(canvas, f"Source clock   {tick/hz:05.1f} s", 1118, 42, MUTED, .65)
    for i, x in enumerate((24, 712)):
        name = cameras[i]["label"]
        item = report["cases"][case]
        rows = item["streams"][name]
        row = rows[tick]
        label(canvas, cameras[i]["name"], x, 98, INK, .77, 2)
        affected = name in item["affected"]
        title = "Injected fault" if affected else "Original input"
        label(canvas, title, x+495, 98, AMBER if affected else MUTED, .60)
        if images[i] is None:
            label(canvas, "No frame received", x+210, 319, RED, .80, 2)
        else:
            canvas[120:498, x:x+672] = cv2.resize(images[i], (672, 378), interpolation=cv2.INTER_AREA)
        status = row["state"].replace("_", " ").upper()
        label(canvas, status, x, 540, color(row), .66, 2)
        cells = row["ground_cells"]
        value = "withheld" if cells is None else f"{cells/576:.2f}%"
        label(canvas, "Ground draft   "+value, x+347, 540, MUTED, .60)
        for y, title, series in ((600, "Clean", report["cases"]["clean"]["streams"][name]),
                                 (654, "Replay", rows)):
            label(canvas, title, x, y+5, INK)
            for j in range(start, end):
                u = x+103+(j-start)*566//(end-start)
                v = x+103+(j-start+1)*566//(end-start)
                cv2.rectangle(canvas, (u, y-14), (v-1, y+12), color(series[j]), -1)
                if series[j]["fault"]:
                    cv2.line(canvas, (u, y+20), (v-1, y+20), INK, 3)
        mark = x+103+round((tick-start+.5)*566/(end-start))
        cv2.line(canvas, (mark, 576), (mark, 686), (0, 0, 0), 5)
        cv2.line(canvas, (mark, 576), (mark, 686), INK, 2)
    for x, tint, name in ((24, GREEN, "Ground draft"), (280, BLUE, "View only"),
                          (498, AMBER, "Collecting evidence"), (866, RED, "Unavailable"),
                          (1145, INK, "Fault interval")):
        cv2.rectangle(canvas, (x, 737), (x+16, 750), tint, -1)
        label(canvas, name, x+28, 751, INK, .61)
    return canvas


def render(folder, mapping, out):
    cameras, times = confirmed(folder, mapping)
    data = json.loads((out/"report.json").read_text())
    require(data["version"] in (VERSION, version(True, False), version(True, True), version(True, True, True))
            and data["mapping_sha256"] == file_hash(mapping)
            and data["cameras"] == [c["label"] for c in cameras], "wrong recording")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "1408x800", "-r", str(data["hz"]), "-i", "-", "-an", "-c:v", "libx264",
           "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", "-n", str(out/"review.mp4")]
    sequence = list(clips(data))
    require(sequence, "empty review")
    last = [-1, -1]
    pictures = [None, None]
    with ExitStack() as stack:
        caps = [cv2.VideoCapture(str(local_file(folder, c["video"]))) for c in cameras]
        for cap in caps:
            stack.callback(cap.release)
        process = stack.enter_context(subprocess.Popen(cmd, stdin=subprocess.PIPE))
        for clip in sequence:
            case, start, end, injection, _ = clip
            for tick in range(start, end):
                images = []
                for i, camera in enumerate(cameras):
                    row = data["cases"][case]["streams"][camera["label"]][tick]
                    idx = row["picture_frame"]
                    if idx is None:
                        images.append(None)
                        continue
                    require(idx >= last[i] and times[i][idx] <= data["origin_ns"]+row["time_ns"],
                            "invalid source frame")
                    if idx != last[i]:
                        for _ in range(idx-last[i]):
                            require(caps[i].grab(), "missing source")
                        ok, pictures[i] = caps[i].retrieve()
                        require(ok, "decode failed")
                        last[i] = idx
                    images.append(perturb(pictures[i], row["fault"], pictures[i], tick))
                canvas = frame(data, cameras, clip, tick, images)
                if tick == injection:
                    require(cv2.imwrite(str(out/f"tick-{tick}.jpg"), canvas), "still write failed")
                process.stdin.write(canvas.tobytes())
    require(process.returncode == 0, "encoder failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "out"):
        parser.add_argument(field, type=Path)
    render(**vars(parser.parse_args()))
