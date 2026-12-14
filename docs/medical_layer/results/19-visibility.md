# 19 · Recovering visible ground and checking changes · 14 December 2026

**Keep the new method optional.** More candidate floor appeared on both home views.
It passed the controlled withdrawal tests. Almost all the improvement on labelled
development footage came from one rainy street. The two held-out endpoints gained
only 12 marked pixels. There is insufficient evidence to change the default.

[12-point local review](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/points.html) ·
[Paired video](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/review.mp4) ·
[Counts and timing](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/report.json) ·
[Per-cell evidence](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/evidence.npz)

## What the footage shows

The upper pictures show the original views at receipt times. Below each, blue marks
the previous ground draft and mint marks additions. The separate history picture
uses purple for sustained differences and gold for a return to the reference appearance.
Each graph scales to its own camera's peak. All percentages refer to the whole image.

| Home development take | Higher Kreo | Lower MacBook |
|---|---:|---:|
| Scheduled source pictures | 765 | 766 |
| Pictures with any ground before | 175 | 12 |
| Pictures with any ground in trial | 273 | 372 |
| Mean area before | 0.048% | 0.0011% |
| Mean area in trial | 0.210% | 0.404% |
| Peak area in trial | 4.98% | 2.91% |
| Ticks with any sustained difference | 181 | 233 |
| Ticks with any newly confirmed return | 120 | 181 |

The trial preserved every previously proposed ground cell and added cells only where
the original scan recorded a quiet match. Actual ground area remains unlabelled.
A single matching cell can make a tick count. A shirt, seat or other stationary
surface could satisfy the appearance checks.

- [11.7 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-117.jpg) shows the largest Kreo proposal.
- [32.0 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-320.jpg) and [32.2 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-322.jpg) show large sustained differences at distinct times. These observations have no established common cause.
- [64.6 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-646.jpg) still has no ground draft on either camera. The Kreo view fails its reference check.
- [70.0 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-700.jpg) shows a visual return over 2.43% of the MacBook image.
- [73.4 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-734.jpg) shows the largest MacBook proposal.

![Both views with ground withheld](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/tick-646.jpg)

## Why coverage changed

A single median colour across the bottom of the picture can shift when one part
of the room changes. A second proposal now samples three central strips separately,
using the default colour limits with the smaller temporal patch size. Each method
has to support a cell independently on three consecutive observations before
the masks can be combined. Exclusions, camera checks and change rejection remain.
On the home replay the stricter full-resolution veto from [result 18](18-room-scan.md)
also remains. A patch supported by alternating methods fails.

**Time evidence.** A sustained difference needs an already settled image change
on every sample for at least one further second of source time. A return requires
three consecutive quiet matches, a directly observed recent or settled change,
then three fresh matches. Unknown cells cannot start changes. Returns describe
endpoints and can span locally unclear pixels. A missing review tick, changed
camera epoch, unavailable alignment or failed view check clears the history.
These are cell observations. They cannot identify a chair, classify an obstruction
as a person, or establish that an object was permanently moved.

## Measured against existing drafts

Identical source timestamps and sparse polygons as [result 15](15-temporal.md).
The table compares the two temporal proposals before the additional home-only
reference checks. Scores count marked floor recovered, including zero on withheld
frames. The previous counts were reproduced. Settings were frozen on development
footage before scoring the held-out frames.

| Split and place | Endpoints | Before | Trial | Marked floor |
|---|---:|---:|---:|---:|
| Development gym | 4 | 46,589 | 46,754 | 176,569 |
| Development street | 5 | 29,819 | 43,633 | 106,900 |
| Development public space | 1 | 25,294 | 26,479 | 43,768 |
| Held-out street | 1 | 0 | 0 | 54,217 |
| Held-out public space | 1 | 52,709 | 52,721 | 65,701 |

[Development data](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/development.json) ·
[Held-out data](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/held_out.json)

Across development frames, recovery rose from 31.08% to 35.71%. Adding the
original single-frame profile alone gained 40 pixels. Using a smaller footprint
without the local strips gained 1,368. The final gain was 15,164, of which 13,796
came from fixed CCTV in rain. Held-out recovery rose from 43.95% to 43.96%.
The Seoul frame remained ineligible while alignment settled. Zero marked
non-floor pixels were claimed among 154,897 marked negatives. Unmarked pixels
included in the proposals rose from 44,266 to 54,766 on development and from
30,583 to 31,287 on held-out frames. True precision and performance on unseen
people remain unknown. The sparse marks are drafts.

![Development recovery and held-out rain failure](../../../runs/medical_layer/phase0/room-20261214-170417-524865/visibility/rain.jpg)

## Controlled withdrawal and geometry

Six existing still-frame controls passed again. On the new method, an additional
six trials perturbed 24 × 24 patches intersecting 384 newly admitted Kreo cells and
576 newly admitted MacBook cells at setup. Zero covered cells remained ground
through 13 changed observations at each of 7, 14 and 45 levels. First partial
returns on both views took 0.2, 0.4 and 1.1 s respectively.

On changing video, the same three perturbations covered ten samples at 4.4–5.3 s
and ten at 11.4–12.3 s per camera. The undisturbed patches included 1,561 Kreo
and 4,202 MacBook added cell observations. Across 12 injections, zero covered
cells remained ground. These controls hold the previous sparse view and motion
inputs fixed to isolate withdrawal. They cannot establish the real obstruction
miss rate or end-to-end latency.

A second geometry check allows landmarks at different depths. Fit a fundamental
matrix to repeated early matches. Require distances within four pixels of the
corresponding line in both images, eight supports and 3% hull coverage in both.
22 of 31 fit, but MacBook coverage was only 1.53%. Of 32 later points, 19 fit.
Only **4 of 13 new locations** fit. A line cannot supply a unique point or
metric scale. Keep the cameras independent. No floor calibration was created.

## Review and repeat locally

For a quick check, open the 12-point page before watching the overlay. Label
the frontmost surface at the centre of each ring. Hold the picture to hide the
marker. Select Unclear for ambiguity, then Save answers. The file contains
references and answers only. There is no automatic upload. Each camera contributes
two previous, two additional and two nearby unselected points. Selection favours
large, separate patches. These are diagnostic examples with no training or
benchmark credit. No answers were assumed.

The five-second check preceded the full comparison. The replay took 4.90 s for
both cameras on the development Mac. Per-view p95 for the additional processing
loop was 6.79 and 6.57 ms, excluding decoding, initial scan, geometry and rendering.
The original scan supplies timing, recent-change inputs and costly feature checks.
This is an offline experiment within a 15-minute time box. No reference hardware
or live speed gate was attempted. All 1,531 evidence maps matched a repeat run.
All 766 H.264 frames decoded. All 12 point images and their references were checked.
173 medical layer tests and the boundary test passed. A synthetic browser check
covered navigation, correcting a choice and exporting answers without images.

Use fresh output names. The benchmark helper scripts are local beside the results.
They extract the existing source samples with FFmpeg and use the repository code.

```sh
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
A=$P/visibility
B=$P/recheck-19
PY=.venv/bin/python
umask 077
"$PY" -B -m medical_layer.dataset.surface_study "$D" "$M" "$P/analysis" "$P/short-19" --seconds 5
"$PY" -B -m medical_layer.dataset.surface_study "$D" "$M" "$P/analysis" "$B"
"$PY" -B -m medical_layer.dataset.surface_review "$D" "$M" "$P/analysis" "$B" --stills 117 320 322 646 700 734
"$PY" -B -m medical_layer.dataset.point_review build "$D" "$M" "$P/analysis" "$B"
cp "$A"/{samples,score,board}.py "$B/"
for split in development held_out
do
  PYTHONPATH=. "$PY" -B "$B/samples.py" "$split"
  PYTHONPATH=. "$PY" -B "$B/score.py" "$split"
done
PYTHONPATH=. "$PY" -B "$B/board.py"
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```

After review, use the key beside the page that generated the answers. Counts stay
separate by view and selection group. Unclear and unanswered points stay separate.

```sh
"$PY" -B -m medical_layer.dataset.point_review score "$A/point-key.json" "$HOME/Downloads/ground-review-$T.json"
```
