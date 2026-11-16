# V2 Implementation Plan

Do not implement all of V2 in one pass.

At each phase:
- preserve V1 behavior;
- run tests;
- report changed files;
- stop.

## Phase 0 — Freeze and branch
- verify `v1-complete`;
- run full V1 tests;
- record baseline performance;
- create V2 branch;
- do not mutate V1 tag.

**Gate:** V1 baseline reproducible.

## Phase 1 — Signal data contracts
Introduce:
- camera metadata;
- hand observation;
- raw frame;
- derived hand frame;
- intent frame.

Adapt one-hand V1 internals to emit these without changing behavior.

**Gate:** V1 behavior unchanged; schema tests pass.

## Phase 2 — Recorder/replay foundation
- manifest;
- JSONL.gz writer;
- bounded queue;
- drop counter;
- deterministic replay;
- dry-run output;
- annotations.

Use one-hand V1 sessions first.

**Gate:** recorder cannot block control; replay reproduces known outcomes.

## Phase 3 — Two-hand perception
- configure 2 hands;
- temporal track IDs;
- handedness attribute;
- independent hand state;
- diagnostics.

Do not enable complex simultaneous control yet.

**Gate:** both hands tracked; crossing test recorded; V1 one-hand behavior preserved.

## Phase 4 — Pointer ownership
- `PointerOwner`;
- acquisition/release;
- safe transfer;
- non-owner hand remains measured;
- conflict handling.

**Gate:** no cursor flicker; detector order cannot steal pointer; owner loss safely releases.

## Phase 5 — Head perception
- one-face Face Landmarker;
- transformation matrix;
- yaw/pitch/roll;
- head center;
- relative scale;
- timestamps/age;
- diagnostics.

Expressions/blendshapes remain disabled.

If pointer latency worsens, lower head cadence.

**Gate:** pose directions correct; pointer remains responsive; face loss harmless.

## Phase 6 — Level 2 signal extraction

Per hand:
- velocity;
- acceleration;
- direction;
- directional persistence;
- hand scale;
- relative distance;
- approach/recede;
- micro-motion features;
- stability radius.

Two-hand:
- inter-hand distance;
- relative velocity;
- synchrony.

Head:
- angular velocity;
- facing-screen confidence.

**Gate:** deterministic unit tests and replay.

## Phase 7 — Micro-motion isolation
Instrument first.

Compare:
A. V1 One Euro baseline  
B. One Euro + adaptive dead zone  
C. One Euro + directional-persistence gate  
D. state-aware combination only if justified

**Gate:** raw micro-motion preserved; pointer jitter reduced; deliberate motion not materially degraded.

## Phase 8 — Full-screen mapping
- measure existing edge reach;
- implement smallest justified mapping change;
- test all corners/edges;
- preserve center precision.

**Gate:** full primary display reachable with continuous/monotonic mapping.

## Phase 9 — Deterministic fusion
Start only with evidence-backed rules:
- engagement;
- intentional pointer motion;
- click-selection confidence;
- scroll-exit protection;
- drag release robustness.

**Gate:** every retained rule has positive/negative recordings and before/after metrics.

## Phase 10 — Global toggle and integration
- global enable/disable;
- emergency escape;
- safe release;
- recorder state separate from control state;
- final diagnostics.

**Gate:** works while other app is focused.

## Phase 11 — V2 acceptance
Run:
- V1 regression;
- two-hand suite;
- crossing-hands suite;
- full-screen suite;
- micro-motion suite;
- deliberate-small-movement suite;
- head-facing/head-away suite;
- fusion replay;
- 10–15 minute continuous session.

Document:
`docs/V2_ACCEPTANCE.md`

Tag `v2-complete` only after acceptance.
