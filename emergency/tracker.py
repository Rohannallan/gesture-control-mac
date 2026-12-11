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

A crowd camera's tracker (`Tracker(looks, crowd=True)`) starts tracks only from boxes of
TRACK_CROWD_SURE_SCORE, takes a lost track up again only at a look of TRACK_CROWD_REFIND_LOOK, and
moves each box by ByteTrack's Kalman filter (KalmanTrack): on MOT17 with the crowd finder, IDF1 74.2%
against 71.8% without it on fixed cameras, level on moving ones (docs/experiments/2026-12-10-mot17-tracker.md).
It also matches a box only to where each track is going, not where it was (in a crowd, where a person
was is often where the person crossing them now is), and weighs the look TRACK_CROWD_LOOK_WEIGHT times
in a pair's cost: at every 3rd frame, IDF1 69.1% against 66.2%, held-out clips 64.1% against 62.0%,
30% fewer swaps (11 December 2026).
A crowd track not yet numbered is not dropped at the first frame it is missed: it survives
TRACK_CROWD_TENTATIVE_S, kept going by unsure boxes, and is numbered after TRACK_CONFIRM_FRAMES sure
readings. A person a finder sees surely only now and then (someone lying, seen faintly by the crowd
finder) still gets a number.

A track is a number within one camera and one session. It says nothing about who the person is
(identity is separate: face_id, voice_id), and it is never merged across cameras here. Missing is
missing: a track not seen in a frame has no Detection for that frame.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from gesture_control.config import (TRACK_CONFIRM_FRAMES, TRACK_CROWD_LOOK_WEIGHT, TRACK_CROWD_REFIND_LOOK,
                                    TRACK_CROWD_SURE_SCORE, TRACK_CROWD_TENTATIVE_S,
                                    TRACK_KEEP_S, TRACK_LOOK_BLOCK, TRACK_MATCH_IOU, TRACK_REFIND_HEIGHTS,
                                    TRACK_REFIND_LOOK, TRACK_REFIND_SIZE, TRACK_SURE_SCORE)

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
    refind_look: float = TRACK_REFIND_LOOK

    def where(self, now):
        """Where the track's box would be at `now`, from its last box and velocity."""
        return tuple(np.asarray(self.box) + self.velocity * min(now - self.last_seen, 1.0))

    def update(self, box, now, look, sure=True):
        """`sure`: a sure box, counted towards the track's confirmation; an unsure one only keeps it going."""
        elapsed = now - self.last_seen
        if elapsed > 0:
            moved = (np.asarray(box) - np.asarray(self.box)) / elapsed
            self.velocity = _MOTION_KEEP * self.velocity + (1 - _MOTION_KEEP) * moved
        self.box, self.last_seen = tuple(box), now
        self.hits += sure
        self.take_look(look)

    def take_look(self, look):
        """Takes in a reading that looks like the track (all of the first)."""
        if look is not None and (self.look is None or float(np.dot(self.look, look)) >= self.refind_look):
            blended = look if self.look is None else _LOOK_KEEP * self.look + (1 - _LOOK_KEEP) * look
            self.look = blended / np.linalg.norm(blended)


_STEP_S = 1 / 30  # the Kalman filter counts in frames of a 30-a-second camera
_POSITION, _SPEED = 1 / 20, 1 / 160  # ByteTrack's noise, per unit of box height


def _measured(box):
    x1, y1, x2, y2 = box
    height = max(y2 - y1, 1e-3)
    return np.array([(x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / height, height])


def _predicted(mean, cov, frames):
    height = mean[3]
    noise = np.square(np.r_[_POSITION * height, _POSITION * height, 1e-2, _POSITION * height,
                            _SPEED * height, _SPEED * height, 1e-5, _SPEED * height]) * max(frames, 1e-3)
    move = np.eye(8)
    move[range(4), range(4, 8)] = frames
    return move @ mean, move @ cov @ move.T + np.diag(noise)


@dataclass
class KalmanTrack(Track):
    """A track whose box moves by ByteTrack's Kalman filter: centre, width over height, height and
    their speeds, noise scaled by the box's height."""
    mean: np.ndarray = None
    cov: np.ndarray = None
    _guess: tuple = None  # (now, last_seen, box): one prediction per frame, not one per pairing

    def where(self, now):
        if self.mean is None:
            return self.box
        if self._guess is None or self._guess[:2] != (now, self.last_seen):
            mean, _ = _predicted(self.mean, self.cov, min(now - self.last_seen, 1.0) / _STEP_S)
            cx, cy, ratio, height = mean[:4]
            self._guess = (now, self.last_seen,
                           (cx - ratio * height / 2, cy - height / 2, cx + ratio * height / 2, cy + height / 2))
        return self._guess[2]

    def update(self, box, now, look, sure=True):
        measured = _measured(box)
        if self.mean is None:
            height = measured[3]
            self.mean = np.r_[measured, np.zeros(4)]
            self.cov = np.diag(np.square(np.r_[2 * _POSITION * height, 2 * _POSITION * height, 1e-2,
                                               2 * _POSITION * height, 10 * _SPEED * height, 10 * _SPEED * height,
                                               1e-5, 10 * _SPEED * height]))
        else:
            mean, cov = _predicted(self.mean, self.cov, max(now - self.last_seen, 0.0) / _STEP_S)
            height = mean[3]
            seen = np.eye(4, 8)
            spread = seen @ cov @ seen.T + np.diag(np.square([_POSITION * height, _POSITION * height, 1e-1,
                                                              _POSITION * height]))
            gain = cov @ seen.T @ np.linalg.inv(spread)
            self.mean, self.cov = mean + gain @ (measured - seen @ mean), (np.eye(8) - gain @ seen) @ cov
        self.box, self.last_seen = tuple(box), now
        self.hits += sure
        self.take_look(look)


def overlap(track, box, now, last_box=True):
    """How much `box` overlaps where the track is going, or (with `last_box`) where it was last seen."""
    if not last_box:
        return iou(track.where(now), box)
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

    def __init__(self, looks=None, crowd=False):
        self.tracks, self._next, self._looks = [], 1, looks
        self._kind = KalmanTrack if crowd else Track
        self._sure = TRACK_CROWD_SURE_SCORE if crowd else TRACK_SURE_SCORE
        self._refind = TRACK_CROWD_REFIND_LOOK if crowd else TRACK_REFIND_LOOK
        self._look_weight = TRACK_CROWD_LOOK_WEIGHT if crowd else 1.0
        self._last_box = not crowd
        self._tentative_s = TRACK_CROWD_TENTATIVE_S if crowd else 0.0

    def _read_looks(self, frame, detections):
        """Each box's look, or None for all when there is no look reader. A reader with `many` reads
        the frame's boxes together (reid.Looks: half the time on CoreML)."""
        if self._looks is None or frame is None:
            return [None] * len(detections)
        if hasattr(self._looks, "many"):
            return self._looks.many(frame, [detection.box for detection in detections])
        return [self._looks(frame, detection.box) for detection in detections]

    def _match(self, tracks, detections, looks, now, refind):
        if not tracks or not detections:
            return [], list(range(len(tracks))), list(range(len(detections)))
        cost = np.full((len(tracks), len(detections)), _FAR)
        for row, track in enumerate(tracks):
            for column, detection in enumerate(detections):
                shared = overlap(track, detection.box, now, self._last_box)
                similar = alike(track.look, looks[column])
                if similar is not None and similar < TRACK_LOOK_BLOCK:
                    continue
                if shared >= TRACK_MATCH_IOU:
                    cost[row, column] = (1 - shared) + self._look_weight * (1 - similar if similar is not None else 0.5)
                elif (refind and now > track.last_seen and similar is not None and similar >= self._refind
                      and near(track, detection.box)):
                    cost[row, column] = 2 - similar
        rows, columns = linear_sum_assignment(cost)
        pairs = [(row, column) for row, column in zip(rows, columns) if cost[row, column] < _FAR]
        joined_rows = {row for row, _ in pairs}
        joined_columns = {column for _, column in pairs}
        return (pairs, [row for row in range(len(tracks)) if row not in joined_rows],
                [column for column in range(len(detections)) if column not in joined_columns])

    def sure(self, detections):
        """The detections sure enough to start a track or be refound by look: the ones whose looks are read."""
        return [detection for detection in detections if detection.score >= self._sure]

    def step(self, detections, now, frame=None, looks=None):
        """`looks`: the sure detections' looks read beforehand (in `sure` order), so they can be read
        while the previous frame is still being tracked; None reads them here."""
        sure = self.sure(detections)
        unsure = [detection for detection in detections if detection.score < self._sure]
        self.tracks = [track for track in self.tracks if now - track.last_seen <= TRACK_KEEP_S]
        sure_looks = self._read_looks(frame, sure) if looks is None else looks
        seen = {}

        pairs, left_tracks, left_sure = self._match(self.tracks, sure, sure_looks, now, refind=True)
        for row, column in pairs:
            self.tracks[row].update(sure[column].box, now, sure_looks[column])
            seen[id(self.tracks[row])] = sure[column]

        waiting = [self.tracks[row] for row in left_tracks if self.tracks[row].confirmed or self._tentative_s]
        near_waiting = [detection for detection in unsure
                        if any(overlap(track, detection.box, now, self._last_box) >= TRACK_MATCH_IOU
                               for track in waiting)]
        read = dict(zip(map(id, near_waiting), self._read_looks(frame, near_waiting)))
        unsure_looks = [read.get(id(detection)) for detection in unsure]
        pairs, _, _ = self._match(waiting, unsure, unsure_looks, now, refind=False)
        for row, column in pairs:
            waiting[row].update(unsure[column].box, now, unsure_looks[column], sure=False)
            if waiting[row].confirmed:
                seen[id(waiting[row])] = unsure[column]

        for column in left_sure:
            track = self._kind(0, sure[column].box, now, refind_look=self._refind)
            track.update(sure[column].box, now, sure_looks[column])
            track.hits = 1
            self.tracks.append(track)
            seen[id(track)] = sure[column]

        kept = []
        for track in self.tracks:
            if id(track) not in seen:
                if now - track.last_seen > (TRACK_KEEP_S if track.confirmed else self._tentative_s):
                    continue  # a new track must be seen frame after frame; an old one ends after a while
            elif not track.confirmed and track.hits >= TRACK_CONFIRM_FRAMES:
                track.confirmed, track.number = True, self._next
                self._next += 1
            kept.append(track)
        self.tracks = kept
        return {track.number: seen[id(track)] for track in self.tracks if track.confirmed and id(track) in seen}
