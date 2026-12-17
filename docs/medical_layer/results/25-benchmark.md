# 25 · A reproducible scorer check · 17 December 2026

**Phase 0.4, ready for independent review.** This run tested how the lab measures errors.
No people detector or incident model ran. No label changed. The three-clip check and
the hardware gate remain open.

[Blind review](../../../runs/medical_layer/phase0/benchmark-25/frames.html) ·
[15-second scoring demonstration](../../../runs/medical_layer/phase0/benchmark-25/review.mp4) ·
[Local report](../../../runs/medical_layer/phase0/benchmark-25/report.json) ·
[Foundation checks](../FOUNDATION_CHECKS.md)

## What broke

Reversing the order of two overlapping detections on a second sample made the old scorer
report two ID switches and a 7 px nose error for each person. The boxes and points
were unchanged. We reproduced this against commit `8c739d4`.

The scorer now maximises the number of eligible matches and then the total intersection
over union. It preserves original prediction indices. Deterministic ordering resolves ties.
Geometry alone cannot identify people whose boxes coincide. The original overlap
threshold is unchanged. The same fixture now has zero switches and zero joint error.
The solver matched exhaustive optima on 1,458 small assignment problems.

![Switched tracks before and after the correction](../../../runs/medical_layer/phase0/benchmark-25/order.png)

## Measurements

| Check | Local result |
|---|---|
| Inventory and controls | 6.819 s on the development Mac, excluding review rendering and tests |
| Source checks | 13 hashed files, 37,315 distinct packet timestamps within their own streams, 23 windows |
| Frame references | 8 people and 12 category references matched size, frame index, time base and timestamp |
| Event controls | 15 scored cases and 7 expected rejections across 10 development windows. 13 held-out windows excluded from controls |
| Synthetic people controls | Six cases. Copying the labels recovered 32 of 32 boxes and 40 of 40 joints. Empty predictions missed all. One duplicate counted once. Moving the joints by 1 px measured 1 px. Removing joints gave 40 missing and no error estimate |
| Injected ID swap | Both changed IDs detected among 23 comparable sampled pairs. Zero consecutive comparable pairs |
| Blind review | 121 + 412 + 190 frames decoded in source time order. All 723 embedded JPEGs read back. A scripted page check exercised stepping, exclusive end, answer export and import |
| Tests | 249 medical-layer tests and one package boundary test passed |

![Sparse frames cannot measure a continuous rate](../../../runs/medical_layer/phase0/benchmark-25/sparse.png)

The standard rate uses consecutive annotated camera time. The additional rate uses
only consecutive intervals with a comparable ID pair, counting each camera interval
once. A missing track cannot dilute this second rate. Neither rate can be estimated
from these sparse samples. The injected swap is a check of the scorer.

## Review once

Watch the three short development clips without the existing answers. For each,
mark onset and down, choose no event, or choose unsure. Until is exclusive and
defaults to the end of the clip. Save once. The comparison reports signed offsets
in source frames. Uncertainty remains unresolved. Saving does not approve or
overwrite labels. The local review contains images and must stay on this machine.

Preflight checks each stream's packet timestamps and declared frame count. Only
the selected review windows also have their decoded timestamps checked. Each
boundary selects the first source frame at or after the labelled time. The last
included frame precedes the exclusive end. FFmpeg and ffprobe are local tools.

## Reproduce

From the project root, choose a fresh output directory. The optional phase0
argument includes both category sets and the surface queue.

```sh
umask 077
PY=.venv/bin/python
B=datasets/medical_layer/benchmark
F=runs/medical_layer/phase0
D="$F/benchmark-25-recheck"
"$PY" -B -m medical_layer.dataset.benchmark "$B" "$D/report.json" --phase0 "$F"
"$PY" -B -m medical_layer.dataset.benchmark_review build "$B" "$D/report.json" "$D/frames.html"
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```

For the saved review of this specific run, use the matching reference.

```sh
"$PY" -B -m medical_layer.dataset.benchmark_review compare "$F/benchmark-25/report.json" \
  "$HOME/Downloads/frame-review-9f80437696.json"
```

Supply complete exported predictions with `--alerts` (alerts-v1) or `--observations`
(observations-v1). Bind each to its own labels with `labels_sha256`. Observations also
require `windows_sha256` from the inventory. Both streams must name the same model
version when supplied together. Absent results stay null. Use `--allow-drafts` only
for review. Results keep place, split and review state separate. A clip with any
draft frame stays in the draft people group to avoid mixing transitions.

This command scores exported runs. Running an actual system over these clips,
independent confirmation, a training workflow and reference hardware still lie ahead.
Confirmed coverage remains two falls. The minimum gaps are 28 incidents, 98 falls,
20 hours of normal video and about 2,000 person-labelled frames. Falls may also
count as incidents. These counts cannot establish distinct episodes or field performance.
