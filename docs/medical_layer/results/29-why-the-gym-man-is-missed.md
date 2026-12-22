# 29 · Why the man on the gym floor is missed · 18 December 2026

The three 512 px networks of [result 28](28-longer-and-larger.md), nothing retrained. "Found" is a box overlapping his outline's box by half at
0.30, averaged over the networks and seven shifts of a few pixels. His outline was drawn by hand. One clip, development footage.

| Change to the lying frame | Found |
|---|---:|
| None | 0% |
| Whole picture brighter (three levels), local contrast, blur to undo sharpening (two levels) | 0% |
| Only his clothes lighter, up to +150 | 0% |
| Closer, 1.5 to 3 times | 0% |
| Whole picture turned 60 degrees | 38% |
| Cut out, on a plain background as dark as the floor | 100% |
| Cut out, in 40 other real places | 49% |
| Cut out, on this gym's open floor, as he lies | 5% |
| **Same cutout, spot and size, turned 90 degrees** | **84%** |

Every frame on the floor (139, from 7.6 to 11.5 s): no network finds him in any. Best scores 0.28, 0.26, 0.25.

Real people in COCO val2017, at least 100 px long, all three networks:

| Group | People | Found |
|---|---:|---:|
| Trunk upright, some of the head marked | 2,673 | 91% |
| Trunk upright, no head marked | 254 | 64% |
| Trunk lying or upside down, some of the head marked | 67 | 60% |
| Trunk lying or upside down, no head marked | 9 | 30% |
| Upright box, body dark and close to its surroundings | 217 | 73% |
| Upright box, body stands out | 941 | 86% |

Training photos: 26,493 people of 48 px or more; 367 (1.4%) are twice as wide as tall, and 29 of those are also dark and blend in.

## Reading

- **Main cause: the body's angle.** The networks learned people as mostly upright shapes. The same pixels are found once stood up.
- **Second: the cluttered, dark gym.** It only defeats him when he is lying; on a plain background he is found lying.
- **Likely third: the hidden head.** It matters for other people, but could not be isolated on him.
- Darkness alone is not the cause. It adds to the problem: rendered lying people on the open floor fell from 66% to 26% when darkened to his level.
- Resolution, compression and sharpening are not shown to matter here. Tracking never starts, because there is no detection to follow.
- The crouch (24%) and the fall (5%) are missed too, and neither turning nor brightening fixes those. Their cause is not settled.
- Training already turns 30% of photos, but the room turns with the person. A person lying in an upright room stays rare.
- Rendered lying people are found by the networks trained on them (93% and 97%, open floor) and not by the other (7%), yet he is still missed.
  Rendered people alone do not carry over to him.

Scripts and pictures: `runs/medical_layer/phase2/gym-diagnosis/` (not committed).
