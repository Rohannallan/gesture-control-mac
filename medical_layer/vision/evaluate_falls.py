"""Staged daily activities (URFD): how often is the one person in view found while upright and while lying?

Measurement only, never training: the set is for research use. It has no boxes, so a frame counts as
found when any person is reported, and every further box in the same frame counts as extra. The marks
kept here cover the 40 activity clips, 16 with lying, and none of the 30 falls.
"""

import argparse
import csv
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import cv2
import torch

from ..config import PERSON_SCORE
from .evaluate_people import look
from .person_net import PersonNet

POSTURES = {"-1": "upright", "0": "in_between", "1": "lying"}


def postures(folder):
    """{clip: {zero-based frame: posture}} from the publisher's marks."""
    marks = defaultdict(dict)
    files = sorted(Path(folder).glob("*.csv"))
    if not files:
        raise ValueError("no URFD marks found")
    for path in files:
        with path.open(newline="") as rows:
            for row in csv.reader(rows):
                marks[row[0]][int(row[1]) - 1] = POSTURES[row[2]]
    return dict(marks)


def frames(path, wanted):
    """The colour half of each wanted frame. The left half is the depth picture."""
    video = cv2.VideoCapture(str(path))
    try:
        for n in range(max(wanted) + 1):
            ok, image = video.read()
            if not ok:
                raise ValueError(f"{path.name} ends at frame {n}, marks go to {max(wanted)}")
            if n in wanted:
                yield wanted[n], image[:, image.shape[1] // 2:]
    finally:
        video.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("urfd", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--side", type=int, default=320)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--clips", type=int, help="only the first clips, for a quick check")
    parser.add_argument("--device", default="mps")
    args = parser.parse_args()
    net = PersonNet()
    net.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    net.to(args.device).eval()
    counts = defaultdict(lambda: [0, 0, 0])
    marks = sorted(postures(args.urfd).items())[:args.clips]
    with torch.inference_mode():
        for clip, wanted in marks:
            rows = list(frames(args.urfd / f"{clip}-cam0.mp4", wanted))
            for start in range(0, len(rows), args.batch):
                group = rows[start:start + args.batch]
                seen = look(net, [image for _, image in group], args.side, args.device, PERSON_SCORE)
                for (posture, _), (boxes, *_) in zip(group, seen, strict=True):
                    tally = counts[posture]
                    tally[0] += len(boxes) > 0
                    tally[1] += 1
                    tally[2] += max(0, len(boxes) - 1)
    result = dict(format="staged-activities-01", weights_sha256=sha256(args.weights.read_bytes()).hexdigest(),
                  clips=len(marks), at_score=PERSON_SCORE,
                  postures={k: dict(found=a, frames=b, share=round(a / b, 4), extra_boxes=c)
                            for k, (a, b, c) in sorted(counts.items())})
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
