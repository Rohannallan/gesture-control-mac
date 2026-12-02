# Coding Agent Rules — Gesture Control Mac V2

These rules are binding.

## Baseline protection
- `v1-complete` is frozen.
- Do not rewrite working V1 interactions wholesale.
- Do not casually change thresholds.
- Preserve reference/replay behavior.

## Scope
Implement only the current phase in `IMPLEMENTATION_PLAN.md`.

Do not build ahead.

## No speculative architecture
Do not add unless currently needed:
- plugin framework;
- service locator;
- dependency-injection container;
- generic event bus;
- database;
- cloud client;
- LLM/agent layer;
- learned intent model;
- external-camera framework merely for future-proofing.

## Local only
- no network calls;
- no telemetry;
- no upload;
- no remote logs.

## Data correctness
- preserve raw measurements;
- never replace raw landmarks with smoothed coordinates;
- missing data is explicit;
- use monotonic timestamps;
- replay uses recorded timestamps;
- do not invent confidence values.

## Control vs analysis
- analysis code never posts Quartz events;
- only output/control code posts system input;
- recorder failure never blocks control;
- head failure never blocks hand control.

## Medical boundary
Do not diagnose or label a user medically from micro-motion.

Use interaction terms:
- micro-motion;
- oscillation;
- stability;
- movement variability.

## Performance
Interaction-critical hand processing has priority over:
- head context;
- diagnostics;
- recorder completeness.

Drop/decimate lower-priority work before increasing pointer latency.

## Code quality
- inspect before editing;
- smallest coherent change;
- no unrelated refactor;
- no dead code;
- no commented-out code;
- no silent exception swallowing;
- no duplicate gesture logic;
- no duplicate coordinate systems;
- comments explain why.

## Testing after every phase
1. Run existing tests.
2. Run new tests.
3. Report count.
4. Report changed files.
5. Report known limitations.
6. Stop.

Do not silently continue to next phase.

## Decision rule
If unsure whether to add an abstraction: **do not add it yet.**
