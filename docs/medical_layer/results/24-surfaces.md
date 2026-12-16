# 24 · Three marked surfaces and point visibility · 16 December 2026

**Phase 0 lab result, pending review.** The two saved marks matched the
original lower-camera image. All three classes produced distinct drafts.
Only the floor point was visible under the current checks on subsequent
frames. Keep this guided method experimental.

[16-second comparison](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/review.mp4) · [Frame and point decisions](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/report.json) ·
[Source and current masks](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/masks.npz) · [Previous experiment](23-local-map.md)

## What survived after the marked frame

The MacBook reference is frame 2207 at 73.572 seconds. The saved review
matched its original camera, capture receipt, image hash, size and floor
point. Each source mark labels a single pixel. Colour and connectivity
supply the draft around it. We have no human outline for any of the three.

| Surface | Draft cells | Checks with any patch | Checks with the exact marked cell |
|---|---:|---:|---:|
| Floor | 239 | 9 | 6 |
| Wall | 1,047 | 4 | 0 |
| Furniture | 117 | 3 | 0 |

The denominator is 25 comparable observations at 10 Hz. Four further
checks were unavailable after the view changed. Of the 25, nine contained
some visible cells and 16 withheld every patch. The floor point survived
on ticks 739 through 744. On the wall, 20 checks showed a local change,
two a nearby change, two lacked a quiet match and one was still collecting
evidence. The furniture point had eight local and 17 nearby changes.
A change describes image evidence only. It cannot establish what moved.

![Original reviewed points](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/frame-2207.jpg)
![Some wall and furniture cells remain while their marked points fail](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/frame-2216.jpg)
![Floor draft only](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/frame-2228.jpg)
![All three patches withheld](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/frame-2243.jpg)
![View expired](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/frame-2285.jpg)

The review now tracks the exact cell and the surrounding patch separately.
The annotated source frame never counts as evidence of recovery. The new
point reporting left every mask byte unchanged from the original run and
an independent replay. The measured median and p95 local update cost was
0.166 and 0.194 ms across 29 updates on the development Mac, excluding
decoding, the existing camera pipeline and report generation.

## Failure checks

Two different full-resolution clicks can occupy one grid cell. The review
page and Python validator now reject such collisions. The owner's three
locations were distinct. All six orderings yielded the same draft.
Under a controlled quiet input, each category was tested with a one-pixel
exclusion and a seven-level change. Each affected point withdrew immediately,
the other categories stayed identical, and the baseline returned only on the
third fresh observation. Those controls cannot certify a real obstruction.

## Phase 0 scorer check

[Scripted results](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/score_audit.json) · [Reproduction script](../../../runs/medical_layer/phase0/room-20261214-170417-524865/surfaces/score_audit.py)

Eleven checks passed on three development windows. Media hashes and ordered
packet presentation timestamps were checked. Frame indices below start at zero,
use the first timestamp at or after the mark, and exclude the final boundary.

| Window | Status | Start | Onset | Down | Until | End |
|---|---|---:|---:|---:|---:|---:|
| Court | Confirmed | 23 | 44 | 63 | 144 | 144 |
| Gym | Draft | 72 | 313 | 331 | 484 | 484 |
| London street | Draft normal | 444 | — | — | — | 634 |

The default scorer rejected draft data. With draft review explicitly enabled,
matching scripted alerts scored two hits. Omission, wrong-person, early and
extra alerts produced the expected misses or false alerts. No labels changed.
This verifies arithmetic. Independent visual scoring, reviewed benchmark
volume, hardware selection and live measurements remain open under the
[foundation checks](../FOUNDATION_CHECKS.md).

## Reproduction

The small mark validation preceded the full replay. Within the 15-minute lab
budget, 227 medical layer tests and one boundary test passed. All 160 movie
frames decoded. Keep answers and images in the private ignored run folder.
Use a fresh destination from the project root.

```sh
umask 077
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
U=$P/boundary
Z=$P/surfaces
E=$P/recheck-24
PY=.venv/bin/python
"$PY" -B -m medical_layer.dataset.local_study "$D" "$M" "$U/automatic" "$U/check" "$Z/answer.json" "$E" --marks "$Z/marks.json"
PYTHONPATH=. "$PY" -B "$Z/review.py" "$D" "$M" "$E"
cp "$Z/score_audit.py" "$E/"
"$PY" -B "$E/score_audit.py"
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```
