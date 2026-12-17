"""Build a blind, source-frame review of three local development windows."""

import argparse
import base64
import json
from pathlib import Path
import re
import subprocess

from .labels import digest, load_labels, require
from .source_clock import probe, verify
from .surroundings import file_hash

CLIPS = ("incident-collapse-helpers", "incident-gym-floor", "fixed-london-bondstreet")
VERSION = "frame-review-01"


def extract(path, row):
    """One JPEG per source image. Check actual decode order against the validated clock."""
    clock = probe(path)
    a, b = row["begin"]["index"], row["end"]["index"]
    require(clock["time_base"] == row["time_base"] and 0 <= a < b <= len(clock["pts"]),
            "invalid source interval")
    pts = clock["pts"][a:b]
    result = subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-protocol_whitelist", "file",
        "-copyts", "-threads", "3", "-i", str(path), "-an", "-map", "0:v:0",
        "-vf", f"select=between(n\\,{a}\\,{b-1}),scale=800:-2,showinfo",
        "-frames:v", str(b-a), "-fps_mode", "passthrough", "-q:v", "4",
        "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"
    ], capture_output=True, check=True)
    log = result.stderr.decode()
    decoded = [int(v) for v in re.findall(r"\bn:\s*\d+\s+pts:\s*(-?\d+)", log)]
    require(decoded == pts and f"config in time_base: {row['time_base']}" in log,
            "decoded presentation times differ from source")
    parts = result.stdout.split(b"\xff\xd9")
    require(len(parts) == len(pts)+1 and not parts[-1] and
            all(part.startswith(b"\xff\xd8") for part in parts[:-1]), "ambiguous JPEG stream")
    return dict(first=a, pts=pts, time_base=row["time_base"],
                images=[base64.b64encode(part+b"\xff\xd9").decode("ascii") for part in parts[:-1]])


def selection(report):
    require(report["format"] == "benchmark-01", "wrong benchmark format")
    lookup = {r["id"]:r for r in report["source_clocks"]["timeline"]}
    require(len(lookup) == len(report["source_clocks"]["timeline"]) and set(CLIPS) <= lookup.keys(),
            "missing or duplicate review window")
    rows = [lookup[name] for name in CLIPS]
    require(all(row["split"] == "development" and len(row["events"]) <= 1 for row in rows),
            "review requires three single-episode development windows")
    return rows


def build(benchmark, report, output):
    data = json.loads(report.read_text())
    labels = load_labels(benchmark/"labels.json")
    require(digest(labels) == data["inventory"]["windows_sha256"], "stale benchmark report")
    sources = {c["id"]:c for c in labels["clips"]}
    rows = selection(data)
    windows = []
    for row in rows:
        clip = sources[row["id"]]
        path = (benchmark/clip["file"]).resolve()
        require(path.is_relative_to(benchmark.resolve()) and clip["split"] == row["split"]
                and file_hash(path) == row["sha256"] == clip["sha256"], "wrong source")
    checked = verify(benchmark, dict(clips=[sources[k] for k in CLIPS]), [])
    require(checked["timeline"] == rows, "stale review boundaries")
    for row in rows:
        windows.append(extract(benchmark/sources[row["id"]]["file"], row))
    payload = dict(version=VERSION, reference=digest(data["source_clocks"]), windows=windows)
    html = Path(__file__).with_name("benchmark_review.html").read_text()
    with output.open("x") as page:
        page.write(html.replace("/*DATA*/", json.dumps(payload).replace("<", "\\u003c")))


def compare(report, response):
    """Return differences for adjudication only. Never update labels or infer approval."""
    rows = selection(report)
    require(response["version"] == VERSION and response["reference"] == digest(report["source_clocks"])
            and isinstance(response["answers"], list) and len(response["answers"]) == len(rows), "wrong review")
    results = []
    for row, answer in zip(rows, response["answers"], strict=True):
        require(isinstance(answer, dict) and type(answer.get("slot")) is int
                and answer["slot"] == len(results), "wrong review order")
        events = row["events"]
        expected = {k:events[0][k]["index"] for k in ("onset", "down", "until")} if events else None
        kind = answer["kind"]
        require(kind in ("event", "none", "unclear"), "unknown response")
        if kind == "event":
            given = {k:answer[k] for k in ("onset", "down", "until")}
            require(all(type(t) is int for t in given.values()) and
                    row["begin"]["index"] <= given["onset"] <= given["down"] < given["until"]
                    <= row["end"]["index"], "invalid frame boundaries")
        else:
            require(all(answer.get(k) is None for k in ("onset", "down", "until")),
                    "conflicting review")
            given = None
        offsets = {k:given[k]-expected[k] for k in expected} if given and expected else None
        results.append(dict(id=row["id"], original_review=row["review"], response=kind,
                            offset_frames=offsets,
                            expected=expected, supplied=given,
                            agrees=None if kind == "unclear" else expected == given))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("build")
    for field in ("benchmark", "report", "output"):
        make.add_argument(field, type=Path)
    check = sub.add_parser("compare")
    check.add_argument("report", type=Path)
    check.add_argument("response", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        build(args.benchmark, args.report, args.output)
    else:
        print(json.dumps(compare(json.loads(args.report.read_text()), json.loads(args.response.read_text())), indent=2))
