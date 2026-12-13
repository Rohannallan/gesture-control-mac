# Phase 0 · Level 1 environment categories · 12 December 2026

[21-second review](../../../runs/medical_layer/phase0/level1/gym.mp4) ·
[Local draft labels](../../../runs/medical_layer/phase0/level1/categories.json) ·
[Raw measurements](../../../runs/medical_layer/phase0/level1/results.json)

The first gym check uses two hand-labelled development frames. Teal marks visible floor,
blue marks gym equipment, amber excludes visible people from the surroundings. Unmarked
areas stay unknown. The category list is provisional. No segmenter, tracking or 3D model ran.

![Draft visible regions beside the rack](../../../runs/medical_layer/phase0/level1/view4.png)

## Coverage and failure

| Time | Floor pixels | Equipment pixels | Person pixels | Marked fraction of frame |
|---|---:|---:|---:|---:|
| 2.50 s | 42,111 | 12,079 | 22,166 | 20.9% |
| 8.40 s | 68,876 | 15,316 | 17,689 | 27.9% |

The two masks contain 34 polygons. They intentionally cover selected regions only. Compare an
identical map as a control, then deliberately apply the earlier map to the later view without
alignment. Of 101,881 marked pixels in the later frame, the old map has no label for 65,122,
disagrees on 23,860 and agrees on 12,899. In particular, it calls 5,152 person pixels floor.
Framing and subjects both changed. This test cannot separate their effects or measure model accuracy.

![Wrong category on shared labelled pixels in red](../../../runs/medical_layer/phase0/level1/view6.png)

The scorer computes intersection over union per class on reference-labelled pixels. A missing
prediction counts as a miss. A missing reference provides no evidence. A class with no union has
no score. Maps use the same ordered category list and canvas. Never treat a historical floor mask
as proof that the current region is clear. Check alignment and changing objects before reuse.

## Local cost

Within a ten-minute time box, on this arm64 Mac with OpenCV 5.0.0, 800 × 456, second frame,
25 warmups and 500 timed calls per operation. The raw category map uses 364,800 bytes.
The operation selecting one class allocates a second mask of the same size.

| Operation | Median | 95th percentile |
|---|---:|---:|
| Draw the existing polygons into a map | 0.294 ms | 0.321 ms |
| Select floor pixels from a prepared map | 0.015 ms | 0.020 ms |

Timings exclude camera input, recognition, alignment, rendering and video encoding.
Live speed and quality remain unmeasured. No reference hardware, held-out footage or owner
recordings were used. The review holds each still for three seconds.

Next review the proposed categories and the treatment of uncertain boundaries with the owner.
Expand to more varied places and continuous movement before setting quality or speed targets.
