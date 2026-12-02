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
