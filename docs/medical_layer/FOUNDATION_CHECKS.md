# Foundation checks · F1

14 December 2026 · [Build plan](BUILD_PLAN.md#phase-0-foundations-about-2-weeks) · [Baseline](results/16-foundations.md) · [Collect footage](SURROUNDINGS_COLLECTION.md)

**Phase 0 stays open.** Test the foundations with controlled inputs before investing in training. A replacement model should consume the same frames and produce traceable observations that can be compared on the same review set. Keep all incident logic independent of experimental ground drafts.

## What would pass?

These checks make the existing plan measurable. The zero-error rules below apply to the specified fixtures. They do not estimate field accuracy. Where the plan has no agreed threshold, collect evidence and leave the decision open.

| Area | Acceptance check | Evidence still needed |
|---|---|---|
| Data integrity | Reject every fixture with a changed benchmark source, inconsistent timestamps, conflicting site assignments or duplicated footage. No unreviewed window enters confirmed metrics. | Check identities of places, people and re-encoded copies manually across sources. |
| Benchmark | At least 30 real incidents, 100 real falls and 20 hours of reviewed normal video. About 2,000 reviewed frames with people, joints and posture. Count each real episode once even when several cameras saw it. | Confirm distinct episodes, shot boundaries, usage rights and subject separation. No silent promotion from a collection count. |
| Labelling and scoring | A reviewer independently marks three known clips. The scorer must match each event count and source-frame boundary and identify every injected miss, extra alert and ID swap in the fixtures. | Review the court, gym and a separate, non-held-out normal shot. Use held-out clips only for frozen evaluation. |
| Per-camera time | All selected frames have an exact source timestamp. No repeated or reversed time. Source gaps remain visible. No cross-camera claim without a verified clock relationship. | Measure offset and drift with a shared visible cue at start and end, preserving raw logs. Validate independent recorders. |
| Fault isolation | Drop, shift and reconnect one feed. Zero reused ground observations across these transitions. Unaffected cameras must produce identical evidence, excluding runtime measurements. | Repeat at different frame rates, with more devices and simultaneous failures. |
| Geometry | Report independent distance errors inside measured patches. Zero scale claims outside validated coverage, after camera movement or on an unmeasured camera. | Measure a real installation and decide acceptable distance errors for the intended use. |
| Current visibility | Zero excluded pixels in a proposal when masks are supplied. On each controlled move, withdraw the affected area on the first changed observation. Require fresh evidence after uncovering it. | Review real object moves, hidden and revealed regions, camera shifts, rain and reflections. Measure misses and false changes. |
| Scene accuracy | Measure per-category intersection over union and boundary error on reviewed visible pixels. Also report unknown fraction, missed floor, body overlap, withheld results and time to correct replacement. | Define accuracy thresholds with the owner after representative labels exist. A result on a few marked polygons cannot pass this check. |
| Evidence | Every saved observation resolves to its camera, source time, view and version. Reading an earlier snapshot after later changes must give identical evidence. | Replay incidents with real occlusion and independent camera start times. |
| Speed and hardware | Measure end-to-end latency, throughput, memory, backlog, gaps and power with all feeds active. Compare full-frame and region updates on identical timestamps. | Measure two or three reference devices and select one. Mac development timings cannot pass the hardware gate. |
| Training workflow | A small run records the code revision, data hashes, settings, runtime and scores. Export and replay through ONNX on a known clip. | Implement and verify the training workflow before a long run. No owner footage leaves the owner's machines. |

## How to read the audit

The report counts event annotations, source windows and fall annotations separately. Falls can also be incidents. Count gaps use confirmed annotations only and represent a minimum amount of work. Real-episode deduplication, label completeness and the owner's sign-off remain separate. A frame with a hidden joint keeps that joint unavailable. Unknown posture, missing camera height and unknown people counts remain explicit.

Group scores by place and split. Empty groups have no evidence. Keep development, training and held-out locations separate. A new source from a known location inherits its existing split. A training reservation alone grants no usage rights. Never tune on held-out results.

Run from the repository root with a fresh output path. The command verifies hashes, membership and review state. It can use both the original people-linked gym polygons and the later window-linked annotations. Supply an updated review queue if the benchmark changes.

```sh
D=runs/medical_layer/phase0
.venv/bin/python -B -m medical_layer.dataset.foundation_audit datasets/medical_layer/benchmark "$D/foundations/recheck.json" \
  --categories "$D/level1/categories.json" --categories "$D/surface/categories.json" \
  --queue "$D/surface/queue.json"
```

The [current audit](../../runs/medical_layer/phase0/foundations/foundation.json) measures inventory. A passing inventory check cannot establish model accuracy. The owner confirms the benchmark and labels, the three-clip comparison and the reference device before closing Phase 0.
