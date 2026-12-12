# Phase 0 · First event review

[Updated timelines](01-timelines.md) supersede these original drafts. The examples below use the saved first-pass labels.

12 December 2026. Review pending. Time box for the first local check was 30 minutes.
About 10 minutes to the browser check on the Mac, with dataset transfers running separately.
No model, GPU, paid service, alert channel or reference device participated.

**Decision needed** — review the marked times, the fall versus incident distinction and the
three reserved sources. All 13 labels are drafts. Phase 0 remains open.

[Local review video](../../../runs/medical_layer/phase0/review.mp4) ·
[scripted report](../../../runs/medical_layer/phase0/challenge-scores.json) ·
[draft snapshot](../../../runs/medical_layer/phase0/labels.json)

## What was visible

The 13 public screen captures yielded 107.0 seconds of selected camera time. Of the ten nominally
normal files' 676.67 seconds, 87.2 seconds were sampled for this check. A short sample can miss an
event. Never count the unreviewed remainder as clean time. The two gym-tour clips stay together.
The doorbell compilation, Seoul rain and overhead plaza are reserved in full before any training.
Unknown cross-source identities and places still need a leakage check. Filenames, hashes and views
are in the local manifest. Exact heights, headcounts and original links remain unavailable.

| Shot | Window (s) | Onset | Down | Until, exclusive | Observation |
|---|---:|---:|---:|---:|---|
| Court | 0.4–2.8 | 0.8 | 1.2 | 2.8 | White shirt in right lane. Fall. Cut interrupts follow-up. |
| Doorbell | 49.2–56.6 | 50.0 | 50.5 | 51.6 | Red top carrying bags. Fall followed by recovery. The other shots are unrelated. |
| Gym | 1.4–11.4 | 6.4 | 7.4 | 11.4 | Dark clothing at rack. Still down when the window ends. Provisional incident. |

Marks are approximate in the screen recording. The first two examples do not demonstrate a sustained
incident in the selected shots. The gym window ends before a change of scale and contains only four
seconds after the down mark. No medical cause, recovery at a cut or physical camera time is inferred.
The video is a silent 15 fps inspection copy (1,600 frames, 106.67 s after per-shot sampling).
Durations for scoring come exclusively from the source windows.

## Scorer check

These are scripted inputs. They test counting and timing, with no estimate of detector performance.
The browser displayed the marked down frame for each shot and saved a draft without confirming it.

| Input | Expected and observed | Mean delay on matches | False alerts |
|---|---|---:|---:|
| Manual mark at down | 3 of 3, delays 0.4, 0.5, 1.0 s | 0.633 s | 0 |
| Silence | 0 of 3 | unavailable | 0 |
| Deliberate errors | 2 of 3, delays 0.5, 1.0 s | 0.750 s | 3 |

| Deliberate errors | Camera seconds | Matched / labelled | False alerts |
|---|---:|---:|---:|
| Gym including court | 26.2 | 1 / 2 | 2 |
| Home | 7.4 | 1 / 1 | 0 |
| Street | 54.2 | 0 / 0 | 1 |
| Public space | 19.2 | 0 / 0 | 0 |
| Development | 80.4 | 1 / 2 | 2 |
| Held out | 26.6 | 1 / 1 | 1 |

The challenge gives 3 × 3600 / 107 = 100.93 false alerts per camera-hour overall.
On normal windows alone it gives 1 × 3600 / 87.2 = 41.28. These rates are arithmetic checks only.

| Wrong person and miss | Duplicate alert | Normal street alarm |
|---|---|---|
| ![Court](../../../runs/medical_layer/phase0/incident-collapse-helpers-false.jpg) | ![Gym](../../../runs/medical_layer/phase0/incident-gym-floor-false.jpg) | ![Seoul](../../../runs/medical_layer/phase0/crowd-seoul-rain-false.jpg) |

## Reproduce locally

From the repository root with Python 3.12 and the existing FFmpeg executable on PATH. FFmpeg makes
short time-based previews for variable-frame-rate footage, avoiding inaccurate OpenCV random seeks.
The scorer uses only the Python standard library. Evidence and footage stay outside git.

```sh
.venv/bin/python -m unittest discover -s tests/medical_layer
.venv/bin/python -m unittest tests.test_medical_layer_boundary
.venv/bin/python -m medical_layer.dataset.score runs/medical_layer/phase0/labels.json runs/medical_layer/phase0/challenge.json --allow-drafts
.venv/bin/python -m medical_layer.dataset.review datasets/medical_layer/benchmark/labels.json
```

Open [the local editor](http://127.0.0.1:8765) after preview preparation. Select a window, use
**Go** to check each mark, pause and use **Mark** to change it. Save a draft or explicitly confirm.
A window with no events is a normal sample. Confirm it only after playing the full window. Ctrl+C
stops the server. A new label version invalidates old runs. Replay the original controls by supplying
`runs/medical_layer/phase0/labels.json` without `--verify-media` since its source paths belong to the
benchmark directory. Replace `challenge.json` with `manual.json` or `silent.json` for the other checks.

### Contract

- `windows-v1` contains one or more disjoint source windows. Each carries camera, file SHA-256,
  source group, split, place, review state, start and exclusive end in integer source milliseconds.
  Each event has a local person ID, kind, onset, first down mark and exclusive last boundary.
  A boundary at the end of a shot means visibility ended. Events for one person must be ordered
  without overlap. A shared group, path or identical file cannot span development and held-out sets.
- `alerts-v1` names the model or control version and the SHA-256 of the canonical labels
  (see `medical_layer.dataset.labels.digest`). Each window must appear once, with matching ID,
  camera, begin and end, plus an ordered list of alerts, explicitly empty for silence. Scope the
  replay to the selected source window. A replay must supply the person association independently.
  The scorer does not infer identity from timing. No confidence is invented for manual inputs.
- The first same-person alert from onset up to but excluding the last boundary earns one match.
  Early, late, duplicate and wrong-person alerts within covered time are false. Missing, unknown or
  partial windows, malformed times and out-of-window alerts invalidate a run. No tuning tolerance.
  Delay is measured from onset. Missing means and zero-exposure rates are null.

## Verification

14 event and review tests plus the package boundary test passed. All three checks reproduced the
saved reports byte for byte. The challenge also passed source hash verification for all 13 files.
The [data register](../DATA.md) records the completed COCO transfer and the separate OOPS outage.

## Gate still open

Targets remain 30+ real incidents, 100+ real falls, 20+ normal hours, human confirmation and a
measured reference box. No verified corpus counts toward the targets yet. The current tool covers
event marks only. Frame annotation, perception and tracking metrics, a system runner, the GPU workflow
and hardware measurements remain open.

Shortlist the [Jetson Orin Nano Super](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/nano-super-developer-kit/)
and [Raspberry Pi 5 with the 26 TOPS AI HAT+](https://www.raspberrypi.com/products/ai-hat/).
Test the same in-house network and input resolution on each. Record compilation failures and host
fallbacks, warm sustained throughput, latency, wall power, cooling and total delivered cost. No device
selected or ordered. Vendor peak throughput cannot establish the camera frame rate.
