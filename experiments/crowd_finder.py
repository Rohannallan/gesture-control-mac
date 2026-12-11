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


def sized(size):
    """The same model fixed at another input size (CoreML runs a fixed size faster than a free one):
    its three fixed reshapes made free, the input set to `size`. Saved beside it, sharing its weights."""
    import onnx

    path = MODEL.with_name(f"bytetrack_x_mot20_{size[0]}x{size[1]}.onnx")
    if not path.exists():
        model = onnx.load(str(MODEL), load_external_data=False)
        constants = {tensor.name: tensor for tensor in model.graph.initializer}
        for node in model.graph.node:
            if node.op_type == "Reshape":
                constants[node.input[1]].CopyFrom(onnx.numpy_helper.from_array(np.array([1, 6, -1], np.int64), node.input[1]))
        dims = model.graph.input[0].type.tensor_type.shape.dim
        dims[2].dim_value, dims[3].dim_value = size
        model.graph.output[0].type.tensor_type.shape.dim[1].dim_value = sum(
            (size[0] // stride) * (size[1] // stride) for stride in (8, 16, 32))
        del model.graph.value_info[:]
        onnx.save(model, str(path))
    return path
SIZE = (896, 1600)  # height, width; the size it was trained at
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_SPREAD = np.array([0.229, 0.224, 0.225], np.float32)


class CrowdFinder:
    def __init__(self, providers=("CoreMLExecutionProvider", "CPUExecutionProvider"), size=SIZE, model=None):
        """`model`: another ONNX file of the same output form, trained by finder_train (BGR 0-255 input,
        not normalised), at `size`."""
        self.size, self.normalise = size, model is None or "bytetrack" in str(model)
        path = model or (MODEL if size == SIZE else sized(size))
        if str(path).endswith(".mlpackage"):  # converted by coreml_convert.py, run on the graphics chip
            import coremltools as ct

            converted = ct.models.MLModel(str(path), compute_units=ct.ComputeUnit.CPU_AND_GPU)
            name = converted.get_spec().description.output[0].name
            self.run = lambda picture: converted.predict({"input": picture})[name]
        else:
            session = onnxruntime.InferenceSession(str(path), providers=list(providers))
            self.run = lambda picture: session.run(None, {"images": picture})[0]
        grids, strides = [], []
        for stride in (8, 16, 32):
            h, w = size[0] // stride, size[1] // stride
            ys, xs = np.mgrid[0:h, 0:w]
            grids.append(np.stack([xs, ys], -1).reshape(-1, 2))
            strides.append(np.full((h * w, 1), stride))
        self.grid, self.stride = np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)

    def boxes(self, frame, min_score=0.1):
        scale = min(self.size[0] / frame.shape[0], self.size[1] / frame.shape[1])
        resized = cv2.resize(frame, (int(frame.shape[1] * scale), int(frame.shape[0] * scale)))
        padded = np.full((self.size[0], self.size[1], 3), 114, np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        picture = ((padded[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _SPREAD if self.normalise
                   else padded.astype(np.float32))
        out = self.run(np.ascontiguousarray(picture.transpose(2, 0, 1)[None]))[0]
        centre = (out[:, :2] + self.grid) * self.stride
        size = np.exp(np.clip(out[:, 2:4], -10, 10)) * self.stride
        score = out[:, 4] * out[:, 5]
        keep = score >= min_score
        centre, size, score = centre[keep], size[keep], score[keep]
        corner = np.c_[centre - size / 2, centre + size / 2] / scale
        chosen = cv2.dnn.NMSBoxes([[float(a), float(b), float(c - a), float(d - b)] for a, b, c, d in corner],
                                  score.tolist(), min_score, 0.7)
        return [(tuple(float(v) for v in corner[i]), float(score[i])) for i in np.array(chosen).reshape(-1)]


def build(take, finder, looks, cache="cache-crowd.pkl"):
    times = [json.loads(line)["timestamp_ns"] for line in (take / "video-frames.jsonl").open()]
    video, rows, started = cv2.VideoCapture(str(take / "video.mp4")), [], time.monotonic()
    for index, stamp in enumerate(times):
        ok, frame = video.read()
        if not ok:
            break
        found = finder.boxes(frame)
        rows.append((index, stamp, [(box, score, None, None, looks(frame, box) if score >= 0.3 else None)
                                    for box, score in found]))
    video.release()
    (take / cache).write_bytes(pickle.dumps(rows))
    print(take.name, len(rows), f"frames, {(time.monotonic() - started) / len(rows) * 1000:.0f} ms a frame", flush=True)


if __name__ == "__main__":
    import argparse

    from emergency.reid import Looks
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("takes", nargs="+", type=Path)
    parser.add_argument("--size", nargs=2, type=int, default=SIZE, metavar=("HEIGHT", "WIDTH"))
    parser.add_argument("--model", type=Path, help="a trained finder (finder_train/export.py)")
    args = parser.parse_args()
    size = tuple(args.size)
    finder, looks = CrowdFinder(size=size, model=args.model), Looks()
    name = (f"cache-{args.model.parent.name}-{args.model.stem}.pkl" if args.model else f"cache-crowd-{size[0]}.pkl")
    if args.model and "bytetrack" in str(args.model):
        name = f"cache-crowd-{size[0]}-coreml.pkl"
    for take in args.takes:
        build(take, finder, looks, name)
