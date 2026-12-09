"""Every person in a picture: where they are and their body, from the light two-step pair.

A person finder (YOLOX-tiny, trained on people in photos and art) gives a box and a score for each
person; a body model (RTMPose-s) reads 17 points (COCO order) inside each box. Both are local
files in models/ (Apache-2.0, OpenMMLab), run by onnxruntime on the CPU: the finder fails on
CoreML here. Points are raw camera pixels of the frame given, never smoothed (AGENTS.md).
Real-world plan P2; the choice: docs/experiments/2026-12-09-perception-bench.md.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rtmlib import YOLOX, RTMPose

from gesture_control.config import PEOPLE_KEYPOINT_SCORE, PEOPLE_MIN_SCORE, PEOPLE_SAME_BODY, PEOPLE_SAME_POINTS

MODELS = Path(__file__).resolve().parent.parent / "models"
FINDER = "yolox_tiny_8xb8-300e_humanart-6f3252f9.onnx"
FINDER_SIZE = (416, 416)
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


class PeopleFinder:
    def __init__(self, models=MODELS):
        self._finder = YOLOX(str(Path(models) / FINDER), model_input_size=FINDER_SIZE, backend="onnxruntime",
                             device="cpu")
        self._body = RTMPose(str(Path(models) / BODY), model_input_size=BODY_SIZE, backend="onnxruntime",
                             device="cpu")

    def boxes(self, frame):
        """[(box, score)] for every person the finder reports, any score."""
        image, ratio = self._finder.preprocess(frame)
        found = self._finder.inference(image)[0][0]
        height, width = frame.shape[:2]
        result = []
        for x1, y1, x2, y2, score in found:
            if score <= 0:
                continue
            box = (max(0.0, x1 / ratio), max(0.0, y1 / ratio), min(width, x2 / ratio), min(height, y2 / ratio))
            if box[2] > box[0] and box[3] > box[1]:
                result.append((tuple(float(value) for value in box), float(score)))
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
