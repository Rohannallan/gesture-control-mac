# Experiment A: micro-motion and the pointer

**Date:** 17 November 2026 · **Code:** branch `v2` after Phase 6 · **Decision: MODIFY (not adopted yet)**

## Hypothesis

A stabiliser added after the V1 One Euro filter can keep more of the hand's small
involuntary movement out of the cursor, without making deliberate movement lag.

## Recordings

Existing V1 takes with a lot of pointing: `accpept_pointer`, `pointer_targets`,
`accept_tracking`, `edges_trial`, `single_clicks`, `accept_clicks`. 263 s of pointing in 51
unbroken runs. **None was recorded for this experiment**: the owner was moving between
targets, so only 295 frames (about 10 s) count as a still hand, and there are 9 departures
from rest. There is no intentionally shaky take and no take of tiny deliberate corrections.

## Method

`experiments/micro_motion.py`. The raw pointer of each run is fed to each candidate. A frame
is "still" when the raw pointer stayed within 1% of the screen of its one-second mean, and
"moving" when it travelled at least 5% of the screen in half a second with directional
persistence of 0.8 or more. Pixels are on the 1710×1112 display.

- **A** One Euro, min cutoff 2.5 Hz, beta 20: the V1 baseline.
- **B** A, then a dead zone whose radius is the hand's own wobble (90th percentile distance
  from its one-second trend, measured only while still) times a gain. The cursor holds
  inside the band and follows at its edge outside, so it never jumps.
- **C** A whose minimum cutoff slides down toward 0.8 Hz or 0.3 Hz as directional
  persistence falls.
- For comparison, A with a fixed lower minimum cutoff of 1.0 Hz.

## Results

| Candidate | Still jitter (px RMS) | Still drift (px) | Lag while moving (px) | Delay leaving rest (frames) |
|---|---|---|---|---|
| Raw pointer, no filter | 3.29 | | | |
| **A** One Euro (V1) | 2.67 | 4.40 | 6.1 | −1.00 |
| **B** dead zone × 1.0 | **1.90** | 2.53 | 6.5 | −0.78 |
| **B** dead zone × 2.0 | 1.75 | 3.07 | 6.9 | 0.00 |
| **C** persistence gate, 0.8 Hz | 2.49 | 4.20 | 6.1 | −1.00 |
| **C** persistence gate, 0.3 Hz | 2.42 | 4.12 | 6.1 | −1.00 |
| One Euro, min cutoff 1.0 Hz | 2.42 | 4.06 | 6.6 | −1.00 |

(The delay is relative to the raw pointer passing 5 px; negative means the cursor got there
first, which the filter's lead on a starting movement allows.)

A first version of B measured the wobble over every window, moving or not. Curved travel
then counted as wobble, the band grew, and the lag while moving was 90 px. Measuring only
while still fixed that. It is recorded here so nobody rebuilds it.

## Reading

- The raw micro-motion is preserved: the derived frame's `micro_motion_rms` and
  `stability_radius` come from raw landmarks and none of the candidates touches them.
- V1 already removes little of the still-hand jitter (3.29 → 2.67 px). It was tuned for
  responsiveness.
- **B × 1.0 cuts still jitter by 29%** (2.67 → 1.90 px) for 0.4 px more lag and a fifth of a
  frame more delay. That is the only candidate with a clear gain.
- **C barely helps** (7–9%), and no more than simply lowering the minimum cutoff. Rejected
  as not worth its complexity.

## Why it is not adopted

Ten seconds of still hand and nine departures are too little to change how the cursor
feels, and the risk of a dead zone is exactly what these recordings cannot show: a small
deliberate correction onto a small target being swallowed by the band. D (a state-aware
combination) is not justified until B is.

## What is needed to decide

Three takes, 30–40 s each, mouse control on, recorded with `--record`:

1. `still_relaxed`: point at one spot and hold the hand as still as is comfortable. Press `7`
   (hand_stationary) at the start.
2. `still_shaky`: the same, deliberately shaking the hand a little.
3. `small_corrections`: move between two small targets a few centimetres apart on screen
   (two adjacent toolbar icons), pausing on each. Press `6` (pointer_target) on each arrival.

Then: `.venv/bin/python experiments/micro_motion.py recordings/still_relaxed recordings/still_shaky recordings/small_corrections`

Adopt B if jitter falls on the first two and the cursor still reaches both targets in the
third without visible sticking.

## V3 fast reversals

The `flicker2` take shows 19 quick reversals in consecutive pointing frames using the
current V2 mapping. A reversal was counted when both steps exceeded 15 screen points,
returned within 36% of the shorter step, and took at most 160 ms. Blending 55% of the
previous sample into large reversals before One Euro smoothing reduced that count to 2.
This runs only in the unified profiles and only on the final pointing movement. Click,
drag and scroll still use the baseline filter. Their action counts matched on
`flicker2`, `reach_all`, `first_v3_take`, `two_hand_scroll` and `two_hand_transform`.
The other takes gained no rapid reversals by that measure.
