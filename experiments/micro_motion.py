"""Experiment A: does anything beat the V1 One Euro filter at keeping hand wobble out of the cursor?

    .venv/bin/python experiments/micro_motion.py recordings/NAME [more recordings ...]

Each recording is replayed through the live pipeline, which gives the pointer before
smoothing (raw) and after (V1's One Euro filter) on every frame. Candidate stabilisers are
then run on the same raw pointer. Frames are sorted by what the raw hand was doing over the
previous second:

  still     the hand stayed within a small circle (net travel and spread both small)
  moving    the hand travelled steadily (high directional persistence, real distance)

and each candidate is scored on

  still jitter     RMS of the cursor about its own one-second trend, in pixels: lower is better
  still drift      how far the cursor sits from the raw hand's one-second mean, in pixels
  moving lag       mean distance of the cursor behind the raw pointer while travelling, in pixels
  start delay      frames from the hand starting to travel until the cursor has moved 5 px

on a 1710 x 1112 display. Nothing here changes the program; it prints a table.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gesture_control import recording, replay  # noqa: E402
from gesture_control.config import SMOOTH_BETA, SMOOTH_MIN_CUTOFF  # noqa: E402
from gesture_control.mapping import Display  # noqa: E402
from gesture_control.tracking import OneEuro  # noqa: E402

DISPLAY = Display(0.0, 0.0, 1710.0, 1112.0)
SIZE = np.array([DISPLAY.width, DISPLAY.height])
WINDOW_S = 1.0
STILL_RADIUS = 0.01  # screen fractions: the raw hand stayed within this of its window mean
MOVING_PERSISTENCE, MOVING_DISTANCE = 0.8, 0.05


def pointer_runs(path):
    """Unbroken runs of (time, raw pointer) while the hand points: no pinch, no scroll, hand in view."""
    runs, current = [], []
    for step in replay.replay(recording.load(path), DISPLAY):
        state = None if step.result is None else step.result.primary
        pointing = (state is not None and state.seen and state.pointer_raw is not None
                    and not state.facts.pinched and not state.facts.scrolling)
        if pointing and (not current or step.t - current[-1][0] <= 0.1):
            current.append((step.t, *state.pointer_raw))
        else:
            if len(current) > 45:
                runs.append(np.array(current))
            current = [(step.t, *state.pointer_raw)] if pointing else []
    if len(current) > 45:
        runs.append(np.array(current))
    return runs


# --- Candidates: each takes a run's times and raw positions and returns cursor positions.
def one_euro(t, raw, min_cutoff=SMOOTH_MIN_CUTOFF, beta=SMOOTH_BETA):
    smooth = OneEuro(min_cutoff, beta)
    return np.array([smooth(p, now) for p, now in zip(raw, t)])


def dead_zone(t, raw, gain=1.0):
    """One Euro, then a band the cursor does not move inside.

    The band's radius is the hand's own wobble times `gain`: the 90th percentile of the raw
    pointer's distance from its one-second trend, measured only while the hand is still and
    kept from the last time it was. The cursor holds until the smoothed pointer leaves the
    band, then follows it at the band's edge, so there is no jump when it starts to move.
    """
    smoothed, out, held, radius = one_euro(t, raw), [], None, 0.0
    for i, target in enumerate(smoothed):
        window = (t > t[i] - WINDOW_S) & (t <= t[i])
        points = raw[window]
        if window.sum() >= 20 and np.linalg.norm(points - points.mean(axis=0), axis=1).max() <= STILL_RADIUS:
            radius = gain * float(np.percentile(np.linalg.norm(detrend(t[window], points), axis=1), 90))
        if held is None:
            held = target
        offset = target - held
        distance = float(np.linalg.norm(offset))
        if distance > radius:
            held = target - offset / distance * radius
        out.append(held)
    return np.array(out)


def persistence_gate(t, raw, low_cutoff=0.8):
    """One Euro whose minimum cutoff drops while the hand is going nowhere.

    Directional persistence over the last half second (net travel over path length) is near
    0 for wobble and near 1 for travel; the minimum cutoff slides between `low_cutoff` and
    the V1 value with it.
    """
    smooth, out = OneEuro(SMOOTH_MIN_CUTOFF, SMOOTH_BETA), []
    for i, (p, now) in enumerate(zip(raw, t)):
        recent = raw[(t > now - 0.5) & (t <= now)]
        path = np.hypot(*np.diff(recent, axis=0).T).sum() if len(recent) > 1 else 0.0
        persistence = float(np.linalg.norm(recent[-1] - recent[0]) / path) if path > 0 else 0.0
        smooth.min_cutoff = low_cutoff + (SMOOTH_MIN_CUTOFF - low_cutoff) * persistence
        out.append(smooth(p, now))
    return np.array(out)


def detrend(t, values):
    centred = (t - t.mean())[:, None]
    slope = (centred * (values - values.mean(axis=0))).sum(axis=0) / (centred ** 2).sum()
    return values - values.mean(axis=0) - slope * centred


CANDIDATES = {
    "A  One Euro (V1)": one_euro,
    "B  + dead zone x1.0": dead_zone,
    "B  + dead zone x2.0": lambda t, raw: dead_zone(t, raw, gain=2.0),
    "C  + persistence gate 0.8 Hz": persistence_gate,
    "C  + persistence gate 0.3 Hz": lambda t, raw: persistence_gate(t, raw, low_cutoff=0.3),
    "-  One Euro, min cutoff 1.0 Hz": lambda t, raw: one_euro(t, raw, min_cutoff=1.0),
}


def score(runs, candidate):
    still_jitter, still_drift, moving_lag, delays, raw_jitter = [], [], [], [], []
    for run in runs:
        t, raw = run[:, 0], run[:, 1:3]
        cursor = candidate(t, raw)
        was_still = False
        for i in range(len(t)):
            window = (t > t[i] - WINDOW_S) & (t <= t[i])
            if window.sum() < 20 or t[i] - t[window][0] < 0.8 * WINDOW_S:
                was_still = False
                continue
            points = raw[window]
            spread = np.linalg.norm(points - points.mean(axis=0), axis=1).max()
            if spread <= STILL_RADIUS:
                still_jitter.append((detrend(t[window], cursor[window] * SIZE) ** 2).sum(axis=1).mean())
                raw_jitter.append((detrend(t[window], points * SIZE) ** 2).sum(axis=1).mean())
                still_drift.append(np.linalg.norm((cursor[i] - points.mean(axis=0)) * SIZE))
                was_still = True
                continue
            recent = raw[(t > t[i] - 0.5) & (t <= t[i])]
            path = np.hypot(*np.diff(recent, axis=0).T).sum()
            net = np.linalg.norm(recent[-1] - recent[0])
            if path > 0 and net / path >= MOVING_PERSISTENCE and net >= MOVING_DISTANCE:
                moving_lag.append(np.linalg.norm((cursor[i] - raw[i]) * SIZE))
            if was_still:  # the hand has just left its resting circle: how long until the cursor follows?
                moved = np.linalg.norm((cursor[i:i + 30] - cursor[i - 1]) * SIZE, axis=1)
                raw_moved = np.linalg.norm((raw[i:i + 30] - raw[i - 1]) * SIZE, axis=1)
                if raw_moved.max(initial=0) > 60 and (moved > 5).any():  # a real departure, not a twitch
                    delays.append(int(np.argmax(moved > 5)) - int(np.argmax(raw_moved > 5)))
            was_still = False
    return (len(still_jitter), np.sqrt(np.mean(raw_jitter)), np.sqrt(np.mean(still_jitter)), np.mean(still_drift),
            len(moving_lag), np.mean(moving_lag), len(delays), np.mean(delays) if delays else float("nan"))


def main(paths):
    runs = [run for path in paths for run in pointer_runs(path)]
    seconds = sum(run[-1, 0] - run[0, 0] for run in runs)
    print(f"{len(paths)} recordings, {len(runs)} unbroken pointing runs, {seconds:.0f} s of pointing\n")
    print(f"{'candidate':32s} {'still frames':>12s} {'raw px':>7s} {'jitter px':>9s} {'drift px':>8s}"
          f" {'moving frames':>13s} {'lag px':>7s} {'starts':>6s} {'delay frames':>12s}")
    for name, candidate in CANDIDATES.items():
        n, raw_px, jitter, drift, m, lag, starts, delay = score(runs, candidate)
        print(f"{name:32s} {n:12d} {raw_px:7.2f} {jitter:9.2f} {drift:8.2f} {m:13d} {lag:7.1f} {starts:6d} {delay:12.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
