# V2 Handoff Checklist

## Before coding
- [ ] `v1-complete` verified
- [ ] V1 tests pass
- [ ] `docs/V1_ACCEPTANCE.md` reviewed
- [ ] V2 branch created
- [ ] V2 docs copied under `docs/v2/`
- [ ] root `AGENTS.md` reviewed
- [ ] no local V1 work lost

## V2 scope
- [ ] two hands
- [ ] persistent identity
- [ ] one-cursor arbitration
- [ ] full primary display
- [ ] global escape
- [ ] head yaw/pitch/roll
- [ ] head position/relative distance
- [ ] Level 1 schema
- [ ] Level 2 schema
- [ ] Level 3 schema
- [ ] analysis/control split
- [ ] micro-motion measurement
- [ ] pointer-shake isolation
- [ ] recorder/replay
- [ ] deterministic fusion

## Explicit exclusions
- [ ] no eye/gaze
- [ ] no blink gestures
- [ ] no facial-expression interpretation
- [ ] no voice
- [ ] no body tracking
- [ ] no LLM
- [ ] no agent
- [ ] no learned fusion
- [ ] no cloud
- [ ] no external-camera requirement
- [ ] no multi-monitor requirement

## Acceptance
- [ ] V1 regression passes
- [ ] two-hand tests pass
- [ ] crossing-hand identity passes
- [ ] pointer-owner tests pass
- [ ] full-screen edge tests pass
- [ ] global escape works outside preview
- [ ] head tracking does not degrade pointer
- [ ] raw micro-motion recorded
- [ ] cursor jitter reduced
- [ ] deliberate motion remains responsive
- [ ] recorder cannot block control
- [ ] replay deterministic
- [ ] retained fusion rules have evidence
- [ ] `docs/V2_ACCEPTANCE.md` completed
- [ ] `v2-complete` tagged only after acceptance
