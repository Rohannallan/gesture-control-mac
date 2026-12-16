# 22 · Recovering floor edges and checking an empty result · 16 December 2026

**Phase 0 lab experiment, pending owner review.** The revised method found five of six
reviewed Kreo floor points, up from four. It continued to withhold all six MacBook
points marked Other. These deliberately chosen development points guided the design.
Keep the method optional. The lower view has no labelled floor positive and many
additional cells in the upper view have no labels.

[16-second paired comparison](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/review.mp4) ·
[One local MacBook check](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/check/index.html) ·
[Point results](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/report.json) · [Grid masks](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/evidence.npz)

## What changed

Keep a patch only where a full 3 × 3 square fits within the supported ground
proposal from [21](21-support.md). A single surviving pixel cannot start a map.
From the surviving squares, take at most five horizontal or vertical steps
over cells that remained clear for three consecutive observations. Each step
needs a local Lab contrast of at most six levels in every channel, a quiet
match, stable colour, no exclusion, and no full-resolution change veto.
Growth restarts from the raw patch every time. A camera interruption clears
the evidence. A quiet wall or rug can still resemble floor.

The first missed floor point on the 14 December home take was five steps from
a patch. At 11.697 s the new rule recovered it. A control that changed the 4 × 4
original pixels at that location immediately withheld it, with the reduced image
held constant. At 18.096 s the other point lacked three clear observations and
remained withheld. The lower view's last isolated cell disappeared at 28.772 s.

![Kreo floor recovered at 11.7 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/tick-117.jpg)
![Kreo floor still missed at 18.1 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/tick-181.jpg)
![Lower camera fragment at 28.8 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/tick-288.jpg)
![Lower camera without a patch at 73.4 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/tick-734.jpg)

Blue shows retained cells, green shows additions and amber shows withdrawals.
Each window includes two seconds of playback and a two-second pause at the
marked frame. The cameras use their own receipt timestamps.

| Fixed reference replay | Higher Kreo | Lower MacBook |
|---|---:|---:|
| Observations | 765 | 766 |
| Ticks with any draft before | 265 | 1 |
| Ticks with any draft after | 192 | 0 |
| Previous cells summed over time | 87,495 | 1 |
| Cells withdrawn | 10,356 | 1 |
| Cells added | 13,946 | 0 |
| Final cells summed over time | 91,085 | 0 |

Kreo gained area but lost 73 ticks that contained only fragments. The previous
masks were reproduced exactly, including every sustained-change and return
bit. The new masks store retained, withdrawn and added cells separately.
The answers only enter scoring. No label transfers between cameras.

## Sparse endpoint checks

For each [development](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/development.json) and [original held-out](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/held_out.json)
endpoint, run the supported temporal proposals on the same timestamps as result 21.
Test the boundary operation on the endpoint using three recent smooth, stable
masks. This isolates the operation without the home-specific full-resolution
reference checks. Rows count matched draft floor pixels. Unavailable contributes zero.

| Original split and place | Frames | Marked floor | Before | After |
|---|---:|---:|---:|---:|
| Development gym | 4 | 176,569 | 46,754 | 47,034 |
| Development street | 5 | 106,900 | 43,633 | 44,869 |
| Development public space | 1 | 43,768 | 26,479 | 26,594 |
| Held-out street, Seoul rain | 1 | 54,217 | 0 | 0 |
| Held-out public space, plaza | 1 | 65,701 | 52,721 | 54,421 |

The high gym camera lost eight matched pixels. The plaza already influenced
the previous support rule. Neither split establishes performance on new
installations or people. No proposed floor overlapped the 154,897 marked
negatives. Unmarked pixels covered by proposals increased from 54,766 to
55,959 on development and 31,287 to 33,651 on the original held-out split.
Precision outside the marked regions is unknown.

## Automatic setup and the guided fallback

The [four replay passes](../../../runs/medical_layer/phase0/room-20261214-170417-524865/boundary/automatic/report.json) covered 6,128 scheduled
camera updates with the existing nine interruptions per affected view.
All 260 affected updates, including repeats, withheld evidence. The unaffected
camera matched its clean run across all 1,532 comparisons. Source timing, setup,
alignment, reset history and raw counts matched result 21.

| Clean automatic setup | Kreo | MacBook |
|---|---:|---:|
| Observed ticks with a patch | 179 | 0 |
| Observed ticks with fragments only | 4 | 1 |
| Observed ticks with no patch | 66 | 517 |
| Median update on development Mac | 4.73 ms | 5.45 ms |
| p95 update | 6.99 ms | 6.75 ms |

The clean 76.54 s replay took 4.37 s with both streams. No update exceeded
100 ms this run. Update timing excludes decoding, display and hashing.
This offline 15-minute engineering experiment does not establish live
performance or pass the reference hardware gate. All 201 medical layer tests
and one boundary test passed. All four stills and 160 H.264 frames decoded.

Only an observed camera with no qualifying patch in the full clean replay
can produce a check. It selects the frame with the largest quiet area in each
third, skipping thirds without usable evidence. MacBook frames 114, 827 and
2207 qualified. Mark one actual floor pixel in any of them or indicate that
none is visible or the answer is unclear. A mark refers only to its original
source frame and camera. No-floor answers describe only the displayed pictures.
The saved JSON contains references and an answer. The pictures stay local.

## Next measurements after review

1. If there is a positive mark, test a local patch around it against other
   timestamps, labelled obstructions and the existing negatives. If no floor is
   visible or the view is unclear, keep the camera available for appearance
   changes and leave its floor status unknown. Never force a calibration.
2. Measure wall, floor, obstruction and unknown outlines on separate sequences.
   Include a wide wall touching the lower edge, a narrow floor and a moving
   person. Count false floor, lost visibility and recovery delay by camera.
3. Freeze settings before an independent paired take. Repeat actual interruption
   and camera movement checks, then measure sustained live latency on the
   reference box. Keep floor geometry and cross-camera transfer unverified.

## Reproduction

Use fresh output names. Run the short replay first. The helper scripts stay with the local evidence.

```sh
umask 077
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
B=$P/recheck-22
U=$P/boundary
PY=.venv/bin/python
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$P/short-22" --seconds 8 --refine
"$PY" -B -m medical_layer.dataset.support_study "$D" "$M" "$P/analysis" "$P/visibility" "$P/support/answers.json" "$B" --refine
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$B/automatic" --refine
"$PY" -B -m medical_layer.dataset.floor_check build "$D" "$M" "$B/automatic" "$B/check" mac
PYTHONPATH=. "$PY" -B "$U/render.py" "$D" "$M" "$B"
cp "$U"/{samples,score}.py "$B/"
for split in development held_out
do
  PYTHONPATH=. "$PY" -B "$B/samples.py" "$split"
  PYTHONPATH=. "$PY" -B "$B/score.py" "$split"
done
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```

For the original check, use its saved key when the answer is available.

```sh
"$PY" -B -m medical_layer.dataset.floor_check check "$U/check/key.json" "$HOME/Downloads/floor-check-mac-$T.json"
```
