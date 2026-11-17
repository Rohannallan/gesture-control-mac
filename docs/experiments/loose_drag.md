# Experiment F: a drag that lets go and picks up again

**Date:** 17 November 2026 · **Code:** branch `v2` after Phase 8 · **Decision: REJECT (no change)**

## Hypothesis

A small state-aware release grace would stop a loosely held drag from releasing and
re-grabbing.

## Recordings

`accept_drag` (26 presses), `drag_window` (6), `drag_hand_leaves` (5), `accept_dragsafety`
(2). `experiments/loose_drag.py` lists every press held under 0.25 s or followed by another
within 0.4 s.

| Take | Pressed | Held | Index reading around the release | What happened |
|---|---|---|---|---|
| `accept_drag` | 24.83 s | 1.03 s | 0.27 0.28 0.31 **0.52 0.71** 0.25 0.68 0.35 0.64 | The reading swings between closed and wide open from frame to frame: tracking noise at that hand angle. Two frames above 0.50 end the drag, as designed |
| `accept_drag` | 28.07 s | 0.07 s | 0.18 0.20 0.22 **0.33** 0.17 0.26 0.22 | One frame at 0.33 ended a pinch 0.07 s old, before it counted as a drag and earned any tolerance |
| `accept_drag` | 57.23 s | 0.04 s | 0.17 0.19 0.28 0.35 0.46 0.50 | The fingers really opened: a quick click, not a fault |
| `drag_window` | 33.40 s | 0.93 s | 0.38 0.39 0.40 0.40 0.41 0.41 0.41 | The pinch loosened to 0.40 and stayed there; the 0.25 s grace ran out |
| `drag_hand_leaves` | 49.67 s | 0.10 s | 0.20 0.14 0.15 0.20 0.37 0.46 0.53 | The fingers really opened |

## Reading

Three real faults in 39 presses, each with a different cause and one example:

1. **Noise at a steep angle.** The same weakness as the known steep-angle click problem. A
   longer grace would not help: the reading is plainly open on alternate frames.
2. **A one-frame blip in the first 0.35 s of a pinch.** The fix is to require two open
   frames to end any pinch. V1 tried exactly that and rejected it: it delayed every release
   and made double-clicks inconsistent (`docs/V1_NOTES.md`). Not retried.
3. **A pinch held steadily at 0.40.** Keeping that alive means raising the release threshold
   for drags from 0.27 toward 0.45, which would make every drag slower to drop. One example
   does not justify it, and "do not make drag sticky" is the standing rule.

No single rule covers two of the three, and each candidate has a known cost. No change.

## What would reopen it

A take of ten or more deliberate drags held loosely on purpose, so the steady-loose case
(3) can be counted rather than inferred from one instance.
