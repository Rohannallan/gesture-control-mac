"""The turned-picture search and the public-falls measurement, without models or video."""

import unittest

import numpy as np

from emergency.down import LYING, UPRIGHT
from emergency.public_falls import _run, setups


class Measure(unittest.TestCase):
    def test_longest_run(self):
        reads = [(1, LYING), (1, LYING), (1, UPRIGHT), (1, LYING), (-1, LYING)]
        self.assertEqual(_run(reads, lambda label, read: label == 1 and read == LYING), 2)

    def test_an_unseen_frame_does_not_break_a_run(self):
        reads = [(1, LYING), (1, "unavailable"), (1, "unavailable"), (1, LYING), (1, UPRIGHT), (1, LYING)]
        self.assertEqual(_run(reads, lambda label, read: label == 1 and read == LYING), 4)

    def test_clips_of_one_room_are_one_setup(self):
        room = np.arange(768, dtype=float)
        clips = {"a": {"thumb": room}, "b": {"thumb": room + np.sin(room)}, "c": {"thumb": room[::-1]}}
        self.assertEqual(setups(clips), [["a", "b"], ["c"]])


if __name__ == "__main__":
    unittest.main()
