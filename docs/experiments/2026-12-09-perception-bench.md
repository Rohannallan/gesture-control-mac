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
