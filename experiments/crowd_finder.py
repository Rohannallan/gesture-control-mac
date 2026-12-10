"""ByteTrack's YOLOX-x trained on CrowdHuman and MOT20, as a person finder for crowds (fix plan part 1, F41).

Not trained on MOT17, so it is fair to score on MOT17. The model (MIT code, weights from
CrowdHuman/MOT20, non-commercial data) is models/bytetrack/bytetrack_x_mot20.onnx: input 896x1600,
RGB, ImageNet mean and spread, padded with 114; output per grid cell: raw box, objectness and class
(both already squashed). Decoding as YOLOX: centre = (raw + cell) * stride, size = exp(raw) * stride.

    PYTHONPATH=. .venv/bin/python experiments/crowd_finder.py TAKE ...   # writes cache-crowd.pkl
"""

import json
import pickle
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

MODEL = Path("models/bytetrack/bytetrack_x_mot20.onnx")
SIZE = (896, 1600)  # height, width
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_SPREAD = np.array([0.229, 0.224, 0.225], np.float32)


class CrowdFinder:
    def __init__(self, providers=("CoreMLExecutionProvider", "CPUExecutionProvider")):
        self.session = onnxruntime.InferenceSession(str(MODEL), providers=list(providers))
        grids, strides = [], []
        for stride in (8, 16, 32):
            h, w = SIZE[0] // stride, SIZE[1] // stride
            ys, xs = np.mgrid[0:h, 0:w]
            grids.append(np.stack([xs, ys], -1).reshape(-1, 2))
            strides.append(np.full((h * w, 1), stride))
        self.grid, self.stride = np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)

    def boxes(self, frame, min_score=0.1):
        scale = min(SIZE[0] / frame.shape[0], SIZE[1] / frame.shape[1])
        resized = cv2.resize(frame, (int(frame.shape[1] * scale), int(frame.shape[0] * scale)))
        padded = np.full((SIZE[0], SIZE[1], 3), 114, np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        picture = (padded[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _SPREAD
        out = self.session.run(None, {"images": picture.transpose(2, 0, 1)[None]})[0][0]
        centre = (out[:, :2] + self.grid) * self.stride
        size = np.exp(np.clip(out[:, 2:4], -10, 10)) * self.stride
        score = out[:, 4] * out[:, 5]
        keep = score >= min_score
        centre, size, score = centre[keep], size[keep], score[keep]
        corner = np.c_[centre - size / 2, centre + size / 2] / scale
        chosen = cv2.dnn.NMSBoxes([[float(a), float(b), float(c - a), float(d - b)] for a, b, c, d in corner],
                                  score.tolist(), min_score, 0.7)
        return [(tuple(float(v) for v in corner[i]), float(score[i])) for i in np.array(chosen).reshape(-1)]


def build(take, finder, looks):
    times = [json.loads(line)["timestamp_ns"] for line in (take / "video-frames.jsonl").open()]
    video, rows, started = cv2.VideoCapture(str(take / "video.mp4")), [], time.monotonic()
    for index, stamp in enumerate(times):
        ok, frame = video.read()
        if not ok:
            break
        found = finder.boxes(frame)
        rows.append((index, stamp, [(box, score, None, None, looks(frame, box) if score >= 0.5 else None)
                                    for box, score in found]))
    video.release()
    (take / "cache-crowd.pkl").write_bytes(pickle.dumps(rows))
    print(take.name, len(rows), f"frames, {(time.monotonic() - started) / len(rows) * 1000:.0f} ms a frame", flush=True)


if __name__ == "__main__":
    from emergency.reid import Looks
    finder, looks = CrowdFinder(), Looks()
    for path in sys.argv[1:]:
        build(Path(path), finder, looks)
