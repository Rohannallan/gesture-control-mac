"""Compare both frozen ground proposals on sparse category drafts without pooling splits."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from .. import config
from .categories import check_names, rasterize
from .frames import validate_samples
from .labels import digest, identifier, load_labels, require
from .surface import proposal

PROFILES = {"default": config.SURFACE_DEFAULT, "trial": config.SURFACE_TRIAL}


def read_image(root, frame):
    name = frame.get("source_image")
    require(identifier(name), "missing source image")
    path = (root / name).resolve()
    require(path.is_relative_to(root.resolve()), "image outside annotation directory")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == frame.get("image_sha256"), "image changed")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
    require(image is not None, "unreadable image")
    return image


def report(counts, names):
    result = {}
    for key, values in zip(("reference", *PROFILES), counts):
        result[key] = dict(zip(("unknown", *names), values.tolist()))
    marked = result["reference"]["floor"]
    for key in PROFILES:
        result[key]["floor_recovery"] = result[key]["floor"] / marked if marked else None
    return result


def score(windows, labels, root):
    clips, drafts = validate_samples(windows, labels, "categories-v1")
    require(labels.get("source_labels_sha256") == digest(windows), "window manifest changed")
    names = labels.get("categories")
    check_names(names)
    require("floor" in names, "missing floor category")
    rows = []
    size = len(names) + 1
    totals = defaultdict(lambda: np.zeros((1 + len(PROFILES), size), np.int64))
    for frame in labels["frames"]:
        clip = clips[frame["clip"]]
        image = read_image(root, frame)
        ref = rasterize(labels["canvas"], names, frame.get("regions"))
        require(ref.shape == image.shape[:2] and ref.any(), "wrong size or no marked pixels")
        counts = [np.bincount(ref.ravel(), minlength=size)]
        for limits in PROFILES.values():
            selected = proposal(image, limits=limits) != 0
            counts.append(np.bincount(ref[selected], minlength=size))
        totals[clip["split"], clip["place"]] += counts
        row = {k: frame[k] for k in ("clip", "camera", "index", "pts", "time_base", "split")}
        rows.append(dict(row, place=clip["place"], **report(counts, names)))
    groups = [dict(split=s, place=p, **report(counts, names))
              for (s, p), counts in sorted(totals.items())]
    return dict(format="surface-scores-v1", annotation_sha256=digest(labels),
                profiles={key: value._asdict() for key, value in PROFILES.items()},
                drafts=drafts, frames=rows, groups=groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("windows", type=Path)
    parser.add_argument("annotations", type=Path)
    args = parser.parse_args()
    windows = load_labels(args.windows, verify_media=True)
    labels = json.loads(args.annotations.read_text(encoding="utf-8"))
    print(json.dumps(score(windows, labels, args.annotations.parent), indent=2))


if __name__ == "__main__":
    main()
