"""One training set for a person finder that sees crowds and people on the floor (P7b step 3).

    .venv-train/bin/python -I experiments/finder_train/prepare.py

Reads, from datasets/train/:
- crowdhuman/: CrowdHuman (CC BY-NC 4.0) train and val zips and their .odgt labels. Each person's
  full-body box ("fbox"), as ByteTrack trained; "mask" boxes and boxes marked ignore are left out.
- falls/: a public collection of fall-detection pictures with boxes (hiennguyen9874/fall-detection-dataset,
  source not stated). Only the fallen person is boxed; standing people beside them are not (seen on a
  drawn sample, 10 December 2026). Trained as they are, they would teach that standing people are not
  people. So every person the large crowd finder (ByteTrack YOLOX-x, 896x1600) boxes at OTHERS_SCORE or
  more, overlapping no labelled box at OTHERS_IOU, is added as a person: the fallen keep their drawn
  boxes, the others get the finder's.
Writes datasets/train/finder/: images/ (pictures as files) and annotations/{train,val}.json (COCO, one
class: person). Validation: 500 CrowdHuman val pictures and 5% of the fall pictures. FALLS_TRAIN fall
pictures, drawn at random, are trained on, to keep a pass over the data near 1.6 hours.

Held out, never trained on: URFD (check B) and MOT17 (check A). A fall picture within HASH_NEAR bits of
any URFD frame's picture hash (16x16 difference hash, every 3rd frame) is dropped and counted, because
the collection's source is not stated. The count goes in the report.
"""

import json
import random
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "datasets" / "train"
OUT = TRAIN / "finder"
URFD = ROOT / "datasets" / "public" / "urfd"
HASH_NEAR = 24  # of 256 bits
OTHERS_SCORE, OTHERS_IOU = 0.5, 0.3
FALLS_TRAIN = 12000  # fall pictures trained on, so a pass is about 27,000 pictures (about 1.6 h on this Mac)


def picture_hash(image):
    """256-bit difference hash of a BGR picture."""
    grey = cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (17, 16), interpolation=cv2.INTER_AREA)
    return np.packbits(grey[:, 1:] > grey[:, :-1])


def urfd_hashes():
    hashes = []
    for video in sorted(URFD.glob("*.mp4")):
        capture, index = cv2.VideoCapture(str(video)), 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % 3 == 0:
                hashes.append(picture_hash(frame))
            index += 1
        capture.release()
    return np.stack(hashes)


def near_urfd(image, known):
    bits = np.unpackbits(np.bitwise_xor(known, picture_hash(image)), axis=1).sum(1)
    return int(bits.min()) <= HASH_NEAR


class Coco:
    def __init__(self):
        self.images, self.annotations = [], []

    def add(self, file_name, width, height, boxes):
        image_id = len(self.images) + 1
        self.images.append({"id": image_id, "file_name": file_name, "width": width, "height": height})
        for x, y, w, h in boxes:
            x1, y1 = max(0.0, x), max(0.0, y)
            x2, y2 = min(float(width), x + w), min(float(height), y + h)
            if x2 - x1 >= 2 and y2 - y1 >= 2:
                self.annotations.append({"id": len(self.annotations) + 1, "image_id": image_id, "category_id": 1,
                                         "bbox": [x1, y1, x2 - x1, y2 - y1], "area": (x2 - x1) * (y2 - y1),
                                         "iscrowd": 0})

    def write(self, path):
        path.write_text(json.dumps({"images": self.images, "annotations": self.annotations,
                                    "categories": [{"id": 1, "name": "person"}]}))


def crowdhuman(train, val):
    folder = TRAIN / "crowdhuman"
    labels = {}
    for name in ("annotation_train.odgt", "annotation_val.odgt"):
        for line in (folder / name).read_text().splitlines():
            row = json.loads(line)
            labels[row["ID"]] = [box["fbox"] for box in row["gtboxes"]
                                 if box["tag"] == "person" and not box.get("extra", {}).get("ignore", 0)]
    val_ids = set(sorted(json.loads(line)["ID"] for line in (folder / "annotation_val.odgt").read_text().splitlines())[:500])
    count = 0
    for archive in sorted(folder.glob("CrowdHuman_*.zip")):
        if "test" in archive.name:
            continue
        with zipfile.ZipFile(archive) as opened:
            for member in opened.namelist():
                key = Path(member).stem
                if not member.endswith(".jpg") or key not in labels:
                    continue
                if "val" in archive.name and key not in val_ids:
                    continue
                target = OUT / "images" / "crowdhuman" / f"{key}.jpg"
                if not target.exists():
                    target.write_bytes(opened.read(member))
                height, width = cv2.imread(str(target)).shape[:2]
                (val if key in val_ids else train).add(f"crowdhuman/{key}.jpg", width, height, labels[key])
                count += 1
    return count


def _iou(a, b):
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - x * y
    return x * y / union if union > 0 else 0.0


def others(image, drawn, finder):
    """[x, y, w, h] for each person the finder is sure of who is not one of the drawn boxes."""
    corners = [(x, y, x + w, y + h) for x, y, w, h in drawn]
    return [[box[0], box[1], box[2] - box[0], box[3] - box[1]] for box, score in finder.boxes(image)
            if score >= OTHERS_SCORE and all(_iou(box, other) < OTHERS_IOU for other in corners)]


def falls(train, val, known):
    sys.path.insert(0, str(ROOT / "experiments"))
    from crowd_finder import CrowdFinder

    finder = CrowdFinder()
    added = 0
    random.seed(0)
    rows = [row for part in sorted((TRAIN / "falls").glob("train-*.parquet")) for row in pq.read_table(part).to_pylist()]
    random.shuffle(rows)
    kept = dropped = 0
    categories = {}
    for row in rows:
        if kept >= FALLS_TRAIN / 0.95:
            break
        image = cv2.imdecode(np.frombuffer(row["image"]["bytes"], np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            continue
        if near_urfd(image, known):
            dropped += 1
            continue
        for category in row["objects"]["category"]:
            categories[category] = categories.get(category, 0) + 1
        target = OUT / "images" / "falls" / f"{row['image_id']}.jpg"
        if not target.exists():
            cv2.imwrite(str(target), image)
        height, width = image.shape[:2]
        more = others(image, row["objects"]["bbox"], finder)
        added += len(more)
        (val if random.random() < 0.05 else train).add(f"falls/{row['image_id']}.jpg", width, height,
                                                       list(row["objects"]["bbox"]) + more)
        kept += 1
        if kept % 1000 == 0:
            print(f"  {kept} fall pictures", flush=True)
    return kept, dropped, categories, added


def main():
    for folder in ("annotations", "images/crowdhuman", "images/falls"):
        (OUT / folder).mkdir(parents=True, exist_ok=True)
    train, val = Coco(), Coco()
    print("URFD hashes ...", flush=True)
    known = urfd_hashes()
    print(f"  {len(known)} URFD frames", flush=True)
    print("CrowdHuman ...", flush=True)
    print(f"  {crowdhuman(train, val)} pictures", flush=True)
    print("Falls ...", flush=True)
    kept, dropped, categories, added = falls(train, val, known)
    print(f"  {kept} pictures kept, {dropped} dropped as near-copies of URFD frames; drawn boxes {categories}; "
          f"{added} other people added by the finder", flush=True)
    train.write(OUT / "annotations" / "train.json")
    val.write(OUT / "annotations" / "val.json")
    print(f"train: {len(train.images)} pictures, {len(train.annotations)} people; "
          f"val: {len(val.images)} pictures, {len(val.annotations)} people")


if __name__ == "__main__":
    main()
