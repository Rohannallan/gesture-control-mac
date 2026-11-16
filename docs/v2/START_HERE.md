# Gesture Control Mac — V2 Engineering Handoff

**Status:** Ready for implementation  
**Baseline:** `v1-complete`

V2 evolves the accepted V1 into a deterministic, two-hand + head-aware, signal-recording interaction system.

## V2 adds

1. Two hands tracked simultaneously.
2. Persistent per-hand identity.
3. One-cursor ownership arbitration.
4. Full-primary-screen control.
5. Global control escape/toggle independent of preview focus.
6. Head movement and positioning.
7. Level 1 raw measurements.
8. Level 2 derived signals.
9. Level 3 deterministic interaction interpretations.
10. Signal recording, replay and deterministic fusion experiments.
11. Separation between signal analysis and interaction control.

## Critical rule

A physical signal can be valuable to measure while being harmful to control.

Hand micro-motion/shaking must therefore:

- remain available in the raw/analysis path;
- be measurable as amplitude, direction, frequency and stability;
- **not** directly shake the pointer or destabilize gesture behavior.

## Non-negotiable rules

- Everything remains local.
- No cloud inference.
- No telemetry.
- No remote logging.
- No LLM.
- No agent.
- No learned intent/fusion model in V2.
- Eye/gaze tracking is deferred.
- Facial-expression interpretation is deferred.
- Voice/body tracking are deferred.
- `v1-complete` remains frozen.
- V1 working behavior is the baseline and must not regress without measured evidence.

## Runtime direction

Continue the validated V1 implementation rather than rewrite it.

Keep:

- Python
- existing camera acquisition path
- MediaPipe Hand Landmarker
- Quartz/PyObjC
- existing One Euro filter
- existing test framework

Add MediaPipe Face Landmarker for head pose/position.

Do not change the hand-perception backend during V2 unless a dedicated experiment proves a need.

## Start

Coding agents must read `AGENTS.md`, then `MASTER_AGENT_PROMPT.md`.
