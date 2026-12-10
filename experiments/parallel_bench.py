"""Where each of the chain's models runs fastest on this Mac, alone and side by side (P7b plan step 1).

    .venv/bin/python -I experiments/parallel_bench.py            # each model on each chip setting
    .venv/bin/python -I experiments/parallel_bench.py --together # the chosen settings at once, in threads

The models get random input of their real size: speed does not depend on what the picture shows.
CoreML's settings (onnxruntime's CoreML provider): which chips it may use (ALL, CPUAndGPU,
CPUAndNeuralEngine) and the model format (NeuralNetwork, or MLProgram, which runs in half precision on
the Neural Engine and, with AllowLowPrecisionAccumulationOnGPU, on the graphics chip).
"""

import argparse
import threading
import time
from pathlib import Path

import numpy as np
import onnxruntime

MODELS = Path(__file__).resolve().parent.parent / "models"
CHAIN = {
    "crowd": MODELS / "bytetrack" / "bytetrack_x_mot20_608x1088.onnx",
    "small": MODELS / "train" / "runs" / "people-m2" / "epoch05.onnx",
    "looks8": MODELS / "person_reid_youtu_2021nov_b8.onnx",
    "body": MODELS / "rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504.onnx",
}
SETTINGS = {
    "cpu": None,
    "all": {"MLComputeUnits": "ALL"},
    "gpu": {"MLComputeUnits": "CPUAndGPU"},
    "neural": {"MLComputeUnits": "CPUAndNeuralEngine"},
    "all-mlp": {"MLComputeUnits": "ALL", "ModelFormat": "MLProgram"},
    "gpu-mlp-half": {"MLComputeUnits": "CPUAndGPU", "ModelFormat": "MLProgram",
                     "AllowLowPrecisionAccumulationOnGPU": "1"},
    "neural-mlp": {"MLComputeUnits": "CPUAndNeuralEngine", "ModelFormat": "MLProgram"},
}


def session(path, setting):
    options = SETTINGS[setting]
    providers = (["CPUExecutionProvider"] if options is None
                 else [("CoreMLExecutionProvider", options), "CPUExecutionProvider"])
    opened = onnxruntime.InferenceSession(str(path), providers=providers)
    shape = [1 if not isinstance(d, int) else d for d in opened.get_inputs()[0].shape]
    feed = {opened.get_inputs()[0].name: np.random.rand(*shape).astype(np.float32) * 255}
    return opened, feed


def timed(opened, feed, runs):
    for _ in range(3):
        opened.run(None, feed)
    started = time.perf_counter()
    for _ in range(runs):
        opened.run(None, feed)
    return (time.perf_counter() - started) / runs * 1000


def alone(runs):
    for name, path in CHAIN.items():
        row = []
        for setting in SETTINGS:
            try:
                row.append(f"{setting} {timed(*session(path, setting), runs):6.1f}")
            except Exception as error:  # a setting CoreML refuses for this model is reported, not fatal
                row.append(f"{setting} refused ({type(error).__name__})")
        print(f"{name:13} ms:  " + "   ".join(row), flush=True)


def together(plan, seconds):
    """Each (model, setting) in its own thread, as fast as it can for `seconds`; runs a second each."""
    opened = [(name, *session(CHAIN[name], setting)) for name, setting in plan]
    counts, stop = {name: 0 for name, _ in plan}, threading.Event()

    def loop(name, run, feed):
        while not stop.is_set():
            run.run(None, feed)
            counts[name] += 1

    threads = [threading.Thread(target=loop, args=item) for item in opened]
    for thread in threads:
        thread.start()
    time.sleep(seconds)
    stop.set()
    for thread in threads:
        thread.join()
    print("  ".join(f"{name} ({setting}) {counts[name] / seconds:5.1f}/s" for name, setting in plan), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--together", nargs="*", help="name=setting pairs to run at once")
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()
    if args.together is None:
        alone(args.runs)
    else:
        together([tuple(pair.split("=")) for pair in args.together], 15)


if __name__ == "__main__":
    main()
