"""Optional local category marks on the exact reviewed source image."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import cv2

from .labels import require
from .room_scan import confirmed
from .site_replay import local_file
from .surface import SIZE
from .surroundings import file_hash

CHOICES = ("wall", "furniture")
VERSION = "surface-marks-01"


def identity(hint, size):
    return dict(version=VERSION, hint=hint, size=list(size))


def validate(hint, size, response):
    require(response["review"] == identity(hint, size), "different surface reference")
    marks = response["marks"]
    require(isinstance(marks, dict) and set(marks) == set(CHOICES), "incomplete category check")

    def cell(pixel):
        return pixel[0]*SIZE[0]//size[0], pixel[1]*SIZE[1]//size[1]

    used = {cell(hint["pixel"])}
    accepted = []
    for name in CHOICES:
        p = marks[name]
        if p in ("unclear", "not_visible"):
            continue
        require(isinstance(p, list) and len(p) == 2 and
                all(type(v) is int and 0 <= v < bound for v, bound in zip(p, size)), "invalid location")
        location = cell(p)
        require(location not in used, "surface marks share a grid cell")
        used.add(location)
        accepted.append((name, p))
    return accepted


def build(folder, mapping, result, output):
    data = json.loads((result/"report.json").read_text())
    require(data["mapping_sha256"] == file_hash(mapping) and data["take"] == folder.name
            and data["answer_sha256"] == file_hash(result/"answer.json"), "unmatched run")
    hint = {k:data[k] for k in ("take", "camera", "source", "pixel")}
    cameras, times = confirmed(folder, mapping)
    i = next(i for i,c in enumerate(cameras) if c["label"] == hint["camera"])
    frame = hint["source"]["frame"]
    require(times[i][frame]-data["origin_ns"] == hint["source"]["time_ns"], "wrong source time")
    cap = cv2.VideoCapture(str(local_file(folder, cameras[i]["video"])))
    try:
        for _ in range(frame+1):
            require(cap.grab(), "missing source")
        ok, image = cap.retrieve()
        require(ok and list(image.shape[1::-1]) == cameras[i]["size"], "bad frame")
        ok, raw = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        require(ok and hashlib.sha256(raw.tobytes()).hexdigest() == hint["source"]["jpg_sha256"],
                "wrong source picture")
    finally:
        cap.release()
    meta = identity(hint, cameras[i]["size"])
    template = Path(__file__).with_name("surface_marks.html").read_text()
    template = template.replace("/*GRID*/", json.dumps(SIZE))
    html = template.replace("/*DATA*/", json.dumps(meta).replace("<", "\\u003c"))
    with output.open("x") as page:
        page.write(html.replace("/*PHOTO*/", base64.b64encode(raw.tobytes()).decode("ascii")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("folder", "mapping", "result", "output"):
        cli.add_argument(field, type=Path)
    build(**vars(cli.parse_args()))
