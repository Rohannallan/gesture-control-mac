# 23 · Guided surface visibility and two-camera replay · 16 December 2026

**Phase 0 lab batch, pending review.** One lower-camera point supplied a local floor
reference. A separate replay exposed a setup failure and a fallback improved availability.
Keep both changes optional. Room-wide category accuracy, an independent installation
and live performance on the reference device remain open.

[15-second local comparison](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/review.mp4) · [Wall and furniture check](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/marks.html) ·
[Frame measurements](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/report.json) · [Current masks](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/masks.npz)

## From a floor point to a changing patch

The owner selected MacBook pixel (171, 690) on frame 2207 at 73.572 s.
The replay regenerated the selection key and verified the exact JPEG digest,
source, time, setup generation and camera. A different replay report was
rejected. The point gives a category at one place and time. Scale and distance
remain unknown.

Within 16 cells of that point, keep the four-connected, locally smooth region
with similar Lab colour and a 3 × 3 interior. The result covered 239 cells of
the 320 × 180 grid. Only the clicked pixel has an owner label. The other cells
are hypotheses. Earlier pictures never receive this later hint.

At each subsequent observation, compare the original full-resolution crop
before reduction, exclude changed neighbours, and require a quiet or supported
cell on three consecutive looks. Exclusions take effect immediately. Drop
isolated fragments separately per category. A changed view or generation
expires the hint. The original draft is preserved separately from visibility.

| Lower view | Measured result |
|---|---|
| First current patch | Tick 739, 233 cells after three fresh checks |
| Marked cell | Present on ticks 739–744, withheld from 745 |
| Last current patch | Tick 747, 15 cells |
| No remaining patch | Ticks 748–761 |
| Reference expired | Ticks 762–765 |
| Incremental median / p95 | 0.057 / 0.079 ms over 29 updates, including unavailable states |

The reference photo occurs near the end of the recording. The short interval
does not establish long-term stability. A change in appearance cannot identify
a person, furniture movement or the cause of an obstruction.

![Initial owner mark](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/frame-2207.jpg)
![First current patch](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/frame-2216.jpg)
![Withheld after appearance change](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/frame-2243.jpg)
![Expired reference](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/frame-2285.jpg)

[Five controls](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/controls.json) used the recorded source image with
the upstream comparison held quiet. They covered 73 draft cells with each
of three colour steps (7, 14, 45), opposing changes in alternating rows, and
an explicit exclusion. Zero tested cells leaked at onset or during the
four affected ticks. All 73 returned on the third clear look in every test.
The first build also counted a single remaining natural cell as a patch.
Requiring spatial support removed this last fragment.

## Category separation

A supplied class stays bound to its source camera and frame. Conflicting
regions become unknown. There is no automatic wall or furniture classifier.
The earlier Other answers remain unchanged. The [optional single-picture
check](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/marks.html) accepts wall and furniture marks or explicit
abstentions. A mark cannot duplicate the floor point or the other class.

For the [development](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/development.json) and [original held-out](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/held_out.json)
controls, simulate one interior point per annotated floor or equipment polygon,
exclude all seed cells from scoring, and compare with the remaining sparse draft
pixels. This tests local completion with the category supplied. It cannot measure
automatic recognition. The denominators include distant parts of the same polygons.

| Split and place | Class | Hints | Matched / marked | Proposed on unmarked |
|---|---|---:|---:|---:|
| Development gym | Floor | 15 | 53,556 / 176,479 | 7,648 |
| Development gym | Equipment | 25 | 3,247 / 31,793 | 2,322 |
| Development street | Floor | 14 | 28,468 / 106,844 | 3,004 |
| Development public space | Floor | 1 | 3,924 / 43,764 | 0 |
| Held-out street | Floor | 1 | 3,932 / 54,213 | 0 |
| Held-out public space | Floor | 4 | 17,180 / 65,685 | 0 |

The [first equipment draft](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/first-development.json) overlapped 239
marked floor pixels. Reducing the permitted equipment shade difference from
10 to 6 removed those errors and reduced matches from 4,834 to 3,247. No
other marked class was claimed in the revised test. The same gym data guided
the change. No held-out equipment, wall or furniture score is available.

![Gym equipment crosses the floor boundary](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/gym.jpg)

## Independent camera processing at recorded speed

The 9 December paired recording is another development take at the same
site. The earlier intake audit verified consent and source hashes. The
[original replay](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/paced/report.json) yielded zero usable MacBook
comparisons. Even the smallest measured recent-change fraction in the
diagnostic was about 3%, above the 2% setup limit.

The [first regional trial](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/regional/report.json) got 507 usable
MacBook comparisons. On the 14 December recording, however, it selected
Kreo too early and reduced draft ticks from 179 to 44. The [revised fallback](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/validated/report.json)
gives ordinary setup one five-second reference interval first. A stalled
camera then collects a fresh second. At least half the tiles must be stable,
and distributed stationary corners in those tiles must match in both directions
with the drift check. Moving tiles cannot enter the reference mask.

| 9 December, 668 scheduled checks each | MacBook | Kreo |
|---|---:|---:|
| Usable comparisons before | 0 | 189 |
| Usable comparisons after | 485 | 189 |
| Selected reference | 6.1 s, 32 stable tiles | 1.4 s, 44 stable tiles |
| Ticks with any floor proposal after | 156 | 151 |
| Median / p95 finish after scheduled tick | 13.38 / 24.32 ms | 10.48 / 23.57 ms |
| Worst finish | 79.62 ms | 63.53 ms |

At least one view could be compared at 554 of 668 ticks, up from 189.
Both were usable at 120 ticks. Neither was usable at 114 ticks. Kreo still
reported 367 unverified checks. Availability cannot establish correct floor
labels or coverage of a specific incident.

![Two-camera availability over the take](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/timing.jpg)

Each camera ran in its own worker using recorded timestamps. When behind,
the scheduler skips obsolete checks. All 1,336 scheduled updates finished
within 100 ms with zero skipped ticks. Seven missing source samples stayed
explicit. Finish times include scheduling, decoding, analysis and mask hashing.
This was disk replay on the development Mac. Capture, display, inference,
alert delivery, hardware power and a live installation were outside the test.

The [14 December fault matrix](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/verify-matrix/report.json) reproduced
the previous 6,128 camera updates except version and timing. All 260 injected
updates withheld evidence, and the 1,532 unaffected comparisons matched.
No view borrowed the other camera's marks. Small runs preceded full replays.
Replayed local masks matched byte for byte. All 150 video frames decoded.
The 15-minute active experiment was followed by a separate review. All 218
medical layer tests and one boundary test passed. The review added checks
for contradictory points leaving orphan regions, confirmation across a
receipt gap, and counting unavailable data as visible. The withheld count
now includes all cells without a current label. A separate count records
cells rejected by visibility checks. The exact answer bytes used for
validation are kept with the report.

An outage before setup now restarts the wait. A grid without a single
reference comparison cannot report an observed view. A decoder failure
produces an incomplete report with the healthy camera's results and a
nonzero exit status. File and permission checks still precede replay.
After these fixes, all 1,336 updates matched the [earlier paced run](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/fallback/report.json)
apart from timing, and the guided masks and category counts matched.
The [fresh inventory audit](../../../runs/medical_layer/phase0/room-20261214-170417-524865/local-map/foundation.json) matched result 16. Reviewed
labels still fall short by at least 28 incident windows, 98 falls, 20 hours
of normal footage and 2,000 people frames. The owner gate and the
[Phase 0 requirements](../FOUNDATION_CHECKS.md) open.

## Reproduction

Use fresh output directories. The original answer stays with the original
check. Private diagnostic scripts live beside the measurements.

```sh
umask 077
PY=.venv/bin/python
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
F=runs/medical_layer/phase0
P=$F/$T
U=$P/boundary
M=$P/confirmed/camera-map.json
Q=$P/local-map
E=$P/recheck-23
L=datasets/medical_layer/own/2026-12-09-living-down-01
"$PY" -B -m medical_layer.dataset.local_study "$D" "$M" "$U/automatic" "$U/check" "$Q/answer.json" "$E"
"$PY" -B -m medical_layer.dataset.surface_marks "$D" "$M" "$E" "$E/marks.html"
"$PY" -B -m medical_layer.dataset.paced_replay "$L" "$F/foundations/pair.json" "$E/short" --seconds 9 --regional
"$PY" -B -m medical_layer.dataset.paced_replay "$L" "$F/foundations/pair.json" "$E/paced"
"$PY" -B -m medical_layer.dataset.paced_replay "$L" "$F/foundations/pair.json" "$E/fallback" --regional
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$E/short-faults" --seconds 8 --regional
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$E/final-faults" --regional
PYTHONPATH=. "$PY" -B "$Q/controls.py" "$D" "$M" "$E"
PYTHONPATH=. "$PY" -B "$Q/video.py" "$D" "$M" "$E"
cp "$Q"/{samples,regions}.py "$E/"
for split in development held_out
do
  PYTHONPATH=. "$PY" -B "$E/samples.py" "$split"
  PYTHONPATH=. "$PY" -B "$E/regions.py" "$split"
done
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```

When additional marks have actually been saved, repeat the local study with
a new output path and `--marks "$HOME/Downloads/surface-marks-mac-$T.json"`.
Only the supplied locations are reviewed. Validate the inferred boundaries
and track errors on other sequences before promotion.
