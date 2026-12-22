"""Pack what a rented training machine may have, and nothing else: cleared photos, rendered people and training code.

The owner's recordings, incident clips, benchmark frames and research-only data are never read here.
"""

import argparse
import io
import json
import tarfile
from hashlib import sha256
from pathlib import Path

from . import coco_people
from .compose import load_cutouts

CODE = ("__init__.py", "dataset/__init__.py", "dataset/labels.py", "vision/__init__.py", "vision/coco_people.py",
        "vision/compose.py", "vision/losses.py", "vision/person_net.py", "vision/train_people.py",
        "vision/runpod.sh")


def cleared_annotations(coco):
    """The training labels, cut down to photos that are cleared and used."""
    records = coco_people.load(coco, "train", coco_people.CLEARED_LICENCES)
    used = {r["id"] for r in records if r["people"]} | {r["id"] for r in coco_people.empty_places(records)}
    data = json.loads((Path(coco) / "annotations/instances_train2017.json").read_text())
    return dict(images=[i for i in data["images"] if i["id"] in used],
                annotations=[a for a in data["annotations"] if a["image_id"] in used],
                categories=data["categories"], licenses=data["licenses"])


def contents(coco, cutouts):
    """(name in the package, a path or bytes) for every file."""
    coco, package = Path(coco), Path(__file__).parents[1]
    for name in CODE:
        yield f"medical_layer/{name}", package / name
    labels = cleared_annotations(coco)
    yield "coco/annotations/instances_train2017.json", json.dumps(labels).encode()
    for image in labels["images"]:
        yield f"coco/train2017/{image['file_name']}", coco / "train2017" / image["file_name"]
    rows = load_cutouts(cutouts)
    yield "cutouts/people.json", json.dumps([dict(r, file=Path(r["file"]).name) for r in rows]).encode()
    for row in rows:
        yield f"cutouts/{Path(row['file']).name}", Path(row["file"])


def pack(coco, cutouts, out):
    count = 0
    with tarfile.open(out, "x") as tar:
        for name, source in contents(coco, cutouts):
            data = source if isinstance(source, bytes) else source.read_bytes()
            entry = tarfile.TarInfo(name)   # carries no user name, dates or local paths
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
            count += 1
    digest = sha256()
    with open(out, "rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return dict(files=count, bytes=Path(out).stat().st_size, sha256=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coco", type=Path)
    parser.add_argument("cutouts", type=Path)
    parser.add_argument("out", type=Path, help="a new .tar file")
    args = parser.parse_args()
    print(json.dumps(pack(args.coco, args.cutouts, args.out)))


if __name__ == "__main__":
    main()
