"""Every person in a picture: where they are and their body.

A person finder (YOLOX-m, trained on people in photos and art) gives a box and a score for each
person; a body model (RTMPose-s) reads 17 points (COCO order) inside each box. Both are local
files in models/ (Apache-2.0, OpenMMLab). Points are raw camera pixels of the frame given, never
smoothed (AGENTS.md).

The finder looks at the whole picture and at four overlapping parts of it (PEOPLE_TILE of each
side), so far and small people are big enough to see, and the boxes of one person are merged.
On twelve public crowd, gym, street and CCTV clips it found 93% of the people a much larger finder
found, against 57% for the YOLOX-tiny used before (docs/experiments/2026-12-10-crowds.md).
It runs on CoreML (the Mac's graphics and neural engine), 15 ms a look instead of 84 on the CPU:
CoreML cannot run the model's own last steps, so the model is cut before them (`cut_finder`, once)
and the boxes are decoded and thinned here, as the model would. The body model stays on the CPU:
on CoreML a seen point sometimes lands hundreds of pixels away.
Real-world plan P1/P2; the first choice: docs/experiments/2026-12-09-perception-bench.md.
"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime
from rtmlib import YOLOX, RTMPose

from gesture_control.config import (PEOPLE_KEYPOINT_SCORE, PEOPLE_MERGE_INSIDE, PEOPLE_MERGE_IOU, PEOPLE_MIN_SCORE,
                                    PEOPLE_SAME_BODY, PEOPLE_SAME_POINTS, PEOPLE_TILE)

MODELS = Path(__file__).resolve().parent.parent / "models"
FINDER = "yolox_m_8xb8-300e_humanart-c2c7a14a.onnx"
FINDER_HEAD = "yolox_m_8xb8-300e_humanart-c2c7a14a-head.onnx"  # cut by cut_finder
FINDER_SIZE = (640, 640)
_RAW = ("1369", "1366", "1368")  # the model's boxes, class scores and objectness, before decoding
_NMS_IOU, _NMS_SCORE, _NMS_KEEP = 0.65, 0.01, 200  # the model's own thinning, as it was exported
BODY = "rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504.onnx"
BODY_SIZE = (192, 256)
KEYPOINTS = ("nose", "left_eye", "right_eye", "left_ear", "right_ear", "left_shoulder", "right_shoulder",
             "left_elbow", "right_elbow", "left_wrist", "right_wrist", "left_hip", "right_hip", "left_knee",
             "right_knee", "left_ankle", "right_ankle")


@dataclass
class Detection:
    """One person in one frame. `box` is (x1, y1, x2, y2) in pixels. `points` is 17 x 2 and
    `point_scores` 17, or both None when the box scored under PEOPLE_MIN_SCORE and was not read."""
    box: tuple
    score: float
    points: np.ndarray = None
    point_scores: np.ndarray = None

    def seen(self):
        """How many of the 17 points were seen."""
        return 0 if self.point_scores is None else int((self.point_scores > PEOPLE_KEYPOINT_SCORE).sum())


def cut_finder(models=MODELS):
    """Writes the finder without its last steps (decoding and thinning), which CoreML cannot run."""
    import onnx

    onnx.utils.extract_model(str(Path(models) / FINDER), str(Path(models) / FINDER_HEAD), ["input"], list(_RAW))


def _grid():
    cells, strides = [], []
    for stride in (8, 16, 32):
        side = FINDER_SIZE[0] // stride
        ys, xs = np.mgrid[0:side, 0:side]
        cells.append(np.stack((xs, ys), -1).reshape(-1, 2))
        strides.append(np.full((side * side, 1), stride))
    return np.concatenate(cells).astype(np.float32), np.concatenate(strides).astype(np.float32)


class PeopleFinder:
    def __init__(self, models=MODELS):
        if not (Path(models) / FINDER_HEAD).exists():
            cut_finder(models)
        self._prepare = YOLOX(str(Path(models) / FINDER), model_input_size=FINDER_SIZE, backend="onnxruntime",
                              device="cpu").preprocess
        self._head = onnxruntime.InferenceSession(str(Path(models) / FINDER_HEAD),
                                                  providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
        self._cells, self._strides = _grid()
        self._body = RTMPose(str(Path(models) / BODY), model_input_size=BODY_SIZE, backend="onnxruntime",
                             device="cpu")

    def _look(self, picture, offset=(0, 0)):
        """[(x1, y1, x2, y2, score)] in one look at `picture`, moved by `offset`."""
        image, ratio = self._prepare(picture)
        raw, classes, objectness = self._head.run(None, {"input": image.transpose(2, 0, 1)[None].astype(np.float32)})
        centre = (raw[0, :, :2] + self._cells) * self._strides
        size = np.exp(raw[0, :, 2:]) * self._strides
        corners = np.concatenate((centre - size / 2, centre + size / 2), 1)
        scores = classes[0, :, 0] * objectness[0]
        keep = scores > _NMS_SCORE
        corners, scores = corners[keep], scores[keep]
        chosen = cv2.dnn.NMSBoxes([[x1, y1, x2 - x1, y2 - y1] for x1, y1, x2, y2 in corners.tolist()],
                                  scores.tolist(), _NMS_SCORE, _NMS_IOU, top_k=_NMS_KEEP)
        return [(*(corners[i] / ratio + (offset[0], offset[1], offset[0], offset[1])), scores[i])
                for i in np.array(chosen).reshape(-1)]

    def boxes(self, frame):
        """[(box, score)] for every person the finder reports, any score: the whole picture and four
        overlapping parts, a person seen in several looks kept once with their best score."""
        height, width = frame.shape[:2]
        found = self._look(frame)
        part_h, part_w = int(height * PEOPLE_TILE), int(width * PEOPLE_TILE)
        for y in (0, height - part_h):
            for x in (0, width - part_w):
                found += self._look(frame[y:y + part_h, x:x + part_w], (x, y))
        result = []
        for x1, y1, x2, y2, score in sorted(found, key=lambda item: -item[4]):
            box = (max(0.0, float(x1)), max(0.0, float(y1)), min(float(width), float(x2)), min(float(height), float(y2)))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            if not any(_iou(box, kept) >= PEOPLE_MERGE_IOU or _inside(box, kept) >= PEOPLE_MERGE_INSIDE
                       for kept, _ in result):
                result.append((box, float(score)))
        return result

    def find(self, frame):
        """Every person in `frame` (BGR), as Detections."""
        found = self.boxes(frame)
        read = [box for box, score in found if score >= PEOPLE_MIN_SCORE]
        points, scores = self._body(frame, bboxes=read) if read else (np.zeros((0, 17, 2)), np.zeros((0, 17)))
        bodies = iter(zip(points, scores))
        detections = []
        for box, score in found:
            if score >= PEOPLE_MIN_SCORE:
                body_points, body_scores = next(bodies)
                detections.append(Detection(box, score, np.asarray(body_points, float), np.asarray(body_scores, float)))
            else:
                detections.append(Detection(box, score))
        return one_each(detections)


def _iou(a, b):
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - x * y
    return x * y / union if union > 0 else 0.0


def _inside(a, b):
    """How much of box a lies inside box b: a person cut by a part's edge is mostly inside their
    whole box."""
    x = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1])
    return x * y / area if area > 0 else 0.0


def same_body(a, b):
    """True when two read bodies are one person: their commonly seen points lie on the same spots."""
    if a.points is None or b.points is None:
        return False
    both = (a.point_scores > PEOPLE_KEYPOINT_SCORE) & (b.point_scores > PEOPLE_KEYPOINT_SCORE)
    if both.sum() < PEOPLE_SAME_POINTS:
        return False
    height = min(a.box[3] - a.box[1], b.box[3] - b.box[1])
    apart = np.linalg.norm(a.points[both] - b.points[both], axis=1).mean()
    return apart <= PEOPLE_SAME_BODY * height


def one_each(detections):
    """The detections with a second box of the same body removed (the higher score stays)."""
    kept = []
    for detection in sorted(detections, key=lambda item: -item.score):
        if not any(same_body(detection, other) for other in kept):
            kept.append(detection)
    return kept
