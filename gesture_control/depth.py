"""How near each point of the picture is, from one camera: Depth Anything V2 Small.

The model (models/depth_anything_v2_small.onnx, Apache-2.0, see README.md) gives each pixel a
nearness relative to the rest of the picture: larger is nearer, with no unit and no zero. It
feeds the HUD's 3D scan and nothing else: it is display only, never recorded, never a
measurement of the person. It runs on its own thread (body.LatestModel), on the processor, only
while the 3D scan is shown.
"""

from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime

from gesture_control.config import DEPTH_ROWS, DEPTH_THREADS
from gesture_control.signals import to_ns

_MEAN = np.array((0.485, 0.456, 0.406), np.float32)  # the model's own input scaling (ImageNet)
_STD = np.array((0.229, 0.224, 0.225), np.float32)
_PATCH = 14  # the model's input sides are multiples of this


@dataclass(frozen=True)
class Depth:
    source_timestamp_ns: int
    nearness: np.ndarray  # rows x cols, relative: larger is nearer
    grey: np.ndarray  # the picture the nearness is of, rows x cols, 0-255


class DepthEstimator:
    def __init__(self, model_path):
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = DEPTH_THREADS  # leaves the other cores to the hands
        self._session = onnxruntime.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name

    def detect(self, frame_bgr, stamp):
        """The nearness of a mirrored BGR frame captured at `stamp` seconds."""
        h, w = frame_bgr.shape[:2]
        cols = max(_PATCH, round(DEPTH_ROWS * w / h / _PATCH) * _PATCH)
        small = cv2.resize(frame_bgr, (cols, DEPTH_ROWS), interpolation=cv2.INTER_AREA)
        rgb = (small[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _STD
        nearness = self._session.run(None, {self._input: rgb.transpose(2, 0, 1)[None]})[0][0]
        return Depth(to_ns(stamp), nearness, cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))

    def close(self):
        pass
