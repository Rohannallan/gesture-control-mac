# Level 1 · When to recheck the surroundings

13 December 2026 · Phase 0 offline trial · [Review video](../../../runs/medical_layer/phase0/changes/changes.mp4)
· [Measurements](../../../runs/medical_layer/phase0/changes/report.json)
· [Gym timeline](../../../runs/medical_layer/phase0/changes/gym.json)

**The detector flagged both street regions on the first frame marked uncertain.** It returned
a visual match two frames after each region became visible again. These are two short development
examples. A match only means the pixels resemble the reference. Physical clearance, object identity,
hazard recognition and cause remain unverified.

## What ran together

The [change detector](../../../medical_layer/dataset/scene_change.py) checks camera alignment,
widespread change and brightness on a 320 × 180 thumbnail. It compares each selected area to a fixed
reference so gradual changes accumulate. A substantial change immediately removes the affected area
from the candidate category map. Restoring a visual match requires three consecutive similar samples.
A new stationary object cannot silently become the reference. The candidate map excludes previously
labelled people and accepts a separate current person mask. The street checks used image differences
alone. No person detector was run.

The detector rejects old timestamps and other cameras. It withdraws the entire map on a view change,
unreliable alignment, resolution change, large exposure change, time gap or reference expiry.
The caller must supply a timeout or disconnect signal when frames stop. Freshly timestamped repeated
images remain a limitation. A new reference requires an independent observation. Any earlier
record stays tied to the original time and view.

## Continuous street checks

| MOT17 training images | Source frames | First uncertain / first flagged | Visible again / match | Gap with no reuse |
|---|---|---|---|---:|
| 04 · cone, 12 × 22 pixels | 421–456 | 436 / 436 | 450 / 452 | 14 frames |
| 02 · pavement, 50 × 50 pixels | 415–465 | 440 / 440 | 457 / 459 | 17 frames |

Across 87 source frames, two establish references and 85 are evaluated. There were no early flags
and no visual matches in the 31 uncertain or hidden frames. Both recovery delays were 66.7 ms in
source time at 30 fps. These are image comparisons against manual boundaries. The cone informed
the provisional settings. We inspected the plaza sequence during development too. No held-out
accuracy, site latency or generalisation claim follows. MOTChallenge images stay local under the
[research terms](../DATA.md). The video plays the street excerpts at one fifth speed.

![Pavement still partly hidden](../../../runs/medical_layer/phase0/changes/plaza456.jpg)

## Controlled changes and failure cases

On the same street image, a simulated move triggered review at both the old and new positions.
Removal flagged only the vacated position. A separate steady area was unchanged. Global brightening
by 24 intensity units preserved the match. A local shadow and a glare patch both triggered review.
This method cannot distinguish reflections, shadows and physical changes. A controlled 12-pixel
translation, a cut to another view and a missing feed all withdrew the old map.

A 6 × 14 test mark changed only 6.25% of its region after smoothing. The [first check](../../../runs/medical_layer/phase0/changes/first-pass.json)
missed it. Adding a 5 × 5 solid core check caught it without changing either street result.
Thinner, low-contrast and differently scaled changes remain unvalidated. The overlap test uses
a 4 × 4 inner region so the surrounding area stays below both limits. The original overlap veto
still applies. Settings are provisional in [config](../../../medical_layer/config.py).

![Small controlled change](../../../runs/medical_layer/phase0/changes/small_change.jpg)

## Gym alignment and recovery

Replayed 243 decoded frames from 2.50 to 8.40 seconds using recorded presentation timestamps.
Both endpoint images matched the earlier [category sample](06-categories.md) byte for byte.
After the first 20 updates, the detector withdrew the old map at frame index 154, 2.967 s.
It stayed unavailable for the remaining 222 updates including that frame. This prevents the prior
5,152 stale person-as-floor pixels from being reused, at the cost of losing the whole map.

![Old alignment withdrawn](../../../runs/medical_layer/phase0/changes/gym1.jpg)

A diagnostic translation of about 1.59 px horizontally and 0.11 px vertically raised the number
of regions matching the reference from 4/13 to 10/13. The corrected image was used only for this
comparison. Three regions still required review. At 8.40 s a second manual reference restored
84,192 labelled environment pixels. Automatic remapping after a camera move remains open.

## Reproduction and cost

A small cone run preceded the wider replay. This trial was time-boxed to one offline batch, with
no GPU run. On the arm64 Mac the median update took 1.84 ms and the 95th percentile took 1.96 ms
over 175 timed updates after one warmup pass. Each included the alignment check on a 1920 × 1080
input and one small region. The timing excludes decoding, category recognition, rendering, and
other cameras. The reference device is still undecided.

From the repository root, rerun the local checks on the saved measurements with the following command.

```sh
R=runs/medical_layer/phase0/changes
PYTHONPATH=. .venv/bin/python -B "$R/verify.py"
```

The same folder contains gym.py, replay.py and show.py to regenerate the gym timeline, results
and video in that order. The next batch should test alignment recovery on more views, a genuine
object relocation behind a crowd and reflected light. Keep the original camera evidence accessible.
