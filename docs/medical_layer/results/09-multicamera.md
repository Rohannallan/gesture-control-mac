# 09 · Simultaneous cameras at one site · 13 December 2026

**Phase 0, offline experiment.** Independent replay and failure isolation worked on this take.
Kreo alignment is an open problem. Level 1 category accuracy and live operation remain untested.

[26-second review](../../../runs/medical_layer/phase0/multicamera/review.mp4) ·
[Local measurements](../../../runs/medical_layer/phase0/multicamera/audit.json).
The home footage stays local. Its part of the review shows only derived grids and times.

## Paired replay

After a four-second check, replayed the full 66.76 s take at 15 checks/s per camera, using
the latest frame available at each tick. Restored the two timing logs from the local archive.
Frame indices, counts, monotonicity and rates matched the take. Times record receipt by
one computer. Camera exposure times may differ. Other computers need clock alignment.

| Camera | Input frames | Rate | Checks with a map | Median / p95 compute |
|---|---:|---:|---:|---:|
| MacBook | 1,983 | 30 fps | 934 / 992 (94.2%) | 1.25 / 1.84 ms |
| Kreo | 3,997 | 59.9 fps | 664 / 1,001 (66.3%) | 1.34 / 2.27 ms |

Of 991 ticks with fresh samples from both cameras, 618 had two maps, 355 had one and 18
had neither. A map compares 48 regions with a recent reference. Availability says nothing
about category accuracy, incident visibility or overlap between views. CPU times above exclude
decoding. The paired replay took 2.06 s locally. Reference hardware testing remains open.

The first alignment check gave 933 and 648 maps respectively. Checking stationary features
across at least three image quadrants raised these to 934 and 664. Kreo still started 159
references, including 97 resets for weak alignment. A new reference requires three matching
checks and carries no previous labels. Thresholds are exploratory on this single home take.

![Difficult interval](../../../runs/medical_layer/phase0/multicamera/difficult.jpg)

## Failure tests

- Withheld Kreo for seconds 12–14 and shifted it 56 pixels during seconds 16–17. All 301
  MacBook results over 20 seconds matched the original. Kreo was stale at 13 s. Its grid
  returned 200 ms after each of the three transitions at 14, 16 and 17 s.
- Replayed two copies of each feed concurrently for 15 s. All 902 samples matched their
  respective originals. Four physical cameras still need a live throughput test.
- On MOT17-04 frame 421, hid a test marker and changed the scene before revealing it.
  Brightness alone missed its destination. Checking colour caught both locations. A uniform
  +22 exposure change caused no recheck. A 12-pixel shift left the exposed border unresolved.
  A synthetic reflection also flagged the region. The grid cannot identify a physical cause.

![Simulated outage](../../../runs/medical_layer/phase0/multicamera/outage.jpg)
![Reflection ambiguity](../../../runs/medical_layer/phase0/multicamera/reflection.jpg)

## Repeat locally from the repository root

```sh
D=runs/medical_layer/phase0/multicamera
.venv/bin/python -B -m medical_layer.dataset.site_replay datasets/medical_layer/own/2026-12-09-living-down-01 "$D/repeat.json" --hz 15
```

Use a fresh output name. The local trials.py and scene_controls.py scripts reproduce the
fault and marker controls using the original site.json and public frame. Next, measure
false resets against marked fixed and moved camera intervals on additional recordings.
