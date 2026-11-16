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
