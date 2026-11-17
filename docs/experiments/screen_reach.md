# Phase 8 measurement: reaching the whole primary screen

**Date:** 17 November 2026 · **Code:** branch `v2` after Phase 6 · **Decision: no mapping change yet**

## Question

Can every edge and corner of the primary display be reached without pushing the hand out
of the camera's view, with the active region V1 ended on, `(0.075, 0.075, 0.87, 0.72)`?

## Recordings

`edges_trial` is the only take made with the current active region. `accpept_pointer` and
`pointer_targets` were made with the older, larger region and are replayed with the current
one, so their screen positions are not where the owner was aiming.

## Results (`experiments/screen_reach.py`)

| Take | Pointer range, x | Pointer range, y | Hand lost | Frames within 3% of left / right / top / bottom edge |
|---|---|---|---|---|
| `edges_trial` (97 s) | 0.13 – 1.08 | 0.10 – 1.25 | 5 times | 0 / 13 / 0 / 392 |
| `accpept_pointer` (64 s) | 0.03 – 1.07 | 0.10 – 1.19 | 0 | 0 / 231 / 0 / 390 |
| `pointer_targets` (36 s) | 0.06 – 1.14 | 0.07 – 1.26 | 1 | 0 / 101 / 0 / 256 |

Corners within 3%: bottom-right only (12, 93 and 42 frames). Top-left, top-right and
bottom-left: none in any take.

## Reading

- **Bottom and right are reached**, with room to spare (the pointer goes past 1.0 and is
  clamped), and in `edges_trial` the hand was lost 5 times in 97 s.
- **The top and left edges were never approached in any recording.** The nearest was 3% from
  the left and 7% from the top. This does not show they cannot be reached: nobody was asked
  to try. With the region's left and top at 7.5% of the image there is no obvious reason they
  could not be, since the rest of the hand hangs below and to the right of the fingertip.
- So the one failure that was measured (bottom and right) was fixed in V1, and there is no
  measurement of any remaining failure. The plan says to measure before choosing complexity;
  a nonlinear edge mapping or a clutch is not justified by anything recorded so far.

## What is needed to decide

One take, mouse control on:

`reach_all`: move the cursor to each of the four corners, then the middle of each of the
four edges, then the centre, holding about two seconds at each. Then try to click a small
target at the very top (a menu bar item) and at the very bottom (a Dock icon).

Then: `.venv/bin/python experiments/screen_reach.py recordings/reach_all`

If any corner or edge shows no frames within 3%, or the hand is lost there, the smallest
fix is to move that side of `ACTIVE_REGION` inward, as V1 did for the bottom and right.
A nonlinear mapping is only worth considering if that costs too much precision in the centre.

The properties any mapping must keep (corners reached, monotonic, continuous, clamped) are
already tested for the current linear one in `tests/test_mapping.py`.

## Update, 17 November 2026: the right edge fails with the hand off the image (`flicker2`)

The owner reported the pointer flickering and recorded `flicker2`: 42 s, one hand, pointing
only, with the cursor near the top-right of the screen throughout (the corner no earlier
take had visited).

| Measure | `flicker2` | Same hand, other takes |
|---|---|---|
| Frames where the fingertip jumps over 30 px relative to the knuckle | 333 of 1057 (32%) | 3 of 5,282 |
| Median fingertip jump per frame, fingertip beyond 0.80 of image width | 31 px | about 1 px |
| Hand's rightmost point, as a fraction of image width | 1.00–1.10 in every frame | 0.73–0.84 median |
| How far the hand reaches right of the fingertip | 0.26 median | 0.15 median, 0.17–0.18 at the 90th percentile |

The hand was partly outside the right of the camera image for the whole take. The hand model
then flips between two readings of the index finger from frame to frame (fingertip left of
the knuckle, then right of it), about 110 px apart in the image, and the cursor follows.
Frame rate (29.5), identity (one track, confidence 1.0) and gestures (none fired) were all
normal: this is not a two-hand or a smoothing fault.

It is the fault V1 fixed for the bottom edge, on the right edge. The active region's right
side is at 0.87. A fingertip there puts the far side of the hand at 1.02–1.05 in its usual
pose, already outside the image.

**Applied on 17 November 2026, with the owner's go-ahead:** the right side of `ACTIVE_REGION` moved from 0.87 to 0.80.
That keeps the usual pose inside the image (far side at 0.95–0.98) at the cost of 10% more
cursor movement per centimetre of hand. To be confirmed with a `reach_all` take afterwards.
The reach of 0.26 seen in `flicker2` is not used to size the change: it was measured with
the hand already out of view, when the model is guessing where the hidden part is.

### What the change did to the recordings

- All sixteen V1 recordings: the same 362 presses and releases at the same times. Scroll
  totals differ by 2–3 px in two takes (of 1,014 and 1,362): the smoothing filter's speed
  estimate includes sideways movement, which is now 10% larger.
- All 21 baselines regenerated. Compared with the old ones: every gesture state, every
  button event and the frame of every cursor event is identical. Cursor positions moved by up
  to 88 px sideways on the 1000-point test display and under 1 px vertically; scroll totals
  moved by at most 1 px.

### Still to confirm live

The `reach_all` take described above: the right side should now be steady, and the left
side must still reach. If the top-right corner still flickers, the hand reaches further
right in that pose than in the others, and the 0.26 measured in `flicker2` was real.
