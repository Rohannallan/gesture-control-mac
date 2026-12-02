# Deterministic Signal Fusion — V2

No LLM. No agent. No trained classifier.

Every interpretation must remain traceable:

```text
raw measurements
→ derived signals
→ named deterministic rule
→ interpretation
```

## First candidate interpretations

### Engagement

Possible inputs:
- stable hand track;
- recent deliberate movement;
- fresh head-facing signal;
- recent interaction.

Output:
- `engaged`;
- `engagement_confidence`.

Head pose is contextual, not mandatory.

### Intentional pointer movement

Inputs:
- speed;
- net displacement;
- directional persistence;
- stability radius;
- micro-motion amplitude.

Purpose:
Suppress oscillation while preserving deliberate travel.

### Click intent

V1 click geometry remains prerequisite.

Context may adjust confidence:
- pointer stability;
- fresh head-facing context;
- approach/settle trend.

Context cannot manufacture a click from invalid click geometry.

### Scroll intent

Retain V1 thumb-middle scroll geometry.

Use deterministic state to protect the known scroll→click edge case.

Example:
- recent scroll-active state;
- short scroll-exit guard;
- suppress ambiguous click transition.

### Drag intent

Retain V1 drag semantics.

Potential robustness signals:
- pinch margin;
- brief release grace;
- movement continuity.

Do not make drag sticky.

### Target-selection intent

Definition:

> Confidence that the user intends to select the current pointer location.

It does not require identifying a macOS accessibility element.

Candidate inputs:
- low pointer velocity;
- stable target position;
- click pinch beginning;
- head facing screen;
- approach then settle.

## Experiment rule

For every fusion rule:

1. state hypothesis;
2. record positive and negative examples;
3. replay V1 baseline;
4. replay candidate rule;
5. compare false positives, misses, latency and control feel;
6. KEEP / MODIFY / REJECT.

More signals do not automatically mean better control.
