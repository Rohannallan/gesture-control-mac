# Phase 0 · Who comes back into view? · 12 December 2026

[Watch the 33-second check](../../../runs/medical_layer/phase0/crossings/review.mp4) ·
[Seven-sequence count](../../../runs/medical_layer/phase0/crossings/census.json)

Two ways of counting returns agreed on all **489** across 5,316 frames of MOT17 training
annotations. This verifies the scoring logic. The tracker has yet to be built.

In three short sequences, scripted outputs kept every visible pedestrian box in place. Changing
only one track ID after an obstruction can leave ordinary adjacent-frame change counts at zero.
The new check counts that return separately.

| Source and inclusive frames | Visible boxes | Returns | Focus in the video | Fully hidden |
|---|---:|---:|---|---:|
| MOT17-05, 490–560 | 398 | 8 | ID 53 retained | 9 frames, 0.64 s |
| MOT17-09, 120–257 | 1,130 | 19 | ID 8 missing on second return | 10 frames, 0.33 s |
| MOT17-11, 621–780 | 1,147 | 13 | ID 39 replaced | 32 frames, 1.07 s |
| Total | 2,675 | 40 | 369 continuous source frames in three shots | |

The 71-frame street check ran first, then the other two. All three controls ran on each shot.
Copying the source IDs retained 40/40. Changing one selected ID per shot gave 37 retained and
three changed. Removing those IDs for the first visible frame gave 37 retained and three missing.
All nine replays use the same boxes within each shot. No model, reference device or GPU was used.

![Missing ID at the second crossing](../../../runs/medical_layer/phase0/crossings/09/198.jpg)
![Changed ID at the mall](../../../runs/medical_layer/phase0/crossings/11/722.jpg)

## How to interpret a return

The optional hidden list in people-v1 contains reference IDs explicitly marked fully obscured.
There is no visible box for those IDs. They contribute neither a hit nor a missed visible person.
A new reference annotation must identify the same person when they reappear. A missing annotation,
exit from view, missing frame index, shot change or camera change breaks the link. A detector miss
on a visible person does not establish an occlusion.

Compare the last visible ID to the first visible ID after the gap. If the first ID was unavailable,
report no prior ID and omit that case from the retention denominator. If the new ID is unavailable,
count missing. Retention is the fraction of eligible returns that kept the previous ID. Elapsed time
runs from the first hidden presentation timestamp to reappearance. The check cannot measure how
quickly the tracker recovers after the first visible frame or detect ID reuse while hidden.

## Source and checks

MOTChallenge, [MOT17](https://motchallenge.net/data/MOT17/), CC BY-NC-SA 3.0 per the local
[data register](../DATA.md). Local research only. The review adds overlays, plays at half speed
and holds each selected return for one extra second. Source rectangles cover the full annotated
body and can include the person blocking the view. No box is drawn for a fully hidden subject.
Only the source images and pedestrian reference rows marked for evaluation were used.
Positive visibility counts as visible. A zero visibility entry is the source's flag for hidden.
The full scan used annotations alone, with 101,812 visible and 10,485 fully hidden person-frames.
An independent backward search from visible rows checked the forward scorer for every sequence.
The three image sequences were remuxed without re-encoding, with source frame rates and verified
timestamps. Timing restarts at zero in each local extract.

Within a ten-minute time box. All extracts are draft tracking fixtures separated from the incident
benchmark. They add no normal-camera hours, incident examples or held-out results. Do not use
their tracking-only windows as event labels. These counts are specific to this evaluation, outside
the official MOTChallenge metrics.

## Repeat one check

From the repository root, select same, change or missing in the run filename.

```sh
R=runs/medical_layer/phase0/crossings/11
.venv/bin/python -m medical_layer.dataset.score_people "$R/windows.json" "$R/people.json" "$R/change.json" --allow-drafts --verify-media
```
