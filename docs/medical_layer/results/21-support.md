# 21 · Checking floor proposals against the owner's answers · 16 December 2026

**Phase 0 lab decision pending owner review.** Keep the shape check optional.
It removed four reviewed false floor proposals and kept four reviewed floor hits.
It also left just one proposed cell in the entire lower camera replay. We have no
confirmed floor point on that camera to measure the cost. The next test should
measure floor coverage separately from false floor on a labelled sequence.

[30-second local comparison](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/review.mp4) ·
[Point results and timing](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/report.json) ·
[Per-cell evidence](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/evidence.npz) ·
[Automatic setup and fault replay](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/automatic/report.json)

The white ring marks the same point in both pictures. Amber shows the previous
proposal and green shows the new one. Each picture lasts 2.5 seconds. The lower
camera starts at 15 seconds. An unmarked area has no floor decision.

## What changed at the 12 points

| Camera and selected group | Answer | Previous proposals | With support check |
|---|---|---:|---:|
| Higher Kreo, original | 2 Floor | 2 | 2 |
| Higher Kreo, added | 2 Floor | 2 | 2 |
| Higher Kreo, nearby | 2 Floor | 0 | 0 |
| Lower MacBook, original | 2 Other | 2 | 0 |
| Lower MacBook, added | 2 Other | 2 | 0 |
| Lower MacBook, nearby | 2 Other | 0 | 0 |

All 12 answers matched the original source camera, receipt time, frame, grid
location, reference epoch, JPEG hash and blinded selection. The owner said most
Other points were walls. Preserve each original answer as Other. New local
questionnaires have a separate Wall choice on key 5. Unclear and pending answers
remain unscored. The experiment used these selected points for development.
Camera and answer are confounded. No field precision estimate follows from this table.

![False proposal at 3.797 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/mac-114-base.jpg)
![Upright strip at 73.376 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/mac-2201-added.jpg)

## What the rule can see

Two of the wrong patches stopped above the bottom of the image. The other two
were 25 and 24 cells wide by 66 cells tall. At each observation, the two existing
colour methods share one blurred Lab image and one local contrast calculation.
On their combined 320 × 180 mask, require a four-connected patch with width at
least half its height and at least five cells in the bottom five rows. Apply the
result to each proposal separately before the existing change and history checks.
Each colour method must still supply its own three observations. The check can
only remove cells. It uses no camera name, review response or inferred wall label.
A broad wall can still pass, and a narrow or obstructed floor can disappear.

| Replay using the reference from [19](19-visibility.md) | Kreo | MacBook |
|---|---:|---:|
| Source observations | 765 | 766 |
| Observations with a proposal before | 273 | 372 |
| Observations with a proposal after | 265 | 1 |
| Proposed cells across observations before | 92,376 | 178,140 |
| Proposed cells across observations after | 87,495 | 1 |
| Ticks with sustained differences, unchanged | 181 | 233 |
| Ticks with newly observed returns, unchanged | 120 | 181 |

The remaining MacBook cell is at (223, 179) on frame 863, 28.772 s. It is
unlabelled. One cell cannot support a usable map. The replay verified that
every retained cell existed previously, only ground proposals became quiet,
and every appearance-history bit matched. Image comparison continues on both views.

**Why the two Kreo floor points are missing.** The [per-frame trace](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/trace.json)
shows neither colour method proposed (225, 90) in the five observations ending at
frame 702. At (211, 75) the complementary method proposed ground throughout
the five observations ending at frame 1086. The full-resolution change check
vetoed the two preceding quiet looks. Only the last observation qualified.
Keep the three-look requirement until actual obstructions are labelled.

![Kreo floor outside both proposals at 11.697 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/kreo-702-nearby.jpg)
![Kreo floor with incomplete visibility evidence at 18.096 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/kreo-1086-nearby.jpg)

## Regression on existing sparse draft labels

These counts measure marked floor pixels at the same presentation times as
[19](19-visibility.md), before the extra home reference checks. Unavailable
frames count as zero recovered pixels.

| Original split and place | Frames | Marked floor | Previous | First check | Revised |
|---|---:|---:|---:|---:|---:|
| Development gym | 4 | 176,569 | 46,754 | 46,754 | 46,754 |
| Development street | 5 | 106,900 | 43,633 | 43,633 | 43,633 |
| Development public space | 1 | 43,768 | 26,479 | 26,479 | 26,479 |
| Held-out street, Seoul | 1 | 54,217 | 0 | 0 | 0 |
| Held-out public space, plaza | 1 | 65,701 | 52,721 | 0 | 52,721 |

The [first attempt](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/held_out_first.json) required contact in the last three
rows. The overhead plaza component stopped three rows short. The bottom row
was darker after resampling. The revised band allows one edge row plus the
blur, gradient and erosion radii. The plaza informed this change and can
now serve only as a regression case for it. Seoul remained unavailable.
Across [development](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/development.json) and the [original held-out split](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/held_out.json),
zero of 154,897 marked non-floor pixels were claimed. Proposals also covered
54,766 and 31,287 unmarked pixels respectively. No independent installation or
person score is available.

## Automatic setup, cost and checks

Repeated the [20](20-recovery.md) matrix with support enabled after an eight-second
smoke test. Across 6,128 scheduled camera updates, the same nine interruptions
per camera withheld evidence on all 260 injected updates, including repeat runs.
The unaffected camera matched the clean supported run for all 1,532 comparisons.
Clean Kreo proposal ticks remained at 183. MacBook went from 367 to one.
Of the 18 distinct fault windows, 17 saw the image comparison resume before the
next test or end. Only eight saw proposed ground again. MacBook had no proposal
immediately before any fault. Its missing coverage also occurs in the clean replay.

On the development Mac, the supported clean replay took 4.44 seconds for 76.54
seconds of source time. Median and p95 update costs were 4.78 and 7.01 ms for Kreo,
5.53 and 6.79 ms for MacBook. No update exceeded 100 ms in this run. These update
times exclude decode, hashing, display and encoding. Previous overruns remain open.
This was an offline experiment within a 15-minute active engineering budget.
Live capture and reference hardware performance remain unverified.

[Interleaved timing samples](../../../runs/medical_layer/phase0/room-20261214-170417-524865/support/bench.json) cover 40 recorded images and six
measured repeats after warmup. For the two colour masks alone, separate preparation
cost 1.493 ms median and shared preparation cost 1.319 ms. Sharing plus the support
check cost 1.479 ms median and 1.781 ms p95, compared with 1.674 ms p95 for separate
preparation. The default path reproduced every cell in result 19 and all 6,128
non-timing records in result 20, including the mask digests. All 194 medical layer
tests and one boundary test passed. The updated questionnaire generated identical
samples. Its keyboard check covered Wall, an invalid sixth choice and Other.
All 12 stills and 60 decoded H.264 frames were verified locally.

## Reproduction

Use fresh destinations on this machine. Keep the original key beside the original
questionnaire. Private diagnostic scripts and outputs stay in the ignored run folder.

```sh
umask 077
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
A=$P/visibility
C=$P/support
B=$P/recheck-21
PY=.venv/bin/python
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$P/short-21" --seconds 8 --check-support
"$PY" -B -m medical_layer.dataset.support_study "$D" "$M" "$P/analysis" "$A" "$C/answers.json" "$B"
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$B/automatic" --check-support
PYTHONPATH=. "$PY" -B "$C/render.py" "$A" "$B"
cp "$C"/{samples,score}.py "$B/"
for split in development held_out
do
  PYTHONPATH=. "$PY" -B "$B/samples.py" "$split"
  PYTHONPATH=. "$PY" -B "$B/score.py" "$split"
done
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```
