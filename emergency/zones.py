"""Zones of one camera's picture: where lying down is normal (a bed, a sofa, a mat, a bench).

    .venv/bin/python -m emergency.zones datasets/2026-12-09-living-down-01            # propose
    .venv/bin/python -m emergency.zones datasets/2026-12-09-living-down-01 --confirm  # accept them

The system proposes zones from what an object finder sees in a few pictures from the camera
(MediaPipe's EfficientDet-Lite2, COCO's couch, bed, bench and chair). A proposal counts for
nothing until a person confirms it: an unconfirmed sofa never hides someone lying on the floor.
A mat, or anything the finder does not know, is drawn by hand in the file.

Written per camera as zones-CAMERA.json:
    {"format": "emergency-zones/1", "camera": ..., "zones": [{"kind": "sofa",
     "polygon": [[x, y], ...], "source": "proposed" | "drawn", "confirmed": true | false}]}
Polygons are in that camera's picture pixels. A person is in a zone when the point between their
feet (or, without feet, nothing: unknown) is inside it.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from gesture_control.config import ZONE_MIN_SCORE

FORMAT = "emergency-zones/1"
REST = ("bed", "sofa", "mat", "bench")  # lying here is normal
_KINDS = {"couch": "sofa", "bed": "bed", "bench": "bench", "chair": "chair"}
_MODEL = Path(__file__).resolve().parent.parent / "models" / "efficientdet_lite2.tflite"
_PICTURES = 8  # pictures looked at across the take


def read(path):
    """The zones in a zones file, or [] when there is no file."""
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{path} is not a {FORMAT} file")
    return data["zones"]


def write(path, camera, zones):
    Path(path).write_text(json.dumps({"format": FORMAT, "camera": camera, "zones": zones}, indent=1) + "\n",
                          encoding="utf-8")


def rest_zone(zones, point):
    """The kind of the confirmed rest zone that `point` (u, v) is in, or None."""
    if point is None:
        return None
    for zone in zones:
        if zone["confirmed"] and zone["kind"] in REST:
            polygon = np.asarray(zone["polygon"], np.float32)
            if cv2.pointPolygonTest(polygon, (float(point[0]), float(point[1])), False) >= 0:
                return zone["kind"]
    return None


def _overlap(a, b):
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    return width * height / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def propose(video_path):
    """Proposed zones from a few pictures of a camera's video: one per thing, merged across pictures."""
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    from mediapipe.tasks.python.core.base_options import BaseOptions

    detector = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
        base_options=BaseOptions(model_asset_path=str(_MODEL)), score_threshold=ZONE_MIN_SCORE,
        category_allowlist=list(_KINDS)))
    video = cv2.VideoCapture(str(video_path))
    count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    found = []
    try:
        for index in np.linspace(0, max(0, count - 1), _PICTURES).astype(int):
            video.set(cv2.CAP_PROP_POS_FRAMES, int(index))
            ok, frame = video.read()
            if not ok:
                continue
            picture = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            for detection in detector.detect(picture).detections:
                box = detection.bounding_box
                kind = _KINDS[detection.categories[0].category_name]
                found.append((kind, (box.origin_x, box.origin_y, box.origin_x + box.width, box.origin_y + box.height)))
    finally:
        video.release()
        detector.close()
    zones = []
    for kind, box in found:
        same = [zone for zone in zones if zone[0] == kind and _overlap(zone[1], box) > 0.5]
        if same:
            old = same[0]
            zones[zones.index(old)] = (kind, (min(old[1][0], box[0]), min(old[1][1], box[1]),
                                             max(old[1][2], box[2]), max(old[1][3], box[3])))
        else:
            zones.append((kind, box))
    return [{"kind": kind, "polygon": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]], "source": "proposed",
             "confirmed": False} for kind, (x1, y1, x2, y2) in zones]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    parser.add_argument("--confirm", action="store_true", help="accept every proposed zone as it is")
    args = parser.parse_args(argv)
    manifest = json.loads((args.take / "manifest.json").read_text(encoding="utf-8"))
    for camera in manifest["cameras"]:
        label = camera["label"]
        path = args.take / f"zones-{label}.json"
        zones = read(path)
        if args.confirm:
            for zone in zones:
                zone["confirmed"] = True
        else:
            zones = [zone for zone in zones if zone["source"] == "drawn"] + propose(args.take / camera["video"])
        write(path, label, zones)
        listed = ", ".join(f"{zone['kind']}{'' if zone['confirmed'] else ' (not confirmed)'}" for zone in zones)
        print(f"{label}: {listed or 'no zones'}")
    if not args.confirm:
        print("Proposed zones count for nothing until confirmed: check them, then run again with --confirm.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
