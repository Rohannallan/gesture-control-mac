"""Local surroundings intake. Reserve whole sites and queue source frames for human review."""

import argparse
from bisect import bisect_left
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess

from .labels import digest, identifier, load_labels, require, validate
from .site_replay import load_times


def catalog(root):
    folder = root/"surroundings"/"catalog"
    require(folder.resolve() == root.resolve()/"surroundings"/"catalog", "redirected catalog")
    batches = []
    for p in sorted(folder.glob("batch-*.json")):
        require(not p.is_symlink(), "redirected catalog batch")
        batches.append(json.loads(p.read_text(encoding="utf-8")))
    return batches


def starter(root):
    """List inbox filenames only. Do not read unapproved footage or guess metadata."""
    inbox = root/"surroundings"/"inbox"
    require(inbox.is_dir() and inbox.resolve() == root.resolve()/"surroundings"/"inbox",
            "missing or redirected inbox")
    assigned = {row["file"] for batch in catalog(root) for row in batch["recordings"]}
    recordings = []
    for path in sorted(inbox.rglob("*")):
        if path.suffix.lower() in (".mov", ".mp4") and path.is_file():
            require(path.resolve().is_relative_to(inbox.resolve()), "file outside inbox")
            if str(path.relative_to(root)) in assigned:
                continue
            recordings.append(dict(file=str(path.relative_to(root)), site=None, take=None,
                                   camera=None, place=None, lighting=None, view=None,
                                   scenario=None, split=None, permission=None, frame_times=None,
                                   camera_height_m=None, people_count=None))
    return dict(format="surroundings-plan-v1", recordings=recordings)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path):
    """Decode every video timestamp. Ignore audio and never use wall time or nominal FPS."""
    result = subprocess.run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov", "-threads", "2",
        "-select_streams", "v:0", "-show_entries",
        "stream=width,height,time_base,nb_frames:frame=pts,width,height",
        "-of", "json", str(path.resolve())], capture_output=True, check=True)
    require(not result.stderr.strip(), "decoder reported errors")
    data = json.loads(result.stdout)
    require(len(data.get("streams", [])) == 1 and data.get("frames"), "no decodable video")
    video = data["streams"][0]
    try:
        base = Fraction(video["time_base"])
    except (ZeroDivisionError, ValueError) as exc:
        raise ValueError("invalid video time base") from exc
    size = [video["width"], video["height"]]
    require(base > 0 and min(size) > 0, "invalid video metadata")
    frames = data["frames"]
    if "nb_frames" in video:
        require(len(frames) == int(video["nb_frames"]), "incomplete frame count")
    pts = []
    for f in frames:
        t = f.get("pts")
        require(type(t) is int and t >= 0 and (not pts or t > pts[-1]),
                "missing or unordered presentation time")
        require([f["width"], f["height"]] == size, "resolution change within recording")
        pts.append(t)
    return video["time_base"], size, pts


def review_times(base, pts, capture=None):
    """Choose actual frames around the start, temporal midpoint and end of a file."""
    clock = capture if capture else pts
    mid = bisect_left(clock, (clock[0] + clock[-1] + 1)//2)
    indices = sorted({0, mid, len(pts)-1})
    marks = [dict(index=i, pts=pts[i], capture_ns=capture[i] if capture else None) for i in indices]
    gap = max((y-x for x, y in zip(pts, pts[1:])), default=None)
    duration = float((pts[-1]-pts[0])*Fraction(base)*1000)
    capture_gap = None
    if capture and len(capture) > 1:
        capture_gap = max(b-a for a, b in zip(capture, capture[1:]))/1e6
    recorded = (capture[-1]-capture[0])/1e6 if capture else None
    return dict(samples=marks, frames=len(pts), time_base=base,
                capture_span_ms=recorded, largest_capture_gap_ms=capture_gap,
                capture_minus_media_ms=recorded-duration if capture else None,
                span_ms=duration,
                largest_gap_ms=float(gap*Fraction(base)*1000) if gap is not None else None)


def register(root, plan, windows, previous=()):
    """Build a complete batch in memory before saving any assignments."""
    validate(windows)
    require(isinstance(plan, dict) and plan.get("format") == "surroundings-plan-v1",
            "expected surroundings-plan-v1")
    items = plan.get("recordings")
    require(isinstance(items, list) and items, "no recordings")
    benchmark = {c["sha256"] for c in windows["clips"]}
    sites = {}
    for clip in windows["clips"]:
        require(sites.setdefault(clip["group"].casefold(), clip["split"]) == clip["split"],
                "ambiguous benchmark group")
    takes, cameras, hashes, files = {}, set(), set(), set()

    def reserve(row):
        site, take, camera, split = (row[k] for k in ("site", "take", "camera", "split"))
        site, take, camera = site.casefold(), take.casefold(), camera.casefold()
        require(sites.setdefault(site, split) == split, "site crosses partitions")
        require(takes.setdefault(take, site) == site, "take belongs to another site")
        require((take, camera) not in cameras, "duplicate camera in take")
        cameras.add((take, camera))
        sha = row["sha256"]
        require(sha not in benchmark, "recording already in the benchmark")
        require(sha not in hashes, "duplicate recording")
        hashes.add(sha)
        require(row["file"] not in files, "recording path already assigned")
        files.add(row["file"])

    for batch in previous:
        require(batch.get("format") == "surroundings-review-v1", "invalid previous batch")
        for entry in batch["recordings"]:
            reserve(entry)
    records = []
    for item in items:
        require(isinstance(item, dict), "invalid recording")
        keys = ("site", "take", "camera", "place", "lighting", "view", "scenario", "file")
        require(all(identifier(item.get(k)) for k in keys), "missing recording metadata")
        require(item.get("permission") in ("everyone_consented", "empty_authorized_site"),
                "missing recording permission")
        require(item.get("split") in ("training", "development", "held_out"), "missing split")
        height, count = item.get("camera_height_m"), item.get("people_count")
        require(height is None or (type(height) in (int, float) and math.isfinite(height) and height > 0),
                "invalid camera height")
        require(count is None or (type(count) is int and count >= 0), "invalid people count")
        require(not count or item["permission"] == "everyone_consented", "people in empty-site entry")
        path = (root/item["file"]).resolve()
        own = path.is_relative_to(root.resolve()/"own")
        require(own or path.is_relative_to(root.resolve()/"surroundings"/"inbox"),
                "file outside recording folders")
        require(path.is_file() and path.suffix.lower() in (".mov", ".mp4"), "expected MOV or MP4")
        require(not own or item["split"] == "development", "existing owner recordings reserved")
        row = {k: item[k] for k in (*keys, "permission", "split")}
        row.update(file=str(path.relative_to(root.resolve())), camera_height_m=height, people_count=count)
        before = path.stat()
        row["sha256"] = file_hash(path)
        if not own:
            for source in (root/"own").glob("*/*"):
                if (source.suffix.lower() in (".mp4", ".mov") and source.is_file()
                        and not source.is_symlink() and source.stat().st_size == before.st_size):
                    require(file_hash(source) != row["sha256"], "copy of reserved owner recording")
        reserve(row)
        base, size, pts = inspect(path)
        capture = None
        if item.get("frame_times") is not None:
            require(identifier(item["frame_times"]) and Path(item["frame_times"]).name == item["frame_times"],
                    "expected a timing filename beside the video")
            capture = load_times(path.parent, dict(frame_times=item["frame_times"], frames=len(pts)))
            row["frame_times"] = item["frame_times"]
            row["frame_times_sha256"] = file_hash(path.parent/item["frame_times"])
        after = path.stat()
        require((before.st_ino, before.st_size, before.st_mtime_ns) ==
                (after.st_ino, after.st_size, after.st_mtime_ns), "recording changed during scan")
        row.update(review="pending", source_size=size, **review_times(base, pts, capture))
        records.append(row)
    return dict(format="surroundings-review-v1", plan_sha256=digest(plan),
                benchmark_sha256=digest(windows), recordings=records)


def intake(root, plan):
    folder = root/"surroundings"/"catalog"
    previous = catalog(root)
    folder.mkdir(parents=True, exist_ok=True)
    windows = load_labels(root/"benchmark"/"labels.json", verify_media=True)
    result = register(root, plan, windows, previous)
    output = folder/f"batch-{len(previous)+1:05d}.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--prepare", action="store_true", help="create an unfilled plan from filenames")
    parser.add_argument("--root", type=Path, default=Path("datasets/medical_layer"))
    args = parser.parse_args()
    try:
        if args.prepare:
            data = starter(args.root)
            with args.plan.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2)
            output = args.plan
        else:
            output = intake(args.root, json.loads(args.plan.read_text(encoding="utf-8")))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(output)


if __name__ == "__main__":
    main()
