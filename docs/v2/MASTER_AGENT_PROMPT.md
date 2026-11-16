# Master Coding-Agent Prompt — Start V2

You are implementing V2 of the existing Gesture Control Mac repository.

Read in this order:

1. `AGENTS.md`
2. `docs/v2/START_HERE.md`
3. `docs/v2/V1_BASELINE.md`
4. `docs/v2/V2_SCOPE.md`
5. `docs/v2/V2_TECHNICAL_CONTRACT.md`
6. `docs/v2/SIGNAL_SCHEMA.md`
7. `docs/v2/CONTROL_VS_ANALYSIS.md`
8. `docs/v2/TWO_HAND_AND_HEAD.md`
9. `docs/v2/FUSION_RULES.md`
10. `docs/v2/RECORDER_REPLAY_SPEC.md`
11. `docs/v2/IMPLEMENTATION_PLAN.md`
12. `docs/v2/TEST_PLAN.md`

## Project facts

V1 is accepted.

At V1 completion:
- all ten phases were done;
- 245 tests passed;
- acceptance was documented in `docs/V1_ACCEPTANCE.md`;
- main/v1 were at commit `732a63f`;
- tag `v1-complete` was created.

Inspect the actual repository; do not assume HEAD still equals that commit.

## V2 direction

V2 adds:
- two simultaneous hands;
- persistent hand identity;
- one-cursor ownership arbitration;
- full-primary-screen control;
- global control escape/toggle;
- head pose/position;
- Level 1 raw signals;
- Level 2 derived signals;
- Level 3 deterministic interpretations;
- analysis/control separation;
- micro-motion measurement without cursor jitter;
- synchronized local recorder/replay;
- deterministic signal fusion.

V2 does NOT use:
- LLM;
- agent;
- trained intent model;
- cloud;
- eye/gaze tracking;
- voice;
- body tracking;
- external-camera support as a completion requirement.

## Critical behavior rule

Do not rewrite V1 gesture behavior from theory.

Preserve:
- One Euro pointer behavior;
- 2D normalized pinch geometry;
- click/scroll disambiguation;
- stable knuckle anchor near pinch;
- historical click placement;
- true double-click placement;
- scroll grace;
- drag semantics.

## Your task now: Phase 0 only

Perform **Phase 0 — Freeze and branch**.

1. Inspect repository status and branches.
2. Confirm `v1-complete` exists and identify its commit.
3. Run the complete existing test suite.
4. Do not modify V1 implementation code.
5. Report any uncommitted/local-only changes before touching them.
6. Establish a clean V2 development branch.
7. Add/copy V2 docs only if they are not already present.
8. Do not implement Phase 1.
9. Stop and report:
   - branch;
   - HEAD;
   - tag commit;
   - test result/count;
   - dirty/clean state;
   - discrepancies from expected V1 baseline;
   - files changed;
   - recommended next step.

Do not build ahead.
