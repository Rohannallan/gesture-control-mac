# Master Prompt for Codex / Cursor

You are implementing V1.1 of Gesture Control Mac in the existing private repository.

The V0 Python prototype has already passed feasibility testing end to end. It can move the cursor, single-click, generate a true macOS double-click, drag and vertically scroll using the Mac built-in camera, MediaPipe landmarks and Quartz events, entirely locally.

Your job is **not to reinvent it**. Your job is to preserve the proven behavior and productionize the codebase according to the handoff documents.

Before changing code, read in this order:

1. `START_HERE.md`
2. `V0_BASELINE.md`
3. `V1_1_TECHNICAL_CONTRACT.md`
4. `IMPLEMENTATION_PLAN.md`
5. `TEST_PLAN.md`
6. `AGENTS.md`

Then inspect the entire current repository and git status.

## First assignment: Phase 0 only

Do only Phase 0 from `IMPLEMENTATION_PLAN.md`.

1. Determine whether the successful scroll grace-period change or any other V0 fix is still uncommitted/unpushed.
2. Preserve all successful local V0 changes.
3. Run the current V0 implementation using the repo’s existing environment and verify it starts successfully. Do not change gesture behavior merely to make this easier.
4. Update `RESULTS.md` with the final GO decision if it is still blank/incomplete.
5. Run any existing tests/replay checks.
6. Commit and push the final successful V0 baseline.
7. Create the immutable tag `v0-feasibility-pass` on that exact commit and push the tag.
8. Create a V1 implementation branch from the tag.
9. Report exactly what you found, changed, tested and committed.
10. Stop. Do not begin Phase 1 in the same pass.

## Mandatory constraints

- V1.1 stays Python + MediaPipe + Quartz.
- Do not rewrite in Swift or Apple Vision.
- Do not remove or rewrite `gesture_v0.py` yet.
- Do not add features outside the locked V1 scope.
- Do not add dependencies without a current requirement.
- Do not create speculative camera/plugin abstractions.
- Do not alter validated thresholds or gesture semantics in Phase 0.
- Everything remains local-only.

If the repository structure differs from the suggested structure in the docs, preserve working code and adapt the plan rather than mechanically forcing folders.
