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
