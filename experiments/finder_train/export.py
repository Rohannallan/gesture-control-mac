"""A trained checkpoint (train.py) as ONNX, in the crowd finder's output form (P7b step 3).

    .venv-train/bin/python -I experiments/finder_train/export.py models/train/runs/people-m/epoch03.pth

Writes beside it NAME.onnx: input "images" 1x3x608x1088, BGR, 0-255 (YOLOX's own input, not normalised),
padded with 114; output "output" 1xNx6: raw box, objectness and class already squashed, as ByteTrack's
export (decoding is done by the reader). Checked against the PyTorch model on one MOT17 picture.
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "models" / "train" / "YOLOX"))
sys.path.insert(0, str(Path(__file__).parent))

from train import Exp  # noqa: E402


def export(checkpoint):
    checkpoint = Path(checkpoint)
    exp = Exp(1)
    model = exp.get_model()
    model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=False)["model"])
    model.eval()
    model.head.decode_in_inference = False
    out = checkpoint.with_suffix(".onnx")
    dummy = torch.zeros(1, 3, *exp.input_size)
    torch.onnx.export(model, dummy, str(out), input_names=["images"], output_names=["output"], opset_version=13,
                      dynamo=False)
    frame = cv2.imread(str(ROOT / "datasets/public/mot/MOT17/train/MOT17-04-FRCNN/img1/000001.jpg"))
    scale = min(exp.input_size[0] / frame.shape[0], exp.input_size[1] / frame.shape[1])
    padded = np.full((*exp.input_size, 3), 114, np.uint8)
    resized = cv2.resize(frame, (int(frame.shape[1] * scale), int(frame.shape[0] * scale)))
    padded[:resized.shape[0], :resized.shape[1]] = resized
    picture = padded.transpose(2, 0, 1)[None].astype(np.float32)
    with torch.no_grad():
        expected = model(torch.from_numpy(picture)).numpy()
    got = onnxruntime.InferenceSession(str(out)).run(None, {"images": picture})[0]
    print(out, "largest difference from PyTorch:", float(np.abs(expected - got).max()))
    return out


if __name__ == "__main__":
    export(sys.argv[1])
