"""RTMO, one model for people and their body points, against today's chain (P7b, 11 December 2026).

    PYTHONPATH=. .venv/bin/python experiments/rtmo_trial.py speed
    PYTHONPATH=. .venv/bin/python experiments/rtmo_trial.py mot s m
    PYTHONPATH=. .venv/bin/python experiments/rtmo_trial.py urfd s m

RTMO (MMPose, Apache-2.0) reads the whole picture once at 640x640 and gives every person's box and 17
points. The ONNX files published are trained on body7, which includes research-only data; the COCO-only
weights are published only for PyTorch and have the same network, so this trial (speed, finding people,
keeping their numbers) holds for both, and only a winner is converted. Input: BGR, 0 to 255, padded
with 114 to the bottom right; output: boxes with scores, then points [x, y, score] per box.

speed: ms a frame for each size on a London frame, beside the crowd finder.
mot: writes cache-rtmo-SIZE.pkl for the seven MOT17 clips (boxes, looks), scored like the crowd finder
with the crowd tracker (track_variants.steady).
urfd: boxes on URFD's colour pictures, lying and not lying (lying_finders.tally_all).
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

sys.path.insert(0, str(Path(__file__).parent))

MODELS = Path(__file__).resolve().parent.parent / "models" / "rtmo"
SIZES = {"s": "rtmo-s_8xb32-600e_body7-640x640-dac2bf74_20231211",
         "m": "rtmo-m_16xb16-600e_body7-640x640-39e78cc4_20231211",
         "l": "rtmo-l_16xb16-600e_body7-640x640-b37118ce_20231211",
         "s-coco": "rtmo-s_coco-640x640-8db55a59_20231211.onnx"}  # written by experiments/rtmo_coco.py
INPUT = 640
NMS_IOU = 0.45  # rtmlib's default for RTMO


class Rtmo:
    def __init__(self, size, providers=("CoreMLExecutionProvider", "CPUExecutionProvider")):
        path = MODELS / SIZES[size]
        self.session = onnxruntime.InferenceSession(str(path if path.suffix == ".onnx" else path / "end2end.onnx"),
                                                    providers=list(providers))

    def people(self, frame, min_score=0.1):
        """[(box, score, points 17x2, point scores 17)]."""
        height, width = frame.shape[:2]
        scale = min(INPUT / height, INPUT / width)
        padded = np.full((INPUT, INPUT, 3), 114, np.uint8)
        padded[:int(height * scale), :int(width * scale)] = cv2.resize(frame, (int(width * scale), int(height * scale)))
        dets, points = self.session.run(None, {"input": padded.transpose(2, 0, 1)[None].astype(np.float32)})
        boxes, scores = dets[0, :, :4] / scale, dets[0, :, 4]
        keep = scores >= min_score
        chosen = cv2.dnn.NMSBoxes([[x1, y1, x2 - x1, y2 - y1] for x1, y1, x2, y2 in boxes[keep].tolist()],
                                  scores[keep].tolist(), min_score, NMS_IOU)
        rows = np.nonzero(keep)[0][np.array(chosen, int).reshape(-1)]
        found = []
        for i in rows:
            x1, y1, x2, y2 = boxes[i]
            box = (max(0.0, float(x1)), max(0.0, float(y1)), min(float(width), float(x2)), min(float(height), float(y2)))
            if box[2] > box[0] and box[3] > box[1]:
                found.append((box, float(scores[i]), points[0, i, :, :2] / scale, points[0, i, :, 2]))
        return found

    def boxes(self, frame, min_score=0.1):
        return [(box, score) for box, score, _, _ in self.people(frame, min_score)]


def speed():
    from crowd_finder import CrowdFinder

    video = cv2.VideoCapture("datasets/public/takes/fixed-london-bondstreet/video.mp4")
    frames = [video.read()[1] for _ in range(20)]
    runs = {"crowd finder 608x1088 (today)": CrowdFinder(size=(608, 1088)).boxes}
    for size in SIZES:
        if (MODELS / SIZES[size]).exists():
            runs[f"RTMO-{size} 640x640"] = Rtmo(size).people
    for name, run in runs.items():
        run(frames[0])
        started = time.perf_counter()
        for frame in frames:
            found = run(frame)
        print(f"{name:32s} {(time.perf_counter() - started) / len(frames) * 1000:6.1f} ms   "
              f"{sum(1 for item in found if item[1] >= 0.5)} people at 0.5 or more", flush=True)


def mot(sizes):
    import functools

    import emergency.tracker as tracker_module
    import track_variants
    from crowd_finder import build
    from emergency.reid import Looks

    looks = Looks()
    for size in sizes:
        finder = Rtmo(size)
        for sequence in track_variants.ALL:
            take = track_variants.TAKES / sequence
            if not (take / f"cache-rtmo-{size}.pkl").exists():
                build(take, finder, looks, f"cache-rtmo-{size}.pkl")
    tracker_module.Tracker = functools.partial(tracker_module.Tracker, crowd=True)
    for cache in ["cache-crowd-608.pkl"] + [f"cache-rtmo-{size}.pkl" for size in sizes]:
        mean, starts = track_variants.steady({"cache": cache, "every": 3})
        print(f"{cache:22s} MOT17 seven clips, every 3rd, three starts: {mean:5.1%}   "
              + " ".join(f"{m:5.1%}" for m in starts), flush=True)


def urfd(sizes):
    from crowd_finder import CrowdFinder
    from emergency.people import PeopleFinder
    from lying_finders import tally_all

    finders = {"product today": PeopleFinder().boxes, "crowd 608x1088": CrowdFinder(size=(608, 1088)).boxes}
    finders.update({f"RTMO-{size}": Rtmo(size).boxes for size in sizes})
    tally_all(Path("datasets/public/urfd"), finders)


if __name__ == "__main__":
    mode, chosen = sys.argv[1], sys.argv[2:] or list(SIZES)
    {"speed": lambda: speed(), "mot": lambda: mot(chosen), "urfd": lambda: urfd(chosen)}[mode]()
