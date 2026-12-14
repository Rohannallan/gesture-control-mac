"""Render independent drafts and appearance histories with exact source frame references."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from .labels import require
from .room_review import HEIGHT, INK, MUTED, OFFSETS, WIDTH, label
from .room_scan import confirmed
from .site_replay import SECOND, local_file
from .surroundings import file_hash

MINT, BLUE, PURPLE, GOLD = (167, 237, 70), (250, 155, 94), (234, 124, 210), (60, 197, 252)


def template(report, cameras):
    panel = np.full((HEIGHT, WIDTH, 3), (27, 20, 16), np.uint8)
    for x, camera, stream in zip(OFFSETS, cameras, report["streams"]):
        label(panel, camera["name"]+"  /  "+camera["position"], x, 44, size=.78, weight=2)
        label(panel, "Candidate ground", x, 553, MUTED)
        label(panel, "Image history", x+392, 553, MUTED)
        for dx, name, color in ((0, "Prior", BLUE), (158, "Added", MINT),
                                (392, "Persists", PURPLE), (590, "Returns", GOLD)):
            cv2.rectangle(panel, (x+dx, 805), (x+dx+11, 816), color, -1)
            label(panel, name, x+dx+19, 817, INK, .51)
        label(panel, "Ground draft area    /    prior + added", x, 865, MUTED, .54)
        peak = max((r["trial"] for r in stream["samples"]), default=0)
        label(panel, f"Peak   {peak/(320*180):.2%}", x+594, 865, MUTED, .54)
        for row in stream["samples"]:
            u = x+round(row["tick"]*SECOND/report["hz"]/max(report["duration_ns"], 1)*767)
            for key, color in (("trial", MINT), ("base", BLUE)):
                if row[key]:
                    height = round(row[key]/peak*53)
                    cv2.line(panel, (u, 934), (u, 934-height), color)
    return panel


def view(canvas, x, image, bits, row):
    label(canvas, "Frame "+str(row["frame"]), x+356, 44, MUTED)
    label(canvas, f'{row["time_ns"]/SECOND:06.3f} s', x+633, 44, INK, .72, 2)
    canvas[72:504, x:x+768] = cv2.resize(image, (768, 432), interpolation=cv2.INTER_AREA)
    source = cv2.resize(image, (320, 180), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
    background = cv2.cvtColor(gray//3, cv2.COLOR_GRAY2BGR)
    for dx, palettes in [(0, [(4, BLUE), (8, MINT)]), (392, [(1, PURPLE), (2, GOLD)])]:
        frame = background.copy()
        for bit, color in palettes:
            frame[bits & bit != 0] = color
        canvas[570:777, x+dx:x+dx+368] = cv2.resize(frame, (368, 207), interpolation=cv2.INTER_NEAREST)
    for dx, key in zip((82, 255, 505, 701), ("base", "added", "persisting", "returns")):
        value = row[key]/bits.size
        label(canvas, f"{value:.2%}" if value == 0 or value >= .0001 else "<0.01%",
              x+dx, 817, MUTED, .49)


def render(folder, mapping, original, out, stills):
    report = json.loads((out/"report.json").read_text())
    cameras, times = confirmed(folder, mapping)
    baseline = json.loads((original/"scan.json").read_text())
    require(report["source_sha256"] == file_hash(original/"scan.json")
            and baseline["camera_map_sha256"] == file_hash(mapping)
            and report["mask_sha256"] == file_hash(out/"evidence.npz")
            and [s["camera"] for s in report["streams"]] == [c["label"] for c in cameras],
            "wrong scan or evidence")
    hz = report["hz"]
    layout = template(report, cameras)
    with np.load(out/"evidence.npz", allow_pickle=False) as z:
        masks = [z[key] for key in ("left", "right")]
    index = [{row["tick"]: (j, row) for j, row in enumerate(s["samples"])} for s in report["streams"]]
    last = [-1, -1]
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{WIDTH}x{HEIGHT}", "-r", str(hz), "-i", "-", "-an", "-c:v", "libx264",
           "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", "-n", str(out/"review.mp4")]
    with ExitStack() as stack:
        caps = [cv2.VideoCapture(str(local_file(folder, camera["video"]))) for camera in cameras]
        for cap in caps:
            stack.callback(cap.release)
        process = stack.enter_context(subprocess.Popen(cmd, stdin=subprocess.PIPE))
        for tick in range(report["duration_ns"]*hz//SECOND+1):
            canvas = layout.copy()
            for i, x in enumerate(OFFSETS):
                if tick not in index[i]:
                    label(canvas, "View unavailable", x+267, 288, MUTED)
                    continue
                j, row = index[i][tick]
                frame = row["frame"]
                require(frame > last[i] and times[i][frame] == report["origin_ns"]+row["time_ns"]
                        and row["time_ns"] <= tick*SECOND//hz, "source timestamp mismatch")
                for _ in range(frame-last[i]):
                    require(caps[i].grab(), "missing frame")
                ok, image = caps[i].retrieve()
                require(ok, "decode failure")
                last[i] = frame
                view(canvas, x, image, masks[i][j], row)
                u = x+round(tick*SECOND/hz/max(report["duration_ns"], 1)*767)
                cv2.line(canvas, (u, 880), (u, 939), INK, 2)
            if tick in stills:
                require(cv2.imwrite(str(out/f"tick-{tick}.jpg"), canvas), "still write failed")
            process.stdin.write(canvas.tobytes())
    require(process.returncode == 0, "encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "original", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--stills", nargs="*", type=int, default=[])
    render(**vars(parser.parse_args()))
