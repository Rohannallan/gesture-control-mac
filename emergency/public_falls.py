"""Public fall datasets through the product's own "down" rule (real-world plan P7).

    .venv/bin/python -m emergency.public_falls points datasets/public/urfd
    .venv/bin/python -m emergency.public_falls measure datasets/public/urfd

URFD (University of Rzeszów fall dataset; CC BY-NC-SA 4.0, non-commercial academic use: used here
only to measure, never to train or ship). 30 falls and 40 daily activities from a front camera,
each frame labelled by its authors: -1 not lying, 0 falling, 1 lying on the ground. The colour
picture is the right half of each video, 320x240, enlarged to 640x480 for the person finder.

points: body points of the largest person in every frame, kept beside the videos (points/*.json).
measure: one floor per camera setup (clips grouped by their first picture: the same room from the
same place), fitted from the standing moments of all that setup's clips, then each frame's head
height and posture exactly as down.py reads them, against the authors' labels.

The clips are 5-10 s, shorter than DOWN_HOLD_S: this measures the posture under a down episode
(is the person on the ground read as lying, and is nobody else), not the episode's timing.
"""

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from emergency.down import LYING, height, posture
from emergency.floor import fit, upright_sample

SIZE = (640, 480)
_SAME_ROOM = 0.9  # first pictures correlated at least this much are one camera setup


def colour_half(frame):
    h, w = frame.shape[:2]
    return cv2.resize(frame[:, w // 2:], SIZE)


def points_of(folder, finder):
    """Writes points/CLIP.json for each video: [{frame, points}] of the largest person, or points None."""
    folder = Path(folder)
    out = folder / "points"
    out.mkdir(exist_ok=True)
    for video_path in sorted(folder.glob("*-cam0.mp4")):
        target = out / f"{video_path.name[:-len('-cam0.mp4')]}.json"
        if target.exists():
            continue
        video, frames, number = cv2.VideoCapture(str(video_path)), [], 0
        thumb = None
        while True:
            ok, frame = video.read()
            if not ok:
                break
            number += 1
            picture = colour_half(frame)
            if thumb is None:
                thumb = cv2.resize(cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY), (32, 24)).flatten().tolist()
            found = finder.find(picture)
            biggest = max(found, key=lambda d: (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]), default=None)
            points = None
            if biggest is not None and biggest.points is not None:
                points = [[round(float(x), 1), round(float(y), 1), round(float(s), 3)]
                          for (x, y), s in zip(biggest.points, biggest.point_scores)]
            frames.append({"frame": number, "points": points})
        video.release()
        target.write_text(json.dumps({"thumb": thumb, "frames": frames}))
        print(target.name, len(frames))


def labels(folder):
    """{clip: {frame: label}} from the authors' two label files."""
    found = defaultdict(dict)
    for name in ("urfall-cam0-falls.csv", "urfall-cam0-adls.csv"):
        with open(Path(folder) / name, encoding="utf-8") as rows:
            for row in csv.reader(rows):
                found[row[0]][int(row[1])] = int(row[2])
    return found


def setups(clips):
    """Clips grouped by camera setup: each joins the first group whose first picture it matches."""
    groups = []
    for name, data in clips.items():
        thumb = np.float32(data["thumb"])
        for group in groups:
            if np.corrcoef(thumb, group["thumb"])[0, 1] >= _SAME_ROOM:
                group["clips"].append(name)
                break
        else:
            groups.append({"thumb": thumb, "clips": [name]})
    return [group["clips"] for group in groups]


def measure(folder):
    folder = Path(folder)
    clips = {path.stem: json.loads(path.read_text()) for path in sorted((folder / "points").glob("*.json"))}
    truth = labels(folder)
    frame_table = Counter()  # (label, read posture or "unavailable")
    per_clip, unfitted = {}, []
    for number, group in enumerate(setups(clips), 1):
        samples = [sample for name in group for item in clips[name]["frames"]
                   if item["points"] is not None and (sample := upright_sample(item["points"], SIZE)) is not None]
        fitted = fit(samples, SIZE)
        if fitted is None:
            unfitted += group
            continue
        floor, error = fitted
        print(f"setup {number}: {len(group)} clips, {len(samples)} standing samples, camera "
              f"{floor.camera_height:.2f} head heights up, tilt {np.degrees(floor.tilt):.0f} deg, error {error:.3f}")
        for name in group:
            heights = [height(item["points"], floor) for item in clips[name]["frames"]]
            standing = [value for value, item in zip(heights, clips[name]["frames"])
                        if value is not None and upright_sample(item["points"], SIZE) is not None]
            own = statistics.median(standing) if len(standing) >= 5 else 1.0
            reads = []
            for item, value in zip(clips[name]["frames"], heights):
                label = truth[name].get(item["frame"])
                read = posture(None if value is None else value / own) or "unavailable"
                reads.append((label, read))
                if label is not None:
                    frame_table[(label, read)] += 1
            per_clip[name] = {"setup": number, "reads": reads}
    return frame_table, per_clip, unfitted


def report(frame_table, per_clip, unfitted):
    lines = ["Frames, by the authors' label, read as:"]
    for label, words in ((1, "lying on the ground"), (-1, "not lying"), (0, "falling")):
        total = sum(n for (l, _), n in frame_table.items() if l == label)
        parts = "  ".join(f"{read} {frame_table[(label, read)] / total:.0%}"
                          for read in ("lying", "low", "upright", "unavailable") if total)
        lines.append(f"  {words:20s} {total:5d}  {parts}")
    falls = [name for name in per_clip if name.startswith("fall")]
    caught = [name for name in falls if _run(per_clip[name]["reads"], lambda l, r: l == 1 and r == LYING) >= 15]
    lines.append(f"Falls with half a second or more read lying while on the ground: {len(caught)} of {len(falls)}")
    adls = [name for name in per_clip if name.startswith("adl")]
    false = {name: _run(per_clip[name]["reads"], lambda l, r: l == -1 and r == LYING) for name in adls + falls}
    lines.append("Clips with half a second or more read lying while not lying: "
                 f"{sum(v >= 15 for v in false.values())} of {len(false)} "
                 f"({', '.join(name for name, v in false.items() if v >= 15) or 'none'})")
    bed = [name for name in adls if any(l == 1 for l, _ in per_clip[name]["reads"])]
    lines.append(f"Daily activities lying down on purpose (bed, sofa; no rest zone confirmed): {len(bed)}")
    lines.append(f"Clips without a floor (setup with too few standing moments): {len(unfitted)} "
                 f"({', '.join(unfitted) or 'none'})")
    missed = sorted(set(falls) - set(caught))
    lines.append(f"Falls not caught: {', '.join(missed) or 'none'}")
    return "\n".join(lines)


def _run(reads, condition):
    """The longest run of frames meeting `condition`, read as down.py reads time: an unavailable
    frame neither ends a run nor starts one, but its time counts once the run goes on."""
    best, start = 0, None
    for index, (label, read) in enumerate(reads):
        if condition(label, read):
            start = index if start is None else start
            best = max(best, index - start + 1)
        elif read != "unavailable":
            start = None
    return best


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("points", "measure"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    if args.step == "points":
        from emergency.people import PeopleFinder
        points_of(args.folder, PeopleFinder())
    else:
        print(report(*measure(args.folder)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
