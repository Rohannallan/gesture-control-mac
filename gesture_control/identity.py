"""Hand identity: which detected hand is which, from one frame to the next.

MediaPipe returns the hands it finds in no dependable order, so the order is never used.
There are two tracks, hand_0 and hand_1, and each detected hand is given to one of them:

- A hand that was being followed a moment ago stays with its track if it is near where the
  track was. Nothing else is trusted over that.
- A track that has not been seen for a few frames (hands hide each other when they cross)
  is picked up again by which hand it was, left or right, and then by where it was.
- A track that has been gone longer keeps only the memory of which hand it was.

Handedness is a property of a track. It is never what makes the track.
"""

import itertools
import math
from typing import Optional

from gesture_control.config import HAND_GONE_S, HANDEDNESS_CONFIDENT, MAX_HAND_SPEED, TRACK_FRESH_S
from gesture_control.perception import INDEX_MCP, WRIST
from gesture_control.signals import HandObservation, to_seconds

TRACK_IDS = ("hand_0", "hand_1")
LITTLE_MCP = 17

# What each kind of match costs, on top of the distance moved (in frame heights, never more
# than 1.7). These only rank the options: staying with a track always beats starting one,
# unless the hand both jumped and is the other hand.
_JUMPED = 3.0  # farther from a fresh track than a hand can move in the time
_NEW_TRACK = 5.0  # taking a track that is not being followed
_OTHER_HAND = 6.0  # the track was the left hand and this is the right, or the reverse


class _Track:
    def __init__(self):
        self.position = None  # palm centre, in frame heights
        self.seen_t = -math.inf
        self.label: Optional[str] = None  # which hand it last confidently was


class HandIdentities:
    def __init__(self):
        self._tracks = {track_id: _Track() for track_id in TRACK_IDS}

    def assign(self, detections, width, height, source_timestamp_ns):
        """The detections as HandObservations, each with its track, in track order."""
        now = to_seconds(source_timestamp_ns)
        detections = detections[:len(TRACK_IDS)]
        positions = [_palm(d.image_landmarks, width, height) for d in detections]

        def distance(i, track_id):
            track = self._tracks[track_id]
            return math.dist(positions[i], track.position) if now - track.seen_t <= HAND_GONE_S else None

        def other_hand(i, track_id):
            d, label = detections[i], self._tracks[track_id].label
            return (label is not None and d.handedness_label is not None and d.handedness_label != label
                    and d.handedness_confidence >= HANDEDNESS_CONFIDENT)

        def jumped(i, track_id):
            moved, waited = distance(i, track_id), now - self._tracks[track_id].seen_t
            return moved is not None and moved > MAX_HAND_SPEED * max(waited, 1e-3)

        def cost(i, track_id):
            moved, age = distance(i, track_id), now - self._tracks[track_id].seen_t
            if moved is None:  # not being followed: only the memory of which hand it was is left
                return _NEW_TRACK + 0.5 * other_hand(i, track_id) + 0.01 * TRACK_IDS.index(track_id)
            if age <= TRACK_FRESH_S:
                return moved + (_JUMPED + _OTHER_HAND * other_hand(i, track_id) if jumped(i, track_id) else 0.0)
            return moved + _OTHER_HAND * other_hand(i, track_id)

        options = sorted(itertools.permutations(TRACK_IDS, len(detections)),
                         key=lambda option: sum(cost(i, track_id) for i, track_id in enumerate(option)))
        chosen = options[0] if detections else ()
        rival = options[1] if len(options) > 1 else None

        observations = []
        for i, track_id in enumerate(chosen):
            d = detections[i]
            observations.append(HandObservation(
                track_id, source_timestamp_ns, d.handedness_label, d.handedness_confidence,
                self._confidence(i, track_id, rival and rival[i], distance, other_hand, jumped, now),
                d.image_landmarks, d.world_landmarks, True))
        for i, track_id in enumerate(chosen):
            track, d = self._tracks[track_id], detections[i]
            track.position, track.seen_t = positions[i], now
            if d.handedness_label is not None and d.handedness_confidence >= HANDEDNESS_CONFIDENT:
                track.label = d.handedness_label
        return tuple(sorted(observations, key=lambda o: o.track_id))

    def _confidence(self, i, track_id, rival_id, distance, other_hand, jumped, now):
        """How sure this hand's track is, from 0 to 1.

        1.0 for a new track or an uncontested continuation. Lower when the hand jumped
        (the speed limit over the speed it would have needed), and lower when the other
        track was nearly as close (1 - this distance / that distance), unless handedness
        tells the two apart.
        """
        moved = distance(i, track_id)
        if moved is None:
            return 1.0
        waited = max(now - self._tracks[track_id].seen_t, 1e-3)
        plausible = min(1.0, MAX_HAND_SPEED * waited / moved) if jumped(i, track_id) else 1.0
        rival = None if rival_id is None else distance(i, rival_id)
        if rival is None:
            return plausible
        if other_hand(i, rival_id) and not other_hand(i, track_id):
            return plausible
        separation = 1.0 - moved / rival if rival > moved else 0.0
        return min(plausible, separation)


def _palm(landmarks, width, height):
    """The palm's centre in frame heights (aspect-correct): steadier than any fingertip."""
    points = [landmarks[i] for i in (WRIST, INDEX_MCP, LITTLE_MCP)]
    return (sum(p.x for p in points) / 3 * width / height, sum(p.y for p in points) / 3)
