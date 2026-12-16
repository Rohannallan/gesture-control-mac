"""Practice in the workshop: bring the engine onto a ghost of it and let go, round after round.

It measures how long that takes and how often a hold breaks, so speeds and ways of measuring depth are chosen by
what he does and not by how they look. The rounds come in pairs, the second the mirror image of the first, one
with crossed lines of sight and the other with the new depth, the order changing from pair to pair. Which one
is on is not shown until the end, so that knowing it cannot help or hurt.

No camera, window or clock: times come in.
"""

from dataclasses import asdict, dataclass
from statistics import median

import numpy as np
from scipy.spatial.transform import Rotation

from gesture_control.assembly import Pose
from gesture_control.config import WORKSHOP_DROPPED_S, WORKSHOP_MATCH, WORKSHOP_ROUNDS
from gesture_control.manipulate import HOME

_FAR = np.array((11.0, 6.0, 8.0))  # cm: the ghost is up to this far from where the engine begins
_TURNED = 35.0, 75.0  # degrees
_SIZE = 0.75, 1.35


@dataclass(frozen=True)
class Round:
    layered: bool
    matched: bool  # False: skipped
    seconds: float  # from first taking it to letting it go in place
    holds: int
    dropped: int  # holds taken up again at once
    off_cm: float  # when it ended
    off_deg: float
    off_size: float


def goals(seed, rounds=WORKSHOP_ROUNDS):
    """[(the ghost's Pose, whether the new depth is on)], the same for the same seed."""
    draw, found = np.random.default_rng(seed), []
    for pair in range((rounds + 1) // 2):
        place = draw.uniform(-_FAR, _FAR)
        axis = draw.normal(size=3)
        turn = axis / np.linalg.norm(axis) * draw.uniform(*_TURNED)
        size = float(draw.uniform(*_SIZE))
        for mirrored in (False, True):
            # Seen in a mirror, left is right, and turns about the two axes in the mirror go the other way.
            to, by = (place * (-1, 1, 1), turn * (1, -1, -1)) if mirrored else (place, turn)
            found.append((Pose(to, Rotation.from_rotvec(by, degrees=True) * HOME.turn, size), mirrored != pair % 2))
    return found[:rounds]


def off(pose, goal):
    """(cm, degrees, share of size) from `pose` to `goal`."""
    return (float(np.linalg.norm(pose.position - goal.position)),
            float(np.degrees((pose.turn * goal.turn.inv()).magnitude())), abs(pose.scale / goal.scale - 1))


class Practice:
    def __init__(self, seed):
        self._goals = goals(seed)
        self.done = []  # Rounds
        self._begin()

    def _begin(self):
        self._taken = self._free = None  # when it was first taken, and last let go
        self._holds = self._dropped = 0
        self._was = "idle"

    @property
    def goal(self):
        """The ghost's Pose, or None when all rounds are over."""
        return self._goals[len(self.done)][0] if len(self.done) < len(self._goals) else None

    @property
    def layered(self):
        return self.goal is not None and self._goals[len(self.done)][1]

    def step(self, now, mode, pose, settled):
        """One picture of the workshop: its mode, the model's pose, and whether it has come to rest. True when a
        round has just been done: the model is to go back to the start."""
        if self.goal is None:
            return False
        if mode == "hold" and self._was != "hold":
            self._taken = self._taken or now
            self._holds += 1
            self._dropped += self._free is not None and now - self._free <= WORKSHOP_DROPPED_S
        elif self._was == "hold" and mode != "hold":
            self._free = now
        self._was = mode
        if mode != "idle" or self._free is None or not settled or now - self._free <= WORKSHOP_DROPPED_S:
            return False  # a hold that broke is taken up again: the round is not over yet
        if any(away > most for away, most in zip(off(pose, self.goal), WORKSHOP_MATCH)):
            return False
        self._end(True, self._free, pose)
        return True

    def skip(self, now, pose):
        if self.goal is not None:
            self._end(False, now, pose)

    def _end(self, matched, now, pose):
        seconds = 0.0 if self._taken is None else now - self._taken
        self.done.append(Round(self.layered, matched, seconds, self._holds, self._dropped, *off(pose, self.goal)))
        self._begin()

    def words(self, pose):
        """What to say on the screen."""
        if self.goal is None:
            return "Practice done. Q: quit"
        cm, degrees, size = off(pose, self.goal)
        return (f"{len(self.done) + 1} of {len(self._goals)}: bring it onto the amber one and let go    "
                f"{cm:.0f} cm, {degrees:.0f} degrees, {size:.0%} off    N: skip")

    def rows(self):
        return [asdict(one) for one in self.done]

    def summary(self):
        """The two ways of measuring depth side by side, as lines of text."""
        lines = ["                     Done   Seconds   Holds   Broken"]
        for name, layered in (("Crossed lines (old)", False), ("New depth", True)):
            all_of = [one for one in self.done if one.layered == layered]
            good = [one for one in all_of if one.matched]
            if good:
                lines.append(f"{name:<20} {len(good)}/{len(all_of)}   {median(one.seconds for one in good):7.1f}"
                             f"   {median(one.holds for one in good):5.1f}   {sum(one.dropped for one in all_of):6d}")
        return lines
