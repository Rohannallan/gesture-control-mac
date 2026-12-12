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

A room (PEOPLE_ROOM_FINDER "rtmo") is read instead by RTMO-s (MMPose, Apache-2.0) with its COCO-only
weights (put into the published network by experiments/rtmo_coco.py): every person's box and 17 points
in one look at the whole picture at 640x640, BGR 0 to 255 padded with 114. On URFD's colour pictures it
catches as many falls as the finder above with RTMPose (13 of 30, 8 of 70 clips read lying while not
lying) in 36 ms a frame against 80, and neither its data nor its code is research-only; it finds fewer
people lying by box alone (44% against 55%) and loses distant people, so crowd cameras keep their own
finder (docs/experiments/2026-12-10-mot17-tracker.md, 12 December 2026).

A crowd camera (`PeopleFinder(crowd=True)`, a place in PEOPLE_CROWD_PLACES) uses instead ByteTrack's
YOLOX-x trained on CrowdHuman and MOT20 (MIT code; weights from non-commercial data, risk accepted by
the owner), on the whole picture at PEOPLE_CROWD_SIZE: it boxes people half hidden behind others,
which this finder misses, but people lying on the floor less often (F50), so rooms keep the one above.
Its input is RGB, ImageNet mean and spread, padded with 114; its output is already squashed.

With PEOPLE_CROWD_GROUND_EVERY set, a crowd camera also runs, every that many reads, the ground finder
(GROUND): YOLOX-m trained here on
CrowdHuman, public fall pictures and COCO (finder_train, round 2 pass 5; CrowdHuman is non-commercial,
prototype only), for people lying on the floor. The crowd finder's boxes are kept as they are; a ground
box overlapping one at PEOPLE_GROUND_SAME_IOU only raises its score, and one overlapping none is added.
On URFD a person lying is numbered 89% of the time against 84%, but the ground finder saw URFD frames in
training, so that gain is not shown; MOT17 is unchanged and on this Mac it costs 7 to 15% of the speed,
under 10 frames a second (docs/experiments/2026-12-10-mot17-tracker.md). The ground finder's input is BGR, 0 to 255, padded
with 114; its output has the crowd finder's form.
"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime
from rtmlib import YOLOX, RTMPose

from gesture_control.config import (PEOPLE_CROWD_GROUND_EVERY, PEOPLE_CROWD_SIZE, PEOPLE_GROUND_SAME_IOU,
                                    PEOPLE_KEYPOINT_SCORE, PEOPLE_MERGE_INSIDE, PEOPLE_MERGE_IOU, PEOPLE_MIN_SCORE,
                                    PEOPLE_ROOM_FINDER, PEOPLE_SAME_BODY, PEOPLE_SAME_POINTS, PEOPLE_TILE)

MODELS = Path(__file__).resolve().parent.parent / "models"
FINDER = "yolox_m_8xb8-300e_humanart-c2c7a14a.onnx"
FINDER_HEAD = "yolox_m_8xb8-300e_humanart-c2c7a14a-head.onnx"  # cut by cut_finder
FINDER_SIZE = (640, 640)
_RAW = ("1369", "1366", "1368")  # the model's boxes, class scores and objectness, before decoding
_NMS_IOU, _NMS_SCORE, _NMS_KEEP = 0.65, 0.01, 200  # the model's own thinning, as it was exported
CROWD = "bytetrack/bytetrack_x_mot20.onnx"  # fixed at 896x1600; sized by size_crowd_finder
_CROWD_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_CROWD_SPREAD = np.array([0.229, 0.224, 0.225], np.float32)
_CROWD_NMS_IOU = 0.7
GROUND = "ground/people-m-2026-12-10.onnx"
ROOM_RTMO = "rtmo/rtmo-s_coco-640x640-8db55a59_20231211.onnx"  # experiments/rtmo_coco.py
ROOM_RTMO_SIZE = 640
_RTMO_NMS_IOU = 0.45  # rtmlib's default for RTMO
_GROUND_MIN = 0.1  # the ground finder's boxes under this are not used (as measured: experiments/crowd_finder.py)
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


def crowd_model(models=MODELS, size=PEOPLE_CROWD_SIZE):
    """The crowd finder fixed at `size` (CoreML runs a fixed size faster than a free one), written beside
    the original once and sharing its weights: its three fixed reshapes made free, its input set."""
    import onnx

    path = Path(models) / CROWD.replace(".onnx", f"_{size[0]}x{size[1]}.onnx")
    if not path.exists():
        model = onnx.load(str(Path(models) / CROWD), load_external_data=False)
        constants = {tensor.name: tensor for tensor in model.graph.initializer}
        for node in model.graph.node:
            if node.op_type == "Reshape":
                constants[node.input[1]].CopyFrom(onnx.numpy_helper.from_array(np.array([1, 6, -1], np.int64),
                                                                               node.input[1]))
        dims = model.graph.input[0].type.tensor_type.shape.dim
        dims[2].dim_value, dims[3].dim_value = size
        cells, _ = _grid(size)
        model.graph.output[0].type.tensor_type.shape.dim[1].dim_value = len(cells)
        del model.graph.value_info[:]
        onnx.save(model, str(path))
    return path


def _grid(size=FINDER_SIZE):
    cells, strides = [], []
    for stride in (8, 16, 32):
        rows, columns = size[0] // stride, size[1] // stride
        ys, xs = np.mgrid[0:rows, 0:columns]
        cells.append(np.stack((xs, ys), -1).reshape(-1, 2))
        strides.append(np.full((rows * columns, 1), stride))
    return np.concatenate(cells).astype(np.float32), np.concatenate(strides).astype(np.float32)


def with_ground(crowd, ground):
    """The crowd finder's [(box, score)] as they are, a ground box overlapping one at PEOPLE_GROUND_SAME_IOU
    raising its score (the one it overlaps most), and a ground box overlapping none added."""
    kept = [[box, score] for box, score in crowd]
    for box, score in ground:
        same = [row for row in kept if _iou(box, row[0]) >= PEOPLE_GROUND_SAME_IOU]
        if same:
            row = max(same, key=lambda row: _iou(box, row[0]))
            row[1] = max(row[1], score)
        else:
            kept.append([box, score])
    return [(box, score) for box, score in kept]


class PeopleFinder:
    def __init__(self, models=MODELS, crowd=False):
        self.crowd = crowd
        self.rtmo = not crowd and PEOPLE_ROOM_FINDER == "rtmo"
        self.finder_model, self.body_model = (CROWD, BODY) if crowd else (ROOM_RTMO, ROOM_RTMO) if self.rtmo else (FINDER, BODY)
        if self.rtmo:
            path = Path(models) / ROOM_RTMO
            if not path.exists():
                raise FileNotFoundError(f"{path}: run .venv-train/bin/python -I experiments/rtmo_coco.py")
            rtmo = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])  # CPU: 36 ms, CoreML 39
            self._rtmo = lambda picture: rtmo.run(None, {"input": picture})
            return
        if crowd:
            crowd_session = onnxruntime.InferenceSession(str(crowd_model(models)),
                                                         providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
            self._crowd = lambda picture: crowd_session.run(None, {"images": picture})[0]
            self._ground = None
            if PEOPLE_CROWD_GROUND_EVERY:
                ground = onnxruntime.InferenceSession(str(Path(models) / GROUND),
                                                      providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
                self._ground = lambda picture: ground.run(None, {"images": picture})[0]
            self._cells, self._strides = _grid(PEOPLE_CROWD_SIZE)
            self.reads = 0
        else:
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

    def _crowd_boxes(self, frame):
        """[(box, score)] from the crowd finder, one look at the whole picture; every
        PEOPLE_CROWD_GROUND_EVERY reads, with the ground finder's people (module docstring)."""
        height, width = frame.shape[:2]
        scale = min(PEOPLE_CROWD_SIZE[0] / height, PEOPLE_CROWD_SIZE[1] / width)
        resized = cv2.resize(frame, (int(width * scale), int(height * scale)))
        padded = np.full((*PEOPLE_CROWD_SIZE, 3), 114, np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        picture = (padded[:, :, ::-1].astype(np.float32) / 255 - _CROWD_MEAN) / _CROWD_SPREAD
        found = self._decode(self._crowd(np.ascontiguousarray(picture.transpose(2, 0, 1)[None]))[0], scale, width, height)
        self.reads += 1
        if self._ground is None or self.reads % PEOPLE_CROWD_GROUND_EVERY:
            return found
        raw = np.ascontiguousarray(padded.astype(np.float32).transpose(2, 0, 1)[None])
        ground = [(box, score) for box, score in self._decode(self._ground(raw)[0], scale, width, height)
                  if score >= _GROUND_MIN]
        return with_ground(found, ground)

    def _decode(self, out, scale, width, height):
        """[(box, score)] in the frame's pixels from a crowd-form output (cells x [box, objectness, class])."""
        scores = out[:, 4] * out[:, 5]
        keep = scores > _NMS_SCORE
        centre = (out[keep, :2] + self._cells[keep]) * self._strides[keep]
        size = np.exp(np.clip(out[keep, 2:4], -10, 10)) * self._strides[keep]
        corners, scores = np.concatenate((centre - size / 2, centre + size / 2), 1) / scale, scores[keep]
        chosen = cv2.dnn.NMSBoxes([[x1, y1, x2 - x1, y2 - y1] for x1, y1, x2, y2 in corners.tolist()],
                                  scores.tolist(), _NMS_SCORE, _CROWD_NMS_IOU)  # no top_k: a crowd has more
        result = []
        for i in np.array(chosen).reshape(-1):
            x1, y1, x2, y2 = corners[i]
            box = (max(0.0, float(x1)), max(0.0, float(y1)), min(float(width), float(x2)), min(float(height), float(y2)))
            if box[2] > box[0] and box[3] > box[1]:
                result.append((box, float(scores[i])))
        return result

    def _room_people(self, frame):
        """[(box, score, points 17x2, point scores 17)] from RTMO, one look at the whole picture."""
        height, width = frame.shape[:2]
        scale = min(ROOM_RTMO_SIZE / height, ROOM_RTMO_SIZE / width)
        padded = np.full((ROOM_RTMO_SIZE, ROOM_RTMO_SIZE, 3), 114, np.uint8)
        padded[:int(height * scale), :int(width * scale)] = cv2.resize(frame, (int(width * scale), int(height * scale)))
        dets, points = self._rtmo(np.ascontiguousarray(padded.transpose(2, 0, 1)[None], np.float32))
        corners, scores = dets[0, :, :4] / scale, dets[0, :, 4]
        keep = np.nonzero(scores > _NMS_SCORE)[0]
        chosen = cv2.dnn.NMSBoxes([[x1, y1, x2 - x1, y2 - y1] for x1, y1, x2, y2 in corners[keep].tolist()],
                                  scores[keep].tolist(), _NMS_SCORE, _RTMO_NMS_IOU)
        found = []
        for i in keep[np.array(chosen, int).reshape(-1)]:
            x1, y1, x2, y2 = corners[i]
            box = (max(0.0, float(x1)), max(0.0, float(y1)), min(float(width), float(x2)), min(float(height), float(y2)))
            if box[2] > box[0] and box[3] > box[1]:
                found.append((box, float(scores[i]), points[0, i, :, :2].astype(float) / scale, points[0, i, :, 2].astype(float)))
        return found

    def boxes(self, frame):
        """[(box, score)] for every person the finder reports, any score: the whole picture and four
        overlapping parts, a person seen in several looks kept once with their best score. A crowd
        finder, and RTMO in a room, look once at the whole picture."""
        if self.crowd:
            return self._crowd_boxes(frame)
        if self.rtmo:
            return [(box, score) for box, score, _, _ in self._room_people(frame)]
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

    def read_bodies(self, frame, detections):
        """The same Detections with their bodies read (a crowd camera reads bodies only now and then)."""
        if not detections:
            return []
        points, scores = self._body(frame, bboxes=[detection.box for detection in detections])
        return [Detection(detection.box, detection.score, np.asarray(body_points, float), np.asarray(body_scores, float))
                for detection, body_points, body_scores in zip(detections, points, scores)]

    def find(self, frame):
        """Every person in `frame` (BGR), as Detections."""
        if self.rtmo:
            return one_each([Detection(box, score, points, point_scores) if score >= PEOPLE_MIN_SCORE
                             else Detection(box, score) for box, score, points, point_scores in self._room_people(frame)])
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
