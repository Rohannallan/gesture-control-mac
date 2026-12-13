# 13 · Guided calibration and floor boundaries · 13 December 2026

**Phase 0, Level 1 offline prototype.** A small measured patch and an installed floor
survey serve separate purposes. No physical camera or printer was used. No new footage
was recorded. Home images stay out of the review.

[24-second review](../../../runs/medical_layer/phase0/guided/review.mp4) ·
[Printable A4 target](../../../runs/medical_layer/phase0/guided/floor-a4.svg) ·
[Setup procedure](../ENVIRONMENT_LEVEL_1.md#guided-fallback-and-floor-distances)

## What did the target establish?

Rendered the generated SVG at 840 × 1,188 pixels and tested two initial perspectives
before 42 projective placements over public MOT17 backgrounds. Each had four valid
variants and five negative controls. Four mark centres determined the projection.
Three others checked it. An unused 100 mm segment with known endpoints tested distance.

| Test | Measurements produced |
|---|---:|
| Clean, JPEG-compressed, uneven brightness | 126 of 126 |
| Blur | 40 of 42 |
| Absent, mirrored, undersized, missing mark, displaced mark | 0 of 210 |

Of the 166 synthetic measurements, median absolute error was 0.074 mm, p95 0.282 mm
and maximum 0.460 mm. These errors describe a digital rendering with known scale,
flatness and endpoints. Real paper distortion, angle and camera optics are untested.
Detection and draft checking took 1.75 ms median and 2.21 ms p95 locally across 378
examples, excluding file input. Reference hardware remains open.

Two encoded simulated camera feeds then went through the recorded-time setup workflow.
They measured [100.32 and 99.98 mm](../../../runs/medical_layer/phase0/guided/distances.json).
On the separate, previously surveyed synthetic plane, camera A and B endpoints
recovered a known 4.60 m separation at 7 s. The result must be unavailable after B moves.

![Two simulated angles](../../../runs/medical_layer/phase0/guided/paired.jpg)

## Where the outline failed

The first method included 16,332 marked person pixels. Reducing colour and edge tolerance,
shrinking boundaries and removing isolated side strips reduced that count to eight.
The cost was lower recovery of marked floor. The two gym frames are partial development
drafts. Unmarked pixels cannot establish precision.

| Sample | Marked floor recovered | Marked person pixels included | Marked equipment pixels included |
|---|---:|---:|---:|
| Gym, 2.50 s | 6,246 / 42,111 | 8 | 0 |
| Gym, 8.40 s | 26,910 / 68,876 | 0 | 0 |
| MOT17-02 pavement patch | 24,235 / 26,617 | Unscored | Unscored |
| MOT17-10 pavement patch | 12,639 / 16,419 | Unscored | Unscored |

Across 280 sampled MOT17 frames in seven sequences, 234 gave a proposal. None included
any of the 5,700 annotated pedestrian box centres. This proxy cannot rule out overlap
with limbs or people on the ground. Median and p95 proposal times were 2.06 and 2.37 ms.
The samples share sequences with development. No independent-site claim is supported.

![Missed mark and incomplete gym floor](../../../runs/medical_layer/phase0/guided/limits.jpg)

At 25.4 s on the home replay, the MacBook proposed 100,240 pixels and Kreo proposed
none after excluding changing regions. Neither yielded reliable floor landmarks.
No target was present. Home distances, overlap and blind spots remain unverified.

## Repeat from the repository root

```sh
D=runs/medical_layer/phase0
.venv/bin/python -B -m medical_layer.dataset.guided "$D/guided/two-views" "$D/guided/pair.json" left
.venv/bin/python -B -m medical_layer.dataset.floor "$D/setup/replay.json" "$D/setup/install.json" 7000000000 --point A 162.5 93.26923 --point B 168.96552 269.82759
```

Local scripts in the guided directory retain the trials and video rendering. The
[raw trials](../../../runs/medical_layer/phase0/guided/run42.json) and
[outline counts](../../../runs/medical_layer/phase0/guided/surface.json) are local.
Physical testing should include a measured distance independent of the sheet.
