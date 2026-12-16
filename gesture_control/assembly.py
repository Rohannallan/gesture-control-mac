"""A model's parts: how far they stand apart, and where each one that was taken out has been put.

Every part has its place in the model, which moves outwards as the model is pulled apart. A part taken out is kept
as how far it is from that place, so the model can be moved, turned and resized with its parts lying beside it.
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.config import WORKSHOP_APART_SHRINK, WORKSHOP_TOUCH_CM


@dataclass(frozen=True)
class Pose:
    position: np.ndarray
    turn: Rotation
    scale: float

    def of(self, inner):
        """Where something at `inner`, as seen from this pose, is."""
        return Pose(self.position + self.scale * self.turn.apply(inner.position), self.turn * inner.turn,
                    self.scale * inner.scale)

    def seen_from(self, outer):
        """The `inner` for which outer.of(inner) is this."""
        back = outer.turn.inv()
        return Pose(back.apply(self.position - outer.position) / outer.scale, back * self.turn,
                    self.scale / outer.scale)

    def matrix(self):
        placed = np.eye(4)
        placed[:3, :3] = self.turn.as_matrix() * self.scale
        placed[:3, 3] = self.position
        return placed


IN_PLACE = Pose(np.zeros(3), Rotation.identity(), 1.0)


def under(eye, pose, half, point, margin):
    """Where the line from the eye through `point` goes into a box and out of it, as shares of the way to `point`,
    or None when it misses. The box has its middle at `pose` and reaches `half` each way and `margin` cm more."""
    back = pose.turn.inv()
    start, along = back.apply(eye - pose.position), back.apply(np.asarray(point) - eye)
    box = np.asarray(half) * pose.scale + margin
    along = np.where(np.abs(along) < 1e-9, 1e-9, along)
    a, b = (-box - start) / along, (box - start) / along
    near, far = float(np.minimum(a, b).max()), float(np.maximum(a, b).min())
    return (near, far) if near <= far and far > 0 else None


class Assembly:
    def __init__(self, parts):
        self.parts = {part.name: part for part in parts}
        self.apart = 0.0  # 0 together to 1 pulled apart
        self.crank = 0.0  # degrees, 0 to 720: how far round the machine is
        self.moved = {}  # the parts taken out: name -> the Pose of each, seen from its place
        self._middle, self._half = {}, {}
        for part in parts:
            low, high = part.vertices.min(axis=0), part.vertices.max(axis=0)
            self._middle[part.name], self._half[part.name] = (low + high) / 2, (high - low) / 2
        self._run()

    def half(self, name):
        """How far a part reaches from its middle each way, at its own size."""
        return self._half[name]

    def _run(self):
        """Works out each part's turn, and where its middle is, with the machine this far round."""
        self._at = {}
        for name, part in self.parts.items():
            middle, turn = self._middle[name], Rotation.identity()
            if part.runs is not None:
                now = part.runs(self.crank)
                turn, through = Rotation.from_rotvec(np.multiply(now.about, now.degrees), degrees=True), (
                    np.add(now.through, part.origin))
                middle = through + turn.apply(middle - through) + now.shift
            self._at[name] = middle, turn

    def turn_crank(self, degrees):
        """Every part that is in its place goes along. Those taken out stay where they are."""
        taken = {name: self.pose(name) for name in self.moved}
        self.crank = (self.crank + degrees) % 720
        self._run()
        self._leave(taken)

    def put(self, name, own):
        """Moves a part to `own`, as seen from its place, or None: into it. What is fixed to it goes along; what
        was taken off it stays where it is."""
        taken = {child: self.pose(child) for child in self.moved if name in self.holders(child)}
        if own is None:
            self.moved.pop(name, None)
        else:
            self.moved[name] = own
        self._leave(taken)

    def _leave(self, taken):
        for name in sorted(taken, key=lambda name: len(self.holders(name))):  # what others are on first
            self.moved[name] = taken[name].seen_from(self.place(name))

    def holders(self, name):
        """The part this one is fixed to, the part that one is, and so on."""
        found = []
        while (name := self.parts[name].on) is not None:
            found.append(name)
        return found

    def in_the_way(self, name):
        """The parts that must come off a real one before this one can."""
        return [other for other in self.parts[name].after if other not in self.moved]

    def missing(self, name):
        """The parts that must be in before this one can go back: those that could not go in after it."""
        return [other for other in self.moved if name in self.parts[other].after]

    def way_to(self, name):
        """The parts to take off, in order, to take this one off; it is the last."""
        steps = []

        def visit(part):
            for other in self.in_the_way(part):
                if other not in steps:
                    visit(other)
            steps.append(part)
        visit(name)
        return steps

    def place(self, name):
        """A part's own place in the model: the Pose of its middle. If it is fixed to a part that was taken out,
        its place went with that one."""
        own, holder = self._own_place(name), self.parts[name].on
        if not any(part in self.moved for part in self.holders(name)):
            return own
        return self.pose(holder).of(own.seen_from(self._own_place(holder)))

    def _own_place(self, name):
        # Pulled apart it would not fit the screen, so it draws smaller as it opens.
        smaller = 1 - WORKSHOP_APART_SHRINK * self.apart
        out = np.array(self.parts[name].out, float) * self.apart
        middle, turn = self._at[name]
        return Pose((middle + out) * smaller, turn, smaller)

    def pose(self, name):
        """Where the part is in the model now."""
        return self.place(name).of(self.moved.get(name, IN_PLACE))

    def matrix(self, pose):
        """The 4x4 of each part, {name: matrix}, for the model at `pose`."""
        return {name: self._drawn(pose.of(self.pose(name)), name) for name in self.parts}

    def place_matrix(self, pose, name):
        return self._drawn(pose.of(self.place(name)), name)

    def _drawn(self, pose, name):
        from_middle = np.eye(4)
        from_middle[:3, 3] = -self._middle[name]
        return pose.matrix() @ from_middle

    def reach(self):
        """How far the model, with the parts that are in their places, reaches from its middle each way."""
        most = np.zeros(3)
        for name in self.parts.keys() - self.moved.keys():
            place = self.place(name)
            most = np.maximum(most, np.abs(place.position) + self._half[name] * place.scale)
        return most

    def touches(self, eye, pose, name, point, margin=WORKSHOP_TOUCH_CM):
        return under(eye, pose.of(self.pose(name)), self._half[name], point, margin) is not None

    def part_at(self, eye, pose, point, among):
        """The one of the parts `among` that a hand at `point` is on, or None. A solid part, even just beside the
        hand, goes before a see-through one around it. Of those behind one another it is the one the hand has
        reached to, by its depth; a hand in front of them all is on the first."""
        point = np.asarray(point)
        away = float(np.linalg.norm(point - eye))
        for shell, margin in ((False, 0.0), (False, WORKSHOP_TOUCH_CM), (True, 0.0)):
            found = []
            for name, part in self.parts.items():
                if part.shell != shell or name not in among:
                    continue
                way = under(eye, pose.of(self.pose(name)), self._half[name], point, margin)
                if way is not None:
                    found.append((max(way[0] - 1, 1 - way[1], 0) * away, way[0], name))
            if found:
                return min(found)[2]
        return None
