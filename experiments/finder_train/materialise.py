"""Writes the pictures a prepared training set names, from the downloaded sources, on a machine that
has the labels (prepare.py's annotations) but not the pictures: a rented GPU (P7b step 3).

    python materialise.py RAW FINDER
RAW holds CrowdHuman_*.zip and the fall collection's train-*.parquet; FINDER holds annotations/.
Fall pictures are written as prepare.py wrote them (decoded, then cv2.imwrite), so the labels fit.
"""

import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pyarrow.parquet as pq


def main(raw, finder):
    raw, finder = Path(raw), Path(finder)
    names = {image["file_name"] for split in ("train", "val")
             for image in json.loads((finder / "annotations" / f"{split}.json").read_text())["images"]}
    crowd = {Path(name).stem for name in names if name.startswith("crowdhuman/")}
    falls = {Path(name).stem for name in names if name.startswith("falls/")}
    for folder in ("crowdhuman", "falls"):
        (finder / "images" / folder).mkdir(parents=True, exist_ok=True)
    written = 0
    for archive in sorted(raw.glob("CrowdHuman_*.zip")):
        with zipfile.ZipFile(archive) as opened:
            for member in opened.namelist():
                if member.endswith(".jpg") and Path(member).stem in crowd:
                    (finder / "images" / "crowdhuman" / Path(member).name).write_bytes(opened.read(member))
                    written += 1
    for part in sorted(raw.glob("train-*.parquet")):
        for row in pq.read_table(part).to_pylist():
            if str(row["image_id"]) in falls:
                image = cv2.imdecode(np.frombuffer(row["image"]["bytes"], np.uint8), cv2.IMREAD_COLOR)
                cv2.imwrite(str(finder / "images" / "falls" / f"{row['image_id']}.jpg"), image)
                written += 1
    print(f"{written} of {len(names)} pictures written")
    return 0 if written == len(names) else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
