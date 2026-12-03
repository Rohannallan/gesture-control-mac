# Coding Agent Rules — Gesture Control Mac (V1.1 and V2)

These instructions are mandatory for Codex, Cursor or any other coding agent working in this repository.

## Mission

V1 productionized the proven V0 gesture-control prototype **without regressing its validated behavior**.
V1 is accepted and frozen at the tag `v1-complete`.

V2 extends it to two hands, head context, recorded signals and deterministic fusion, again
without regressing what V1 does. The V2 documents are in `docs/v2/`; the rules that V2 adds
are in the last section of this file. Every V1 rule below still applies.

## Before every implementation phase

1. Inspect current code and git status.
2. Read the relevant handoff docs.
3. Identify the smallest set of files that need to change.
4. State what behavior must remain unchanged.
5. Make the smallest coherent change.
6. Run relevant tests.
7. Run/compare replay fixtures when gesture behavior is touched.
8. Stop when the phase acceptance criteria are satisfied.

Do not build later phases opportunistically.

## Behavior-first rule

V0 is the reference implementation.

Do not replace a working empirical rule because another rule looks cleaner theoretically.

Specifically, preserve unless measured evidence says otherwise:

- 2D pinch geometry
- middle-finger-based click/scroll discrimination
- fingertip→knuckle cursor-anchor switch near pinch
- historical click location (~0.12 s)
- cursor hold during pinch
- exact double-click second location
- two-frame pinch confirmation
- 0.25 s scroll grace
- One Euro smoothing
- recorded-data tuning/replay workflow

## Do not rewrite in Swift

V1.1 and V2 remain Python + MediaPipe + Quartz.

Do not introduce Apple Vision, Swift, Electron or a Python/Swift bridge.

## Code quality

- Every file must have a clear current responsibility.
- No speculative abstractions.
- No framework-like architecture for one implementation.
- No dependency-injection container.
- No event bus.
- No service locator.
- No generic plugin system.
- No database.
- No networking, except Ruby's conversation turns (see Local only).
- No telemetry.
- No unnecessary new package.
- No broad exception swallowing.
- No duplicated thresholds.
- No duplicated screen transforms.
- No Quartz event posting outside the output module after that boundary is introduced.
- No MediaPipe-specific calls inside interaction logic after perception boundary is introduced.
- No unrelated refactor bundled with a functional change.

## Real-time rules

- newest frame wins
- never accumulate a camera backlog
- mutable interaction state has one owner
- diagnostics must not block the processing loop
- do not record raw video by default

## Safety

Any path that terminates or disables interaction must leave macOS in a safe input state.

Use one idempotent cleanup/reset path.

Test quitting/hand-loss while dragging.

## Tests

When gesture/interaction behavior changes, tests must cover it before or with the change.

Prefer replay of real recorded landmark sessions over invented synthetic geometry for behavior regressions.

Never make tests pass by weakening assertions without documenting why the expected behavior changed.

## Git discipline

- do not force-push
- do not rewrite the V0 feasibility tag/history
- make phase-sized commits with clear messages
- keep V0 runnable until V1 matches it

## When uncertain

Inspect the working V0 code and recordings first.

Do not invent a new behavior from the prose spec when the reference implementation already answers the question.

## V2 rules

These come from the V2 handoff (`docs/v2/`) and add to everything above.

### Baseline protection

- `v1-complete` is frozen. Do not move or rewrite the tag.
- Where `docs/v2/V1_BASELINE.md` and the code disagree about a V1 value, the code,
  `gesture_control/config.py` and `docs/V1_NOTES.md` are right.
- Do not rewrite working V1 interactions wholesale, and do not change a threshold without
  recorded evidence.

### Scope

- Follow `docs/v2/IMPLEMENTATION_PLAN.md`. The owner asked on 17 November 2026 for the
  phases to be implemented together and not stopped after each one. Keep phase-sized commits
  all the same (two phases that cannot stand apart may share one), and report tests and
  changed files for each.
- Out of V2: eye or gaze tracking, blink gestures, facial-expression interpretation, voice,
  body pose, an LLM or agent layer, a learned intent or fusion model, cloud, multi-camera,
  and external-camera or multi-monitor support as a completion requirement.

### Local only

- No network calls, no telemetry, no upload, no remote logs.
- The one exception, agreed by the owner on 4 December 2026: Ruby's conversation turns go to
  OpenAI (`gesture_control/openai_ruby.py`), as text, with `store: false`. Audio stays on the
  Mac. A turn carries the controller state, which includes an open incident in words: its
  phase, what Ruby noticed and who was reached (owner, 4 December 2026), so she can explain it
  and stay with him. No measurements, landmarks or frames. Gesture control, the medical layer,
  emergency alerts, the wake word and exact commands never wait for OpenAI, and keep working
  without a connection.

### Data correctness

- Preserve raw measurements. Never replace raw landmarks with smoothed coordinates.
- Missing data is explicit (`None`), never a made-up number.
- Timestamps are monotonic. Replay uses recorded timestamps, never the wall clock.
- A confidence value is a deterministic score with a written definition, or it is absent.

### Control and analysis

- Analysis code never posts Quartz events. Only the output module posts system input.
- A recorder failure never blocks or disables hand control.
- A head-tracking failure never blocks or disables hand control.
- Context can raise or lower confidence. It cannot create a click that the V1 click
  geometry does not show.

### Medical boundary

- Do not diagnose or label a user from micro-motion. Use interaction terms: micro-motion,
  oscillation, stability, movement variability.

### Performance priority

1. safety
2. pointer latency
3. hand perception
4. head-context freshness
5. diagnostics
6. recording completeness

Drop or decimate lower-priority work before adding pointer latency.

### Evidence

- Every fusion rule and every new stabiliser is kept only if recordings show it beats the
  V1 baseline. A rejected idea is a valid result; write it down in `docs/experiments/`.
- No dead code and no commented-out code.
- If unsure whether to add an abstraction: do not add it yet.
