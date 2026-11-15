# V1.1 Implementation Plan

The coding agent must work sequentially. Do not implement later phases early.

## Phase 0 — Freeze the successful V0 baseline

### Work

- inspect `git status`, current branch and unpushed commits
- preserve the final scroll grace-period change and any other successful local fixes
- run current V0 end to end once
- update/fill `RESULTS.md` with the final **GO** decision
- commit/push the final V0 state
- tag exact commit: `v0-feasibility-pass`
- create V1 branch

### Acceptance

- V0 still runs from the tagged commit
- tag exists
- working tree clean before V1 refactor begins

### Suggested GO statement for RESULTS.md

> **GO.** The built-in Mac camera can provide sufficiently usable local hand tracking for cursor movement, single-click, true double-click, drag and vertical scrolling. The feasibility prototype passed the initial success criteria. V1 will preserve the validated interaction logic and productionize the codebase. Current thresholds remain development-machine starting values rather than universal calibration values.

---

## Phase 1 — Characterize before refactoring

### Work

Before moving code, write tests/fixtures around the parts whose behavior must survive:

- One Euro filter output characteristics
- active-region screen mapping
- click pinch hysteresis/confirmation
- click-vs-scroll discrimination
- historical click position selection
- double-click time/spatial qualification and stabilized second click
- scroll activation/release/grace behavior
- drag state transitions based on current V0 behavior
- safe reset behavior already present

Use existing recordings if available. If not, capture representative sessions with the existing recorder before refactoring.

### Acceptance

- tests fail if core V0 rules are intentionally broken
- V0 runtime behavior unchanged

---

## Phase 2 — Extract configuration and pure data contracts

### Work

- move empirical constants into one `config`/tuning module
- introduce minimal value objects/dicts/dataclasses only where they simplify boundaries
- do not change algorithms

### Acceptance

- no duplicated gesture threshold values remain
- replay/characterization tests pass unchanged
- live V0 behavior still matches baseline

---

## Phase 3 — Extract capture and perception

### Work

Separate:

- newest-frame camera capture
- MediaPipe inference / landmark extraction

Preserve 640×480 and one-hand configuration.

Do not introduce a camera plugin abstraction.

### Acceptance

- live preview and hand tracking unchanged
- processing does not build a frame backlog
- tests pass

---

## Phase 4 — Extract tracking, mapping and gesture recognition

### Work

Separate the proven logic into cohesive modules:

- One Euro filtering / anchor choice
- screen mapping
- gesture measurements and temporal confirmation

Do not “simplify” empirical V0 behavior.

### Acceptance

- replay output event classification matches baseline
- cursor remains subjectively equivalent or better in live comparison
- thresholds remain identical unless a test demonstrates a necessary correction

---

## Phase 5 — Extract interaction controller and Quartz output boundary

### Work

- interaction controller owns semantic state
- Quartz output owns all system side effects
- introduce plain input commands/events between them
- current drag and double-click behavior must be preserved

### Acceptance

- interaction tests run without moving the real mouse
- only output module imports/uses Quartz event posting for synthetic input
- live behavior matches V0

---

## Phase 6 — Formalize recorder and deterministic replay

### Work

- define documented recording format
- default to landmarks/metadata, not raw video
- make replay call production tracking/gesture/interaction code
- add representative regression fixtures

Minimum fixture categories:

- normal pointer movement
- single click
- double-click
- scroll with brief dropout
- click pose that should not become scroll
- scroll pose that should not become click
- drag
- temporary hand loss

### Acceptance

- regression suite can run without camera and without moving OS cursor
- event sequence assertions pass

---

## Phase 7 — Safety/lifecycle hardening

### Work

Ensure one idempotent reset path handles:

- mouse control disabled
- hand lost beyond tolerance
- camera read failure
- capture stopped
- app quit / KeyboardInterrupt
- unexpected exception escaping the live loop

Use `try/finally` at the application boundary where needed so interaction cleanup always runs.

### Acceptance

- no test/manual scenario leaves mouse state stuck
- taking hand away reliably returns control
- quitting while mid-drag releases safely

---

## Phase 8 — V1 debug/control experience

### Work

Keep UI lean.

Required:

- camera preview + landmarks
- clear mouse-control ON/OFF state
- current interaction mode
- FPS / inference time
- relevant gesture measurements
- explicit recorder status if recording
- existing development toggles if still useful

Do not build polished consumer onboarding or settings screens.

### Acceptance

A developer can diagnose whether a failure occurred in:

camera → perception → gesture → interaction → output

without editing code.

---

## Phase 9 — Documentation and clean run path

### Work

Update README with:

- Python version actually used
- virtualenv setup
- dependencies
- model asset setup if applicable
- camera permission instructions
- Accessibility permission instructions
- run command
- controls
- recorder/replay commands
- privacy/local-only statement
- current scope/limitations

### Acceptance

A clean checkout can be installed and run by following README only.

---

## Phase 10 — Full V1 acceptance run

Run the complete manual test plan.

Do not add new features during this phase. Fix only regressions, safety problems or tuning issues necessary to meet V1 acceptance criteria.
