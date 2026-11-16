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
