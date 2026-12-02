# V2 Signal Experiment Plan

The purpose is discovery through deterministic measurement.

For each candidate signal document:
1. What is measured?
2. How is it computed?
3. What hypothesis does it test?
4. What interaction might it improve?
5. What negative example could fool it?
6. Does replay evidence justify keeping it?

## Experiment A — Micro-motion vs pointer intent

Record:
- stationary relaxed;
- intentionally shaky;
- slow deliberate travel;
- fast deliberate travel;
- small-target correction.

Compare:
- residual RMS;
- directional persistence;
- net displacement/path length;
- cursor jitter.

Decision:
Does adaptive dead zone and/or persistence gating help?

## Experiment B — Head-facing context

Hypothesis:
A valid hand gesture while head orientation is toward the display may be more likely to be intentional interaction than similar geometry while head is turned away.

Record:
- deliberate interactions while facing;
- incidental movements while turned away;
- missing head;
- moving head during click.

Head may adjust confidence, never become mandatory for baseline click.

## Experiment C — Approach trend

Record:
- normal click;
- lateral click;
- approach + click;
- approach without click;
- random depth movement.

Use only relative distance trend.

## Experiment D — Two-hand coordination

Record:
- hands together;
- hands apart;
- alternating movement;
- simultaneous pinch;
- one stationary/one active.

Goal:
Determine which relational signals are stable enough to retain.

V2 does not need a new bimanual gesture for every signal.

## Experiment E — Scroll-to-click failure

Reproduce:
scroll active → middle finger lifts → index still near thumb.

Test deterministic exit guards.

Keep only if intentional post-scroll clicks remain easy.

## Experiment F — Loose drag

Record multiple pinch strengths during drag.

Measure:
- pinch margin;
- brief threshold crossings;
- movement continuity.

Test a small state-aware release grace only if needed.

## Experiment result document

Create:
`docs/experiments/<experiment>.md`

Include:
- hypothesis;
- recording IDs;
- algorithm version;
- metrics;
- baseline;
- candidate result;
- KEEP / MODIFY / REJECT.

A rejected idea is a valid result if it prevents unnecessary code.
