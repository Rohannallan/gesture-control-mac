# 12 · Automatic setup and camera changes · 13 December 2026

**Phase 0, Level 1 offline review.** The system can select quiet views and recheck a
measured calibration under controlled conditions. Real floor calibration remains open.
The customer preference is [automatic first, short guided check if needed](../ENVIRONMENT_LEVEL_1.md#installation-and-camera-changes).

[30-second review](../../../runs/medical_layer/phase0/setup/review.mp4) ·
[Setup selection](../../../runs/medical_layer/phase0/setup/scan.json) ·
[Camera evidence](../../../runs/medical_layer/phase0/setup/watch66.json)

## MacBook and Kreo replay

Ranked one-second windows without crossing a reference change or stale interval. Among
106 eligible shared end times, the best window was 24.4–25.4 s. The MacBook retained 41 of
48 stable regions and Kreo 43 of 48. The end frames were 762 and 1,523. These are receipt
times on one recorder. This retrospective shortlist cannot prove that the floor was visible.

After a three-check trial, compared each view with its own setup image once per second
from 26 through 66 s. The MacBook matched on all 41 checks. Kreo matched seven times,
became uncertain at 33 s, and first differed at 36 s. On 24 changed checks the median
point displacement was 69 pixels. Ten checks were uncertain. There is no ground truth
about physical camera movement. The home plan has no scale or verified floor positions.

![Camera comparison](../../../runs/medical_layer/phase0/setup/home.jpg)

Cached original features reduced median comparison time from about 57 to 31 ms per camera.
Local p95 was 35 ms on MacBook images and 41 ms on Kreo images, excluding decode and initial
feature extraction. Run this check sparingly. Live throughput and reference hardware remain open.

## Addition, renewal and removal

In a 25 s controlled replay, B joined at 5 s. The system withheld B's coverage until
confirmation at 6 s and retained A's 49 points. At 7 s the checked views shared 14 points.
Both survived routine reference renewal at 10 s. At 15 s B shifted 35 pixels and failed
renewal. A kept contributing 49 points and 47 were unknown. Explicit removal of B at
20 s allowed the known remaining survey to establish 47 uncovered points. Replaying
7 s produced the identical record. No test used a live camera.

![Invalidated view](../../../runs/medical_layer/phase0/setup/stage3.jpg)

## When guidance is needed

On 14 MOT17 images used as flat textures, arbitrary point locations failed even on
unchanged copies. Selecting distinctive points yielded candidates on all 14 and on 12
of 14 additional images from the same sequences. A synthetic geometry generator supplied
the measurements. For these 26 cases, all 52 unchanged or brightened copies renewed.
All 78 shifted, rotated or locally covered copies withheld renewal. This measures image
matching on supplied geometry. It cannot score real-world floor discovery.

The whole-image test selected some points on people and buildings. Restricting selection
to hand-outlined pavement on MOT17-02 frame 76 and MOT17-10 frame 351 yielded no usable
set on either. Relaxing the contrast and uniqueness checks admitted one set, but zero of
its seven points matched in the next frame. Kept the stricter checks. Neither example
supports floor coordinates. A short physical reference check still needs real validation.

![Real floor limits](../../../runs/medical_layer/phase0/setup/pavement.jpg)

## Reproduce offline

```sh
D=runs/medical_layer/phase0
.venv/bin/python -B -m medical_layer.dataset.setup_scan "$D/floor/extent.json"
.venv/bin/python -B -m medical_layer.dataset.floor "$D/setup/replay.json" "$D/setup/install.json" 15500000000
```

The local setup directory contains audit.py, trial.py, proposals.py, street.py and review.py.
Use the repository root on PYTHONPATH. The review uses only aggregate home observations,
controlled geometry and public MOT17 examples. No home images are embedded.
