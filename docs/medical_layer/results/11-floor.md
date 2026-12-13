# 11 · Shared floor coverage and changing light · 13 December 2026

**Phase 0, Level 1 offline review.** The 9 December paired recording has valid timing but
no surveyed floor coordinates. Both local annotation files are empty. The following floor
measurements apply only to a simulated layout. No home video appears in the review.

[24-second review](../../../runs/medical_layer/phase0/floor/review.mp4) ·
[Sample plan](../../../runs/medical_layer/phase0/floor/plan.json) ·
[Setup and limitations](../ENVIRONMENT_LEVEL_1.md#shared-floor-coverage-in-the-offline-lab)

## What remains covered when one view changes?

Used two different perspective projections over a 6 × 4 m plane. Each view had four fit
points and three independent check points. Sampled 96 centres at half-metre spacing.
Deliberately wrong, clustered, repeated and mismatched landmarks were rejected.

| Controlled moment | Two stable views | One | Recheck | Surveyed blind | Unknown |
|---|---:|---:|---:|---:|---:|
| Both cameras ready | 14 | 70 | 0 | 12 | 0 |
| Patch covered in A | 13 | 70 | 1 | 12 | 0 |
| After three visual matches | 14 | 70 | 0 | 12 | 0 |
| B stale | 0 | 49 | 0 | 0 | 47 |
| B back at a different angle | 0 | 49 | 0 | 0 | 47 |

A second view retained one of two affected points. An expired view could no longer
establish a blind spot anywhere. The original incident snapshot stayed unchanged.
A four-camera unit test also retained individual source tiles. For 1,000 two-camera
snapshot queries, median and p95 were about 0.04 ms each, excluding setup and video.
This tests geometry and appearance stability. Visibility through a crowd remains unverified.

![Expired geometry](../../../runs/medical_layer/phase0/floor/moved.jpg)

## Which visual changes were missed?

Applied seven changes to four tiles on four frames each from seven public MOT17 sequences.
Repeated on four different frames per sequence. These are controlled patches at 320 × 180.
The extra frames share locations with development. No held-out location claim is made.

| Test | First 784 | Additional 784 |
|---|---:|---:|
| Requested review | 761 | 753 |
| Missed horizontal flips | 8 | 12 |
| Missed simulated reflections | 15 | 19 |
| Uniform offsets recognised out of 224 | 187 | 184 |
| Other changes labelled uniform out of 560 | 0 | 0 |

All 448 controlled brightness changes still requested review. The cue describes the
pixel pattern only. The initial method missed 30 changes on the first set. A lower colour
threshold recovered 11 but increased JPEG flags from 17 to 38. Requiring both area and a
coherent luminance patch recovered seven. JPEG, random noise and subpixel jitter flags
stayed at 17, 0 and 4 respectively across 1,344 tiles per condition.

![Unflagged blend](../../../runs/medical_layer/phase0/floor/miss.jpg)

## Real paired replay

After a three-second check, repeated the full 66.76 s take. The MacBook retained 930 of
992 maps and Kreo 764 of 1,001. Region requests rose from 37,286 to 39,765 (+6.6%).
The additional requests have no ground truth. Neither camera produced a uniform offset
flag. Median / p95 map compute in ms was 1.66 / 2.18 and 1.66 / 2.34 respectively,
excluding decode. Local CPU only. The reference device and live feed remain untested.

## Repeat a controlled snapshot from the repository root

```sh
D=runs/medical_layer/phase0/floor
.venv/bin/python -B -m medical_layer.dataset.floor "$D/controlled.json" "$D/plan.json" 800000000
```

The local floor_trial.py builds the example. The scripts light.py, validate.py, noise.py
and review.py retain the tests and diagnostic. The [paired measures](../../../runs/medical_layer/phase0/floor/measures.json)
use the replay in extent.json. The next real test needs surveyed floor landmarks plus
known occlusions. Do not carry setup marks from the simulation into a real site.
