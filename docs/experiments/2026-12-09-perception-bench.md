# P1 perception bench, first pass: MediaPipe multi-pose vs RTMO (9 December 2026)

Real-world plan P1 (`docs/realworld/PLAN.md`). Script: `experiments/perception_bench.py`, in a
separate environment (`bench-env/`, git-ignored); the app's `.venv` is unchanged.

## What was run

Eight public COCO val2017 photos with 0 to about 13 people (ids 139, 872, 1000, 2153, 5529, 6471,
7386, 8211), on this Mac (Apple Silicon). Each model ran each image 10 times after a warm-up.
A person counts when at least 5 keypoints score above 0.3 (RTMO), or when MediaPipe returns a pose
(asked for up to 10).

| Image | People by eye | MediaPipe full | MediaPipe heavy | RTMO-s | RTMO-m | RTMO-l |
|---|---|---|---|---|---|---|
| 1000, tennis group | about 13 | 2 | 3 | 10 | 10 | 9 |
| 6471, baseball and dugout | about 9 | 2 | 2 | 8 | 9 | 9 |
| 2153 | (not checked by eye) | 1 | 1 | 4 | 4 | 4 |
| 8211 | (not checked by eye) | 1 | 1 | 2 | 2 | 2 |
| the other four | 0 or 1 | 0–1 | 0–1 | 0–1 | 0–1 | 0–1 |

Time per image (mean ms):

| | MediaPipe full | MediaPipe heavy | RTMO-s | RTMO-m | RTMO-l |
|---|---|---|---|---|---|
| CPU | 21.7 | 30.7 | 53.3 | 126.9 | 230.5 |
| CoreML (`mps`) | 21.2 | – | 45.6 | 81.2 | – |

## What it shows

- MediaPipe finds 2–3 people in a group of 9–13. It cannot be the product's perception. It stays
  for gesture control and the desk, where it was tuned.
- RTMO finds most of a group. Its time does not change with the number of people (45.6 ms for one
  person or ten), as the paper says.
- RTMO-s with CoreML is about 22 frames a second on this Mac; RTMO-m about 12. At the 5–15 frames a
  second per camera the research says is enough, RTMO-s can serve about 2–4 cameras from this Mac.

## What it does not show yet

- Not our footage: no corner or ceiling camera, no people lying on the floor, no dim light, no
  saris. Those decide the choice and need recordings (with video, consent given).
- Keypoint quality is not measured, only whether a person is found.
- People counted by eye on two images only; COCO's own labels were not used.
- YOLO-pose is not tried (AGPL; only with a licence).

## Next

Record bench footage with consent: 3 to 6 people, desk height and a high corner, standing, sitting,
lying on the floor, crossing each other; then run this bench on it and choose the model by numbers.

## Second pass: our own take (9 December 2026, later)

`datasets/2026-12-09-living-down-01`: three people walk around a living room, then two sit on the
sofa. Mac camera at the desk (tilted up: half the picture is ceiling), Kreo at chest height near
the people. People counted by eye every 2 s, 33 frames per camera, 106 person-appearances.
Script: `experiments/take_people_count.py`.

| Model | Mac | Kreo | Total found | Time per frame |
|---|---|---|---|---|
| RTMO-s (CoreML) | 77% | 79% | 78% | 54–67 ms |
| RTMO-m (CoreML) | 89% | 70% | 79% | ~95 ms |
| RTMO-l (CoreML) | 87% | 64% | 75% | ~140 ms |
| Two-step, light (YOLOX-tiny finder + RTMPose-s, CPU) | 98% | 94% | 96% | 55–60 ms (finder ~30, bodies ~28) |
| Two-step, medium (YOLOX-m + RTMPose-m, CPU) | 100% | 94% | 97% | ~230–290 ms |

The two-step models' "extra" people were checked by eye: every one was a real person the hand
count had missed (in the doorway, cut by the frame's edge, sitting behind someone). So they found
close to everyone and invented no one. The count by eye is a lower bound, not exact.

What it shows:
- RTMO misses people who are close, cut by the frame's edge, bending, or in the dark; a bigger RTMO
  does not fix it (better on the Mac camera, worse on the Kreo).
- The light two-step model finds nearly everyone at the same speed as RTMO-s. Its body step grows
  with the number of people (about 9 ms each here), so a crowded camera costs more; the finder
  can run less often with a tracker between (P2).
- The two-step finder does not run on CoreML in this setup (onnxruntime error); CPU only for now.

**Choice for now: the light two-step model** (rtmlib `Body(mode="lightweight")`, Apache-2.0), to be
confirmed on takes with someone on the floor, a high corner camera and dim light. Nobody went down
in this take, so lying people are not yet tested.
