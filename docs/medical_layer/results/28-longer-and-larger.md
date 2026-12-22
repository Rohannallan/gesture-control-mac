# 28 · Longer training and larger pictures · 18 December 2026

**Phase 2.1. Phase 0 is still open, so this closes neither phase.** The same 4,543,062-parameter network, 60 passes instead of 12, trained
on a rented RTX PRO 4500. Four runs, $1.49 for the whole session. The machine was terminated after every copy was verified.

Each model is scored at the picture size it was trained at. A person is found when a box overlaps theirs by at least half, at a score of 0.30.

| Check | 12 passes, 320 px, 15% | 60, 320 px, 15% | 60, 512 px, 15% | same, other seed | 60, 512 px, 0% |
|---|---:|---:|---:|---:|---:|
| 30 staged falls, last frame, draft boxes | 13 | 7 | **17** | 15 | 11 |
| Boxes on those frames that are not the fallen person | 38 | 40 | 17 | 22 | **13** |
| COCO AP50 | 0.265 | 0.449 | 0.543 | 0.545 | **0.547** |
| COCO, everyone | 32.0% | 48.5% | 56.2% | 56.8% | **57.4%** |
| COCO, small people | 4.7% | 11.8% | 23.5% | 24.7% | **25.0%** |
| False boxes per 100 COCO photos | 101 | 94 | **83** | 89 | 94 |
| Person pixels overlapping the outlines | 49.9% | 68.1% | 69.3% | **69.4%** | 67.6% |
| Gym and court frames, draft labels, of 32 | 11 | 15 | 18 | 18 | **19** |
| False boxes in those frames | 11 | 7 | 8 | 4 | **3** |
| Lying people in those frames, of 3 | 0 | 0 | 1 | 2 | 2 |

## Reading

- Training longer and then enlarging the picture each raised COCO AP50. This is the clearest result.
- At 512 px, rendered people found 17 and 15 of 30 fallen people against 11 without, at almost no cost on COCO. Two seeds with, one without, and all
  30 falls are in one room, so this is encouraging and not proven.
- The 30-fall count is unstable: at 320 px it fell from 13 to 7 with longer training while COCO improved. No decision may rest on it alone.
- The gym man is now found standing by all three 512 px networks, and by none while crouching, falling or lying. The lying people found are on the court.
- Office chairs are boxed less. The backpack is now the usual false person in that room.

**Decision:** 512 px, 60 passes and 15% rendered people is the recipe to beat. No network is near the Phase 2 pass marks.

Next: darker, textured and partly hidden rendered people with matched light and contact shadows; more real lying footage; a size comparison.
Weights and scores: `runs/medical_layer/phase2/pod-01/` (not committed).
