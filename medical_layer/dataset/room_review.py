"""Render local diagnostic playback from exact source indices and recorded scan masks."""

import argparse
import base64
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from .labels import require
from .room_scan import VERSION, confirmed
from .scene_layers import KEY
from .site_replay import SECOND, local_file
from .surroundings import file_hash

INK, MUTED = (242, 245, 251), (181, 169, 154)
COLORS = [(58, 46, 41), (179, 135, 87), (62, 184, 255), (240, 138, 201), (170, 232, 85)]
NAMES = ["Unknown", "Quiet match", "Recent change", "Settled change", "Ground draft"]
WIDTH, HEIGHT = 1600, 960
OFFSETS = [24, 808]


def label(canvas, text, x, y, color=INK, size=0.61, weight=1):
    cv2.putText(canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, size, color, weight, cv2.LINE_AA)


def timeline(report):
    canvas = np.full((HEIGHT, WIDTH, 3), (27, 20, 16), np.uint8)
    duration = max(1, report["duration_ns"])
    for x, s in zip(OFFSETS, report["streams"]):
        c = s["source"]
        label(canvas, c["name"] + "  /  " + c["position"], x, 46, size=0.82, weight=2)
        label(canvas, "Recent change   /   area of image", x, 846, MUTED)
        for i, name in enumerate(NAMES):
            y = 590 + 43*i
            cv2.rectangle(canvas, (x+516, y-14), (x+532, y+2), COLORS[i], -1)
            label(canvas, name, x+544, y, size=0.52)
        for k in range(0, duration//SECOND+1, 10):
            u = x + int(k*SECOND/duration*767)
            cv2.line(canvas, (u, 858), (u, 920), (56, 48, 43))
            label(canvas, str(k)+"s", u, 943, MUTED, 0.45)
        for row in s["frames"]:
            if row["recent"] is not None:
                u = x + int(row["time_ns"]/duration*767)
                cv2.line(canvas, (u, 919), (u, 919-round(row["recent"]*60)), COLORS[2])
        label(canvas, "100%", x+713, 869, MUTED, 0.45)
        label(canvas, "0%", x+734, 919, MUTED, 0.45)
    return canvas


def panel(canvas, x, entry, source, layer, frame):
    if entry is None:
        label(canvas, "View unavailable", x+267, 288, MUTED)
        return
    canvas[72:504, x:x+768] = cv2.resize(source, (768, 432), interpolation=cv2.INTER_AREA)
    display = np.uint8(COLORS)[layer]
    canvas[528:807, x:x+496] = cv2.resize(display, (496, 279), interpolation=cv2.INTER_NEAREST)
    label(canvas, "Source  " + str(entry["frame"]), x+336, 45, MUTED)
    label(canvas, f'{frame["time_ns"]/SECOND:06.3f} s', x+630, 46, INK, 0.72, 2)
    state = entry["ground"]["alignment"]["state"]
    check = entry["check"]
    if check and check["state"] != "consistent":
        state = "view " + check["state"]
    label(canvas, state.upper(), x+516, 546, MUTED, 0.56)
    for i, key in enumerate(KEY):
        amount = entry["counts"][key] / layer.size
        value = f"{amount:.1%}" if not 0 < amount < 0.001 else "<0.1%"
        label(canvas, value, x+700, 590+43*i, INK, 0.51)
    label(canvas, "Appearance only", x+516, 807, MUTED, 0.52)


def review(folder, mapping, out, stills):
    report = json.loads((out/"scan.json").read_text())
    require(report["version"] == VERSION and report["camera_map_sha256"] == file_hash(mapping),
            "review provenance mismatch")
    cameras, times = confirmed(folder, mapping)
    streams = report["streams"]
    require([s["source"] for s in streams] == cameras, "wrong cameras")
    require(report["mask_sha256"] == file_hash(out/"layers.npz"), "mask mismatch")
    with np.load(out/"layers.npz", allow_pickle=False) as data:
        masks = [data[k] for k in ("left", "right")]
    entries = [{row["tick_ns"]: j for j, row in enumerate(s["observations"])} for s in streams]
    hz = report["hz"]
    base = timeline(report)
    previous = [-1, -1]
    assets = []
    command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", f"{WIDTH}x{HEIGHT}", "-r", str(hz), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags",
               "+faststart", "-n", str(out/"review.mp4")]
    with ExitStack() as stack:
        caps = [cv2.VideoCapture(str(local_file(folder, c["video"]))) for c in cameras]
        for cap in caps:
            stack.callback(cap.release)
        proc = stack.enter_context(subprocess.Popen(command, stdin=subprocess.PIPE))
        for tick in range(report["duration_ns"]*hz//SECOND+1):
            ns = tick*SECOND//hz
            canvas = base.copy()
            item = []
            for i, x in enumerate(OFFSETS):
                u = x + round(ns/max(1, report["duration_ns"])*767)
                cv2.line(canvas, (u, 857), (u, 922), INK, 2, cv2.LINE_AA)
                j = entries[i].get(ns)
                if j is None:
                    panel(canvas, x, None, None, None, None)
                    item.append(None)
                    continue
                row = streams[i]["observations"][j]
                idx = row["frame"]
                frame = streams[i]["frames"][idx]
                require(previous[i] < idx and times[i][idx] == report["origin_ns"] + frame["time_ns"]
                        and frame["time_ns"] <= ns, "source index mismatch")
                for _ in range(idx-previous[i]):
                    require(caps[i].grab(), "missing source frame")
                previous[i] = idx
                ok, image = caps[i].retrieve()
                require(ok, "decoder failed")
                mask = masks[i][j]
                panel(canvas, x, row, image, mask, frame)
                ok, png = cv2.imencode(".png", mask, [cv2.IMWRITE_PNG_COMPRESSION, 3])
                require(ok, "mask encoding failed")
                item.append([idx, frame["time_ns"], base64.b64encode(png).decode("ascii")])
            assets.append(item)
            if tick in stills:
                require(cv2.imwrite(str(out/f"tick-{tick}.jpg"), canvas), "cannot save still")
            proc.stdin.write(canvas.tobytes())
    require(proc.returncode == 0, "video encoding failed")
    marks = []
    if report["reference_tick"] < len(assets):
        marks.append(["Reference", report["reference_tick"]])
    for s in streams:
        if s["bursts"]:
            peak = max(s["bursts"], key=lambda b: b["peak"])
            at = min(len(assets)-1, round(peak["peak_ns"]*hz/SECOND))
            marks.append([s["source"]["name"]+" peak", at])
    marks.extend(["Review", i] for i in stills if i < len(assets) and i not in {t for _, t in marks})
    payload = dict(hz=hz, marks=sorted(marks, key=lambda m: m[1]), samples=assets, labels=NAMES, colors=[c[::-1] for c in COLORS],
                   offsets=OFFSETS, cameras=[c["name"] for c in cameras])
    template = Path(__file__).with_name("room_review.html").read_text()
    with (out/"review.html").open("x") as f:
        f.write(template.replace("/*DATA*/", json.dumps(payload).replace("<", "\\u003c")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stills", nargs="*", type=int, default=[])
    args = parser.parse_args()
    review(args.take, args.mapping, args.output, args.stills)
