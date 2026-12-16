"""The build: the model flies to pieces, and he puts it together against the clock, in an order that would work on a
real one. Let go at its place too early, a part does not go in, and that counts. No camera, window or clock."""

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.assembly import IN_PLACE, Assembly, Pose
from gesture_control.config import (
    BUILD_APART_S, BUILD_FLY_S, BUILD_LEVELS, BUILD_PIECE_SCALE, BUILD_SCALE, BUILD_SLOTS_CM, BUILD_TURN_DEG,
)


def _slots():
    """Places round the model where a part can lie, nearest to it first."""
    (wide, high), (step_x, step_y), (clear_x, clear_y) = BUILD_SLOTS_CM
    across, up = np.arange(-wide, wide + 0.1, step_x), np.arange(-high, high + 0.1, step_y)
    found = [(x, y) for x in across for y in up if abs(x) > clear_x or abs(y) > clear_y]
    return sorted(found, key=lambda at: (max(abs(at[0]) / wide, abs(at[1]) / high), at))


def order_off(assembly):
    """Every part that can come off, in an order that works on a real one. The last one is left: it is built on."""
    trial, order = Assembly(assembly.parts.values()), []
    while len(order) < len(assembly.parts) - 1:
        # The one that has the most in the way of it goes as late as it can, so that a short build is of outer parts.
        free = [name for name in trial.parts if name not in trial.moved and not trial.in_the_way(name)]
        name = min(free, key=lambda part: (len(assembly.way_to(part)), list(trial.parts).index(part)))
        trial.put(name, IN_PLACE)
        order.append(name)
    return order


class Build:
    def __init__(self, workshop, now, level, seed):
        self.level, self.wrong, self.seconds = level, 0, None  # seconds: how long it took, once it is done
        order = order_off(workshop.assembly)
        self.parts = order[:round(len(order) * BUILD_LEVELS[level])]
        workshop.reset(now)
        workshop.ordered = workshop.building = True
        pose = Pose(np.zeros(3), Rotation.from_euler("xy", BUILD_TURN_DEG, degrees=True), BUILD_SCALE)
        slots = _slots()
        slots = [slots[i % len(slots)] for i in range(len(self.parts))]
        np.random.default_rng(seed).shuffle(slots)
        # Laid out once on a trial model, as where a part lies is kept as seen from its place, which may be on another.
        trial = Assembly(workshop.assembly.parts.values())
        flights = {None: (now, BUILD_FLY_S, workshop.pose, pose)}
        trial.crank = workshop.assembly.crank
        trial.turn_crank(0)
        for name, (x, y) in zip(self.parts, slots):
            small = min(1.0, BUILD_PIECE_SCALE / float(trial.half(name).max()))
            lies = Pose(np.array((x, y, 0.0)), pose.turn, BUILD_SCALE * small).seen_from(pose)
            trial.put(name, lies.seen_from(trial.place(name)))
        # What others are fixed to flies first, as where they lie is counted from it.
        for i, name in enumerate(sorted(self.parts, key=lambda name: len(trial.holders(name)))):
            flights[name] = now + i * BUILD_APART_S, BUILD_FLY_S, IN_PLACE, trial.moved[name]
        workshop.fly(flights)
        self._began = now + len(self.parts) * BUILD_APART_S + BUILD_FLY_S

    def step(self, now, workshop):
        """Whether it was finished just now."""
        if workshop.refused is not None:
            self.wrong += 1
        if self.seconds is not None or now < self._began or workshop.assembly.moved or workshop.held_parts():
            return False
        self.seconds = now - self._began
        workshop.building = False
        return True

    def clock(self, now):
        taken = max(now - self._began, 0.0) if self.seconds is None else self.seconds
        return f"{int(taken // 60)}:{taken % 60:04.1f}"

    def next(self, workshop):
        """The parts that could go in now."""
        return [name for name in self.parts if name in workshop.assembly.moved and not workshop.assembly.missing(name)]
