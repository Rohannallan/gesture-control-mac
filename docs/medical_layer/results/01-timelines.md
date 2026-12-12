# Phase 0 · Event timelines, 12 December 2026

[Watch the marked shots](../../../runs/medical_layer/phase0/timelines/timelines.mp4) ·
[Down frames](../../../runs/medical_layer/phase0/timelines/marks.jpg) ·
[Labels](../../../runs/medical_layer/phase0/timelines/labels.json)

The first pass missed ten candidate falls because it sampled a single episode in the doorbell
compilation. The new pass contains 13 marked episodes and 10 normal samples across the same 13 files.
Two owner confirmations were preserved verbatim. Eleven event marks and all normal samples are drafts.
No detector ran. Nothing has been promoted to a validated benchmark.

## How to read the marks

Times are seconds in the original screen capture. Amber covers the visible fall, teal the down interval.
The right edge of teal ends the observation. It may reflect rising, lost visibility or an edit. Separate
shots never extend a timer. Person IDs start over in each shot.

| Source or shot | Starts | Down | Until | What ends the mark |
|---|---:|---:|---:|---|
| Court, confirmed | 0.8 | 1.2 | 2.8 | End of close shot. Wide view and later helpers excluded. |
| Gym rack | 6.7 | 7.2 | 11.5 | Still down before the change of framing. |
| Doorbell, indoor stairs | 13.3 | 13.7 | 14.4 | Starts to sit up. |
| Small pool | 17.8 | 18.1 | 20.3 | Shot ends. Intent unclear. |
| Driveway | 21.8 | 22.2 | 23.9 | Shot ends. Torso partly cropped. |
| Roadside | 26.9 | 27.3 | 27.9 | Rolls up behind tree. |
| Railing | 45.2 | 45.6 | 46.1 | Slides out of sight beyond ledge. |
| Bags, confirmed | 50.0 | 50.5 | 51.6 | Sits up. Later stands. |
| Parcel | 58.6 | 59.2 | 59.6 | Obstructed by gate. |
| Front steps | 64.0 | 64.5 | 65.5 | Starts pushing up. |
| Patio | 69.1 | 69.5 | 73.1 | Still down at cut. |
| Wooden stairs | 74.0 | 74.4 | 75.1 | Starts sitting up. |
| Wet lawn | 80.1 | 80.3 | 82.2 | Starts pushing up. |

The gym draft uses the start of the backward tip from the crouch. After the change of view
at about 11.6 s, someone bends beside the person on the floor. At about 15.7 s the footage
cuts away. Elapsed real time across this edit is unknown. The doorbell compilation also shows a
person going into water around 40.5–41.3 s and another disappearing behind a fence and vegetation
around 89.4–89.9 s. Ground contact is unclear in those two shots. Neither is scored as normal or a fall.
The porch railing label is for the visible landing on the ledge only. No second impact is assumed.

![Occlusion at the railing](../../../runs/medical_layer/phase0/timelines/doorbell-railing-down.jpg)
![Gym down mark](../../../runs/medical_layer/phase0/timelines/incident-gym-floor-down.jpg)

## Check

Local review within a 15-minute time box of active work, about 5 minutes excluding a session pause.
Sampled all three incident files at 4 fps with closer inspection of selected transitions at 10 fps.
Times are approximate. Scanned the ten nominally normal files at 1 fps with no clear additional falls
seen. The scan cannot exclude a short or distant event, so normal coverage remains 87.2 seconds.
All doorbell windows remain in the same held-out source group. Advertisements, edits and obscured
sequences are outside the scored windows. The reel uses 15 fps previews, 941 frames. Its length differs
slightly from the 62.8 seconds of source windows.

All 13 source hashes verified. The 14 event and review tests and package boundary test passed.
A scripted alert at every down mark yielded 13 matches and zero misses over 150 seconds of coverage.
This checks label compatibility only. Owner review is pending. For a reproducible check after edits,
use the immutable label snapshot with its matching run.

```sh
R=runs/medical_layer/phase0/timelines
.venv/bin/python -m medical_layer.dataset.score "$R/labels.json" "$R/marks.json" --allow-drafts
```
