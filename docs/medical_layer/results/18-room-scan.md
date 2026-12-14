# 18 · What changed in the two views? · 14 December 2026

**Phase 0 development review.** Frame accounting passed. The two cameras must keep separate maps.
The new ground filter passed six controlled obstructions but leaves too little usable area for
automatic floor mapping. Keep it experimental. No model training, live logic, alerts or product HUD changed.

[Interactive layer review](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/review.html) ·
[Paired video](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/review.mp4) ·
[Source measurements](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/scan.json) ·
[Lossless masks](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/layers.npz)

Open the local HTML next to the MP4. Choose **Isolate** and turn on just one layer. Arrow keys step
by 100 ms. The labels above the two images show the original frame and recorder receipt time.
Peak links jump to a nearby sample. The exact frame peaks are in the JSON. All media stays on site.

## What to inspect

| Time | Why it matters |
|---|---|
| [3.6 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-36.jpg) | Same reference time as result 17. Kreo frame 215 and MacBook frame 107. Neither image is assumed empty. |
| [14.6 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-146.jpg) to [14.9 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-149.jpg) | The Kreo view fails its comparison, then reaches its largest recent change. |
| [31.1 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-311.jpg) | The lower camera marks 35.07% as settled change. The higher one withholds comparison and leaves 99.28% unknown. |
| [64.6 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-646.jpg) | The Kreo reference fails again. Keep the MacBook evidence separate. |
| [73.2 s](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-732.jpg) | Little recent change, but 11.72% and 2.78% respectively differ steadily from setup. Neither view supplies ground here. |

![Kreo view mismatch and withheld evidence](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-646.jpg)

## Timing and visibility

The confirmed map binds device, position, video, dimensions, count and timing log. Both hashes per
stream were checked again. The shared recorder clock orders receipts. Exposure synchronisation remains
unmeasured. Every source frame is decoded. The scan preserves per-frame brightness, contrast, exact
black/white fraction, Laplacian variance as a sharpness proxy, comparison timestamp, raw change,
median luminance shift and residual change at 320 × 180. The first frames without history are unavailable.

| One home, development only | Kreo, higher | MacBook, lower |
|---|---:|---:|
| Decoded / logged frames | 4,594 / 4,594 | 2,297 / 2,297 |
| Frames with roughly 100 ms of history | 4,587 | 2,294 |
| Largest recent difference | 27.36% at 14.849 s | 35.52% at 76.542 s |
| Groups of high change | 21 | 24 |
| 10 Hz masks | 765 | 766 |
| Mean unknown area | 69.47% | 58.15% |
| Mean quiet match | 20.36% | 32.33% |
| Mean recent change | 6.17% | 7.44% |
| Mean settled change | 3.95% | 2.08% |
| Ground draft ticks before / after extra checks | 357 / 175 | 52 / 12 |
| Mean retained ground area | 0.048% | 0.001% |

A group links frames with at least 10% recent change separated by at most 250 ms, breaking at
missing comparisons. These are review shortcuts. Do not add the cameras' counts or interpret
a group as an event. The 10 Hz replay uses the newest available source at each tick, starting
with only the MacBook. It has 766 frames including time zero. The final source receipts can
fall after the final review tick. All 1,531 source selections and embedded masks were checked.

Amber means the grayscale difference exceeds 20 levels after a bounded global correction.
Median offsets over the short comparison ranged from −1 to +1 and −3 to +2 respectively.
No existing textured tile met the uniform-lighting test. Shadows, exposure, focus and obstruction
can all affect the result. No person, object, obstruction cause or camera fault is identified.

Blue and violet require ten recent samples, a consistent reference check and a usable per-view
alignment. Blue matches the setup picture within ten levels in every channel. Violet requires
separated colour ranges across both windows by more than 20 levels in at least one channel
with a coherent 5 × 5 core. Both require low within-window variation. A stationary person
can meet these rules. A same-colour obstruction can evade them. Mint is a further restricted
subset of the quiet matches. Every other cell stays unknown. View resets clear recent history.
No cells are filled from a different camera or from a previously visible surface.

## Shared geometry fails

There were 73 one-second checks per camera including the reference itself. Across the 72 later
checks, the MacBook was consistent 72 times. Kreo had 63 consistent, five uncertain and four
changed results at 12.6, 14.6, 62.6 and 64.6 s. Those four had median displacements of
5.1 to 8.1 pixels and fitted image magnifications of about 1.0% to 2.0% above setup.
These are image measurements. No physical movement or lens operation is established.

64 looks including setup had consistent views on both sides. Match locations had to recur in
at least three distinct looks, within four pixels at both ends. Fit on the first half of
the take and test on the second. Eleven of 31 early landmarks supported a plane. Ten of 32
later ones agreed, covering only 0.945% and 0.330% of the two images against a 3% minimum
in each. **Zero of 13 new locations supported it.** Reobserving the same small cluster would
overstate the result. No full calibration target was found. Camera heights, scale, common floor
area, distances and cross-camera associations remain unknown.

## Withdrawal experiment

Repeat the two actual setup frames. Cover a 24 × 24 cell patch for 13 observations with
controlled per-channel changes of 7, 14 and 45 levels. Direct changes towards the middle of
the range, allowing different signs in adjacent pixels and channels. Each patch intersects
524 Kreo or 360 MacBook candidate cells. These are unlabelled candidate regions.

The first method left 42 Kreo cells visible at the smallest step. A margin left four.
Taking the absolute grayscale difference before resizing still left four. Taking **absolute
differences per colour channel at source resolution before averaging** removed all leaks.
Require three fresh confirmations before a ground cell returns. On six trials, zero tested
cells were marked ground during the obstruction, starting with its first observation.
First partial returns took 0.2, 0.2 and 0.4 seconds on Kreo and 0.4, 0.4 and 1.1 on MacBook.
A 12-pixel shift, +25 illumination step and blackout on each setup image produced zero
ground or settled-change cells during injection. The controlled check supplies the view
comparison at the change itself. It cannot measure the delay of the sparse live check.

![Coverage loss on the higher view](../../../runs/medical_layer/phase0/room-20261214-170417-524865/analysis/tick-311.jpg)

## Reproduce locally

The final five-second trial preceded the 76.54-second run. Analysis took 21.84 s on the
development Mac excluding review rendering. This full-history diagnostic retains sparse
features and masks in memory. It has no real-time or reference-device pass. One home,
no reviewed object outlines and no held-out site or person scores. Work was bounded to
a 15-minute development experiment. The existing FFmpeg executable encodes the local video.
No packages or weights were downloaded.

```sh
T=room-20261214-170417-524865
D=datasets/medical_layer/surroundings/inbox/$T
P=runs/medical_layer/phase0/$T
M=$P/confirmed/camera-map.json
umask 077
.venv/bin/python -B -m medical_layer.dataset.room_scan "$D" "$M" "$P/trial-18" --seconds 5
.venv/bin/python -B -m medical_layer.dataset.room_scan "$D" "$M" "$P/recheck-18"
.venv/bin/python -B -m medical_layer.dataset.room_review "$D" "$M" "$P/recheck-18" --stills 36 146 149 311 646 732
.venv/bin/python -B -m unittest discover -s tests/medical_layer
.venv/bin/python -B -m unittest tests.test_medical_layer_boundary
```

158 medical layer tests and one boundary test passed, including the local recorded controls.
Full video decode passed. A synthetic browser test exercised jumping, isolation, stepping
and playback. The next experiment should compare real, reviewed outlines during one
obstruction and one lasting change. Measure the lost area and missed changes before
adopting a less restrictive rule. Keep camera fusion disabled.
