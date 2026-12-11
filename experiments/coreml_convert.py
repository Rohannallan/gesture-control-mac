"""The chain's models converted straight to Core ML, timed against onnxruntime's CoreML provider
(P7b plan, after option 1: is there speed left on this Mac?).

    .venv-train/bin/python -I experiments/coreml_convert.py crowd small looks8

ONNX -> PyTorch (onnx2torch) -> traced -> Core ML ML Program (coremltools), half precision, written beside
the ONNX file as .mlpackage. Each is timed on CPU+Neural Engine, CPU+GPU and all, and its output compared
with onnxruntime's on the same random input (largest difference). Accuracy on real frames is measured
separately before anything is used.
"""

import sys
import time
from pathlib import Path

import coremltools as ct
import numpy as np
import onnxruntime
import torch
from onnx2torch import convert

MODELS = Path(__file__).resolve().parent.parent / "models"
CHAIN = {
    "crowd": MODELS / "bytetrack" / "bytetrack_x_mot20_608x1088_op13.onnx",
    "small": MODELS / "train" / "runs" / "people-m2" / "epoch05.onnx",
    "looks8": MODELS / "person_reid_youtu_2021nov_b8.onnx",
}
UNITS = {"neural": ct.ComputeUnit.CPU_AND_NE, "gpu": ct.ComputeUnit.CPU_AND_GPU, "all": ct.ComputeUnit.ALL}


def timed(run, runs=20):
    for _ in range(3):
        run()
    started = time.perf_counter()
    for _ in range(runs):
        run()
    return (time.perf_counter() - started) / runs * 1000


def main(names):
    for name in names:
        path = CHAIN[name]
        reference = onnxruntime.InferenceSession(str(path), providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
        source = reference.get_inputs()[0]
        shape = [d if isinstance(d, int) else 1 for d in source.shape]
        picture = (np.random.rand(*shape) * 255).astype(np.float32)
        onnx_ms = timed(lambda: reference.run(None, {source.name: picture}))
        expected = reference.run(None, {source.name: picture})[0]
        target = path.with_suffix(".mlpackage")
        if not target.exists():
            model = convert(str(path)).eval()
            traced = torch.jit.trace(model, torch.from_numpy(picture))
            converted = ct.convert(traced, inputs=[ct.TensorType(name="input", shape=picture.shape)],
                                   convert_to="mlprogram", minimum_deployment_target=ct.target.macOS14)
            converted.save(str(target))
        row = [f"onnxruntime {onnx_ms:6.1f}"]
        for unit_name, unit in UNITS.items():
            model = ct.models.MLModel(str(target), compute_units=unit)
            output = model.get_spec().description.output[0].name
            got = model.predict({"input": picture})[output]
            difference = float(np.abs(got.reshape(expected.shape) - expected).max())
            row.append(f"{unit_name} {timed(lambda: model.predict({'input': picture})):6.1f} (diff {difference:.3g})")
        print(f"{name:7} ms:  " + "   ".join(row), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
