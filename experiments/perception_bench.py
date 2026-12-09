"""P1 perception bench: people found and speed, MediaPipe multi-pose vs RTMO, on a folder of images.

    uv venv bench-env && uv pip install --python bench-env/bin/python rtmlib onnxruntime opencv-python-headless mediapipe
    bench-env/bin/python experiments/perception_bench.py FRAMES_DIR models [cpu|mps]

A separate environment: the app's own .venv is not changed. Results: docs/experiments/2026-12-09-perception-bench.md.
"""
import sys
import time
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
from rtmlib import Body

frames_dir, models_dir = Path(sys.argv[1]), Path(sys.argv[2])
DEVICE = sys.argv[3] if len(sys.argv) > 3 else "mps"  # mps: CoreML
images = sorted(frames_dir.glob("*.jpg"))
REPEAT = 10
KP_SCORE = 0.3  # a keypoint counts as seen above this score
MIN_KP = 5      # a person counts when at least this many keypoints are seen


def timed(fn, image):
    fn(image)  # warm-up
    start = time.perf_counter()
    for _ in range(REPEAT):
        result = fn(image)
    return result, (time.perf_counter() - start) / REPEAT * 1000


def mediapipe_runner(model, num_poses=10):
    landmarker = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(models_dir / model)),
        running_mode=vision.RunningMode.IMAGE, num_poses=num_poses,
        min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5))

    def run(image):
        rgb = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        return len(landmarker.detect(rgb).pose_landmarks)
    return run


def rtmo_runner(mode, device):
    body = Body(pose="rtmo", mode=mode, backend="onnxruntime", device=device)

    def run(image):
        keypoints, scores = body(image)
        return int(sum((row > KP_SCORE).sum() >= MIN_KP for row in scores))
    return run


runners = {
    "mediapipe full (10)": mediapipe_runner("pose_landmarker_full.task"),
    "mediapipe heavy (10)": mediapipe_runner("pose_landmarker_heavy.task"),
    f"rtmo-s {DEVICE}": rtmo_runner("lightweight", DEVICE),
    f"rtmo-m {DEVICE}": rtmo_runner("balanced", DEVICE),
    f"rtmo-l {DEVICE}": rtmo_runner("performance", DEVICE),
}
print("image".ljust(18) + "".join(name.rjust(22) for name in runners))
totals = {name: [] for name in runners}
for path in images:
    image = cv2.imread(str(path))
    row = f"{path.stem[-6:]} {image.shape[1]}x{image.shape[0]}".ljust(18)
    for name, run in runners.items():
        people, ms = timed(run, image)
        totals[name].append(ms)
        row += f"{people:>3} people {ms:6.1f} ms".rjust(22)
    print(row, flush=True)
print("mean ms".ljust(18) + "".join(f"{sum(v) / len(v):6.1f} ms".rjust(22) for v in totals.values()))
