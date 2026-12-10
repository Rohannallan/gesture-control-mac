"""How a person looks, as a number list that is near for the same person and far for others.

Re-identification: OpenCV Zoo's Youtu ReID model (Apache-2.0, models/person_reid_youtu_2021nov.onnx),
run by onnxruntime with CoreML, about 2 ms per person on this Mac (23 on the CPU). It reads the whole box of a
person and gives 768 numbers, scaled to length 1, so two looks compare by their dot product: 1 is
the same look, near 0 unrelated. On the first take, the same person scored 0.39 to 0.78 and
different people 0.07 to 0.41 (docs/experiments/2026-12-09-tracks.md).

It says whether two boxes look like the same person in this session. It is not identity: it
never names anyone, and looks are kept only in memory, never saved.
"""

from pathlib import Path

import cv2
import numpy as np
import onnxruntime

MODEL = Path(__file__).resolve().parent.parent / "models" / "person_reid_youtu_2021nov.onnx"
_SIZE = (128, 256)
_MEAN, _STD = np.array([0.485, 0.456, 0.406]), np.array([0.229, 0.224, 0.225])


class Looks:
    def __init__(self, model=MODEL):
        # CoreML (the Mac's graphics and neural engine) when it is there: 1.8 ms a person instead of
        # 26 on the CPU, looks within 0.001 of the CPU's (docs/experiments/2026-12-10-crowds.md).
        self._session = onnxruntime.InferenceSession(
            str(model), providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])

    def __call__(self, frame, box):
        """The look of the person in `box` of `frame` (BGR), or None when the box is too small."""
        x1, y1, x2, y2 = (int(round(value)) for value in box)
        crop = frame[max(0, y1):y2, max(0, x1):x2]
        if crop.shape[0] < 16 or crop.shape[1] < 8:
            return None
        image = (cv2.resize(crop, _SIZE)[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _STD
        vector = self._session.run(None, {"input": image.transpose(2, 0, 1)[None].astype(np.float32)})[0].reshape(-1)
        return vector / np.linalg.norm(vector)
