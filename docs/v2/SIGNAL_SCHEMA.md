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
