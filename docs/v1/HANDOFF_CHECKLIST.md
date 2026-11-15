# Handoff Checklist

Use this before giving the repository to a coding agent.

## Put these documents in the repository root or `docs/`

- [ ] `START_HERE.md`
- [ ] `V0_BASELINE.md`
- [ ] `V1_1_TECHNICAL_CONTRACT.md`
- [ ] `IMPLEMENTATION_PLAN.md`
- [ ] `TEST_PLAN.md`
- [ ] `AGENTS.md`
- [ ] `MASTER_AGENT_PROMPT.md`

Recommended placement:

- `AGENTS.md` at repo root so agents see it immediately.
- all other design docs under `docs/v1/`.

## Before coding

- [ ] final V0 scroll grace fix is committed
- [ ] V0 still works end to end
- [ ] `RESULTS.md` says GO
- [ ] final V0 commit is tagged `v0-feasibility-pass`
- [ ] V1 branch created from that tag

## During V1

- [ ] characterize behavior before refactoring
- [ ] centralize tuning constants
- [ ] extract modules without changing behavior
- [ ] preserve V0 script until V1 parity
- [ ] formalize recorder/replay
- [ ] add safe reset path
- [ ] run replay regressions after gesture changes
- [ ] run live acceptance test before declaring V1 complete

## V1 complete

- [ ] pointer parity or better
- [ ] click parity or better
- [ ] double-click parity or better
- [ ] drag parity or better
- [ ] scroll parity or better
- [ ] no stuck mouse state in safety tests
- [ ] recorder and replay documented
- [ ] local-only invariant verified
- [ ] clean setup/run instructions exist
