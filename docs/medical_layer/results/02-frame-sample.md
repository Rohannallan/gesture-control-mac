# Phase 0 · First person and posture labels · 12 December 2026

[Eight frames together](../../../runs/medical_layer/phase0/frames/contact.png) ·
[16-second review](../../../runs/medical_layer/phase0/frames/frames.mp4) ·
[Draft labels](../../../datasets/medical_layer/benchmark/people.json)

The green box follows the person going down within each shot. Blue boxes belong to other people.
Amber dots mark selected body points. Each still is displayed for two seconds. Read the source
time in the header to see when it happened.

| Development shot | Source seconds | Boxes | Partial | Posture supplied | Body points marked |
|---|---|---:|---:|---:|---:|
| Gym | 2.50, 6.60, 7.00, 8.40 | 8 | 8 | 4 | 8 |
| Court | 0.55, 1.00, 1.60, 2.40 | 24 | 16 | 14 | 32 |
| Total | 8 frames | 32 | 24 | 18 | 40 |

Each box counts one person in one frame. All labels are visual drafts. No model ran.
The sample deliberately includes the lead-up, descent and aftermath. It does not estimate
performance or represent the full benchmark. Held-out footage was excluded from sampling.

## Hard cases

![Gym at 8.40 seconds](../../../runs/medical_layer/phase0/frames/marked3.png)

The weight rack hides part of the person on the floor. The posture is visible but the
individual joints are difficult to locate. All 17 body points for this person are unset.

![Court at 0.55 seconds](../../../runs/medical_layer/phase0/frames/marked4.png)

Two runners overlap at the upper left and others are cropped. Their boxes are approximate.
The play symbol comes from the source recording. Review the person boundaries before scoring.

## Checks and limits

Within a ten-minute time box, verified source hashes, selected decoded frames by recorded
presentation timestamp and checked the overlays visually. The render check matched all eight
frames to the extraction manifest, with increasing times per shot, unique person IDs per frame,
in-bounds boxes and all marked points inside their boxes. The event and review suite passed
14 tests and the package boundary test passed. No GPU run or reference device measurement.

The local people-v1 draft uses an 800 × 456 canvas, pixel edges with right and bottom excluded,
shot-local IDs and anatomical left and right. Each frame retains its source dimensions, hash,
decoded index, time base and presentation timestamp. Partial means cropped or obscured.
Null means unlabelled, including 14 postures and 504 of 544 possible points. It is never a negative
example. Ignore rectangles flag fragments at the edge. This separate sample is outside the event
editor. Review the box boundaries, posture and point visibility before expanding to more places.
