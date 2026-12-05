"""The surroundings in words (medical F3)."""

import unittest
from types import SimpleNamespace

from gesture_control.surroundings import describe, surroundings
from gesture_control.signals import Landmark, ObjectSighting, ObjectsObservation


def _raw(objects, hand_at=None):
    hands = () if hand_at is None else (SimpleNamespace(image_landmarks=(Landmark(*hand_at, 0.0),) * 21),)
    return SimpleNamespace(objects=None if objects is None else ObjectsObservation(0, tuple(objects)), hands=hands)


PERSON = ObjectSighting("person", 0.9, 0.2, 0.1, 0.6, 0.9)
PHONE = ObjectSighting("cell phone", 0.6, 0.7, 0.6, 0.1, 0.15)
CUP = ObjectSighting("cup", 0.5, 0.1, 0.7, 0.08, 0.1)


class Surroundings(unittest.TestCase):
    def test_people_things_and_what_is_in_a_hand(self):
        found = surroundings(_raw([CUP, PERSON, PHONE, PERSON], hand_at=(0.75, 0.65)))
        self.assertEqual((found.people, found.things, found.in_hand), (2, ("cell phone", "cup"), ("cell phone",)))
        self.assertEqual(describe(found), "Around: 2 people; cell phone, cup; in hand: cell phone")

    def test_nothing_seen_and_not_looked_yet_are_different(self):
        self.assertEqual(describe(surroundings(_raw([]))), "Around: nobody")
        self.assertIsNone(surroundings(_raw(None)))
        self.assertEqual(describe(None), "Around: not looked yet")


if __name__ == "__main__":
    unittest.main()
