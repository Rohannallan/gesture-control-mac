<!-- FILE: START_HERE.md -->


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


<!-- FILE: V1_BASELINE.md -->


# V1 Baseline — Do Not Regress

V2 starts from the accepted V1 state.

## Accepted state

- V1 implementation complete.
- All ten V1 phases complete.
- 245 tests passed at V1 completion.
- Acceptance recorded in `docs/V1_ACCEPTANCE.md`.
- `main` and `v1` were at commit `732a63f`.
- Frozen tag: `v1-complete`.

The agent must verify the repository state rather than assume it.

## Proven behaviors that V2 must preserve

### Pointer
- Built-in Mac camera drives the system cursor.
- Center 85% frame mapping is the V1 baseline.
- One Euro filtering is the baseline stabilizer.
- Baseline tuning: min cutoff 2.5 Hz, beta 20.

### Click
- Thumb + index pinch.
- 2D image-plane geometry.
- Normalized by hand scale.
- Baseline enter ~0.22 / release ~0.27.
- Consecutive-frame confirmation.
- Middle-finger geometry disambiguates click from scroll.

### Stable click placement
- Pointer normally follows index fingertip.
- Near pinch, control uses a more stable knuckle reference.
- Click uses an earlier stable cursor position.
- Cursor is held stable during click.
- Second double-click lands on the first click location.

### Double-click
- True macOS double-click.
- Baseline ~1.5 s window.
- Spatially constrained.
- Second click position equals first.

### Scroll
- Thumb + middle pinch.
- Baseline enter ~0.30 / release ~0.45.
- Scroll dropout grace ~0.25 s.
- Baseline speed ~3000 px per screen-height of hand travel.

### Drag
- Pinch-hold drag exists and passed V1 acceptance.

## Known accepted V1 limitations

1. Steep/edge-on hand angles can break click recognition.
2. Scroll can end in a click if index remains on thumb when middle finger lifts.
3. Loose drag can release and re-grab.
4. Keyboard toggles require preview focus.
5. Tuning is user/Mac/seating dependent.

V2 may address these only where they overlap V2 scope.

## Baseline rule

If V2 architecture makes a proven V1 behavior worse, V2 is wrong until evidence says otherwise.


<!-- FILE: V2_SCOPE.md -->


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


<!-- FILE: V2_TECHNICAL_CONTRACT.md -->


# V2 Technical Contract

**Status:** Locked for implementation unless measured evidence requires a change.

## 1. Runtime

Continue V1.

Core stack:
- Python
- existing OpenCV/camera path
- MediaPipe Hand Landmarker
- MediaPipe Face Landmarker
- existing One Euro filter
- Quartz/PyObjC
- existing test framework

No LLM, agent, cloud, database, or network dependency.

## 2. Camera and perception

Preserve newest-frame behavior.

```text
Camera
  ↓
LatestFrameStore
  ├──→ Hand perception (interaction-critical)
  └──→ Head perception (contextual)
```

### Hand
- configure up to 2 hands;
- preserve image landmarks;
- preserve world landmarks only as analysis data;
- preserve handedness output;
- never assume result-array order is identity.

### Head
Use one-face Face Landmarker.

- facial transformation matrix enabled;
- expression/blendshape interpretation disabled;
- head may run at lower cadence if needed to protect pointer latency;
- each head observation retains its source timestamp.

## 3. Timestamp discipline

Use monotonic timestamps.

Every observation carries:
- `source_timestamp_ns`
- `processed_timestamp_ns`

Derived frames expose:
- `head_age_ms`

Fusion must ignore stale head context beyond a tunable maximum age.

## 4. Hand identity

Each detected hand observation includes:
- handedness label;
- handedness confidence;
- wrist/palm position;
- landmarks;
- timestamp.

Persistent matching starts simple:
1. prefer high-confidence handedness where non-conflicting;
2. match temporal wrist/palm proximity;
3. gate physically implausible jumps;
4. lower identity confidence when ambiguous.

Do not silently swap tracks.

Stable session IDs:
- `hand_0`
- `hand_1`

Handedness is an attribute, not the primary key.

## 5. Per-hand runtime state

Each hand gets independent:
- last-valid timestamp;
- smoothed control state;
- pinch state;
- scroll state;
- drag state;
- derived-motion history;
- micro-motion window;
- interaction confidence;
- pointer-intent state.

No shared gesture state.

## 6. Pointer ownership

```text
PointerOwner = track_id | None
```

Rules:
- owner persists while valid;
- result ordering cannot steal ownership;
- owner loss beyond timeout safely releases held action;
- transfer occurs only after safe release;
- if no owner, a valid pointer-intent hand may acquire;
- non-owner hand remains fully measured.

Conflicting mouse actions are resolved deterministically.

## 7. V1 gesture compatibility

Retain unless experiment proves a change:
- index pointer;
- stable knuckle anchor near pinch;
- thumb-index click;
- true double-click;
- pinch-hold drag;
- thumb-middle scroll;
- hysteresis;
- consecutive-frame confirmation;
- scroll grace;
- click/scroll disambiguation.

## 8. Head pose

Prefer MediaPipe facial 4×4 transformation matrix.

Derive:
- yaw;
- pitch;
- roll.

Also record:
- normalized head center;
- face scale;
- relative translation;
- freshness/validity.

Head distance is relative, not metric centimetres.

## 9. Relative distance

For hand distance, V2 may compare:
- apparent palm width;
- hand bounding scale;
- MediaPipe world-Z trend.

Control must not depend on the previously unreliable 3D pinch-depth reading.

Expose:
- `relative_distance`;
- `approach_velocity`;
- `approaching`;
- `receding`.

## 10. Raw vs control data

Raw observations are preserved before filtering.

```text
RawObservation
   ├──→ Analysis
   └──→ Control stabilization
```

Never overwrite raw landmarks with smoothed coordinates.

## 11. Micro-motion

### Analysis
Possible features:
- residual RMS;
- peak-to-peak amplitude;
- X/Y RMS;
- dominant frequency estimate;
- directional coherence;
- stability radius.

These are kinematic interaction signals, not medical diagnoses.

### Control
Start from existing One Euro behavior.

Experiment with:
- adaptive dead zone;
- directional-persistence gating;
- state-aware stabilization.

A more complex stabilizer is kept only if it beats baseline.

## 12. Intentional motion

Useful features:
- net displacement;
- path length;
- directional consistency;
- velocity persistence;
- residual oscillation around low-frequency trajectory.

Oscillation around one center should influence cursor less than persistent travel in one direction.

## 13. Interaction-aware filtering

### Pointer travel
Responsive + smooth.

### Hover/low speed
Increase stability and dead-zone suppression.

### Pinch beginning
Keep V1 historical click-position stabilization.

### Drag
Add robustness only if it reduces release/re-grab without sticky release.

### Scroll
Suppress irrelevant-axis noise.

## 14. Full-screen mapping

Measure the current edge problem first.

Any V2 mapping must:
- reach all corners;
- preserve center precision;
- remain monotonic;
- remain continuous;
- avoid forcing the hand outside reliable view.

If nonlinear mapping is used, unit-test monotonicity and continuity.

## 15. Global escape

Implement a global enable/disable path.

Requirements:
- works while other apps have focus;
- releases mouse state before disable;
- does not automatically stop signal recording;
- control state and recorder state are separate.

## 16. Core data contracts

Use explicit dataclasses/value objects:
- `CameraFrameMeta`
- `Landmark`
- `HandObservation`
- `HeadObservation`
- `RawSignalFrame`
- `HandDerivedSignals`
- `TwoHandDerivedSignals`
- `HeadDerivedSignals`
- `DerivedSignalFrame`
- `IntentFrame`
- existing/updated `InputCommand`

Avoid anonymous dicts between core layers.

## 17. Recorder performance

Recorder consumes snapshots.

It must never block cursor control.

Use:
- bounded queue;
- background writer;
- dropped-record counter.

If it cannot keep up, drop recorder samples rather than backlog interaction.

## 18. Replay

Replay supports:
- Level 1 → derived → intent;
- Level 2 → intent;
- dry-run control output with no Quartz side effects.

Replay uses recorded timestamps, not wall time.

## 19. Diagnostics

Expose:
- hand count;
- track IDs;
- handedness/confidence;
- pointer owner;
- per-hand state;
- micro-motion/stability radius;
- head yaw/pitch;
- head age;
- engagement;
- recorder state;
- FPS;
- inference latency;
- dropped recorder frames.

Do not render all face landmarks by default.

## 20. Safety invariants

- pressed + owner loss → exactly one release;
- pointer transfer while pressed → release before transfer;
- global disable → release;
- camera failure → release;
- head failure does not disable hand control;
- recorder failure does not disable hand control;
- analysis code never posts Quartz events;
- only output/control path posts system events.

## 21. Performance priority

Priority:
1. safety;
2. pointer latency;
3. hand perception;
4. head-context freshness;
5. diagnostics;
6. recording completeness.

Lower head/recorder cadence before harming pointer responsiveness.


<!-- FILE: SIGNAL_SCHEMA.md -->


# V2 Signal Schema

## Principles

1. Raw observations are preserved.
2. Derived values are reproducible where practical.
3. Interpretation is separate from measurement.
4. Everything is timestamped.
5. Missing data is explicit.
6. Recordings are schema-versioned.
7. Everything stays local.

# Level 1 — Raw

## CameraFrameMeta

```python
@dataclass(frozen=True)
class CameraFrameMeta:
    frame_id: int
    source_timestamp_ns: int
    width: int
    height: int
    nominal_fps: float | None
    source_name: str
    mirrored_for_display: bool
```

Optional metadata may be included only when actually available.

## Landmark

```python
@dataclass(frozen=True)
class Landmark:
    x: float
    y: float
    z: float | None
    visibility: float | None = None
    presence: float | None = None
```

## HandObservation

```python
@dataclass(frozen=True)
class HandObservation:
    track_id: str
    source_timestamp_ns: int

    handedness_label: str | None
    handedness_confidence: float | None
    identity_confidence: float

    image_landmarks: tuple[Landmark, ...]
    world_landmarks: tuple[Landmark, ...] | None

    detection_valid: bool
```

## HeadObservation

```python
@dataclass(frozen=True)
class HeadObservation:
    source_timestamp_ns: int
    face_landmarks: tuple[Landmark, ...] | None
    transform_4x4: tuple[float, ...] | None
    valid: bool
```

Blendshape/expression data is out of V2.

## RawSignalFrame

```python
@dataclass(frozen=True)
class RawSignalFrame:
    schema_version: int
    camera: CameraFrameMeta
    hands: tuple[HandObservation, ...]
    head: HeadObservation | None
    hand_inference_ms: float | None
    head_inference_ms: float | None
```

# Level 2 — Derived

## HandDerivedSignals

```python
@dataclass(frozen=True)
class HandDerivedSignals:
    track_id: str
    timestamp_ns: int

    control_point_x: float | None
    control_point_y: float | None

    velocity_x: float | None
    velocity_y: float | None
    speed: float | None

    acceleration_x: float | None
    acceleration_y: float | None

    direction_x: float | None
    direction_y: float | None
    directional_persistence: float | None

    index_pinch_ratio: float | None
    middle_pinch_ratio: float | None

    index_extended: bool | None
    middle_extended: bool | None
    ring_extended: bool | None
    little_extended: bool | None

    hand_scale: float | None
    relative_distance: float | None
    approach_velocity: float | None
    approaching: bool | None
    receding: bool | None

    micro_motion_rms: float | None
    micro_motion_peak_to_peak: float | None
    dominant_micro_motion_hz: float | None
    micro_motion_x_rms: float | None
    micro_motion_y_rms: float | None
    stability_radius: float | None
```

If the window is too short, use `None`. Do not fabricate a number.

## TwoHandDerivedSignals

```python
@dataclass(frozen=True)
class TwoHandDerivedSignals:
    timestamp_ns: int
    hand_a_track_id: str
    hand_b_track_id: str
    inter_hand_distance: float | None
    inter_hand_distance_velocity: float | None
    moving_together_score: float | None
    motion_synchrony: float | None
    simultaneous_index_pinch: bool | None
    simultaneous_middle_pinch: bool | None
```

## HeadDerivedSignals

```python
@dataclass(frozen=True)
class HeadDerivedSignals:
    source_timestamp_ns: int
    derived_timestamp_ns: int

    yaw_deg: float | None
    pitch_deg: float | None
    roll_deg: float | None

    center_x: float | None
    center_y: float | None

    angular_velocity_yaw: float | None
    angular_velocity_pitch: float | None

    relative_distance: float | None
    distance_velocity: float | None

    facing_screen_confidence: float | None
```

## DerivedSignalFrame

```python
@dataclass(frozen=True)
class DerivedSignalFrame:
    schema_version: int
    timestamp_ns: int
    hands: tuple[HandDerivedSignals, ...]
    two_hand: TwoHandDerivedSignals | None
    head: HeadDerivedSignals | None
    head_age_ms: float | None
```

# Level 3 — Interpretation

## IntentFrame

```python
@dataclass(frozen=True)
class IntentFrame:
    timestamp_ns: int

    pointer_owner_track_id: str | None

    engaged: bool
    engagement_confidence: float

    pointing_track_id: str | None

    click_intent_track_id: str | None
    click_confidence: float

    scroll_intent_track_id: str | None
    scroll_confidence: float

    drag_intent_track_id: str | None
    drag_confidence: float

    target_selection_confidence: float

    suppress_incidental_action: bool
```

Confidence values are deterministic scores, not ML probabilities unless explicitly defined.

# Recording envelope

Recommended line record:

```json
{
  "schema_version": 1,
  "record_type": "signal_frame",
  "timestamp_ns": 1234567890,
  "raw": {},
  "derived": {},
  "intent": {}
}
```

Session manifest should include:
- schema version;
- session ID;
- timestamp;
- git commit;
- app version/branch;
- camera;
- display dimensions;
- tuning snapshot;
- experiment label;
- notes.

Use JSONL + gzip initially.

# Annotations

Allow timestamped markers:
- `expected_click`
- `expected_scroll_start`
- `expected_scroll_end`
- `expected_drag`
- `expected_no_action`
- `pointer_target`
- `hand_stationary`
- `hand_intentional_move`
- `head_turned_away`

This allows deterministic replay evaluation without recording video.


<!-- FILE: CONTROL_VS_ANALYSIS.md -->


# Control Path vs Analysis Path

This is mandatory in V2.

## Model

```text
observed motion
=
intentional motion
+
natural micro-motion
+
tracking/model noise
```

The raw signal is valuable. The raw signal is not necessarily good control input.

## Architecture

```text
Raw hand landmarks
        │
        ├──────────────────────────→ Analysis path
        │                              ├─ amplitude
        │                              ├─ frequency
        │                              ├─ stability
        │                              └─ recorder
        │
        └→ Control stabilization
               ├─ One Euro
               ├─ adaptive dead zone
               ├─ intent-motion gate
               ├─ state-aware filtering
               └→ cursor/gesture control
```

Raw landmarks are never replaced by smoothed values.

## Analysis path

Goal: preserve fine movement.

Candidate rolling-window features:
- RMS displacement around a low-frequency trajectory;
- peak-to-peak residual;
- X/Y residual RMS;
- dominant oscillation frequency estimate;
- spectral power;
- directional coherence;
- stability radius;
- directional persistence.

A 30 FPS camera limits frequency resolution and Nyquist range. Do not claim medical-grade tremor measurement.

Use terms such as:
- micro-motion;
- oscillation;
- movement variability;
- stability.

## Control path

Start with the V1 One Euro filter.

### Adaptive dead zone experiment

Estimate recent micro-motion envelope during effective stationary periods.

Concept:

```text
stability_radius = robust_recent_residual_scale
dead_zone = stability_radius × gain
```

Small oscillations inside the zone should not move the pointer.

Deliberate motion must break out quickly.

Use robust statistics, not a single maximum outlier.

### Directional persistence

Micro-motion often reverses around a center.

Deliberate movement often keeps direction for several frames.

Use a bounded `directional_persistence` signal to help separate them.

### State-aware behavior

**Pointer travel**
- responsive;
- smoothing remains moderate.

**Hover**
- more stabilization;
- adaptive dead zone more active.

**Pinch beginning**
- preserve V1 historical click-position stabilization.

**Drag**
- reduce release/re-grab due to tiny fluctuations.

**Scroll**
- suppress irrelevant-axis noise.

## Success criterion

V2 must demonstrate in the same recording:
- raw micro-motion remains measurable;
- cursor jitter decreases during stationary trials;
- deliberate target movement remains responsive;
- click/drag/scroll do not regress.

Do not keep a more complex control filter unless it beats the V1 baseline.


<!-- FILE: TWO_HAND_AND_HEAD.md -->


# Two-Hand and Head Tracking Contract

## Two-hand tracking

MediaPipe can return multiple hands, handedness, and landmarks, but V2 must add temporal identity.

### Track identity

A track stores:
- stable `track_id`;
- current handedness label;
- handedness confidence;
- identity confidence.

Handedness is not identity.

### Matching strategy

Start simple:

1. Match high-confidence handedness when non-conflicting.
2. Use wrist/palm distance to previous track.
3. Gate implausible jumps.
4. Lower confidence if ambiguous.
5. Do not swap pointer owner because detection order changed.

Only add a more complex assignment algorithm if crossing-hand recordings prove the simple approach insufficient.

## Concurrent behavior

Both hands independently produce:
- observations;
- derived signals;
- gesture states;
- micro-motion metrics.

Only one owns the OS cursor.

Valid concurrency may include:
- one hand owns pointer while the other is fully measured;
- one hand owns pointer while the other scrolls, if conflict testing proves it safe.

Do not allow:
- two simultaneous left-mouse presses;
- pointer theft during an active press;
- owner transfer without safe release.

## Head tracking

Use one face.

V2 needs:
- yaw;
- pitch;
- roll;
- normalized center X/Y;
- relative face scale/distance;
- angular velocity;
- facing-screen confidence.

V2 does not infer gaze.

"Head facing display" is not equivalent to "eyes looking at target."

## Head cadence

Head motion changes more slowly than finger motion.

If full-rate face inference hurts pointer responsiveness:
- process head less frequently;
- preserve source timestamp;
- publish latest observation;
- expose `head_age_ms`.

Head context is used only when fresh enough.

## Failure behavior

Face/head loss:
- does not stop pointer;
- does not stop gestures;
- simply removes head-based context from fusion.


<!-- FILE: FUSION_RULES.md -->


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


<!-- FILE: RECORDER_REPLAY_SPEC.md -->


# V2 Recorder and Replay Specification

## Purpose

The recorder turns V2 into a repeatable signal laboratory.

A session should answer:
- what was measured?
- what was derived?
- what was inferred?
- what control command would be emitted?
- how would a different algorithm behave on the same movement?

## Record

- session manifest;
- Level 1 raw signal frames;
- Level 2 derived frames;
- Level 3 intent frames;
- emitted control commands;
- annotations;
- performance counters.

Do not record camera video by default.

## Initial format

```text
recordings/
  <session-id>/
    manifest.json
    signals.jsonl.gz
    annotations.jsonl
```

Reasons:
- standard-library support;
- no database;
- line-oriented recovery;
- compressed;
- human-inspectable after decompression.

Replace only if measurements prove this inadequate.

## Manifest

Include:
- schema version;
- session ID;
- timestamp;
- git commit;
- branch/version;
- camera;
- resolution;
- display dimensions;
- tuning/config snapshot;
- model asset identifiers/checksums when practical;
- experiment label;
- notes.

Do not store unnecessary personal profile data.

## Performance

Recording is lower priority than interaction.

Use:
- bounded queue;
- background writer;
- dropped-frame counter.

If writer falls behind:
- drop recorder samples;
- never backlog pointer control.

## Replay modes

### Level 1 replay
Raw observations → Level 2 → Level 3.

### Level 2 replay
Derived signals → Level 3.

### Dry run
Intent → control commands, but do not post Quartz events.

Automated replay defaults to dry run.

## Determinism

Same:
- recording;
- tuning;
- code version

should produce the same replay outputs.

Use recorded timestamps, not wall clock.

## Regression corpus

Curate recordings for:
- V1 pointer;
- click;
- double-click;
- scroll;
- scroll-end edge case;
- drag;
- loose drag;
- stationary low micro-motion;
- stationary high micro-motion;
- deliberate slow movement;
- two hands;
- crossing hands;
- pointer ownership transfer;
- head facing;
- head away;
- approach/recede.

Large personal recordings should not be assumed safe for any future public repo.


<!-- FILE: IMPLEMENTATION_PLAN.md -->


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


<!-- FILE: TEST_PLAN.md -->


# V2 Test Plan

Testing has four levels.

## 1. Unit tests

### Signal schema
- serialization/deserialization;
- missing optional values;
- schema version;
- timestamp preservation.

### Hand identity
- same hand + small movement keeps track ID;
- detector list reorder does not swap track ID;
- implausible jump rejected;
- ambiguous crossing lowers identity confidence.

### Motion math
- velocity;
- acceleration;
- direction;
- directional persistence;
- inter-hand distance;
- relative velocity.

### Micro-motion
Synthetic trajectories:
- perfectly stationary;
- low-amplitude oscillation;
- high-amplitude oscillation;
- steady rightward travel;
- rightward travel + oscillation.

Verify:
- oscillation measured;
- deliberate travel has higher directional persistence;
- stability radius responds to amplitude.

### Head helpers
- transform → yaw/pitch/roll;
- angle wrapping;
- head age;
- facing-screen score.

### Pointer ownership
- first valid hand acquires;
- owner persists;
- list reorder does not transfer;
- owner loss safely releases;
- no transfer while pressed without release.

### Fusion
- V1 click geometry remains prerequisite;
- stale head context ignored;
- no head does not block click;
- scroll-exit guard prevents ambiguous click;
- same inputs produce deterministic output.

### Full-screen mapping
- monotonicity;
- continuity;
- center;
- corners;
- clamping.

## 2. Replay tests

Curated recordings:
- V1 baseline pointer;
- click;
- double-click;
- scroll;
- scroll-end edge case;
- drag;
- loose drag;
- stationary low micro-motion;
- stationary high micro-motion;
- deliberate slow movement;
- two hands;
- crossing hands;
- owner transfer;
- head facing;
- head away;
- approach/recede.

Expected output should be event/intent sequences, not fragile pixel-perfect floating-point equality.

## 3. Live tests

### Two hands
- left only;
- right only;
- both;
- crossing;
- one leaves;
- owner leaves while secondary remains.

### Full screen
Targets:
- center;
- four corners;
- four edge midpoints;
- small top/bottom edge targets.

### Head
- neutral;
- turn left/right;
- head up/down;
- move closer/farther;
- face lost.

Hand control must continue.

### Micro-motion control
Record:
- relaxed stationary hand;
- intentionally shaky hand;
- tiny deliberate corrections.

Measure raw movement and cursor movement simultaneously.

### Global escape
With another app focused:
- enable/disable;
- disable while pressed;
- disable while dragging;
- verify safe release.

## 4. Acceptance metrics

Record:
- hand FPS;
- head cadence/FPS;
- pointer output FPS;
- hand latency;
- head latency;
- tracking losses;
- hand-ID swaps;
- pointer-owner transfers;
- false clicks;
- missed clicks;
- scroll transition errors;
- drag release/re-grab;
- stationary raw-motion RMS;
- stationary cursor-motion RMS;
- full-screen target success;
- recorder dropped frames.

## Regression requirement

V2 should meet or exceed accepted V1 interaction behavior unless a trade-off is explicitly documented and accepted.


<!-- FILE: EXPERIMENT_PLAN.md -->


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


<!-- FILE: AGENTS.md -->


# Coding Agent Rules — Gesture Control Mac V2

These rules are binding.

## Baseline protection
- `v1-complete` is frozen.
- Do not rewrite working V1 interactions wholesale.
- Do not casually change thresholds.
- Preserve reference/replay behavior.

## Scope
Implement only the current phase in `IMPLEMENTATION_PLAN.md`.

Do not build ahead.

## No speculative architecture
Do not add unless currently needed:
- plugin framework;
- service locator;
- dependency-injection container;
- generic event bus;
- database;
- cloud client;
- LLM/agent layer;
- learned intent model;
- external-camera framework merely for future-proofing.

## Local only
- no network calls;
- no telemetry;
- no upload;
- no remote logs.

## Data correctness
- preserve raw measurements;
- never replace raw landmarks with smoothed coordinates;
- missing data is explicit;
- use monotonic timestamps;
- replay uses recorded timestamps;
- do not invent confidence values.

## Control vs analysis
- analysis code never posts Quartz events;
- only output/control code posts system input;
- recorder failure never blocks control;
- head failure never blocks hand control.

## Medical boundary
Do not diagnose or label a user medically from micro-motion.

Use interaction terms:
- micro-motion;
- oscillation;
- stability;
- movement variability.

## Performance
Interaction-critical hand processing has priority over:
- head context;
- diagnostics;
- recorder completeness.

Drop/decimate lower-priority work before increasing pointer latency.

## Code quality
- inspect before editing;
- smallest coherent change;
- no unrelated refactor;
- no dead code;
- no commented-out code;
- no silent exception swallowing;
- no duplicate gesture logic;
- no duplicate coordinate systems;
- comments explain why.

## Testing after every phase
1. Run existing tests.
2. Run new tests.
3. Report count.
4. Report changed files.
5. Report known limitations.
6. Stop.

Do not silently continue to next phase.

## Decision rule
If unsure whether to add an abstraction: **do not add it yet.**


<!-- FILE: MASTER_AGENT_PROMPT.md -->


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


<!-- FILE: HANDOFF_CHECKLIST.md -->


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


<!-- FILE: V2_ACCEPTANCE_TEMPLATE.md -->


# V2 Acceptance Record

**Date:**  
**Commit:**  
**Branch:**  
**Camera:**  
**Resolution/FPS:**  
**Tester:**  

## Automated tests
- Total:
- Passed:
- Failed:

## V1 regression
- Pointer:
- Click:
- Double-click:
- Scroll:
- Drag:

## Two-hand tracking
- Both hands:
- Track-ID stability:
- Crossing hands:
- Owner transfer:
- Owner loss:
- Conflicting gestures:

## Full-screen control
- center:
- top-left:
- top-right:
- bottom-left:
- bottom-right:
- edge midpoints:
- small edge targets:

## Global escape
- works with other app focused:
- disable during click:
- disable during drag:
- safe release:

## Head tracking
- yaw:
- pitch:
- roll:
- center movement:
- relative distance:
- face-loss behavior:
- pointer latency impact:

## Micro-motion / control

### Stationary relaxed
- raw RMS:
- cursor RMS:
- stability radius:

### Intentionally shaky
- raw RMS:
- cursor RMS:
- dominant-frequency estimate:

### Deliberate small movement
- target success:
- oversuppression:
- responsiveness:

## Recorder
- session:
- duration:
- frames:
- dropped recorder frames:
- replay deterministic:

## Signal fusion
For each retained rule:
- hypothesis:
- recordings:
- baseline:
- candidate:
- decision:

## Continuous session
Duration:

- tracking losses:
- false clicks:
- missed clicks:
- scroll transition errors:
- drag release/re-grab:
- pointer-owner errors:
- head-context errors:
- recorder drops:

## Final decision
- GO / MODIFY / STOP

### Rationale

...

### Accepted limitations

...


<!-- FILE: REFERENCES.md -->


# Technical References

## MediaPipe Hand Landmarker

Official Google AI Edge documentation:

https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python

Relevant V2 capabilities:
- multiple detected hands;
- 21 landmarks per hand;
- image-space and world-space landmarks;
- handedness;
- Python `num_hands` configuration;
- live-stream/current-frame workflows.

## MediaPipe Face Landmarker

Official Google AI Edge documentation:

https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker?tab=Python

Relevant V2 capabilities:
- 478 3D face landmarks;
- optional 4×4 facial transformation matrix;
- single-face tracking;
- transformation matrix can be enabled without using facial-expression interpretation.

## macOS input

Continue the existing accepted Quartz/PyObjC output path from V1.

Do not replace working system-event generation without a concrete limitation.
