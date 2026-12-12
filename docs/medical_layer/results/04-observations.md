# Phase 0 · Body points and tracking · 12 December 2026

[Watch the 27-second replay](../../../runs/medical_layer/phase0/observations/check.mp4) ·
[See all nine stills](../../../runs/medical_layer/phase0/observations/contact.png)

The scorer caught a swap involving the person on the floor even though **all 32 boxes and all 40
labelled joint positions were correct**. A separate test removed all four labelled ankle outputs
on the floor. Overall point coverage remained 90% while floor coverage fell to zero.

These are scripted checks on two development shots. No model ran. The [eight original frames](02-frame-sample.md)
remain drafts. A separate local snapshot flags the three visually verified on-floor observations.
The gym subject has no reliable joint marks behind the rack. The four floor points come from two
court frames of the same person. No held-out results or reference device measurements are available.

| Scripted change | Boxes found | Joint outputs at labelled points | On-floor points supplied | Key result |
|---|---:|---:|---:|---|
| Copy labels | 32/32 | 40/40 | 4/4 | Zero error on paired points |
| Remove on-floor joints | 32/32 | 36/40 | 0/4 | Floor distance error unavailable |
| Move floor points 6 px right and 8 down | 32/32 | 40/40 | 4/4 | Mean floor error 10 px |
| Exchange two court IDs | 32/32 | 40/40 | 4/4 | 2 changes across 23 pairs, 1 involving the event subject |
| Remove on-floor boxes | 29/32 | 36/40 | 0/4 | 3 untracked person-frames, 20 of 23 pairs comparable |

![Scripted 10 pixel error](../../../runs/medical_layer/phase0/observations/view3.png)
![Scripted identity error](../../../runs/medical_layer/phase0/observations/view5.png)

## What the numbers mean

- The box matcher associates each prediction with at most one person. Each detection keeps its own
  box, track ID and 17 named joints together. Joint coordinates and track IDs can be null.
- A missing box loses all its labelled points. A prediction on an unlabelled joint of a matched
  person is unverified. Only paired joints contribute Euclidean distance in canvas pixels and as a
  fraction of the longer reference box edge. Coverage reports how many labelled points have outputs.
  The report separates standing, lying and explicitly marked floor observations. A single returned
  point does not establish a usable pose. The Phase 3 availability target remains unevaluated.
- Only compare IDs for the same labelled person in adjacent samples within a shot. Count an event
  change when the later sample lies in that person's event window. One two-person exchange counts
  twice. The exact time between samples is unknown. Missing tracks break continuity and are reported
  separately. The scorer cannot yet assess reacquisition across a gap.
- Per-minute rates use consecutive source intervals only, counted once per camera, with at least one
  comparable pair needed. The original eight stills provide no such intervals. For a stable track,
  centre jitter is the change in predicted centre error between consecutive frames after accounting
  for labelled motion. Size changes are outside this measurement.

## Separate stationary check

Court frames 82, 83 and 84 have timestamps 960, 970 and 980 in units of 1/600 s. The first matches
the original still byte for byte. All three show almost identical positions on visual review.
They are a separate test of the maths and add no independent evidence to the main sample.
Moving one person's box right by six pixels for the middle frame produced **6 px peak jitter**
and **1 px mean** across 12 person pairs. The 33 ms sequence is too short to estimate real tracking
quality. Next, sample longer continuous motion, occlusion and reappearance across more places.

![Moving one box in the stationary sequence](../../../runs/medical_layer/phase0/observations/view7.png)

## Repeat locally

Ten-minute time box. Source hashes checked. The review video holds each still for three seconds.
The original box-only inputs still work. For observations-v1 replace each frame's boxes with
detections carrying box, track and points. See [example](../../../runs/medical_layer/phase0/observations/swap.json).
Use the separate burst labels for the jitter run.

```sh
R=runs/medical_layer/phase0/observations
.venv/bin/python -m medical_layer.dataset.score_people "$R/labels.json" "$R/people.json" "$R/swap.json" --allow-drafts
.venv/bin/python -m medical_layer.dataset.score_people "$R/labels.json" "$R/burst.json" "$R/jitter.json" --allow-drafts
```
