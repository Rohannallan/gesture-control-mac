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
_MEAN, _STD = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)
_BATCH = 8


class Looks:
    def __init__(self, model=MODEL):
        # CoreML (the Mac's graphics and neural engine) when it is there: 1.8 ms a person instead of
        # 26 on the CPU, looks within 0.001 of the CPU's (docs/experiments/2026-12-10-crowds.md).
        self._session = onnxruntime.InferenceSession(
            str(model), providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
        self._batched = onnxruntime.InferenceSession(
            str(batched_model(model)), providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])

    def __call__(self, frame, box):
        """The look of the person in `box` of `frame` (BGR), or None when the box is too small."""
        image = _picture(frame, box)
        if image is None:
            return None
        vector = self._session.run(None, {"input": image[None]})[0].reshape(-1)
        return vector / np.linalg.norm(vector)

    def many(self, frame, boxes):
        """The looks of several boxes of one frame, read _BATCH at a time: the same looks as one by one
        (to 1e-4), in less time on CoreML (32 people: about half, 10 December 2026)."""
        crops = [_crop(frame, box) for box in boxes]
        shown = [crop for crop in crops if crop is not None]
        found = []
        for start in range(0, len(shown), _BATCH):
            group = np.zeros((_BATCH, _SIZE[1], _SIZE[0], 3), np.uint8)
            group[:len(shown[start:start + _BATCH])] = shown[start:start + _BATCH]
            pictures = ((group[..., ::-1].astype(np.float32) / 255 - _MEAN) / _STD).transpose(0, 3, 1, 2)
            vectors = self._batched.run(None, {"input": np.ascontiguousarray(pictures, np.float32)})[0]
            vectors = vectors.reshape(_BATCH, -1)[:len(shown[start:start + _BATCH])]
            found.extend(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))
        looks = iter(found)
        return [None if crop is None else next(looks) for crop in crops]


def _crop(frame, box):
    """The box's picture at the model's size (BGR, 0-255), or None when the box is too small."""
    x1, y1, x2, y2 = (int(round(value)) for value in box)
    crop = frame[max(0, y1):y2, max(0, x1):x2]
    if crop.shape[0] < 16 or crop.shape[1] < 8:
        return None
    return cv2.resize(crop, _SIZE)


def _picture(frame, box):
    """The model's input for `box`: 3 x 256 x 128, RGB, normalised; None when the box is too small."""
    crop = _crop(frame, box)
    if crop is None:
        return None
    image = (crop[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _STD
    return image.transpose(2, 0, 1).astype(np.float32)


def batched_model(model=MODEL):
    """The model fixed at _BATCH boxes a run (CoreML runs a fixed size, not a free batch), written once
    beside it."""
    import onnx

    path = Path(model).with_name(Path(model).stem + f"_b{_BATCH}.onnx")
    if not path.exists():
        fixed = onnx.load(str(model))
        for tensor in list(fixed.graph.input) + list(fixed.graph.output):
            tensor.type.tensor_type.shape.dim[0].dim_value = _BATCH
        onnx.save(fixed, str(path))
    return path
