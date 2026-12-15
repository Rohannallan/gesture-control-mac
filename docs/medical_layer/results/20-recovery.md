# 20 · Automatic reference selection and camera recovery · 16 December 2026

**Phase 0 lab result.** Two fixed cameras found their own appearance references without
a manually selected frame. Losing one feed left the other camera’s output unchanged on
this recording. Keep this experiment offline. The loss of ground coverage on Kreo and
slow returns still need work. No physical camera was disconnected.

[Private 39.9-second review](../../../runs/medical_layer/phase0/room-20261214-170417-524865/recovery/review.mp4) ·
[Measured states and mask hashes](../../../runs/medical_layer/phase0/room-20261214-170417-524865/recovery/report.json) ·
[Previous visibility study](19-visibility.md)

The upper pictures in the review show the test inputs. Each pair of strips compares the
clean recording with the injected replay. Green indicates a ground proposal, blue a usable
view with no ground proposal, amber a wait for evidence and red an unavailable view.
A white underline marks the injected interval. The source clock jumps between tests.

## Automatic setup

Use 10 checks per second on the recorded receipt clock. Keep only the most recent
available source frame at each tick. Each view needs an uninterrupted second in one
camera epoch, low recent change, at least half the 48 image tiles stable and distributed
corners that match in both directions between the ends of the window. The test fixes
the first eligible reference in memory. It never uses a future frame to select it.
The reference can contain people. It supplies no distance or floor calibration.

| Home development take | Higher Kreo | Lower MacBook |
|---|---:|---:|
| Selected tick | 4.3 s | 3.8 s |
| Source frame, zero based | 258 | 114 |
| Stable tiles | 46 / 48 | 46 / 48 |
| Ticks with usable image comparison | 249 | 518 |
| Ticks with any ground proposal | 183 | 367 |
| Ticks with unverified reference | 149 | 0 |
| Ticks collecting fresh history | 325 | 210 |

There were 766 scheduled ticks per view. Kreo had no first frame at time zero.
The other 765 Kreo and 766 MacBook observations have exact source timestamps.
A usable image comparison says nothing about object identity or whether the
ground proposal is correct. The home point review is still unscored.

## Fault test

Run the take clean, with only Kreo affected, only MacBook affected and both affected.
One run contains nine windows per affected camera. Every affected tick returned
no map, ground draft or recent ground evidence, starting with the first injected
observation. The 1,532 unaffected camera ticks exactly matched their clean
counterparts, including hashes of the cell maps and appearance histories.
Timing measurements are excluded. Both affected streams matched their respective
single-camera fault runs, too.

The table counts each camera and window once. Times in seconds start at the first
scheduled tick after the fault. A dash means the result was still absent at the
next test or end of recording. It does not mean zero delay.

| Source start | Test input | Kreo view | Kreo ground | MacBook view | MacBook ground |
|---|---|---:|---:|---:|---:|
| 4.7 s | No frames | 2.3 | 2.5 | 2.3 | 4.6 |
| 11.5 s | Horizontal shift of 3 px | 2.2 | 5.0 | 0.9 | 1.1 |
| 17.4 s | Exact repeated image | 1.6 | 1.8 | 0.9 | 1.1 |
| 21.8 s | JPEG repeats at three quality settings | — | — | 0.9 | 1.1 |
| 24.0 s | Black image | 3.4 | 7.2 | 0.9 | 1.1 |
| 42.3 s | Black image | 2.6 | 2.8 | 2.1 | — |
| 47.0 s | Horizontal shift of 48 px | 0.9 | 2.4 | 0.9 | 1.1 |
| 57.6 s | 1% zoom | 1.9 | 8.8 | 0.9 | 1.1 |
| 73.3 s | 5% zoom | 0.9 | — | 0.9 | 1.1 |

The 48 px shift lasted 2.5 seconds. Each other interruption lasted half a second.
Of 18 camera windows, 15 had an active ground proposal immediately beforehand.
The other three test withholding and recovery only. The view returned in 17 windows
and a ground proposal returned in 15. Ten fresh observations are needed for an image
comparison. Ground requires three fresh checks including the first comparison.
The original picture remains available only to check alignment and appearance.
The system does not silently accept a new camera angle.

![Recompressed repeats on the lower view](../../../runs/medical_layer/phase0/room-20261214-170417-524865/recovery/tick-218.jpg)

![Both cameras lose alignment during the final zoom](../../../runs/medical_layer/phase0/room-20261214-170417-524865/recovery/tick-733.jpg)

## Failures that changed the method

- Requiring raw corner matches alone withheld 326 MacBook checks. Dividing the
  corner budget across quadrants alone withheld 328. A second check on local
  detail when raw matches fail recovered those 328. A highly repetitive background
  might still match the wrong position.
- The first repeat detector allowed ground on 53 of 64 recompressed frozen
  samples per camera. The first coarse-grid correction also rejected a genuine
  quiet synthetic sequence with small noise. The final check compares both
  a 40 × 24 grid and 320 × 180 detail. The replay alternates JPEG qualities
  93, 94 and 95. All 128 repeated samples were withheld. Static scenes and
  different encoders need more testing. This check signals a possible repeat.
- Counting stationary corners without testing the overall movement allowed
  three MacBook ground drafts under a 3 px shift. Rejecting median point
  displacement above the existing tolerance stopped those leaks. The cost was
  a drop from 253 to 183 Kreo draft ticks and a rise from 73 to 149 unverified
  Kreo checks on the clean recording. The two-camera regression covers 64
  samples per camera for each of the compressed freeze and 3 px shift.

## Limits and next checks

One home development take supplied the settings and the tests. No held-out
installation or person scores exist for these changes. This cannot establish
live availability, real exposure synchronisation, body camera performance,
person tracking, emergency recognition or alert delivery. A permanently changed
view needs a separate setup. The next measurement should isolate Kreo’s long
recovery intervals, then test actual interruptions on an independent take.

The Kreo interval from 58.1 to 66.9 s had no ground in the clean run either.
Both runs had 22 unverified, 59 settling and seven observed ticks in that interval.
The full 8.8 s wait cannot be attributed to zoom. There were separate losses after
interruptions. From 22.3 to 24.0 s Kreo lost two available ground ticks. From 42.8 to
47.0 s MacBook lost seven. From 73.8 s to the end Kreo lost ten.

![Three-pixel shift test](../../../runs/medical_layer/phase0/room-20261214-170417-524865/recovery/tick-115.jpg)

## Reproduction

Use fresh output paths on this machine. Eight seconds of the paired recording
preceded the full replay. Each sample is the newest received source picture
available at the review tick. Repeated inputs keep the frozen frame index and
the advancing simulated receipt time separately. A frame loss has no receipt
or image. The masks stay local and the report keeps their SHA-256 hashes.
The diagnostic movie uses FFmpeg and shows selected windows at original speed.

```sh
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
PY=.venv/bin/python
umask 077
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$P/short-20" --seconds 8
"$PY" -B -m medical_layer.dataset.fault_replay "$D" "$M" "$P/recheck-20"
"$PY" -B -m medical_layer.dataset.fault_review "$D" "$M" "$P/recheck-20"
"$PY" -B -m unittest discover -s tests/medical_layer
"$PY" -B -m unittest tests.test_medical_layer_boundary
```

## Processing cost and verification

The final clean pass processed 76.54 s of source time in 22.14 s including
decoding and hashing, with the two streams running concurrently. The three
injected passes took 16.76, 4.60 and 19.13 s on the development Mac. Timing
varied substantially between runs. Per-camera update times below exclude decode,
hashing, capture, display and encoding.

| Clean replay | Median | p95 | Maximum |
|---|---:|---:|---:|
| Kreo | 21.25 ms | 34.93 ms | 201.17 ms |
| MacBook | 26.69 ms | 37.22 ms | 206.48 ms |

Seven of 6,128 scheduled camera updates exceeded the 100 ms review interval.
Two were during clean startup and five during the Kreo-only fault run.
These are processing overruns in an offline loop. No live frame loss or
end-to-end alert latency can be inferred. Profile setup, steady-state tails and
queue behaviour under sustained load before making any speed commitment.

The two runs agreed on every recorded state, source index, timestamp and mask
digest across all 6,128 updates. Of those, 260 affected ticks comprise two runs
of the same 130 camera and time combinations. All nine stills and all 399
H.264 video frames were checked. The suite passed 186 medical layer tests and
one boundary test within this 15-minute active engineering experiment. No
reference hardware gate was attempted.
