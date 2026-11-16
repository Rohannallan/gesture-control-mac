"""Level 2: signals derived from the raw frame alone.

Nothing here reads the control path's state, so replaying the same raw frames gives the
same derived frames. Positions are in active-region coordinates (0..1 across the screen),
the same units the pointer uses.
"""

from gesture_control.config import POINTER_BASE
from gesture_control.gestures import hand_size, pinch_ratio
from gesture_control.mapping import to_region
from gesture_control.perception import INDEX_TIP, MIDDLE_TIP
from gesture_control.signals import SCHEMA_VERSION, DerivedSignalFrame, HandDerivedSignals


class SignalDeriver:
    def update(self, raw):
        """The derived frame for one raw frame."""
        width, height = raw.camera.width, raw.camera.height
        hands = tuple(self._hand(hand, width, height, raw.processed_timestamp_ns) for hand in raw.hands)
        return DerivedSignalFrame(SCHEMA_VERSION, raw.processed_timestamp_ns, hands, None, None, None)

    def no_frame(self, timestamp_ns):
        """The derived frame for a moment the camera delivered nothing."""
        return DerivedSignalFrame(SCHEMA_VERSION, timestamp_ns, (), None, None, None)

    def _hand(self, hand, width, height, timestamp_ns):
        landmarks = hand.image_landmarks
        # The index knuckle: the part of the hand the pointer is anchored to, and one a pinch barely moves.
        knuckle = landmarks[POINTER_BASE]
        point = to_region(knuckle.x, knuckle.y)
        return HandDerivedSignals(
            hand.track_id, timestamp_ns,
            control_point_x=float(point[0]), control_point_y=float(point[1]),
            index_pinch_ratio=pinch_ratio(landmarks, width, height, INDEX_TIP),
            middle_pinch_ratio=pinch_ratio(landmarks, width, height, MIDDLE_TIP),
            hand_scale=hand_size(landmarks, width, height) / height,
        )
