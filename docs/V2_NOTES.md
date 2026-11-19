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

## Phases 3 and 4: two hands and one cursor owner (17 November 2026)

One commit again: two tracked hands with no rule for which one drives the cursor would have
left the program in a state nobody should run.

### What changed

- The hand model is asked for up to two hands (`MAX_HANDS = 2`).
- `identity.py` gives each detected hand one of two tracks, `hand_0` and `hand_1`:
  - a hand that was seen within the last 0.1 s stays with its track by position alone;
  - a track not seen for longer than that, but within 0.5 s, is picked up again by left or
    right first and position second (crossing hands hide each other, and come back on the
    other side);
  - after 0.5 s a track keeps only the memory of which hand it was, so a hand that returns
    gets its own track back.
  The order the hand model lists hands in is never used.
- `identity_confidence` is defined in `HandIdentities._confidence`: 1.0 for a new track or an
  uncontested one; reduced by `speed limit / speed needed` after a jump no hand could make;
  reduced to `1 - this distance / the other track's distance` when the other track was nearly
  as close, unless left and right tell the two apart.
- `Pipeline` holds one `HandPipeline` (recognizer, pointer, controller) per track, so no
  gesture state is shared. Only the owner's controller is switched on.
- Ownership: the first hand in view takes the cursor. It keeps it while in view and through
  any absence up to `HAND_GONE_S` (0.5 s, the V1 value for "the hand has really gone").
  Then its controller is switched off, which releases anything held, and only after that can
  the other hand take over. There is no way to take the cursor from a hand that is in view.
- The preview draws both hands (the owner in colour, the other grey, each with its track
  name) and has a new `tracks` line: hand count, owner, handovers, and for each hand its
  left/right reading, identity confidence and mode.

### Evidence

- 314 tests pass. The twenty recorded baselines are unchanged, and all sixteen V1 recordings
  still replay identically to `v1-complete`.
- Every frame of every one-hand fixture, run through the identity tracker, is `hand_0`.
- The jump limit (`MAX_HAND_SPEED = 8` frame heights per second) is from data: across the
  sixteen V1 recordings the fastest palm movement between consecutive frames was 4.1, and
  99.9% were under 2.6.
- Speed, no hand in view, measured back to back on the same minute: `v1-complete` 17.7
  frames per second, this code 17.7; one-hand model 17.3, two-hand model 17.7. (Every figure
  was lower than Phase 0's 28.8 because the camera itself was delivering about 18 frames per
  second at the time, on battery at 03:00. Speed comparisons are only meaningful back to back.)

### Not yet measured, because it needs a hand in front of the camera

- **The cost of looking for a second hand while one is in view.** With `MAX_HANDS = 2` the
  hand model keeps searching for the other hand. Set `MAX_HANDS = 1` in `config.py` to get
  exactly the V1 model and compare `infer` and `frame->cursor` in the preview.
- **Whether the hand model ever reports one real hand twice.** MediaPipe removes overlapping
  detections itself; nothing more is done here until a recording shows it is needed.
- **Crossing hands.** The rules above are tested on scripted hands only. `HANDEDNESS_CONFIDENT`
  (0.8) and `TRACK_FRESH_S` (0.1 s) are starting values with no recording behind them.
- **Left and right.** The image is mirrored before the hand model sees it, which is what
  MediaPipe expects, so "Right" should be the user's right hand. To be confirmed live.

### Decisions the documents left open

- **A hand taking the cursor needs no pointing pose.** The scope says "first valid
  pointer-intent hand". V1 moves the cursor for any visible hand, and requiring a pose would
  have changed one-hand behaviour, so any detected hand qualifies. Both hands appearing on
  the same frame: the lower track wins.
- **The hand that does not own the cursor does nothing.** Its pinches and scrolls are
  recognized and recorded but send no events. The contract allows a second-hand scroll only
  "if conflict testing proves it safe", and there is no such test yet.
- **A hand that takes over mid-pinch does not click.** The press edge happened while it did
  not own the cursor. This is V1's behaviour when control is switched on mid-pinch.
- **`detection_valid` is always true.** Only detected hands are put in a raw frame; a track
  with no detection is simply absent from it.
- **An implausible jump with no alternative keeps the track.** With one hand in view and no
  other track to explain it, V1 treated the hand as the same hand, so V2 does too and lowers
  `identity_confidence` to say so. If the hand also reads as the other hand, it gets the
  other track.

## Phase 5: head perception (17 November 2026)

### What changed

- `perception.FaceLandmarker`: MediaPipe Face Landmarker for one face, with the facial
  transformation matrix on and expression output (blendshapes) off. The model file is
  `models/face_landmarker.task`; the README has the download command. If the file is
  missing the program says so and runs without head tracking.
- `head.LatestHead` runs the face model on its own thread. The control loop offers each
  frame and reads the newest result; neither call waits. A frame is taken at most every
  `HEAD_INTERVAL_S` (0.06 s, about every second camera frame).
- Each raw frame carries the newest `HeadObservation` and the time it took. `derive.py`
  turns it into yaw, pitch, roll, head centre, relative distance, their rates of change and
  `facing_screen_confidence`. `head_age_ms` says how far behind the frame the observation is.
- A new `head` line on the preview: the three angles, facing score, distance and age, or why
  there is no head (`off`, `no face`, `FAILED`).
- Nothing in the control path reads the head. A test checks the commands are identical with
  no head and with a head turned 60 degrees away.

### Evidence

- 343 tests pass. All sixteen V1 recordings still replay identically to `v1-complete`.
- Speed, back to back, no hand in view: hand model median 10.9 ms with head tracking off,
  10.5–10.9 ms with it on (every 0.06 s and every frame alike); processed frames per second
  17.0–17.8 either way. The face model itself took about 7 ms per frame, on its own thread,
  and usually finished before the hand model did, so the head observation was from the same
  frame (median age 0 ms, at most 60 ms).
- A live recording with head tracking on replays with 0 differences.

### Not yet verified, because it needs someone to turn their head on purpose

- **Which way is positive.** `derive.head_pose` states it: yaw positive toward the right of
  the mirrored preview, pitch positive up, roll positive anticlockwise in the preview. The
  maths is tested against constructed matrices; that MediaPipe's matrix uses the axes its
  documentation says is not. The Phase 5 gate ("pose directions correct") is the owner's to
  close: turn left and right, nod, tilt, and read the `head` line.
- **The turned-away angles** (`HEAD_YAW_AWAY_DEG` 45, `HEAD_PITCH_AWAY_DEG` 35) are starting
  values. The camera sits above the screen, so looking at the middle of the screen probably
  reads as a few degrees of downward pitch; a neutral offset may be needed.

### Departures from the V2 documents

- **Five face landmarks are kept, not 478.** Nose tip, forehead, chin and the two sides of
  the face, in the order given by `perception.FACE_KEY_POINTS`. They are enough for the head
  centre and apparent size; the pose comes from the matrix. Keeping all 478 would add about
  10 KB to every recorded frame and work to every frame for no present use.
- **The catch-all in the head thread.** `LatestHead` catches any exception from the face
  model, keeps it in `.error`, shows it on the preview and prints it at exit. That is what
  "head failure does not disable hand control" requires at a thread boundary; nothing is
  hidden.

## Phase 6: Level 2 signal extraction (17 November 2026)

### What changed

`derive.py` now fills in the rest of the derived frame. It reads raw landmarks only, never
the smoothed pointer, so it is the analysis path of `docs/v2/CONTROL_VS_ANALYSIS.md`.

Per hand, from the index knuckle's position in screen fractions (the "control point"):

| Signal | Definition |
|---|---|
| velocity, speed, direction | Change of the control point since the previous frame, per second |
| acceleration | Change of that velocity, per second |
| directional persistence | Net distance moved over the last 0.5 s divided by the path length: 1 for straight travel, near 0 for motion about one spot |
| hand scale, relative distance | Wrist to middle knuckle in frame heights, and its inverse |
| approach velocity, approaching, receding | Least-squares growth of apparent hand size over 0.5 s, as a fraction per second; the two flags are beyond ±0.4 |
| micro-motion RMS, X and Y RMS, peak to peak | What is left of the last 1 s of control points after a straight line is fitted and removed |
| stability radius | The distance 90% of that residual stays within |
| dominant micro-motion frequency | Largest peak of the residual's spectrum, in steps of about 1 Hz up to 15 Hz |
| finger extension | Fingertip farther from the wrist than the finger's middle joint |

Two hands: distance apart (frame heights) and its rate, motion synchrony (cosine of the two
net movements over 0.5 s), moving-together score, and whether both read as pinched.

A window must be 80% full and hold at least 8 frames, and tracking must be unbroken (no gap
over 0.1 s), or the signal is `None`.

### Evidence

- 379 tests pass. The new ones use trajectories with known answers: a still hand, small and
  large oscillations, steady travel, travel with an oscillation on top, uneven frame times,
  a single-frame glitch, hands closing, parting and moving together.
- All sixteen V1 recordings still replay identically to `v1-complete`: the control path
  does not read any of this.
- Cost: about 0.09 ms per frame with a hand in view.
- The approach threshold is from data: across 28,000 half-second windows of ordinary use in
  the V1 recordings, apparent hand size changed by under 0.39 per second in 95% of them.

### Findings

- **Apparent hand size is a weak distance signal.** In ordinary use, with nobody moving
  toward the camera on purpose, it still changes by more than 26% per second in a tenth of
  all half-second windows, because turning the hand and pinching change the wrist-to-knuckle
  distance in the image. Experiment C should expect many false "approaching" readings.
- **The frequency estimate is coarse by construction**: one second at 30 FPS gives steps of
  about 1 Hz and nothing above 15 Hz.

## Phases 7 and 8: micro-motion isolation and full-screen mapping (17 November 2026)

Both phases are experiments whose gates need takes recorded for the purpose. What could be
done with the existing recordings was done; **neither gate is closed, and neither changed
how the cursor behaves.**

- **Phase 7.** `experiments/micro_motion.py` compares the V1 One Euro filter with an adaptive
  dead zone and a directional-persistence gate on the same raw pointer. On the 10 s of
  still-hand data that exist, the dead zone cut cursor jitter from 2.67 to 1.90 px for 0.4 px
  more lag; the persistence gate did no better than lowering the filter's cutoff and is
  rejected. The dead zone is not adopted: there is no take of small deliberate corrections,
  which is where a dead zone does harm. Full write-up and the three takes needed:
  `docs/experiments/micro_motion.md`.
- **Phase 8.** `experiments/screen_reach.py` measures where the pointer goes and where the
  hand is lost. Bottom and right are reached. The top and left edges were never approached
  in any recording, so nothing shows whether they can be. No mapping change is justified.
  Write-up and the one take needed: `docs/experiments/screen_reach.md`. A test now checks the
  camera-to-screen path is monotonic and continuous and reaches both edges, which any future
  mapping must keep.

The raw micro-motion is measured and recorded regardless (Phase 6), so the half of the
Phase 7 gate that says "raw micro-motion preserved" holds.

## Phase 9, first part: the scroll-exit rule (17 November 2026)

**The one deliberate change to V1 gesture behaviour in V2 so far.** After a scroll that ends
with the index finger on the thumb, a click cannot start until the index finger has been
seen open (`GestureRecognizer`, using the existing `PINCH_EXIT`).

Evidence, in `docs/experiments/scroll_exit.md`: across all sixteen V1 recordings it removes
1 of 363 presses, the known false click at 81.33 s of `accept_scroll`, and leaves every
other press and release identical to the frame, including all four deliberate clicks made
within 1.5 s of a scroll. A 5.5 s slice of that take is now a regression fixture. The twenty
earlier baselines are unchanged.

Not changed: loose drags. `docs/experiments/loose_drag.md` finds three faults with three
different causes, one example each, and no rule that is worth its cost.

From here on, "replays identically to `v1-complete`" means identically apart from that one
press and the three scroll frames after it.

## Phase 9, second part: intent confidences and replay from derived signals (17 November 2026)

### What changed

- `intent.Interpreter` gives every confidence in the intent frame a written definition: the
  plain average of whichever of five terms are available (`closed`, `closing`, `steady`,
  `active`, `facing`; defined at the top of `intent.py`). A term with no data is left out.
- A new `intent` line on the preview shows them.
- `replay --intent` (Level 2 replay) recomputes the intent frames from the recorded derived
  signals and control states alone and reports where they differ from the recording.

### What each rule is, and its standing

| Rule | Inputs | Standing |
|---|---|---|
| Scroll-exit protection | Index reading at the end of a scroll | **Kept, acts on control.** Evidence in `docs/experiments/scroll_exit.md` |
| Drag release robustness | Pinch margin, brief crossings | **Rejected.** `docs/experiments/loose_drag.md` |
| Intentional pointer motion | Directional persistence, stability radius | **Not adopted.** `docs/experiments/micro_motion.md`; needs three takes |
| Engagement | Tracked hand, recent activity, fresh head facing | Reported only. No recording to judge it on |
| Click and target-selection confidence | Pinch closure, hand speed, fresh head facing | Reported only. Needs Experiment B (head) |
| Incidental-action flag | Head fully turned away, hand just entered, pinch-like reading | Reported only. Needs Experiment B |
| Approach trend | Apparent hand size | Measured, used by no rule. Phase 6 found it weak; needs Experiment C |
| Two-hand coordination | Distance, synchrony | Measured, used by no rule. Needs Experiment D |

So the Phase 9 gate ("every retained rule has positive and negative recordings and
before/after metrics") holds for the one rule that acts. The reported-only rules are
candidates: they cannot affect the cursor, which tests check by comparing commands with the
head facing, turned away and absent.

### Recordings still needed (Experiments B, C, D)

- **B, head context:** clicks and scrolls made while looking at the screen; the hand coming
  in and out of view while looking away (talking to someone, reaching for a cup), marked
  with key `9`; a few clicks made while the head is moving.
- **C, approach:** ordinary clicks; clicks made after moving the hand toward the screen;
  moving toward the screen without clicking.
- **D, two hands:** both hands together, apart, alternating, both pinching, one still and
  one active, and crossing.

## Phase 10: global toggle (17 November 2026)

### What changed

- `hotkey.GlobalHotkey` listens system-wide for **Control+Option+Command+M** and counts
  presses; the control loop reads the count as each frame (or stall) arrives and toggles
  mouse control. Switching control off goes through the same release path as the `m` key.
- Recording is untouched by the switch: it carries on and notes the toggle.
- The listener is a listen-only Quartz event tap on its own thread. It cannot alter or block
  a key and it posts nothing. macOS shows such a listener every key-down; the callback
  compares the key code and modifiers with the shortcut and keeps only a count. A test
  checks the source has no posting, no character reading and no writing.
- The boundary test now reads: only `output.py` and `hotkey.py` use Quartz, and only
  `output.py` creates or posts events.

### Evidence

- 425 tests pass, including: off mid-drag releases exactly once and nothing more is sent;
  off mid-press before it is a drag also releases; the shortcut is noticed while the camera
  is stalled; recording continues; a refused listener leaves the program running.
- On the development Mac the listener starts (`available: True`) and shuts down cleanly.
- A live run with everything on (two hands, head, shortcut, recording) starts, stops on
  SIGTERM with exit 0, and its recording replays with 0 differences, at Level 1 and Level 2.

### Not yet verified live

- **Pressing the shortcut.** No key press was sent to test it, since that would type into
  whatever app the owner had in front. The Phase 10 gate ("works while another app is
  focused") is the owner's to close: with another app in front, press it; press it again
  mid-drag.
- The shortcut also reaches the app in front, because the listener cannot swallow it. No
  common app is known to use it.

### Speed under load

The last measurements were taken with the Mac heavily loaded (load average 18, a browser and
other apps busy). `v1-complete` itself fell to 10–12 frames per second with the hand model
at 45 ms. V2 measured 7–10. With the processor saturated the face model competes with the
hand model; on an idle machine the two measured the same (Phase 5). If the preview shows
`infer` rising with head tracking on, raise `HEAD_INTERVAL_S`, or remove
`models/face_landmarker.task` to switch head tracking off.

## Phase 11: acceptance — not started

Acceptance needs the owner in front of the camera. `docs/v2/V2_ACCEPTANCE_TEMPLATE.md` is
the form; `docs/V2_ACCEPTANCE.md` and the `v2-complete` tag come only after it is run.
What is open, in the order worth doing:

1. One-hand regression: point, click, double-click, drag, scroll. Should feel exactly as V1,
   except that a scroll no longer ends in a click.
2. `infer` and `frame->cursor` on the preview with a hand in view, against `MAX_HANDS = 1`.
3. The shortcut, from another app, including mid-drag.
4. Two hands: both in view, handover by lowering the owner, crossing; watch the `tracks` line.
5. Head: turn, nod, tilt and check the signs on the `head` line.
6. The takes for the experiments: `still_relaxed`, `still_shaky`, `small_corrections`
   (`docs/experiments/micro_motion.md`), `reach_all` (`docs/experiments/screen_reach.md`),
   and those for head, approach and two hands listed under Phase 9.

## First live take: a recorder fault, found and fixed (17 November 2026)

The owner reported the pointer flickering and recorded `flicker1` (about 125 s). The
recording holds only the first 78 s: the recorder's writing thread died there and said
nothing, so the part the owner pointed to ("at the end") was not saved.

- **Cause.** A pinch became a drag by moving 3% of the screen, not by being held 0.35 s.
  That comparison is on a NumPy number, so `dragging` became a NumPy boolean, which JSON
  cannot write. Every earlier drag in the take had started by time, which gives an ordinary
  boolean. The tests had only ever recorded drags that started by time.
- **Why it was silent.** The writer caught disk errors only. Any other error ended the
  thread with a traceback in the terminal and nothing on the preview; 1,156 later records
  were counted as dropped and 257 sat in the queue unwritten.
- **Fix.** `dragging` is now always an ordinary boolean, and the writer treats any failure
  as "recording stopped": it is shown on the preview's `REC` line and written to the manifest.
- **Tests.** A recorded drag that starts by moving (it fails without the fix), and a record
  the writer cannot write.

What the saved 78 s do show, for the flicker question:

- 29.8 frames per second, hand model 10.3 ms median with `MAX_HANDS = 2` and a hand in view:
  the first measurement of that, and no slower than V1's one-hand figure.
- "Left" was the owner's left hand and "Right" the right, as expected.
- A handover from the left hand (`hand_0`) to the right (`hand_1`) at 54.7 s, after 1.6 s with
  no hand. Three single frames where a second hand was detected; none moved the cursor.
- No back-and-forth cursor jump anywhere: no step over 40 px that returned within two frames.

So the flicker is not in the part that was saved. It has to be recorded again.

## The active region's right side moved in: 0.87 to 0.80 (17 November 2026)

The second deliberate behaviour change in V2, made with the owner's go-ahead after the
`flicker2` take. With the cursor at the right of the screen the far side of the hand was
outside the camera image, and the hand model flipped between two readings of the index
finger from frame to frame. Evidence, sizing and the before/after comparison are in
`docs/experiments/screen_reach.md`. Cost: 10% more cursor movement per centimetre of hand,
sideways only. Gestures are unchanged on every recording. To undo: `git revert` this commit.
This is the Phase 8 change; its gate still needs the owner's `reach_all` take.

## Second-hand scrolling (17 November 2026)

A change the owner specified after trying V2 ("V2 Patch: Secondary-Hand Concurrent
Scrolling", given in conversation). The state before it is tagged
`v2-before-second-hand-scroll`.

### The rule

| | Hand with the cursor | Other hand |
|---|---|---|
| Move, click, double-click, drag | yes | no |
| Scroll | yes | **yes** |
| Recognized and recorded | yes | yes |

### How

- `interaction.HandControlPermissions` (`can_move_pointer`, `can_click`, `can_drag`,
  `can_scroll`) with three fixed values: owner, secondary, and none (mouse control off). The
  controller's four output points each ask the one permission that covers them. Nothing in
  recognition reads permissions, and there is still one scroll implementation: both hands
  run the same `GestureRecognizer` and `InteractionController`.
- `Pipeline._grant` gives every hand the permissions of its role whenever ownership or the
  control switch changes. Any change of permissions releases a held button first.
- `Pipeline._choose_scroll_source`: one hand's scroll is sent at a time. The hand that is
  the source stays the source until its scroll ends (including through its grace period);
  with no source, the owner is taken first and the other hand second. Scroll commands from
  any other hand are dropped, never added.
- A hand does not take the cursor in the middle of its own scroll. If the owner leaves while
  the other hand is scrolling, the owner times out and releases as before, the scroll
  carries on with no owner, and the scrolling hand takes the cursor when its scroll ends.
- The intent frame has `active_scroll_source_track_id`; `scroll_intent_track_id` now names
  that hand. The preview's `tracks` line shows `scroll by hand_1 (second hand N)`.

### Decisions the specification left open

- **Sections 8 and 9 disagree** on whether the owner can take a scroll the other hand has
  already started. The specification's own recommendation is followed: it cannot.
- **Owner drag with second-hand scroll is allowed**, as specified, and untested against
  real apps.
- **No candidate-action layer was added.** The specification allows extending the existing
  gating, and the controller already had exactly four places where output is decided.
- **The new intent field is optional**, so recordings made before it still load, and
  `--verify` ignores a field a recording never had.

### Evidence

- 455 tests pass; 28 are new (`tests/test_second_hand_scroll.py`): permissions; second-hand
  scroll with the cursor still moving; identical scroll distance to the owner's for the same
  movement; roles independent of left and right; both scrolling (one stream, not doubled);
  the source lock, including through a blurred frame; second-hand click and drag suppressed;
  owner clicks identical while the other hand scrolls; owner drag with second-hand scroll;
  each hand vanishing; the post-scroll click guard surviving a change of owner; and a
  recorded two-hand session replaying with 0 differences at Level 1 and Level 2.
- The one test that asserted the old rule ("its scroll pinch does nothing") was removed and
  replaced by those.
- All sixteen V1 recordings replay identically to before the change, the 21 baselines are
  untouched, and the owner's `reach_all` take verifies with 0 differences.
- No new model, thread, frame copy or recognizer. The pipeline step costs about 0.1–0.2 ms
  per frame before and after.

### Known risk, to be measured live

A second hand resting in view can now scroll. A relaxed, half-curled hand often has the
thumb near the middle finger, which is the scroll pinch. The existing protections apply
(two confirming frames, the half-second settle on coming into view, no scroll without
vertical movement), but no recording says how often it will happen. The specification's
"secondary scroll false activations" metric is the thing to watch.

### Still needs the owner

The nine live tests and six recordings (A–F) of the specification. All are covered by
scripted two-hand sessions for now; none has been tried with real hands.

### To undo

`git revert <this commit>`, or `git checkout v2-before-second-hand-scroll` to look at the
state before it.

## Cursor events carry how far they moved, for games (19 November 2026)

The owner could click (shoot) in the FPS game Combat Master but not aim. Games that aim
with the mouse lock and hide the cursor and read only each event's movement amount
(`kCGMouseEventDeltaX`/`Y`). An event made from a position alone has those at 0, which is
what the program sent, so the game saw no movement.

`QuartzMouseOutput` now fills them in on every move and drag: the difference from the last
move or drag sent, in whole points, with the part under a point carried to the next event so
a slow hand still registers and the total always matches where the cursor went. Where the
cursor is sent is unchanged, so ordinary apps should behave as before. Five tests in
`tests/test_output.py`; no baseline changed (the harness records positions, not these fields).

The state before is tagged `v2-before-mouse-deltas`.

Not verified: whether Combat Master reads these events at all. A game that reads the mouse
hardware directly ignores any event a program posts, and nothing here could change that.

Limits that remain, from V1's design:
- The view stops turning when the hand reaches the edge of the active region, as a mouse
  does at the edge of its pad.
- The cursor holds still during a click pinch (V1's stable click), so aim freezes for the
  moment of a shot. With drag mode off a pinch is an instant press and release, so fire
  cannot be held; with drag mode on (`d`) it can, and aiming continues once the pinch has
  become a drag.

## Lag in a full-screen game: asking macOS not to slow the program down did not help (19 November 2026)

With deltas in place the owner could aim in Combat Master, but called it "very laggy" with a
smaller range than on the desktop. The `combat1` recording (133 s of play) shows why:

| | first 10 s (before the game) | 30–80 s and 120–130 s (playing) |
|---|---|---|
| frames processed per second | 29 | about 7 |
| time between frames | 33 ms | 145–148 ms |
| hand inference | 8 ms | 47–49 ms |
| rest of the loop | 25 ms (mostly waiting for the camera) | 106–108 ms |
| camera frame's age when inference starts | 0 ms | 17 ms |

The camera kept delivering 29.7 frames a second; the program skipped 2,678 of them. Every
part of the program slowed down about six times, not only the model, which is how macOS
treats an app whose windows are covered (App Nap, and background priority that can move it to
the slower cores). At 7 frames a second, the cursor moves in steps of up to 195 points (90th
percentile) about every 145 ms, which is the lag. The smoothing filter is not a large part of
it: during fast movement the filtered pointer trailed the raw one by a median of 13 points.

The change: at start-up the program declares a user-initiated, latency-critical activity
(`NSProcessInfo.beginActivityWithOptions_reason_`), which exempts it from App Nap and keeps
it at the priority of work the user is waiting on. The state before is tagged
`v2-before-stay-awake`.

Result: rejected and removed. The `combat2` recording, made with it in place, is the same as
`combat1`: about 7 frames a second while playing, hand inference 51 ms and 109 ms in the rest
of the loop. App Nap and background priority are not the cause. `experiments/loop_timing.py`
runs the program with a stopwatch on each step of the loop, to find where the 109 ms goes.

The range: in `combat1` the raw pointer sat at the left or right edge of the active region
for 28% of the frames with a hand in view. At the edge the cursor stops, so the view stops
turning. A higher in-game sensitivity gives more turn per hand movement but cannot remove
the edge; that would need a new behaviour (for example, keep turning while the hand is held
at the edge), which has not been built.

## The cursor gets a thread of its own; the preview no longer holds it up (19 November 2026)

`experiments/loop_timing.py` timed each step of the loop with Combat Master running in front:

| step, ms per frame | before the game | playing |
|---|---|---|
| preview events (`cv2.waitKey(1)`) | 12–18 | **90–106** |
| hand model | 8–10 | 33–51 |
| waiting for the camera | 9–12 | 0 |
| everything else together | under 3 | under 4 |

So most of the lag was the preview window: with a full-screen game in front, macOS took about
95 ms to service it, and because one loop did everything, the cursor waited for it every
frame. The owner also noticed pinches registering late. Same cause: a pinch must be seen in
two frames in a row, which at 7 frames a second is about 290 ms instead of about 70 ms.

The change, in `gesture_control/app.py`: the camera-to-cursor work (hand model, identities,
gestures, mouse events, recorder, status text) runs on a thread named `processing`. The main
thread keeps the preview, because macOS draws windows only from the main thread. They meet
in `LatestPreview`: the processing thread publishes each frame and goes on at once, and the
preview shows the newest one it has not shown, skipping any it fell behind on. Keys pressed in
the preview are acted on by the main thread while holding the lock that the processing thread
holds for each frame, so the pipeline, recorder and metrics still have one user at a time.
Quitting, a stop signal, a dead camera or an error in either thread all end in the same
cleanup, which stops the processing thread before releasing any held button.

Performance priority in AGENTS.md puts pointer latency above diagnostics; this is that rule.

Tests: the harness replaces `LatestPreview` with a lockstep version, so a key scripted for
frame i still lands after frame i and before frame i + 1, and every baseline and existing
test passes unchanged (460). `tests/test_preview_thread.py` adds six: the hand-over itself,
and a run whose first preview update takes half a second, during which the cursor still
moves on nearly every one of 41 frames, and quitting from it still cleans up.

The state before is tagged `v2-before-preview-thread`.

Verified live (owner, Combat Master, `loop_timing.py` second run): the processing thread made
18–28 cursor updates a second during play (mostly 22–28), against about 7 before. The hand
model took 38–45 ms an update and was nearly all of that thread's time. The preview, still
slowed by the game, updated about 10 times a second (waitKey about 94 ms), and no longer
mattered to the cursor. The owner: "it is better now".
