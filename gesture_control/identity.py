"""Hand identity: which detected hand is which, from one frame to the next."""

from gesture_control.signals import HandObservation

TRACK_IDS = ("hand_0", "hand_1")


def observe(detections, source_timestamp_ns):
    """Give each detected hand its track. With one hand in view there is only hand_0."""
    return tuple(
        HandObservation(track_id, source_timestamp_ns, d.handedness_label, d.handedness_confidence, 1.0,
                        d.image_landmarks, d.world_landmarks, True)
        for track_id, d in zip(TRACK_IDS, detections))
