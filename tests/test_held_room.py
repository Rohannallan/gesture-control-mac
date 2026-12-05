"""Held things from a close-up of the hand, the room's memory, and the surroundings card (6 Dec 2026)."""

import unittest
from types import SimpleNamespace

import numpy as np

from gesture_control.app import gesture_status
from gesture_control.config import HELD_SURE_SCORE, ROOM_MEMORY_S
from gesture_control.held import HeldLook, HeldObservation, HeldThing, close_up, held_reply
from gesture_control.held_check import tally
from gesture_control.hud import HEIGHT, Hud, HudFacts
from gesture_control.layers import Layers
from gesture_control.room import Room
from gesture_control.signals import Landmark, ObjectSighting, ObjectsObservation


def _hand(x=0.5, y=0.5, size=0.1):
    return tuple(Landmark(x + size * (i % 5) / 4 - size / 2, y + size * (i // 5) / 4 - size / 2, 0.0) for i in range(21))


class Classifier:
    def __init__(self, answer):
        self.answer, self.pictures = answer, []

    def classify(self, picture):
        self.pictures.append(picture.shape)
        return (self.answer,)

    def close(self):
        pass


def _held(name, score, camera="kreo"):
    return HeldObservation(1, camera, (HeldThing(name, score, (0.4, 0.4, 0.6, 0.6), np.zeros((96, 96, 3), np.uint8)),))


class CloseUp(unittest.TestCase):
    def test_a_square_twice_the_hand_inside_the_picture(self):
        left, top, right, bottom = close_up(_hand(size=0.1), 1920, 1080)
        self.assertEqual(right - left, bottom - top)
        self.assertAlmostEqual(right - left, 0.1 * 1920 * 2, delta=2)
        edge = close_up(_hand(0.97, 0.97), 1920, 1080)
        self.assertEqual((edge[2], edge[3]), (1920, 1080))

    def test_each_hand_is_classified_from_the_full_picture(self):
        classifier = Classifier(("remote control", 0.81))
        seen = HeldLook(classifier).detect(np.zeros((1080, 1920, 3), np.uint8), 2.0, (_hand(), _hand(0.2)), "kreo")
        self.assertEqual(len(classifier.pictures), 2)
        self.assertAlmostEqual(classifier.pictures[0][0], 384, delta=1)  # sharp: cut from 1080p, not shrunk first
        self.assertEqual((seen.camera, seen.things[0].name, seen.things[0].picture.shape), ("kreo", "remote control",
                                                                                           (96, 96, 3)))

    def test_ruby_is_plain_when_sure_and_honest_when_not(self):
        self.assertEqual(held_reply([_held("remote control", 0.8)], True), "You're holding a remote.")
        self.assertEqual(held_reply([_held("mouse", 0.3)], True), "It might be a computer mouse, but I'm not sure.")
        self.assertIn("can't make out", held_reply([_held("band aid", 0.1)], True))
        self.assertIn("can't see your hands", held_reply([], False))
        self.assertEqual(held_reply([_held("mouse", 0.3, "mac"), _held("cellular telephone", 0.9)], True),
                         "You're holding a phone.")  # the surer camera


class Memory(unittest.TestCase):
    def test_both_cameras_feed_one_memory_with_where_and_when(self):
        room = Room()
        hand = SimpleNamespace(image_landmarks=_hand(0.5, 0.5))
        room.take_objects("mac", ObjectsObservation(1, (ObjectSighting("cup", 0.8, 0.1, 0.1, 0.1, 0.1),
                                                        ObjectSighting("person", 0.9, 0, 0, 1, 1))), (), 10.0)
        room.take_objects("kreo", ObjectsObservation(2, (ObjectSighting("cell phone", 0.4, 0.45, 0.45, 0.1, 0.1),)),
                          (hand,), 100.0)
        room.take_held(_held("remote control", HELD_SURE_SCORE + 0.1), 105.0)
        room.take_held(_held("band aid", 0.2), 105.0)  # unsure close-ups are not remembered
        words = room.words(106.0, {"mac": "the Mac's camera", "kreo": "the Kreo webcam"}.get)
        self.assertEqual(words, ["remote: in a hand, through the Kreo webcam, just now",
                                 "phone (not sure): in a hand, through the Kreo webcam, just now",
                                 "cup: through the Mac's camera, 2 minutes ago"])

    def test_old_sightings_are_forgotten_and_each_reading_counts_once(self):
        room = Room()
        reading = ObjectsObservation(1, (ObjectSighting("cup", 0.8, 0.1, 0.1, 0.1, 0.1),))
        room.take_objects("mac", reading, (), 0.0)
        room.take_objects("mac", reading, (), 50.0)  # the same reading on a later frame
        self.assertEqual(room.seen(1.0)[0].when, 0.0)
        self.assertEqual(room.seen(ROOM_MEMORY_S + 1), [])

    def test_ruby_is_told_the_words_never_a_picture(self):
        status = gesture_status(SimpleNamespace(two_hand=False, control=False, clicking=True, drag=False), 0, True,
                                SimpleNamespace(value="control"), "s1", 1, True,
                                surroundings_seen=["cup: through the Mac's camera, just now"])
        self.assertEqual(status["surroundings"], ["cup: through the Mac's camera, just now"])
        self.assertNotIn("surroundings", gesture_status(SimpleNamespace(two_hand=False, control=False, clicking=True,
                                                                         drag=False), 0, True,
                                                         SimpleNamespace(value="control"), "s1", 1, True))


class Card(unittest.TestCase):
    def test_the_card_draws_with_every_layer_off(self):
        frame = np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)
        base = dict(vertical="control", fps=29.0, ruby="listening")
        card = ("REMOTE", ("Sure 0.81", "In your hand", "Through the Kreo webcam"), np.zeros((96, 96, 3), np.uint8),
                (0.4, 0.4, 0.6, 0.6))
        plain = Hud(Layers(()), lambda: 0.0).render(frame, [], None, HudFacts(**base))
        shown = Hud(Layers(()), lambda: 0.0).render(frame, [], None, HudFacts(**base, thing=card))
        self.assertFalse(np.array_equal(plain[:HEIGHT - 60], shown[:HEIGHT - 60]))


class Check(unittest.TestCase):
    def test_the_check_counts_right_names_and_the_highest_wrong_score(self):
        rows = [("a TV remote", "kreo", "remote control", 0.8), ("a TV remote", "kreo", "cellular telephone", 0.4),
                ("nothing: an empty open hand", "kreo", "band aid", 0.45), ("a TV remote", "mac", "mouse", 0.3)]
        table, wrong = tally(rows)
        self.assertEqual(table[("a TV remote", "kreo")], (2, 1, 0.8))
        self.assertEqual(wrong, {"kreo": 0.45, "mac": 0.3})


if __name__ == "__main__":
    unittest.main()
