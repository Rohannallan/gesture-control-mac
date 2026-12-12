# Phase 0 · Checking person detection scores · 12 December 2026

[Watch the 16-second control](../../../runs/medical_layer/phase0/controls/check.mp4) ·
[Inspect the scores](../../../runs/medical_layer/phase0/controls/drop-lying-scores.json) ·
[Source annotations](02-frame-sample.md)

Removing every lying box still gives **90.6% overall recall**. Separate lying recall exposes all
three misses, one at the rack and two on the court. Both recordings have the gym place tag.
The eight frames are development drafts. These are scripted checks of the scorer. No detector ran.

| Input constructed from the labels | Found | Lying found | False boxes | Precision |
|---|---:|---:|---:|---:|
| Copy all boxes | 32/32 | 3/3 | 0 | 100% |
| Return no boxes | 0/32 | 0/3 | 0 | Unavailable |
| Omit lying people | 29/32 | 0/3 | 0 | 100% |
| Duplicate one box per frame and add two ignored fragments | 32/32 | 3/3 | 8 | 80% |

![One gym miss at 8.40 seconds](../../../runs/medical_layer/phase0/controls/check3.png)
![Second court miss at 2.40 seconds](../../../runs/medical_layer/phase0/controls/check7.png)

The red boxes show scripted omissions. Counts accumulate over the eight stills. Each box is one
person in one frame. The two court misses concern the same person.

## Measurement rules

- Score every sampled frame once. Require the annotation digest, canvas, clip, camera, time base
  and presentation timestamp. Empty predictions need an explicit empty list. Drafts in either the
  frame or its source window require an explicit review run.
- Boxes use the annotation canvas and exclude their right and bottom edges. Match as many distinct
  label and prediction pairs as possible with intersection divided by union at least 0.50.
  This provisional convention in [config](../../../medical_layer/config.py) was checked on both
  recordings. Prefer closer overlaps locally. The assignment maximises count. Total overlap may vary.
- A prediction that cannot match any person can be ignored if it meets the same overlap rule with
  a marked fragment. A duplicate of a valid detection counts as false. Indices in the report start at zero.
- Report counts by split and place. Standing, lying, partial and far recall use the labelled subsets.
  All 32 distances are unknown. No held-out frames were scored. Missing denominators produce null.
- The sample has only one standing box and 24 partial boxes. The check says nothing about deployment
  speed or readiness. No reference device was used. Body point and tracking scores remain open.

## Repeat locally

Within a ten-minute time box, checked the four controls against the expected counts and verified
the source hashes. The matcher also agreed with brute force on all 66,066 square pair eligibility
graphs from one to four people and the same number of predictions.

Run from the repository root. The saved run directory contains both input snapshots and the script
that generated predictions. For a fresh media check use the live benchmark labels with
`--verify-media` while they match the snapshot.

```sh
R=runs/medical_layer/phase0/controls
.venv/bin/python -m medical_layer.dataset.score_people "$R/labels.json" "$R/people.json" "$R/drop-lying.json" --allow-drafts
```

A boxes-v1 run supplies model_version, labels_sha256 from the frame labels, canvas and frames.
Each frame contains clip, camera, time_base, pts and boxes in left, top, right, bottom order.
The sample's [input file](../../../runs/medical_layer/phase0/controls/drop-lying.json) shows the format.
