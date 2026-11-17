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
