# Gesture Control Mac — V1.1 Implementation Handoff

**Status:** Approved for implementation after successful V0 feasibility testing  
**Repository:** `https://github.com/Rohannallan/gesture-control-mac` (private)  
**Primary rule:** Preserve proven V0 behavior. Productionize it; do not rewrite it from theory.

## 1. Decision

V0 passed the feasibility gate. The Mac built-in camera can drive the cursor, single-click, double-click, drag and vertical scroll entirely on-device.

V1.1 will therefore **adopt the existing Python + MediaPipe + Quartz implementation** and expand it into the full V1 scope.

Do **not** migrate the perception engine to Apple Vision or rewrite the system in Swift during V1.1. That would change the landmark backend, invalidate tuned thresholds, and turn implementation back into a feasibility exercise.

A native Swift rewrite or shell is a later product/distribution decision, not a V1.1 requirement.

## 2. Read these files in order

1. `V0_BASELINE.md` — behavior that is already proven and must be preserved.
2. `V1_1_TECHNICAL_CONTRACT.md` — final scope, architecture and technical rules.
3. `IMPLEMENTATION_PLAN.md` — phase-by-phase work order and acceptance gates.
4. `TEST_PLAN.md` — automated, replay and manual validation requirements.
5. `AGENTS.md` — mandatory coding-agent behavior.
6. `MASTER_AGENT_PROMPT.md` — prompt to give Codex/Cursor when starting implementation.

## 3. First action in the repository

Before changing architecture:

1. Inspect the entire current repo and current git status.
2. Preserve any local V0 changes, especially the scroll grace-period fix if it is still uncommitted.
3. Run V0 once and confirm the known-good behavior still works.
4. Commit/push the final V0 feasibility baseline.
5. Tag that exact commit `v0-feasibility-pass`.
6. Create a V1 branch from that tag, recommended: `v1` or `feat/v1-productionization`.
7. Do not delete or rewrite the working V0 script until V1 has passed regression tests against it.

## 4. V1 objective

Turn the proven prototype into a maintainable local macOS application codebase while preserving the exact interaction qualities that made V0 work:

- stable cursor control
- single-click
- real macOS double-click
- drag
- vertical scroll
- safe recovery from tracking/camera failures
- local-only processing
- recorder/replay-based tuning and regression testing
- diagnostics sufficient to debug the full pipeline

## 5. Non-negotiable principle

> Future-proof through clean responsibility boundaries, not speculative abstractions.

Every new file, class, dependency or abstraction must serve a current V1 requirement.
