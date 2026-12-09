"""Down: a person lying low on the floor, outside a place for lying, and not getting up (plan P3).

    .venv/bin/python -m emergency.down datasets/2026-12-09-living-down-01

Everything here is in floor terms, from one camera's floor (floor.py), so it reads the same from a
desk, a corner or a ceiling. For each tracked person in each frame:

- height: how high the head is above the floor where the feet are, in head heights. The head is
  the nose, or the eyes and ears without it; the feet are the seen ankles. Without both, or with
  the feet at or above the horizon, the height is None: unavailable, never low.
- rise: that height against the person's own standing height (the middle of their standing
  moments once DOWN_OWN_MOMENTS are seen, otherwise 1, a usual adult), so a child is measured
  against themselves.
- posture: upright at DOWN_UPRIGHT_RISE or more, lying under DOWN_LYING_RISE, low in between
  (sitting, kneeling, crouching, bending). A word for where the body is, never a reading of why.

A down episode opens when a person has been lying, outside a confirmed rest zone (zones.py), for
DOWN_HOLD_S. It keeps how they went down (seconds from last upright to first lying: None if never
seen upright) and ends once they have been low or upright for DOWN_UP_HOLD_S. Missing frames
change nothing: a track not seen is unknown, neither down nor up.

Known limit, from geometry: a person lying with their feet toward a high camera looks like a
person sitting (the head is further off, so it shows high in the picture). From a corner camera
1.7 head heights up, tilted 35 degrees, such a person reads low out to about 3 m, lying beyond. A second camera from the side, or P5's slower "low, not moving" rules, cover it.

A down episode is an observation (scope §26): it is not a fall, a faint or any cause, and it is not
an alert. The incident engine (P4) decides what happens next.
"""

import argparse
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from emergency import zones as zone_file
from emergency.floor import Floor, upright_sample
from gesture_control.config import (DOWN_HOLD_S, DOWN_LYING_RISE, DOWN_OWN_MOMENTS, DOWN_UP_HOLD_S,
                                    DOWN_UPRIGHT_RISE, PEOPLE_KEYPOINT_SCORE)

UPRIGHT, LOW, LYING = "upright", "low", "lying"
_HEAD, _FEET = (0, 1, 2, 3, 4), (15, 16)


def _mean(points, indices):
    seen = [points[index] for index in indices if points[index][2] > PEOPLE_KEYPOINT_SCORE]
    if not seen:
        return None
    return sum(point[0] for point in seen) / len(seen), sum(point[1] for point in seen) / len(seen)


def feet(points):
    """The point between the seen ankles, or None."""
    return None if points is None else _mean(points, _FEET)


def height(points, floor):
    """How high the head is above the floor at the feet, in head heights; None when unavailable."""
    if points is None:
        return None
    foot = feet(points)
    head = points[0][:2] if points[0][2] > PEOPLE_KEYPOINT_SCORE else _mean(points, _HEAD[1:])
    if foot is None or head is None:
        return None
    ahead = floor.floor_distance(foot[1])
    if ahead is None:
        return None
    return floor.height_above(head[1], ahead)


def posture(rise):
    if rise is None:
        return None
    if rise >= DOWN_UPRIGHT_RISE:
        return UPRIGHT
    return LYING if rise < DOWN_LYING_RISE else LOW


@dataclass
class _Person:
    standing: list = field(default_factory=list)
    last_upright: float = None
    lying_since: float = None
    up_since: float = None
    episode: dict = None


class DownWatch:
    """Down episodes for the tracks of one camera. One owner: whoever reads that camera's tracks."""

    def __init__(self, floor, zones=()):
        self.floor, self.zones, self.people, self.episodes = floor, list(zones), {}, []

    def own_standing(self, number):
        moments = self.people[number].standing if number in self.people else []
        return statistics.median(moments) if len(moments) >= DOWN_OWN_MOMENTS else 1.0

    def step(self, number, points, now):
        """One frame of one track. Returns (height, rise, posture, rest zone kind or None)."""
        person = self.people.setdefault(number, _Person())
        measured = height(points, self.floor)
        if measured is not None and upright_sample(points, (self.floor.width, self.floor.height)) is not None:
            person.standing.append(measured)
        rise = None if measured is None else measured / self.own_standing(number)
        state = posture(rise)
        rest = zone_file.rest_zone(self.zones, feet(points))
        if state is None:
            return measured, rise, state, rest
        if state == UPRIGHT:
            person.last_upright = now
        if state == LYING and rest is None:
            person.up_since = None
            if person.lying_since is None:
                person.lying_since = now
            if person.episode is None and now - person.lying_since >= DOWN_HOLD_S:
                went = None if person.last_upright is None else round(person.lying_since - person.last_upright, 2)
                person.episode = {"track": number, "start": person.lying_since, "opened": now, "end": None,
                                  "went_down_s": went}
                self.episodes.append(person.episode)
        elif state == LYING:
            person.lying_since = None  # lying where lying is normal
        else:
            person.lying_since = None
            if person.episode is not None:
                if person.up_since is None:
                    person.up_since = now
                if now - person.up_since >= DOWN_UP_HOLD_S:
                    person.episode["end"] = person.up_since
                    person.episode, person.up_since = None, None
        return measured, rise, state, rest


def watch_take(folder, label, floor, zones):
    """(episodes, seconds per posture per track) for one camera's tracks file. Episode times are
    the take's own monotonic seconds, the same clock for every camera of the take."""
    from emergency.track_take import read_tracks

    watch, seconds, previous = DownWatch(floor, zones), {}, {}
    _, frames = read_tracks(Path(folder) / f"tracks-{label}.jsonl")
    for frame in frames:
        now = frame["timestamp_ns"] / 1e9
        for person in frame["people"]:
            _, _, state, rest = watch.step(person["track"], person["points"], now)
            name = "unavailable" if state is None else (f"{state} in {rest}" if rest else state)
            if person["track"] in previous:
                per = seconds.setdefault(person["track"], {})
                per[name] = per.get(name, 0.0) + now - previous[person["track"]]
            previous[person["track"]] = now
    return watch.episodes, seconds


def take_start(folder):
    """The take's first frame time, in its own monotonic seconds, over all its cameras."""
    import glob

    firsts = []
    for path in glob.glob(str(Path(folder) / "*-frames.jsonl")):
        with open(path, encoding="utf-8") as lines:
            first = lines.readline()
        if first:
            firsts.append(json.loads(first)["timestamp_ns"] / 1e9)
    return min(firsts) if firsts else 0.0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("take", type=Path)
    args = parser.parse_args(argv)
    manifest = json.loads((args.take / "manifest.json").read_text(encoding="utf-8"))
    for camera in manifest["cameras"]:
        label = camera["label"]
        floor_path = args.take / f"floor-{label}.json"
        if not floor_path.exists():
            print(f"{label}: no floor; run emergency.floor first. Down is unavailable for this camera.")
            continue
        floor = Floor.from_json(json.loads(floor_path.read_text(encoding="utf-8")))
        episodes, seconds = watch_take(args.take, label, floor, zone_file.read(args.take / f"zones-{label}.json"))
        (args.take / f"down-{label}.json").write_text(json.dumps({"camera": label, "episodes": episodes}) + "\n")
        start = take_start(args.take)
        print(f"{label}: {len(episodes)} down episodes")
        for episode in episodes:
            end = "still down" if episode["end"] is None else f"up at {episode['end'] - start:.1f} s"
            print(f"  track {episode['track']}: lying from {episode['start'] - start:.1f} s, {end}; "
                  f"went down in {episode['went_down_s']} s")
        for number, per in sorted(seconds.items()):
            listed = ", ".join(f"{name} {value:.1f} s" for name, value in sorted(per.items(), key=lambda item: -item[1]))
            print(f"  track {number}: {listed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
