# Gesture Control Mac — V1.1 Post-Feasibility Technical Contract

**Status:** LOCKED for V1 implementation  
**Relationship to V0:** V0 is the behavioral reference implementation.

## 1. Goal

Build a maintainable V1 macOS gesture-control implementation from the proven V0 engine without losing the interaction behavior established during feasibility testing.

V1 is successful when the existing camera → hand → gesture → macOS loop remains reliable while the code becomes modular, testable, safe and suitable for continued open-source development.

## 2. V1 scope

### Included

- built-in Mac camera
- one hand
- primary display
- cursor movement
- single-click
- true macOS double-click
- drag
- vertical scroll
- local-only processing
- manual enable/disable control
- camera preview/debug visualization
- live metrics/diagnostics
- safe interaction reset on hand loss, camera loss, disable and exit
- centralized tuning values
- recorder for landmark sessions
- deterministic replay through the real gesture/interaction code
- regression tests using recorded sessions
- camera and Accessibility permission checks appropriate to the current Python/macOS runtime
- README/run instructions suitable for another developer

### Explicitly excluded

- external camera support
- camera-selection UI
- multi-camera fusion
- two hands
- multiple displays
- horizontal scroll
- face/head tracking
- eye/gaze tracking
- body tracking
- depth gestures
- custom gesture training
- cloud processing
- accounts
- telemetry
- analytics SDKs
- networking dependency
- application-specific gesture profiles
- user-created automation rules
- launch-at-login
- auto-update system
- Swift rewrite
- Apple Vision migration
- plugin architecture

## 3. Runtime stack

Use the validated stack unless the existing repo proves a slightly different installed package set.

- Python — keep the version currently used by the working `.venv`; do not upgrade merely for cleanliness.
- OpenCV — camera capture and debug preview, unless current V0 uses a more specific pattern.
- MediaPipe Hand Landmarker — one-hand landmark inference.
- Quartz/CoreGraphics via PyObjC — system mouse and scroll output.
- NumPy only where the current implementation genuinely uses it.
- Python standard library for threading, timing, data structures, serialization and CLI where practical.

### Dependency rule

Do not add a package unless the standard library/current stack cannot cleanly meet a V1 requirement.

No web framework, GUI framework, event bus, database or configuration library is required by default.

## 4. Architecture

Target responsibility flow:

```text
CameraCapture
    ↓ newest frame only
HandLandmarker
    ↓ normalized landmarks
HandTracker
    ↓ filtered / anchored pointer data
GestureRecognizer
    ↓ gesture facts
ScreenMapper
    ↓ screen-space positions
InteractionController
    ↓ input commands
QuartzMouseOutput
    ↓
macOS
```

Recorder/replay and diagnostics observe this flow but must not change its real-time behavior.

## 5. Suggested package structure

The coding agent must inspect the current repo first. Do not mechanically create every file if existing V0 code already has a clean equivalent.

A reasonable target is:

```text
gesture-control-mac/
├── gesture_v0.py                 # keep runnable during migration
├── src/
│   └── gesture_control/
│       ├── __init__.py
│       ├── app.py
│       ├── config.py
│       ├── capture.py
│       ├── perception.py
│       ├── tracking.py
│       ├── gestures.py
│       ├── mapping.py
│       ├── interaction.py
│       ├── output.py
│       ├── recording.py
│       ├── replay.py
│       └── diagnostics.py
├── tests/
│   ├── test_tracking.py
│   ├── test_mapping.py
│   ├── test_gestures.py
│   ├── test_interaction.py
│   └── test_replay_regressions.py
├── recordings/
│   └── README.md
├── docs/
│   ├── RESULTS.md
│   └── V1_NOTES.md
└── README.md
```

Prefer cohesive modules over one-file-per-class ceremony.

## 6. State ownership and concurrency

V0 already proved the correct real-time pattern: **newest frame wins**.

### Camera reader

A background camera reader may continuously capture frames but retains only the latest available frame.

Do not build an unbounded or FIFO processing queue.

### Processing loop

One processing loop owns mutable interaction state:

- filter state
- cursor-history state
- pinch confirmation counters
- click state
- double-click state
- scroll state/grace timing
- drag state
- last valid hand timestamp

Do not mutate these from multiple worker threads.

### UI/debug input

Keyboard/control changes may be communicated into the processing loop using the smallest safe mechanism already present in V0 (simple atomic/locked flags are sufficient).

No asyncio architecture is required.

## 7. Coordinate convention

Preserve V0’s working mirrored-camera convention.

Do not “clean up” coordinate flips unless tests prove the current convention is wrong.

All mapping logic must have one owner (`ScreenMapper` or equivalent). Do not duplicate camera→screen transformation in gesture or output code.

## 8. Perception

Use MediaPipe Hand Landmarker with:

- one hand maximum
- the same model/runtime configuration that passed V0
- 2D normalized landmarks for gesture measurements

Do not use world/depth landmarks for pinch classification.

V1 may expose a simple immutable landmark frame/value object to isolate MediaPipe-specific output from downstream logic.

Do not create a generic perception plugin system.

## 9. Tracking and cursor smoothing

Preserve the validated One Euro filter behavior:

- min cutoff baseline: 2.5 Hz
- beta baseline: 20

Normal pointer anchor: index fingertip.

Pinch-near anchor: the V0 knuckle landmark, using the existing V0 threshold/logic.

Do not replace the filter with EMA/Kalman/etc. unless replay + live measurements demonstrate an improvement.

## 10. Screen mapping

Preserve the centre-85%-to-full-primary-display mapping.

Active-region values must be centralized in config/tuning.

V1 supports primary display only.

Do not add multi-monitor coordinate logic.

## 11. Gesture recognition

Gesture recognition produces facts, not operating-system events.

At minimum expose the equivalent of:

- click pinch candidate/active/released
- middle finger clearance measurement
- scroll pinch candidate/active/released
- current pointer anchor choice
- relevant normalized distances

Preserve:

- click enter < 0.22
- click release > 0.27
- middle-thumb clearance > 0.55 for click
- scroll enter < 0.30
- scroll release > 0.45
- two-frame confirmation
- 0.25 s scroll dropout grace
- knuckle switch when either pinch < 0.40

Thresholds are starting values, not hard-coded magic numbers spread through the codebase.

## 12. Interaction controller

The interaction controller owns semantic behavior:

- pointer movement
- single-click
- double-click
- drag
- scroll
- control enable/disable
- safe reset

It must not contain MediaPipe calls or camera capture.

### Click position stabilization

Preserve V0 behavior:

- maintain sufficient recent cursor history
- on click, use the cursor position approximately 0.12 s before activation
- hold click location stable during the pinch

### Double-click

Preserve V0 behavior:

- window: 1.5 s
- spatial qualification: within 12% of screen according to current V0 semantics
- qualifying second click uses the exact first-click position
- output must continue to produce a true macOS double-click

### Drag

Preserve the currently working V0 drag semantics exactly during refactor.

Do not redesign drag from prose. Characterize the existing code with tests first.

### Scroll

Preserve V0 vertical scroll semantics and speed baseline:

- thumb + middle interaction
- vertical hand movement
- ~3000 px per screen-height hand travel
- 0.25 s dropout grace

## 13. Output layer

Only the output module may create/post Quartz mouse/scroll events.

The rest of the application produces plain input commands/state transitions.

This boundary must make the interaction layer testable without moving the real mouse.

## 14. Safety invariants

These are mandatory:

1. Taking the hand out of view must give normal mouse control back.
2. Disabling gesture control must stop synthetic input immediately.
3. Exiting the application must not leave any mouse button logically down.
4. Camera failure/disconnect/read failure must reset interaction state safely.
5. Any active drag/click state must release safely on abnormal interaction termination.
6. A single bad landmark frame must not cause a destructive reset if V0 already tolerates it.
7. No frame or landmark recording occurs unless explicit recorder mode is enabled.

Create one idempotent interaction reset path rather than multiple partially duplicated cleanup branches.

## 15. Recorder

Recorder mode is a development capability, not normal always-on behavior.

Record the smallest useful data needed for deterministic replay, for example:

- timestamp / frame delta
- required normalized hand landmarks
- selected derived measurements if useful for diagnosis
- optional expected/user-labelled event markers

Do not record raw camera images by default.

Use a documented versioned file format (JSONL or similarly simple text format is preferred unless V0 already uses CSV effectively).

No database.

## 16. Replay

Replay must execute recorded landmark frames through the **same production tracking/gesture/interaction path** used live, bypassing only camera/MediaPipe inference.

Do not create a separate simplified recognizer for replay.

Replay should be deterministic enough to assert event sequences such as:

```text
move → clickDown → clickUp
```

or

```text
scrollStart → scroll... → scrollEnd
```

without generating actual OS events during tests.

## 17. Diagnostics

V1 debug view/overlay should expose enough to answer where a failure occurred:

- camera FPS
- processing FPS
- model/inference time
- hand detected
- raw pointer anchor
- filtered pointer position
- click pinch ratio
- middle-thumb clearance
- scroll pinch ratio
- current interaction state/mode
- mouse control enabled
- click/drag/scroll enabled if those feature toggles remain useful during development

Do not log every frame to console.

## 18. Permissions

The current Python runtime must check/report:

- camera access failure clearly
- Accessibility permission status before enabling OS control

Do not attempt to build a full polished onboarding experience in V1.

README must explain exactly what executable/app requires Camera and Accessibility permission in the current run mode.

## 19. Local-only invariant

V1 must run with networking disabled.

No code path may upload:

- camera frames
- landmarks
- recordings
- metrics
- logs

No analytics or crash-reporting SDK.

## 20. Configuration

All empirical values must live in one configuration/tuning object/module.

No scattered numeric gesture thresholds.

Configuration should include at least:

- active region
- One Euro values
- pinch enter/release thresholds
- click middle-clearance threshold
- cursor-anchor switch threshold
- click history offset
- pinch confirmation frame count
- double-click time/spatial window
- scroll enter/release thresholds
- scroll grace
- scroll speed
- hand-loss/reset timing if applicable

Do not build persistent user settings unless required by the V1 scope.

## 21. Code-quality rules

- Preserve behavior before refactoring architecture.
- No speculative interfaces.
- No dependency-injection framework.
- No event bus.
- No service locator.
- No one-implementation protocol/ABC without a current testing or runtime need.
- No giant “manager” class containing camera, gestures and Quartz output together.
- No duplicated thresholds.
- No duplicated coordinate transforms.
- No silent exception swallowing.
- No broad `except Exception: pass`.
- No dead/commented-out code.
- Comments explain why, not what.
- Keep functions small enough to understand, but do not split code purely to satisfy line-count rules.
- Avoid refactoring unrelated working code in the same change.

## 22. Completion definition

V1 is technically complete when:

1. V0 baseline is tagged and preserved.
2. V1 modular implementation matches the V0 interaction behavior.
3. cursor, click, double-click, drag and vertical scroll work live.
4. replay tests protect the critical gesture behavior.
5. recorder can capture new tuning sessions without raw video.
6. safe reset works on hand loss, disable, camera failure and exit.
7. all tuning values are centralized.
8. another developer can clone the private repo, follow README steps, grant permissions and run it.
9. no network is required.
10. V1 passes the full manual acceptance protocol in `TEST_PLAN.md`.
