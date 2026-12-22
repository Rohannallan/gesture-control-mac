"""Marked frames of people on the floor: does a reported box fit the fallen person, not just anyone in view?"""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
import torch

from ..config import BOX_IOU, PERSON_SCORE
from .evaluate_people import draw, look
from .person_net import PersonNet, overlap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("marks", type=Path, help="folder with labels.json and its pictures")
    parser.add_argument("out", type=Path)
    parser.add_argument("--side", type=int, default=320)
    parser.add_argument("--device", default="mps")
    args = parser.parse_args()
    labels = json.loads((args.marks / "labels.json").read_text())
    args.out.mkdir(parents=True, exist_ok=False)
    net = PersonNet()
    net.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    net.to(args.device).eval()
    rows = []
    for frame in labels["frames"]:
        image = cv2.imread(str(args.marks / frame["file"]))
        with torch.inference_mode():
            boxes, scores, people, matrix = look(net, [image], args.side, args.device, PERSON_SCORE)[0]
        fit = overlap(torch.from_numpy(np.float32(boxes)).reshape(-1, 4), torch.tensor([frame["box"]]).float())
        best = float(fit.max()) if len(boxes) else 0.0
        rows.append(dict(file=frame["file"], posture=frame["posture"], best_overlap=round(best, 3), boxes=len(boxes)))
        cv2.imwrite(str(args.out / frame["file"]), draw(image, boxes, scores, people, matrix))
    found = sum(r["best_overlap"] >= BOX_IOU for r in rows)
    result = dict(format="fallen-scores-01", weights_sha256=sha256(args.weights.read_bytes()).hexdigest(),
                  labels_sha256=sha256((args.marks / "labels.json").read_bytes()).hexdigest(),
                  drafts=sum(f["review"] == "draft" for f in labels["frames"]),
                  found=found, frames=len(rows), share=round(found / len(rows), 4), rows=rows)
    (args.out / "scores.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}))


if __name__ == "__main__":
    main()
