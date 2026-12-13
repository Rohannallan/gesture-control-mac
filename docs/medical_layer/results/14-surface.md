# 14 · Ground coverage across places · 13 December 2026

**Phase 0, Level 1 offline evaluation. Keep the default.** A tighter colour check
and a wider brightness range helped the original gym. The trial lost all marked
ground on a rainy street. Neither setting found a patch in a second crowded gym.
No automatic floor confirmation, calibration, incident decision or UI changed.

[24-second comparison](../../../runs/medical_layer/phase0/surface/review.mp4) ·
[Frame counts](../../../runs/medical_layer/phase0/surface/frozen.json) ·
[Ten new drafts and their regions](../../../runs/medical_layer/phase0/surface/categories.json)

## What changed in the test

The four original development examples were checked first. The trial starts sampling at
70% of image height, instead of 78%, and permits 32 units of brightness difference
instead of 24 in the reduced Lab image. Colour tolerance fell from 15 to 4 per channel
and local contrast from 18 to 15. Raising brightness tolerance alone to 36 included
8,398 marked person pixels across the two original frames. That variant was discarded.

Settings were frozen before scoring the ten new samples. One still per existing
normal window was decoded at the first presentation timestamp at or after the
midpoint, scaled proportionally and padded to 640 × 360. Sparse draft polygons were
drawn on the source stills before comparing outputs. The scorer verifies source
and still hashes, window membership, camera, time, order, split and canvas.
A source hash ties a file to a recording. A reviewer must still check the crop and labels.

**Recovery** is the fraction of marked ground pixels the method outlined. Here the
floor code groups pavement, road and indoor ground for this one appearance test.
Missing outlines score zero when ground is marked. Unmarked areas contribute no
credit. Precision over the whole frame and physical scale remain unknown.

| Development sample | Marked ground pixels | Default | Trial |
|---|---:|---:|---:|
| Original gym, 2.50 s | 42,111 | 14.8% | 43.9% |
| Original gym, 8.40 s | 68,876 | 39.1% | 49.8% |
| MOT17-02 pavement | 26,617 | 91.1% | 79.5% |
| MOT17-10 pavement | 16,419 | 77.0% | 77.4% |
| Gym, overhead | 16,026 | 0% | 0% |
| Gym, walkthrough | 49,556 | 87.6% | 87.6% |
| Street, Amsterdam | 18,806 | 0% | 0% |
| Street, Italy | 4,795 | 0% | 0% |
| Street, New York | 10,326 | 0% | 0% |
| Street, fixed camera in rain | 37,243 | 0% | 0% |
| Street, London | 35,730 | 82.2% | 90.2% |
| Public space, waterfront | 43,768 | 42.9% | 33.0% |

| Held-out sample | Marked ground pixels | Default | Trial |
|---|---:|---:|---:|
| Street, Seoul in rain | 54,217 | 14.9% | 0% |
| Public space, overhead plaza | 65,701 | 88.1% | 88.2% |

The original gym went from 33,156 to 52,821 of 110,987 marked ground pixels.
Person overlaps fell from eight pixels to zero, with zero marked equipment overlap.
On the ten new frames, 423,815 pixels were marked, including 60,404 person pixels.
Neither setting intersected marked people, equipment or vehicles there.
The trial returned nothing in six of ten frames. These two held-out recordings
are too few to establish reliability across sites or people. Keep them out of tuning.

![Both methods miss this gym](../../../runs/medical_layer/phase0/surface/page3.jpg)

![Lost patch in the rain](../../../runs/medical_layer/phase0/surface/page6.jpg)

## Street checks and timing

Across 280 development frames from seven MOT17 sequences the default returned 234
outlines and the trial 227. Both avoided all 5,700 annotated pedestrian box centres
and intersected three of 5,736 points at 80% of box height. Box probes can land
outside a person's silhouette. The lower probe flags potential overlap the centre test misses.
[Raw timings and counts](../../../runs/medical_layer/phase0/surface/proxy.json) include
frame and sequence. Local median / p95 proposal time was 2.40 / 2.74 ms for default
and 2.36 / 2.69 ms for trial, excluding file input. No reference hardware or
simultaneous-camera pass is claimed. Work took about seven minutes within a
ten-minute offline trial budget.

## More footage for review

The [queue](../../../runs/medical_layer/phase0/surface/queue.json) contains 92
five-second candidates from nine local recordings, separated by at least 500 ms
from labels and one another on each recording. The remaining plaza recording
had no large enough gap. Development has 82 candidates (410 s), held-out has ten
(50 s). Each is identified by recording hash and source time. The split follows
the recording. Any recording with a labelled event is excluded.

A one-file packet check preceded the full scan. [Timestamp coverage](../../../runs/medical_layer/phase0/surface/coverage.json)
shows at least 143 video packets per candidate and a maximum spacing of 66.7 ms
including window edges. This does not verify decoding throughout, scene continuity,
camera identity or absence of incidents. The queue cannot be scored as labels.
No canonical window changed. Existing normal windows still total 87.2 seconds
including drafts. The 20-hour target remains open. These new sparse annotations
also do not count as complete people, posture or joint labels.

## Repeat locally

From the repository root, use a fresh output name for each queue. The scorer reports
each frame plus counts by split and place. Draft references remain explicit.

```sh
D=runs/medical_layer/phase0/surface
W=datasets/medical_layer/benchmark/labels.json
.venv/bin/python -B -m medical_layer.dataset.score_surface "$W" "$D/categories.json"
.venv/bin/python -B -m medical_layer.dataset.candidates "$W" "$D/recheck.json" --length-ms 5000 --gap-ms 500
```

Local scripts preserve the still extraction, draft polygons, timing probes and review
rendering. No downloads or live camera use. The next development test should compare
visible patches across several frames from a fixed view, excluding movement and
expiring evidence on view changes. Keep unobserved ground unknown.
