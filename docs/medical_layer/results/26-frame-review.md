# 26 · Independent event review and local export check

17 December 2026 · Phase 0 lab · 15-minute time box

[23-second comparison](../../../runs/medical_layer/phase0/review-26/comparison.mp4) ·
[Street after edit](../../../runs/medical_layer/phase0/review-26/street.mp4) ·
[Reviewed scores](../../../runs/medical_layer/phase0/review-26/reviewed.json) ·
[Training tool check](../../../runs/medical_layer/phase0/review-26/toolchain/run.json)

## What the independent marks changed

The saved response matched the source-clock digest. A new verification of all 13 media
files, 23 windows and 20 frame references reproduced the inventory, clocks and controls
from result 25. The three clips are development footage. No held-out label changed.

| Clip | Existing onset / down / exclusive end | Review onset / down / exclusive end | Finding |
|---|---|---|---|
| Court | 44 / 63 / 144 | 37 / 67 / 143 | Same event, different start, landing and final included frame |
| Gym | 313 / 331 / 484 | 233 / 345 / 484 | Same event, different phases of motion |
| London | Draft normal | Unsure | Visible crossfade inside the selected window |

The court onset moved 167 ms earlier and down 83 ms later. Frame 143 is the last
visible frame. Marking it as the exclusive end omits it. The gym onset moved
2.050 s earlier and down 383 ms later, using exact presentation times. The earlier
mark captures movement at the rack before the later backward tip. Preserve both
observations. I recommend that the onset used to time a fall be the first visible
loss of support. An earlier change can be recorded separately. No cause is inferred.

![Earlier gym movement](../../../runs/medical_layer/phase0/review-26/frame-233.jpg)
![Later backward movement](../../../runs/medical_layer/phase0/review-26/frame-313.jpg)

A scripted alert at each review onset is counted as early against the old labels.
At each reviewed down frame both versions count a hit. The same court alert measures
483 ms against the old onset and 650 ms against the review. At the gym the delay
changes from 883 ms to 2,917 ms. A scorer that uses either set silently would
misrepresent the difference. No real incident alerts were produced.

![Two street views visible together](../../../runs/medical_layer/phase0/review-26/frame-458.jpg)

Frame 458 at 10.400 s contains two overlapping shots. The candidate street extract
starts at the first frame at or after 11.500 s, index 500, and stops before frame 634.
The 134 original timestamps are in [the extract record](../../../runs/medical_layer/phase0/review-26/street.json).
The preview is 104 frames at 30 fps. No part of this window was counted as
confirmed normal time. The original single-shot label needs review.

## Decision and reproduction

**The arithmetic passed. Independent frame agreement remains open.** Both event
reviews round-trip through the millisecond scorer. Nine scripted checks cover early
alerts, onset, down, the last included millisecond and the exclusive end where
it lies inside the window. Frame indices are zero-based. Convert timestamps by
rounding down to integer milliseconds, verify that the scorer selects exactly
the same frame and retain the original PTS. A clip-end mark keeps its original
exclusive time. The reviewed intervals test timing only. The review supplies
neither identity nor event type.

Use the saved response on each reviewed run. With `--review`, a disagreement
blocks prediction scoring by default. With explicit `--allow-drafts`, disputed
windows form a separate group against the old labels. Unclear windows are absent
from prediction rows and totals. The historical inventory and synthetic controls
still describe the original manifest. Running without `--review` reproduces
the earlier baseline. The answer and source labels remain separate.

```sh
umask 077
F=runs/medical_layer/phase0
D="$F/review-26"
T=$(mktemp -d "$D/recheck.XXXXXX")
.venv/bin/python -B -m medical_layer.dataset.benchmark datasets/medical_layer/benchmark \
  "$T/reviewed.json" --phase0 "$F" --review "$D/answer.json"
cp "$D/preflight.py" "$D/replay.py" "$T/"
PYTHONPATH=. .venv/bin/python -B "$T/replay.py"
PYTHONPATH=. .venv-train/bin/python -B "$T/preflight.py" "$T/toolchain"
.venv/bin/python -B -m unittest discover -s tests/medical_layer
.venv/bin/python -B -m unittest tests.test_medical_layer_boundary
```

## Local training tool preflight

The benchmark took 5.767 seconds on the development Mac. 261 medical-layer tests
and the package boundary test passed. After a single-input export check, two
CPU runs trained a tiny brightness regression on 128 synthetic colour patches
for 100 steps. Mean squared training error fell from 0.02243 to 6.51e-9.
ONNX validation passed. Across the 723 review JPEGs resized to 32 × 32, the largest
absolute PyTorch to ONNX difference was 2.39e-7. Both logs and model hashes matched
apart from run time (2.66 s and 2.40 s). The local environment uses the older
TorchScript ONNX exporter and emitted a deprecation warning. ONNX Runtime also
reported an in-memory telemetry identifier. The run used no remote compute.

This is a software check. No footage entered training. It gives no estimate of
detection accuracy, GPU speed or live response time. RunPod, training data rights
and volume, reference device measurements and owner agreement remain open.

## 17 December follow-up · Street confirmed

The owner reviewed the [corrected street preview](../../../runs/medical_layer/phase0/review-26/street.mp4)
and saw ordinary walking with no incident. The earlier unsure answer remains
attached to the five-second original. The [updated benchmark](../../../runs/medical_layer/phase0/review-26/confirmed-report.json)
uses a separate [confirmation](../../../runs/medical_layer/phase0/review-26/confirmed.json).
Only the corrected interval counts. The court and gym timing differences remain open.

The preview and its frame list reproduced byte for byte. Conversion to 30 fps
showed 104 of 134 source frames, starting at 501 and ending at 632. For the
event label, use the continuous interval spanned by those displayed frames.
The source interval is [501, 633), or [11,533, 14,983) in integer milliseconds.
It adds **3.450 seconds** of confirmed normal development footage. This is a clip
review, not individual confirmation of every person or frame. The street
category annotation at frame 538 stays a draft. The original media, labels
and held-out windows are unchanged.

The revised inventory has 82.2 seconds of draft normal footage. Regenerating
the candidate list from the shorter interval incorrectly proposed 5.5–10.5 s
including part of the crossfade. The reviewed report retains the 92 original
candidates and their exclusion margins. The other 22 timelines matched exactly.
Silent and one-alert synthetic inputs produced zero and one false alerts
respectively. The sample cannot establish a field false-alarm rate.

Use the follow-up file for current scores. The earlier commands above reproduce
the original comparison. Prediction files must bind to the revised digest and
intervals in `reviewed_windows`.

```sh
F=runs/medical_layer/phase0
D="$F/review-26"
T=$(mktemp -d "$D/recheck.XXXXXX")
.venv/bin/python -B -m medical_layer.dataset.benchmark datasets/medical_layer/benchmark \
  "$T/confirmed-report.json" --phase0 "$F" --review "$D/confirmed.json"
cp "$D/verify.py" "$D/reviewed.json" "$T/"
PYTHONPATH=. .venv/bin/python -B "$T/verify.py"
```
