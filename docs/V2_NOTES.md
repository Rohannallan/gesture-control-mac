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

## Phases 1 and 2: signal frames, recorder and replay (17 November 2026)

The two phases share one commit: the frames have no use without something that carries them,
and the recorder had nothing to write without the frames.

### What changed

- `signals.py` defines the Level 1, 2 and 3 frames from `docs/v2/SIGNAL_SCHEMA.md` and their
  JSON form. `perception.py` now returns `HandDetection`s (image landmarks, world landmarks,
  handedness); `identity.py` turns them into `HandObservation`s. For now the one hand is
  always `hand_0`.
- `pipeline.py`: V1's per-frame path is now `HandPipeline`, unchanged inside. `Pipeline` takes
  a `RawSignalFrame` and returns the derived frame, the intent frame, each hand's control state
  and the commands.
- `derive.py` computes the first derived values (control point, the two pinch ratios, hand
  scale). The rest are `None` until Phase 6.
- `intent.py` reports only what the V1 recognizer has confirmed. Confidences are 1.0 or 0.0
  until Phase 9.
- `recording.py` writes session folders (manifest, `signals.jsonl.gz`, `annotations.jsonl`)
  from a background thread behind a bounded queue. `replay.py` replays from the raw frames and
  `--verify` compares the result with what the live run wrote.

### Evidence that V1 behaviour is unchanged

- All twenty recorded-session baselines in `tests/fixtures/expected/` pass without being
  regenerated.
- All sixteen of the owner's V1 recordings (about 35,000 frames) were replayed with the code at
  `v1-complete` and with this code. Every gesture state, button event, scroll and cursor
  position is identical.
- Live start check, 9 s, no hand: 27.6 processed frames per second, hand model median 7.6 ms
  (V1: 28.8 and 7.7). A recording made during it replays with 0 differences and 0 dropped
  records.
- 280 tests pass (245 before; test changes are listed below).

### Departures from the V2 documents

- **`RawSignalFrame` has a `processed_timestamp_ns`.** The schema lists only the camera's
  source timestamp, but the technical contract (section 3) asks for both, and V1's gesture
  timing has always run on the time the hand model returned. Replay needs it to be exact.
- **`Landmark` is a named tuple, not a dataclass.** It is immutable either way, and hundreds
  are created per frame.
- **Numbers are recorded in full, not rounded.** V1 rounded to five decimals. Full precision
  means a replay starts from exactly what the live program used, which is what makes
  `--verify` exact. It costs disk space: expect a few megabytes per minute.
- **Level 2 replay (derived → intent) is not built yet.** It comes with Phase 9, when the
  intent rules have something to decide.
- **The camera's nominal frame rate is recorded as the camera reports it.** On the
  development Mac that is 15, although it delivers about 29. It is metadata only.

### Changes to existing tests

- **Time is whole nanoseconds.** The pipeline now runs on `processed_timestamp_ns / 1e9`, live
  and in replay, so both see the same clock. One scripted test moved by a frame:
  `test_a_pinch_still_held_after_the_settle_time_does_start` expected a pinch to start 17
  frames after a hand came back; it is now 16. Fifteen frames at 30 FPS are exactly 0.5 s, and
  in V1 the test clock's floating-point rounding left that frame at 0.49999999999997 s, just
  short of the settle time. No recording is affected, because real timestamps do not sit on
  the boundary.
- `test_depth_estimated_world_landmarks_are_not_exposed` became a test that world landmarks
  are carried separately and that no gesture, tracking, interaction, pipeline or mapping code
  reads them. V2 records them for analysis; the 3D pinch reading stays rejected for control.
- The V1 recorder tests were replaced by tests of the session recorder. V1 files are still
  loaded, and that is still tested; V1 files are no longer written.
- A camera stall is recorded as a `camera_stall` line, not as a frame with no hand.
