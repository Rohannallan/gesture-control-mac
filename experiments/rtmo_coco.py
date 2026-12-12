"""RTMO-s with MMPose's COCO-only weights, as an ONNX file (12 December 2026).

    .venv-train/bin/python -I experiments/rtmo_coco.py

The published RTMO ONNX files are trained on body7 (research data); the COCO-only weights are published
for PyTorch only. Both have one network, so the body7 ONNX file is the network and the COCO weights are
put into it. The mapping is found, not written by hand: every value of the body7 ONNX file is matched
with the body7 PyTorch weights (raw, transposed, split, or with their batch norm or RepVGG branches
folded in, as the exporter stored them); the same mapping then takes the COCO values. The check: body7
rebuilt from its PyTorch file must reproduce the published file. Four decoder constants are learned
values folded together (gau gamma; gau beta plus the keypoint position code); three single numbers keep
their names; sigma_fc and out_kpt_reg are used only in training. The .pth files are opened with torch's
weights-only loader, allowing only the numpy types their training log holds.
"""

import codecs
import copy
from pathlib import Path

import numpy as np
import onnx
import torch
from numpy.core.multiarray import _reconstruct
from onnx import numpy_helper

MODELS = Path(__file__).resolve().parent.parent / "models" / "rtmo"
BODY7 = "rtmo-s_8xb32-600e_body7-640x640-dac2bf74_20231211"
COCO = "rtmo-s_8xb32-600e_coco-640x640-8db55a59_20231211"
OUT = "rtmo-s_coco-640x640-8db55a59_20231211.onnx"
EPS = (1e-3, 1e-5)  # the network's batch norms use one or the other
SAFE = [(_reconstruct, "numpy.core.multiarray._reconstruct"), np.ndarray, np.dtype, codecs.encode] + [
    type(np.dtype(t)) for t in ("float32", "float64", "int64", "int32", "uint8", "bool")]
DECODER = {"onnx::Mul_1503": lambda s: s["head.dcc.gau.gamma"][0],
           "onnx::Add_1505": lambda s: s["head.dcc.gau.beta"][0] + s["head.dcc.pos_enc"],
           "onnx::Mul_1507": lambda s: s["head.dcc.gau.gamma"][1],
           "onnx::Add_1509": lambda s: s["head.dcc.gau.beta"][1] + s["head.dcc.pos_enc"]}
SCALARS = ("head.head_module.out_cls.0.bias", "head.head_module.out_cls.1.bias", "head.dcc.gau.ln.g")


def load(path):
    """The state dict, as floats in numpy."""
    with torch.serialization.safe_globals(SAFE):
        state = torch.load(path, map_location="cpu", weights_only=True)["state_dict"]
    return {k: v.float().numpy() for k, v in state.items() if v.dtype.is_floating_point}


def candidates(sd):
    """name -> array: every tensor as it is and transposed, every conv with its batch norm folded in,
    every RepVGG block made one conv, the attention projections split, pose_to_kpts with its norm."""
    out = dict(sd)
    out.update({k + "|T": v.T.copy() for k, v in sd.items() if v.ndim == 2})

    def fold(p, e):
        g, b, m, v = (sd[f"{p}.bn.{n}"] for n in ("weight", "bias", "running_mean", "running_var"))
        s = g / np.sqrt(v + e)
        return sd[p + ".conv.weight"] * s[:, None, None, None], b + (sd.get(p + ".conv.bias", 0) - m) * s

    for e in EPS:
        for p in {k[:-len(".conv.weight")] for k in sd if k.endswith(".conv.weight")}:
            if p + ".bn.weight" in sd:
                out[f"{p}|fold{e}|w"], out[f"{p}|fold{e}|b"] = fold(p, e)
        for r in {k.split(".branch_3x3")[0] for k in sd if ".branch_3x3." in k}:
            (w3, b3), (w1, b1) = fold(r + ".branch_3x3", e), fold(r + ".branch_1x1", e)
            w, b = w3 + np.pad(w1, ((0, 0), (0, 0), (1, 1), (1, 1))), b3 + b1
            if r + ".branch_norm.weight" in sd:
                g, bb, m, v = (sd[f"{r}.branch_norm.{n}"] for n in ("weight", "bias", "running_mean", "running_var"))
                s, same = g / np.sqrt(v + e), np.zeros_like(w3)
                for i in range(w3.shape[0]):
                    same[i, i % w3.shape[1], 1, 1] = 1
                w, b = w + same * s[:, None, None, None], b + bb - m * s
            out[f"{r}|rep{e}|w"], out[f"{r}|rep{e}|b"] = w, b
        p = "head.dcc.pose_to_kpts"
        s = sd[p + ".1.weight"] / np.sqrt(sd[p + ".1.running_var"] + e)
        out[f"{p}|fold{e}|T"] = (sd[p + ".0.weight"] * s[:, None]).T.copy()
        out[f"{p}|fold{e}|b"] = (sd[p + ".0.bias"] - sd[p + ".1.running_mean"]) * s + sd[p + ".1.bias"]
    for k in [k for k in sd if k.endswith("in_proj_weight")]:
        w, b, d = sd[k], sd[k.replace("weight", "bias")], sd[k].shape[1]
        for i, name in enumerate("qkv"):
            out[f"{k}|{name}|T"], out[f"{k}|{name}|b"] = w[i * d:(i + 1) * d].T.copy(), b[i * d:(i + 1) * d].copy()
    return out


def mapping(model, sd):
    """{initializer: candidate name} for every float initializer of two or more values that matches one,
    and the names of those that match none."""
    cand, by_shape = candidates(sd), {}
    for k, v in cand.items():
        by_shape.setdefault(v.shape, []).append(k)
    found, missing = {}, []
    for init in model.graph.initializer:
        a = numpy_helper.to_array(init)
        if a.dtype != np.float32 or a.size < 2:
            continue
        best = min(((float(np.abs(cand[k] - a).max()), k) for k in by_shape.get(a.shape, [])), default=(None, None))
        if best[0] is not None and best[0] < 1e-3 * max(1.0, float(np.abs(a).max())):
            found[init.name] = best[1]
        else:
            missing.append(init.name)
    return found, missing


def transplant(model, found, sd):
    model, cand = copy.deepcopy(model), candidates(sd)
    for init in model.graph.initializer:
        source = cand[found[init.name]] if init.name in found else sd.get(init.name) if init.name in SCALARS else None
        if source is not None:
            shape = numpy_helper.to_array(init).shape
            init.CopyFrom(numpy_helper.from_array(source.astype(np.float32).reshape(shape), init.name))
    for node in model.graph.node:
        if node.op_type == "Constant" and node.output[0] in DECODER:
            shape = numpy_helper.to_array(node.attribute[0].t).shape
            node.attribute[0].t.CopyFrom(numpy_helper.from_array(DECODER[node.output[0]](sd).astype(np.float32).reshape(shape)))
    return model


def main():
    model = onnx.load(str(MODELS / BODY7 / "end2end.onnx"))
    body7 = load(MODELS / f"{BODY7}.pth")
    found, missing = mapping(model, body7)
    print(f"{len(found)} values mapped; not mapped (fixed constants): {missing}")
    published = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
    rebuilt = transplant(model, found, body7)
    worst = max(float(np.abs(numpy_helper.to_array(i) - published[i.name]).max())
                for i in rebuilt.graph.initializer if published[i.name].dtype == np.float32 and published[i.name].size)
    assert worst < 1e-5, worst
    print(f"body7 rebuilt from its PyTorch weights: largest difference from the published file {worst:.1e}")
    onnx.save(transplant(model, found, load(MODELS / f"{COCO}.pth")), str(MODELS / OUT))
    print(f"wrote {MODELS / OUT}")


if __name__ == "__main__":
    main()
