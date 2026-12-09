"""Tracks: one number per person, per camera, for as long as that person is in view.

Each frame's Detections (people.py) are joined to the tracks there are (the ByteTrack idea, with
an appearance cue as in BoT-SORT):
1. Sure boxes (score at least TRACK_SURE_SCORE) are matched first, to where each track was going
   or where it was last seen (a sudden arm or a bend can throw its movement off), by overlap: at
   least TRACK_MATCH_IOU. Every sure box's look is read (reid.py): looks that are unlike (under
   TRACK_LOOK_BLOCK) never join, and alike looks make a pair cheaper. Two people are never merged:
   a split (a new number) is better than a swap. A track's look takes in only readings that look
   like it. A track out of sight for a moment is taken up by a sure box near where it was, of a
   similar size, that looks like it (TRACK_REFIND_LOOK).
2. Unsure boxes then keep a seen track going, by overlap, if they do not look unlike it. They
   never start a track.
3. A sure box left over starts a new track, counted once it has been seen TRACK_CONFIRM_FRAMES
   frames in a row. A track unseen for TRACK_KEEP_S ends; a returning person gets a new number.

A track is a number within one camera and one session. It says nothing about who the person is
(identity is separate: face_id, voice_id), and it is never merged across cameras here. Missing is
missing: a track not seen in a frame has no Detection for that frame.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from gesture_control.config import (TRACK_CONFIRM_FRAMES, TRACK_KEEP_S, TRACK_LOOK_BLOCK,
                                    TRACK_MATCH_IOU, TRACK_REFIND_HEIGHTS, TRACK_REFIND_LOOK, TRACK_REFIND_SIZE,
                                    TRACK_SURE_SCORE)

_FAR = 1e6  # cost of a pair that may not be joined
_MOTION_KEEP = 0.5  # how much of the previous velocity each new frame keeps
_LOOK_KEEP = 0.8  # how much of a track's look each new reading keeps


def iou(a, b):
    """Overlap of two boxes (x1, y1, x2, y2): shared area over joint area."""
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    return shared / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared)


def alike(a, b):
    """How alike two looks are, 1 the same; None when either is unknown."""
    if a is None or b is None:
        return None
    return float(np.dot(a, b))


@dataclass
class Track:
    number: int
    box: tuple
    last_seen: float
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4))
    hits: int = 1
    confirmed: bool = False
    look: np.ndarray = None

    def where(self, now):
        """Where the track's box would be at `now`, from its last box and velocity."""
        return tuple(np.asarray(self.box) + self.velocity * min(now - self.last_seen, 1.0))

    def update(self, box, now, look):
        elapsed = now - self.last_seen
        if elapsed > 0:
            moved = (np.asarray(box) - np.asarray(self.box)) / elapsed
            self.velocity = _MOTION_KEEP * self.velocity + (1 - _MOTION_KEEP) * moved
        self.box, self.last_seen = tuple(box), now
        self.hits += 1
        if look is not None and (self.look is None or float(np.dot(self.look, look)) >= TRACK_REFIND_LOOK):
            blended = look if self.look is None else _LOOK_KEEP * self.look + (1 - _LOOK_KEEP) * look
            self.look = blended / np.linalg.norm(blended)


def overlap(track, box, now):
    return max(iou(track.where(now), box), iou(track.box, box))


def near(track, box):
    """True when `box` is near where the track was last seen and of a similar size."""
    old = track.box
    height = old[3] - old[1]
    centre_old = ((old[0] + old[2]) / 2, (old[1] + old[3]) / 2)
    centre_new = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    if np.hypot(centre_new[0] - centre_old[0], centre_new[1] - centre_old[1]) > TRACK_REFIND_HEIGHTS * height:
        return False
    return 1 / TRACK_REFIND_SIZE <= (box[3] - box[1]) / height <= TRACK_REFIND_SIZE


class Tracker:
    """The tracks of one camera. `step` takes one frame's Detections and returns {number: Detection}
    for the confirmed tracks seen in that frame. `looks(frame, box)` reads a person's look (reid.py);
    without it, tracks join by overlap only."""

    def __init__(self, looks=None):
        self.tracks, self._next, self._looks = [], 1, looks

    def _read_looks(self, frame, detections):
        """Each box's look, or None for all when there is no look reader."""
        if self._looks is None or frame is None:
            return [None] * len(detections)
        return [self._looks(frame, detection.box) for detection in detections]

    def _match(self, tracks, detections, looks, now, refind):
        if not tracks or not detections:
            return [], list(range(len(tracks))), list(range(len(detections)))
        cost = np.full((len(tracks), len(detections)), _FAR)
        for row, track in enumerate(tracks):
            for column, detection in enumerate(detections):
                shared = overlap(track, detection.box, now)
                similar = alike(track.look, looks[column])
                if similar is not None and similar < TRACK_LOOK_BLOCK:
                    continue
                if shared >= TRACK_MATCH_IOU:
                    cost[row, column] = (1 - shared) + (1 - similar if similar is not None else 0.5)
                elif (refind and now > track.last_seen and similar is not None and similar >= TRACK_REFIND_LOOK
                      and near(track, detection.box)):
                    cost[row, column] = 2 - similar
        rows, columns = linear_sum_assignment(cost)
        pairs = [(row, column) for row, column in zip(rows, columns) if cost[row, column] < _FAR]
        joined_rows = {row for row, _ in pairs}
        joined_columns = {column for _, column in pairs}
        return (pairs, [row for row in range(len(tracks)) if row not in joined_rows],
                [column for column in range(len(detections)) if column not in joined_columns])

    def step(self, detections, now, frame=None):
        sure = [detection for detection in detections if detection.score >= TRACK_SURE_SCORE]
        unsure = [detection for detection in detections if detection.score < TRACK_SURE_SCORE]
        sure_looks = self._read_looks(frame, sure)
        self.tracks = [track for track in self.tracks if now - track.last_seen <= TRACK_KEEP_S]
        seen = {}

        pairs, left_tracks, left_sure = self._match(self.tracks, sure, sure_looks, now, refind=True)
        for row, column in pairs:
            self.tracks[row].update(sure[column].box, now, sure_looks[column])
            seen[id(self.tracks[row])] = sure[column]

        waiting = [self.tracks[row] for row in left_tracks if self.tracks[row].confirmed]
        near_waiting = [detection for detection in unsure
                        if any(overlap(track, detection.box, now) >= TRACK_MATCH_IOU for track in waiting)]
        read = dict(zip(map(id, near_waiting), self._read_looks(frame, near_waiting)))
        unsure_looks = [read.get(id(detection)) for detection in unsure]
        pairs, _, _ = self._match(waiting, unsure, unsure_looks, now, refind=False)
        for row, column in pairs:
            waiting[row].update(unsure[column].box, now, unsure_looks[column])
            seen[id(waiting[row])] = unsure[column]

        for column in left_sure:
            track = Track(0, sure[column].box, now)
            track.update(sure[column].box, now, sure_looks[column])
            track.hits = 1
            self.tracks.append(track)
            seen[id(track)] = sure[column]

        kept = []
        for track in self.tracks:
            if id(track) not in seen:
                if not track.confirmed or now - track.last_seen > TRACK_KEEP_S:
                    continue  # a new track must be seen frame after frame; an old one ends after a while
            elif not track.confirmed and track.hits >= TRACK_CONFIRM_FRAMES:
                track.confirmed, track.number = True, self._next
                self._next += 1
            kept.append(track)
        self.tracks = kept
        return {track.number: seen[id(track)] for track in self.tracks if track.confirmed and id(track) in seen}
