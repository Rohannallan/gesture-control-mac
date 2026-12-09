"""The skeleton replay a responder sees: the seconds around an incident as stick figures, no video.

    .venv/bin/python -m emergency.skeleton_replay datasets/TAKE kreo 4 --from 50 --to 70

Drawn from a camera's tracks file (track_take.py): every person as grey lines on black, the
incident's person in red with their number, and the time. Points not seen are not drawn. Nothing
of the picture itself is used, so faces and rooms are not shown (SCOPE §8).
"""

import argparse
from pathlib import Path

import cv2
import numpy as np

from emergency.track_take import read_tracks
from gesture_control.config import PEOPLE_KEYPOINT_SCORE

BONES = ((5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14),
         (14, 16), (0, 5), (0, 6))
_SCALE = 0.5


def _draw(canvas, points, colour):
    for a, b in BONES:
        if points[a][2] > PEOPLE_KEYPOINT_SCORE and points[b][2] > PEOPLE_KEYPOINT_SCORE:
            cv2.line(canvas, (int(points[a][0] * _SCALE), int(points[a][1] * _SCALE)),
                     (int(points[b][0] * _SCALE), int(points[b][1] * _SCALE)), colour, 2, cv2.LINE_AA)
    if points[0][2] > PEOPLE_KEYPOINT_SCORE:
        cv2.circle(canvas, (int(points[0][0] * _SCALE), int(points[0][1] * _SCALE)), 6, colour, 2, cv2.LINE_AA)


def render(tracks_path, track, start, end, out, size):
    """Writes the replay of `track` from `start` to `end` (the take's own seconds) to `out`; returns
    the number of frames written (0 when that span has no frames)."""
    _, frames = read_tracks(tracks_path)
    chosen = [frame for frame in frames if start <= frame["timestamp_ns"] / 1e9 <= end]
    if len(chosen) < 2:
        return 0
    fps = (len(chosen) - 1) / ((chosen[-1]["timestamp_ns"] - chosen[0]["timestamp_ns"]) / 1e9)
    width, height = int(size[0] * _SCALE), int(size[1] * _SCALE)
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"avc1"), fps, (width, height))
    try:
        for frame in chosen:
            canvas = np.zeros((height, width, 3), np.uint8)
            for person in frame["people"]:
                if person["points"] is None:
                    continue
                mine = person["track"] == track
                _draw(canvas, person["points"], (40, 40, 230) if mine else (150, 150, 150))
                if mine:
                    x1, y1 = person["box"][:2]
                    cv2.putText(canvas, str(track), (int(x1 * _SCALE), max(18, int(y1 * _SCALE))),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 40, 230), 2)
            seconds = frame["timestamp_ns"] / 1e9 - start
            cv2.putText(canvas, f"{seconds:5.1f} s", (8, height - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            writer.write(canvas)
    finally:
        writer.release()
    return len(chosen)


def main(argv=None):
    import json

    from emergency.down import take_start

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    parser.add_argument("camera")
    parser.add_argument("track", type=int)
    parser.add_argument("--from", dest="start", type=float, required=True, help="seconds into the take")
    parser.add_argument("--to", dest="end", type=float, required=True)
    args = parser.parse_args(argv)
    manifest = json.loads((args.take / "manifest.json").read_text(encoding="utf-8"))
    camera = next(item for item in manifest["cameras"] if item["label"] == args.camera)
    zero = take_start(args.take)
    out = args.take / f"replay-{args.camera}-{args.track}.mp4"
    count = render(args.take / f"tracks-{args.camera}.jsonl", args.track, zero + args.start, zero + args.end, out,
                   camera["size"])
    print(f"{out}: {count} frames" if count else "no frames in that span")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
