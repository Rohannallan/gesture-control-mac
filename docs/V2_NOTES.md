# V2 notes

What each V2 phase did, what was measured, and every place the implementation departs from
the V2 handoff documents in `docs/v2/`, with the reason. Newest phase last.

## Phase 0: freeze and branch (17 November 2026)

- `v1-complete` is at `732a63f`, the same commit as `main` and `v1`. The working tree was
  clean apart from the new V2 handoff folder.
- All 245 V1 tests pass (5.9 s).
- Branch `v2` was created from `v1-complete`. The tag was not touched.
- The V2 handoff documents were copied to `docs/v2/`. Its `AGENTS.md` was merged into the
  root `AGENTS.md` as a "V2 rules" section, so the V1 behaviour rules stay in force.
- `docs/v2/V1_BASELINE.md` listed five V0 values that V1 had changed (double-click window,
  scroll speed, active region, drag grace, hand-entry settle). It was corrected to match the
  code.

### V1 speed, the reference for later phases

Measured by running the V1 program for 10 s on the development Mac (MacBook Air, Apple M5,
built-in camera, 640×480), mouse control off, no hand in view:

| Measure | V1 |
|---|---|
| Processed frames per second | 28.8 |
| Hand model time per frame | median 7.7 ms, 95th percentile 9.1 ms |
| Camera frames skipped | 8 in 10 s |

No hand was in view, so this is the cost of searching for a hand on every frame. It does not
include the frame-to-cursor time, which needs a hand and mouse control on.
