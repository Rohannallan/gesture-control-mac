"""ByteTrack's Kalman filter for a track's box, as a variant of tracker.Track's motion (fix plan part 1).

State: centre x, centre y, width over height, height, and their speeds per frame (30 frames a
second of elapsed time). Noise scales with the box's height (ByteTrack: position 1/20, speed 1/160).
`install()` swaps Track.where and Track.update for these; `remove()` puts the originals back.
"""

import numpy as np

import emergency.tracker as tracker_module

_STEP_S = 1 / 30
_POSITION, _SPEED = 1 / 20, 1 / 160
_original = {}


def _measure(box):
    x1, y1, x2, y2 = box
    h = max(y2 - y1, 1e-3)
    return np.array([(x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / h, h])


def _box(state):
    cx, cy, a, h = state[:4]
    w = a * h
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _motion(frames):
    move = np.eye(8)
    for i in range(4):
        move[i, 4 + i] = frames
    return move


def _predict(mean, cov, frames):
    h = mean[3]
    q = np.square(np.r_[_POSITION * h, _POSITION * h, 1e-2, _POSITION * h,
                        _SPEED * h, _SPEED * h, 1e-5, _SPEED * h]) * max(frames, 1e-3)
    move = _motion(frames)
    return move @ mean, move @ cov @ move.T + np.diag(q)


def where(self, now):
    if getattr(self, "kf_mean", None) is None:
        return self.box
    frames = min(now - self.last_seen, 1.0) / _STEP_S
    mean, _ = _predict(self.kf_mean, self.kf_cov, frames)
    return _box(mean)


def update(self, box, now, look):
    measured = _measure(box)
    if getattr(self, "kf_mean", None) is None:
        h = measured[3]
        self.kf_mean = np.r_[measured, np.zeros(4)]
        self.kf_cov = np.diag(np.square(np.r_[2 * _POSITION * h, 2 * _POSITION * h, 1e-2, 2 * _POSITION * h,
                                              10 * _SPEED * h, 10 * _SPEED * h, 1e-5, 10 * _SPEED * h]))
    else:
        frames = max(now - self.last_seen, 0.0) / _STEP_S
        mean, cov = _predict(self.kf_mean, self.kf_cov, frames)
        h = mean[3]
        r = np.diag(np.square([_POSITION * h, _POSITION * h, 1e-1, _POSITION * h]))
        project = np.eye(4, 8)
        s = project @ cov @ project.T + r
        gain = cov @ project.T @ np.linalg.inv(s)
        self.kf_mean = mean + gain @ (measured - project @ mean)
        self.kf_cov = (np.eye(8) - gain @ project) @ cov
    self.box, self.last_seen = tuple(box), now
    self.hits += 1
    if look is not None and (self.look is None or float(np.dot(self.look, look)) >= tracker_module.TRACK_REFIND_LOOK):
        blended = look if self.look is None else tracker_module._LOOK_KEEP * self.look + (1 - tracker_module._LOOK_KEEP) * look
        self.look = blended / np.linalg.norm(blended)


def install():
    _original.update(where=tracker_module.Track.where, update=tracker_module.Track.update)
    tracker_module.Track.where, tracker_module.Track.update = where, update


def remove():
    tracker_module.Track.where, tracker_module.Track.update = _original["where"], _original["update"]
