"""A model's parts: how far they stand apart, and where each one that was taken out has been put.

Every part has its place in the model, which moves outwards as the model is pulled apart. A part taken out is kept
as how far it is from that place, so the model can be moved, turned and resized with its parts lying beside it.
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.config import WORKSHOP_APART_SHRINK, WORKSHOP_TOUCH_CM
from gesture_control.engine_model import CENTRE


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
        self.crank = 0.0  # degrees, 0 to 720: how far round the engine is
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
        """Works out each part's turn, and where its middle is, at this crank angle."""
        self._at = {}
        for name, part in self.parts.items():
            middle, turn = self._middle[name], Rotation.identity()
            if part.runs is not None:
                now = part.runs(self.crank)
                turn, axis = Rotation.from_euler("x", now.degrees, degrees=True), np.array((0.0, *now.axis)) - CENTRE
                middle = axis + turn.apply(middle - axis) + now.shift
            self._at[name] = middle, turn

    def turn_crank(self, degrees):
        """Every part that is in its place goes along. Those taken out stay where they are."""
        taken = {name: self.pose(name) for name in self.moved}
        self.crank = (self.crank + degrees) % 720
        self._run()
        self.moved = {name: pose.seen_from(self.place(name)) for name, pose in taken.items()}

    def place(self, name):
        """A part's own place in the model: the Pose of its middle."""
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
