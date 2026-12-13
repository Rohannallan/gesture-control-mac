# 10 · When to withdraw a surroundings map · 13 December 2026

**Phase 0, Level 1 review.** The paired take has fewer gaps overall. Some intervals got worse.
Keep each camera independent. A repeated visual change cannot establish physical movement.

[24-second review](../../../runs/medical_layer/phase0/reliability/review.mp4) ·
[Replay measures](../../../runs/medical_layer/phase0/reliability/audit.json) ·
[View comparison](../../../runs/medical_layer/phase0/reliability/pair.json)

## What changed on the 9 December home recording?

After a four-second check, repeated [the paired replay](09-multicamera.md) at 15 checks/s.
A map means the camera could compare 48 regions to its own reference at that check.
These numbers measure availability. They say nothing about the accuracy of categories
or whether either camera saw an incident.

| Measure | Earlier | Revised |
|---|---:|---:|
| Kreo checks with a map | 664 / 1,001 | 764 / 1,001 |
| MacBook checks with a map | 934 / 992 | 930 / 992 |
| Both maps available | 618 / 991 | 706 / 991 |
| Only one available | 355 / 991 | 278 / 991 |
| Neither available | 18 / 991 | 7 / 991 |

Kreo reference starts fell from 159 to 101. At 50–55 s availability rose from 3 to 34 of
75 checks. At 5–10 s it fell from 66 to 49. The recording lacks ground truth for actual
camera motion. Reference starts cannot be scored as false resets from these numbers alone.

![Gaps and regressions](../../../runs/medical_layer/phase0/reliability/gaps.jpg)

## Could the improvement hide a camera move?

Cache up to 300 corners per reference. Check local movement across three quadrants. Ignore
two extreme coordinates at either end of each axis when measuring spread. Recheck geometry
after compensating a translation. A zoom can leave the centre nearly stationary.

Tested 133 home frames and 30 frames from six MOT17 sequences. The original method missed
one 5% zoom on the home frames. An edge-only alternative accepted three 24 px shifts.
A denser feature set without trimming missed five 2% zooms across the two sets.
With trimming, all 163 unchanged frames retained their reference and all 163 eight-pixel
shifts were compensated. All 1,304 larger shifts, rotations and scale changes withdrew it.
Another 30 frames from the same public sequences passed 300 controls including reversed
directions and different magnitudes. These are simulated changes on selected frames.
New sites, real lens motion and representative live loads still need independent testing.

The 2 s simulated outage and 56 px shift left all 301 MacBook samples unchanged. Kreo
recovered in 200 ms after each transition. Local paired replay took 2.29 s for 66.76 s.
Median / p95 map compute in ms excluding decode was 1.59 / 2.13 for MacBook and 1.64 / 2.30
for Kreo. Median cost rose from 1.25 and 1.34 ms. Reference device testing remains open.

## What did both cameras see?

Fitted a tentative planar alignment to distinctive two-way image matches at 5 s. Tested
the same alignment at later receipt times. At 10–30 s, 8–11 matches supported it per check.
At 35–65 s, zero supported it at all seven checks. A controlled warp of MOT17-04 held on a
later frame. A mirrored view and an unrelated sequence did not. This is a visual clue only.
The surface could be anywhere in the scene. Neither floor calibration nor the reason for
the lost match is known. No person, location or category was transferred.

![Original alignment becomes unsupported](../../../runs/medical_layer/phase0/reliability/overlap.jpg)

## What persisted after the cover lifted?

On MOT17-04, flag a difference immediately, report repetition after three consecutive
differences, and report a visual return after three matches. Forget history at a camera
reset or newly exposed edge. Six covered regions returned after the unchanged and uniform
brightness controls. Removing the marker left two different regions. Moving it and a
simulated reflection both left the same four. The cause remains unresolved.

![Ambiguous marker control](../../../runs/medical_layer/phase0/reliability/ambiguity.jpg)

Local reproduction uses site_replay with a fresh output name as in the previous note.
The adjacent local motion.py, held.py, trials.py, scene_controls.py, compare.py and review.py
scripts retain the controls. Run from the repository root with PYTHONPATH set to the root.
Next check independently marked camera movements and shared floor landmarks before any fusion.
