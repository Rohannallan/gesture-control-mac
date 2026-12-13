# Phase 0 · When a view is blocked · 13 December 2026

[12-second replay](../../../runs/medical_layer/phase0/visibility/visibility.mp4) ·
[Draft observations](../../../runs/medical_layer/phase0/visibility/labels.json) ·
[Level 1 design](../ENVIRONMENT_LEVEL_1.md#environmental-conditions)

A pedestrian and a bag cross the camera's view of a traffic cone. The highlighted region
covers a small part of the cone. Other parts remain visible. Whether the walkway was physically
blocked is unverified throughout. No automatic detector ran.

| Original frames | Manual review of the highlighted region | Frames |
|---|---|---:|
| 421–435 | Visible | 15 |
| 436–437 | Uncertain boundary | 2 |
| 438–445 | Hidden | 8 |
| 446–449 | Uncertain boundary | 4 |
| 450–456 | Visible again | 7 |

The earlier label would be unsupported for 14 consecutive frames if blindly reused.
Visibility of this patch is uncertain or lost for 0.47 seconds from frame 436 to 450.
These are visual draft boundaries. They do not establish whether the cone moved.

![View blocked by a pedestrian](../../../runs/medical_layer/phase0/visibility/441.jpg)
![Partial view as the bag passes](../../../runs/medical_layer/phase0/visibility/448.jpg)

## Check

MOTChallenge MOT17-04 training images, [local research terms](../DATA.md), 1920 × 1080 at
30 frames per second. A 12 × 22 pixel sample uses the half-open rectangle from (1376, 620)
to (1388, 642). Reviewed all 36 source frames within a ten-minute time box. The 1.2 seconds
of footage play at one tenth speed with a crop and magnification. Each source image has a
SHA-256 digest and source timestamp. This is a separate development example. No held-out
footage, reference hardware, owner videos or incident labels were used.

For a diagnostic, take the median across the patch of red minus the larger of green and blue.
The visible frames range from 68.5 to 75, hidden frames from −21.5 to −5 and uncertain frames
from −21 to 64. The latter two overlap. A colour cutoff would not reliably distinguish the
boundary states. No colour threshold was adopted. This example measures no detector accuracy.

The next useful comparison is an object actually moving behind an obstruction, alongside an
unchanged scene. Review both first-visible frames before drawing conclusions about a change.
