"""Measure trained people weights on COCO val2017 and on the reviewed benchmark frames, and draw what they see."""

import argparse
import contextlib
import io
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from ..config import PERSON_NMS, PERSON_SCORE
from ..dataset.labels import digest
from ..dataset.score_people import score as score_frames
from . import coco_people
from .person_net import INPUT_MULTIPLE, MASK_STRIDE, PersonNet, decode, overlap

FOUND = 0.50        # overlap that counts as found, the same rule as the benchmark's BOX_IOU
WIDE = 1.3          # wider than tall by this much: mostly lying, reaching or cut off at the waist
MASK_LEVEL = 0.5


def look(net, images, side, device, score):
    """Boxes in each picture's own pixels, their scores, and the raw person map with its transform."""
    matrices = [coco_people.fit(i.shape[1::-1], side) for i in images]
    batch = torch.stack([coco_people.as_input(coco_people.picture(i, m, side))
                         for i, m in zip(images, matrices, strict=True)])
    centre, distances, mask = net(batch.to(device))
    results = []
    for (boxes, scores), people, image, matrix in zip(
            decode(centre, distances, (side, side), score=score, nms=PERSON_NMS),
            mask.sigmoid().cpu().numpy(), images, matrices, strict=True):
        boxes = (boxes.numpy() - np.tile(matrix[:, 2], 2)) / matrix[0, 0]
        boxes = boxes.clip(0, np.tile(image.shape[1::-1], 2))
        solid = ((boxes[:, 2:] - boxes[:, :2]) > 0).all(1) if len(boxes) else np.zeros(0, bool)
        results.append((boxes[solid], scores.numpy()[solid], people[0], matrix))
    return results


def coco_scores(net, root, side, device, batch):
    records = coco_people.load(root, "val")
    detections, shared, joined = [], 0, 0
    counts = {k: [0, 0] for k in ("all", "small", "medium", "large", "wide")}
    false = 0
    for start in range(0, len(records), batch):
        group = records[start:start + batch]
        for record, (boxes, scores, people, matrix) in zip(
                group, look(net, [cv2.imread(r["file"]) for r in group], side, device, 0.02), strict=True):
            detections += [dict(image_id=record["id"], category_id=coco_people.PERSON, score=float(s),
                                bbox=[float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])])
                           for b, s in zip(boxes, scores, strict=True)]
            wanted = coco_people.targets(record, matrix, side)
            guess, truth, use = people > MASK_LEVEL, wanted["mask"][0] > 0, wanted["mask_counted"][0] > 0
            shared += int((guess & truth & use).sum())
            joined += int(((guess | truth) & use).sum())
            truth = [np.concatenate(p) for p in record["people"]]
            truth = np.float32([np.concatenate((p.min(0), p.max(0))) for p in truth]).reshape(-1, 4)
            sure = boxes[scores >= PERSON_SCORE]
            ious = overlap(torch.from_numpy(np.float32(sure)).reshape(-1, 4), torch.from_numpy(truth)).numpy()
            taken = set()
            for i in range(len(sure)):  # best first, one person each
                options = [j for j in np.argsort(-ious[i]) if ious[i, j] >= FOUND and j not in taken]
                if options:
                    taken.add(options[0])
                elif not any(inside(sure[i], c) for c in record["crowds"]):
                    false += 1
            for j, box in enumerate(truth):
                width, height = box[2:] - box[:2]
                size = "small" if width * height < 32 ** 2 else "medium" if width * height < 96 ** 2 else "large"
                for key in ["all", size] + ["wide"] * bool(width > WIDE * height):
                    counts[key][0] += j in taken
                    counts[key][1] += 1
    with contextlib.redirect_stdout(io.StringIO()):
        truth = COCO(str(Path(root) / "annotations/instances_val2017.json"))
        judge = COCOeval(truth, truth.loadRes(detections), "bbox")
        judge.params.catIds = [coco_people.PERSON]
        judge.evaluate()
        judge.accumulate()
        judge.summarize()
    return dict(pictures=len(records), ap=round(float(judge.stats[0]), 4), ap50=round(float(judge.stats[1]), 4),
                at_score=PERSON_SCORE, found={k: dict(found=a, total=b, recall=round(a / b, 4))
                                              for k, (a, b) in counts.items()},
                false_per_100_pictures=round(100 * false / len(records), 2),
                outline_iou=round(shared / joined, 4))


def inside(box, crowd):
    middle = (box[:2] + box[2:]) / 2
    return bool((crowd.min(0) <= middle).all() and (middle <= crowd.max(0)).all())


def draw(image, boxes, scores, people, matrix):
    inverse = cv2.invertAffineTransform(matrix)
    inverse[:, :2] *= MASK_STRIDE
    inverse[:, 2] += inverse[:, :2] @ np.array([0.5, 0.5]) - 0.5
    seen = cv2.warpAffine(people, inverse, image.shape[1::-1], flags=cv2.INTER_LINEAR) > MASK_LEVEL
    out = (image * 0.35).astype(np.uint8)
    out[seen] = image[seen]
    edges = cv2.findContours(seen.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    cv2.drawContours(out, edges, -1, (170, 255, 90), 1)
    for box, value in zip(boxes, scores, strict=True):
        x, y, right, bottom = np.round(box).astype(int)
        cv2.rectangle(out, (x, y), (right, bottom), (90, 200, 255), 1)
        cv2.putText(out, f"{value:.2f}", (x + 3, y + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (90, 200, 255), 1, cv2.LINE_AA)
    return out


def frame_scores(net, windows, labels, folder, side, device, version, out):
    """Pictures are named by their position in the label file and already sit on its canvas."""
    frames = []
    for n, frame in enumerate(labels["frames"]):
        image = cv2.imread(str(folder / f"{n}.png"))
        if image is None or list(image.shape[1::-1]) != labels["canvas"]:
            raise ValueError(f"picture {n} is missing or off the label canvas")
        boxes, scores, people, matrix = look(net, [image], side, device, PERSON_SCORE)[0]
        cv2.imwrite(str(out / f"frame{n}.png"), draw(image, boxes, scores, people, matrix))
        frames.append(dict({k: frame[k] for k in ("clip", "camera", "time_base", "pts", "index")},
                           boxes=[[float(v) for v in b] for b in boxes]))
    run = dict(format="boxes-v1", model_version=version, labels_sha256=digest(labels), canvas=labels["canvas"],
               frames=frames)
    (out / "boxes.json").write_text(json.dumps(run))
    return score_frames(windows, labels, run, allow_drafts=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("coco", type=Path)
    parser.add_argument("benchmark", type=Path, help="folder with labels.json and people.json")
    parser.add_argument("pictures", type=Path, help="folder with 0.png, 1.png ... for the labelled frames")
    parser.add_argument("out", type=Path)
    parser.add_argument("--side", type=int, default=320)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--device", default="mps")
    args = parser.parse_args()
    if args.side % INPUT_MULTIPLE:
        parser.error(f"--side must be a multiple of {INPUT_MULTIPLE}")
    args.out.mkdir(parents=True, exist_ok=False)
    net = PersonNet()
    net.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    net.to(args.device).eval()
    version = sha256(args.weights.read_bytes()).hexdigest()
    started = perf_counter()
    with torch.inference_mode():
        windows, labels = (json.loads((args.benchmark / f"{n}.json").read_text()) for n in ("labels", "people"))
        result = dict(format="people-evaluation-01", weights_sha256=version, side=args.side,
                      frames=frame_scores(net, windows, labels, args.pictures, args.side, args.device, version, args.out),
                      coco=coco_scores(net, args.coco, args.side, args.device, args.batch))
    result["elapsed_s"] = round(perf_counter() - started, 1)
    (args.out / "scores.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(coco=result["coco"], frames=[{k: s[k] for k in (
        "split", "place", "found", "total", "false", "standing", "lying")} for s in result["frames"]["scores"]])))


if __name__ == "__main__":
    main()
