"""Adds everyday pictures of people from COCO 2017 to a prepared training set, so the finder keeps its
sense of ordinary standing people (P7b step 3, round 2: standing people fell from 97% to 92% on URFD
with crowds and falls alone).

    python coco_add.py COCO FINDER COUNT
COCO holds train2017.zip and annotations/instances_train2017.json; FINDER holds annotations/train.json.
Only pictures with a person are taken, and none with a crowd region (an unmarked group of people would
be trained as background). Each person keeps COCO's box. COCO's labels are CC BY 4.0.
"""

import json
import random
import sys
import zipfile
from pathlib import Path

PERSON = 1


def main(coco, finder, count):
    coco, finder, count = Path(coco), Path(finder), int(count)
    source = json.loads((coco / "annotations" / "instances_train2017.json").read_text())
    people, crowded = {}, set()
    for box in source["annotations"]:
        if box["category_id"] != PERSON:
            continue
        if box["iscrowd"]:
            crowded.add(box["image_id"])
        elif box["bbox"][2] > 1 and box["bbox"][3] > 1:
            people.setdefault(box["image_id"], []).append(box["bbox"])
    pictures = {picture["id"]: picture for picture in source["images"]}
    random.seed(0)
    chosen = random.sample(sorted(set(people) - crowded), count)
    path = finder / "annotations" / "train.json"
    labels = json.loads(path.read_text())
    image_id = max(image["id"] for image in labels["images"])
    box_id = max(box["id"] for box in labels["annotations"])
    folder = finder / "images" / "coco"
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(coco / "train2017.zip") as opened:
        for picture_id in chosen:
            picture = pictures[picture_id]
            (folder / picture["file_name"]).write_bytes(opened.read(f"train2017/{picture['file_name']}"))
            image_id += 1
            labels["images"].append({"id": image_id, "file_name": f"coco/{picture['file_name']}",
                                     "width": picture["width"], "height": picture["height"]})
            for x, y, w, h in people[picture_id]:
                box_id += 1
                labels["annotations"].append({"id": box_id, "image_id": image_id, "category_id": 1,
                                              "bbox": [x, y, w, h], "area": w * h, "iscrowd": 0})
    path.write_text(json.dumps(labels))
    added = sum(len(people[picture_id]) for picture_id in chosen)
    print(f"{count} COCO pictures, {added} people added; train now {len(labels['images'])} pictures")


if __name__ == "__main__":
    main(*sys.argv[1:4])
