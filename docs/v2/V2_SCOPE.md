# V2 Scope — Locked

## Definition

V2 transforms Gesture Control Mac from a single-hand gesture controller into a **two-hand, head-aware, signal-driven local interaction system** that records synchronized measurements, derives deterministic features, separates analysis from control, and combines selected signals to infer interaction intent more reliably.

## Goals

V2 must determine:

1. Whether two hands can be tracked and used concurrently without identity instability.
2. Whether pointer control can remain usable across the full primary display.
3. Whether head pose/position adds useful context without degrading interaction.
4. Which useful signals can be extracted from hand/head tracking.
5. Which deterministic signal combinations improve interaction interpretation.
6. Whether hand micro-motion can be preserved as a signal while being suppressed from cursor behavior.
7. Whether sessions can be recorded/replayed for repeatable algorithm testing.

## In scope

### A. Two hands
- Detect up to two hands.
- Maintain persistent track IDs.
- Preserve handedness as an attribute, not as identity.
- Independent per-hand gesture/signal state.
- Stable behavior when hands cross.
- Both hands remain observable even when only one owns the pointer.

### B. Single system cursor arbitration
macOS has one system cursor.

V2 therefore has:
- one pointer owner at a time;
- deterministic acquisition/release;
- no per-frame ownership flicker;
- safe release before ownership transfer;
- non-owner hand still available for signals and non-conflicting interactions.

Initial policy:
- current owner keeps ownership while valid/engaged;
- if no owner exists, first valid pointer-intent hand acquires;
- optional preferred-hand bias may exist later;
- detector ordering alone never transfers ownership.

### C. Full-primary-screen control
V2 must make the full **primary display** practically reachable.

Requirements:
- all corners and edges reachable;
- no need to push most of the hand outside camera view;
- central precision preserved;
- no discontinuous pointer jumps.

Possible solutions may include nonlinear edge mapping or a clutch/recenter experiment, but the current failure must be measured before choosing complexity.

### D. Global control escape/toggle
Remove the V1 preview-focus limitation.

- enable/disable works while another app has focus;
- disabling always safely releases held mouse state;
- recording state is separate from control state.

### E. Head movement and positioning
Track one face/head.

Capture:
- yaw;
- pitch;
- roll;
- normalized head center;
- relative scale/distance;
- head movement/angular velocity;
- facing-screen confidence.

Head is mainly a context signal, not a command vocabulary.

### F. Level 1 — raw measurements
- frame/camera timestamp;
- processing timestamp;
- camera metadata;
- per-hand 21 landmarks;
- handedness + confidence;
- hand world landmarks for analysis where available;
- face landmarks or facial transform;
- inference timing.

### G. Level 2 — derived signals

Per hand:
- pinch ratios;
- finger extension;
- position;
- velocity;
- acceleration;
- movement direction;
- directional persistence;
- hand scale;
- relative distance;
- approach/recede trend;
- micro-motion amplitude;
- micro-motion direction;
- dominant micro-motion frequency estimate;
- stability radius.

Two-hand:
- inter-hand distance;
- relative velocity;
- approach/separation;
- motion synchrony;
- simultaneous pinch state.

Head:
- yaw/pitch/roll;
- normalized position;
- angular velocity;
- translation trend;
- relative distance;
- facing-screen confidence.

### H. Level 3 — interaction interpretation
Deterministic only:
- pointing;
- cursor movement intent;
- click intent;
- double-click intent;
- scroll intent;
- drag intent;
- engaged/disengaged;
- target-selection intent;
- interaction confidence;
- pointer ownership.

### I. Deterministic signal fusion
Example:

hand approaching/settling
+ head facing display
+ pointer stable
+ pinch beginning
→ higher selection-intent confidence

or:

head turned away
+ hand leaving frame
+ pinch-like geometry
→ suppress incidental activation

Existing V1 gesture geometry remains authoritative; context does not invent a click when click geometry is invalid.

### J. Analysis/control split
The same raw hand data feeds two consumers.

**Analysis path**
- preserves micro-motion;
- extracts oscillation/stability features;
- records signals.

**Control path**
- stabilizes pointer;
- rejects nuisance motion;
- uses interaction-aware filtering;
- must remain usable for naturally shaky hands.

### K. Recorder/replay
- synchronized Level 1/2/3 recording;
- schema versioning;
- deterministic replay;
- local only;
- no video recording by default.

## Explicitly out of V2
- eye tracking;
- gaze point;
- blink gestures;
- facial-expression interpretation;
- voice/speech;
- full-body pose;
- LLM;
- agent;
- trained intent classifier;
- cloud;
- accounts;
- telemetry;
- multi-camera fusion;
- depth-camera integration;
- external-camera support as a V2 completion requirement;
- multi-monitor support as a V2 completion requirement.

External cameras remain a parallel V1.1 refinement experiment.

## V2 complete when
- two hands are stably tracked;
- persistent identities work;
- one-cursor ownership is safe;
- V1 interactions still pass;
- full primary screen is reachable;
- head pose/position is captured;
- Level 1/2/3 frames exist;
- analysis and control paths are separate;
- raw micro-motion is measurable while pointer jitter is reduced;
- recorder/replay is deterministic;
- evidence-backed fusion rules are validated;
- V2 acceptance is documented.
