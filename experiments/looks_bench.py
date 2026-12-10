"""Looks models compared on MOT17's marked people: how well same-person pairs separate from others.

    PYTHONPATH=. .venv/bin/python experiments/looks_bench.py

For each sequence, marked people at least 60% visible, every 10th frame, up to 400 crops. Pairs of the
same person at least 1 s apart against pairs of different people in the same frame (the ones a
tracker has to tell apart). Reports AUC (chance 0.5, perfect 1) and the share of same-person pairs
falling under the threshold that keeps 99% of different-person pairs out.
"""

import random
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

from emergency.reid import Looks

TRAIN = Path("datasets/public/mot/MOT17/train")


class OSNet:
    """Qualcomm AI Hub's OSNet x1.0 (MIT), Market-1501: RGB 0-1 at 128x256, normalised inside the model."""

    def __init__(self, path="models/osnet/osnet_x1_0_market.onnx", rgb=True):
        self.session, self.rgb = onnxruntime.InferenceSession(
            path, providers=["CoreMLExecutionProvider", "CPUExecutionProvider"]), rgb

    def __call__(self, frame, box):
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        crop = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if crop.size == 0:
            return None
        crop = cv2.resize(crop, (128, 256))
        if self.rgb:
            crop = crop[:, :, ::-1]
        out = self.session.run(None, {"image": (crop.astype(np.float32) / 255).transpose(2, 0, 1)[None]})[0][0]
        return out / np.linalg.norm(out)


def crops(sequence):
    marks = defaultdict(list)
    for line in (sequence / "gt" / "gt.txt").read_text().splitlines():
        f, n, x, y, w, h, c, k, v = line.split(",")[:9]
        if int(k) == 1 and int(c) == 1 and float(v) >= 0.6 and int(f) % 10 == 1:
            marks[int(f)].append((int(n), (float(x), float(y), float(x) + float(w), float(y) + float(h))))
    return marks


def auc(same, other):
    s, o = np.array(same), np.array(other)
    return float((s[:, None] > o[None, :]).mean() + 0.5 * (s[:, None] == o[None, :]).mean())


def main():
    models = {"youtu (today)": Looks(), "osnet market": OSNet(), "osnet market, BGR": OSNet(rgb=False)}
    random.seed(0)
    for sequence in sorted(TRAIN.glob("MOT17-0[249]-FRCNN")):
        marks = crops(sequence)
        items = []
        for frame_number, people in sorted(marks.items()):
            picture = cv2.imread(str(sequence / "img1" / f"{frame_number:06d}.jpg"))
            for number, box in people:
                items.append((frame_number, number, box, picture))
        items = random.sample(items, min(400, len(items)))
        rate = 30.0
        same_pairs = [(a, b) for a in range(len(items)) for b in range(a + 1, len(items))
                      if items[a][1] == items[b][1] and abs(items[a][0] - items[b][0]) >= rate]
        other_pairs = [(a, b) for a in range(len(items)) for b in range(a + 1, len(items))
                       if items[a][1] != items[b][1] and items[a][0] == items[b][0]]
        for name, model in models.items():
            looks = [model(picture, box) for _, _, box, picture in items]
            same = [float(np.dot(looks[a], looks[b])) for a, b in same_pairs]
            other = [float(np.dot(looks[a], looks[b])) for a, b in other_pairs]
            bar = float(np.quantile(other, 0.99))
            print(f"{sequence.name[:8]} {name:18s} AUC {auc(same, other):.3f}  same-person pairs under the bar "
                  f"{np.mean(np.array(same) < bar):.0%}  ({len(same)} same, {len(other)} different)", flush=True)
        items.clear()


if __name__ == "__main__":
    sys.exit(main())
