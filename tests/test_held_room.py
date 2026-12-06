"""Held things: close-ups matched with his taught things, a detailed look, the room's memory, the card."""

import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from gesture_control import vision
from gesture_control.app import gesture_status
from gesture_control.config import ROOM_MEMORY_S, THING_LOOKS
from gesture_control.held import HeldLook, HeldObservation, HeldThing, best, close_up
from gesture_control.held_check import UNTAUGHT, tally
from gesture_control.hud import HEIGHT, Hud, HudFacts
from gesture_control.layers import Layers
from gesture_control.openai_ruby import name_held_thing
from gesture_control.room import Room
from gesture_control.ruby import Command, thing_request
from gesture_control.signals import Landmark, ObjectSighting, ObjectsObservation
from gesture_control.things import EMPTY, Teaching, Things


def _hand(x=0.5, y=0.5, size=0.1):
    return tuple(Landmark(x + size * (i % 5) / 4 - size / 2, y + size * (i // 5) / 4 - size / 2, 0.0) for i in range(21))


def _unit(*values):
    vector = np.zeros(8, np.float32)
    vector[:len(values)] = values
    return vector / np.linalg.norm(vector)


REMOTE, EMPTY_HAND, OTHER = _unit(1, 0.2), _unit(0.2, 1), _unit(0, 0, 1)


def _things(folder):
    things = Things(Path(folder) / "things.json")
    things.teach("remote", [("kreo", REMOTE)])
    things.teach(EMPTY, [("kreo", EMPTY_HAND)])
    return things


def _thing(name=None, similarity=None, side=96):
    picture = np.zeros((96, 96, 3), np.uint8)
    return HeldThing(name, similarity, (0.4, 0.4, 0.6, 0.6), picture, np.zeros((side, side, 3), np.uint8), REMOTE)


class Matching(unittest.TestCase):
    def test_a_taught_thing_is_named_through_the_camera_it_was_taught_on(self):
        with tempfile.TemporaryDirectory() as folder:
            things = _things(folder)
            self.assertEqual(things.match("kreo", REMOTE)[0], "remote")
            self.assertEqual(things.match("mac", REMOTE), (None, None))  # never taught through the Mac's camera
            self.assertIsNone(things.match("kreo", OTHER)[0])  # unknown, never guessed
            self.assertIsNone(things.match("kreo", EMPTY_HAND)[0])  # an empty hand is nothing

    def test_a_thing_too_like_the_empty_hand_is_not_named(self):
        with tempfile.TemporaryDirectory() as folder:
            things = _things(folder)
            between = (REMOTE + EMPTY_HAND) / np.linalg.norm(REMOTE + EMPTY_HAND)
            self.assertIsNone(things.match("kreo", between)[0])

    def test_taught_things_are_kept_and_forgotten(self):
        with tempfile.TemporaryDirectory() as folder:
            _things(folder)
            again = Things(Path(folder) / "things.json")
            self.assertEqual(again.names(), ["remote"])
            self.assertTrue(again.has_empty("kreo"))
            self.assertTrue(again.forget("remote"))
            self.assertFalse(again.forget("remote"))
            self.assertEqual(Things(Path(folder) / "things.json").names(), [])
            self.assertNotIn("picture", (Path(folder) / "things.json").read_text())

    def test_teaching_takes_each_close_up_once_until_enough(self):
        lesson = Teaching("remote", 0.0)
        for stamp in range(THING_LOOKS):
            observation = HeldObservation(stamp, "kreo", (_thing(),))
            lesson.take(observation)
            lesson.take(observation)
        self.assertTrue(lesson.done)
        self.assertEqual(len(lesson.looks), THING_LOOKS)


class CloseUps(unittest.TestCase):
    def test_a_square_twice_the_hand_cut_from_the_full_picture(self):
        left, top, right, bottom = close_up(_hand(size=0.1), 1920, 1080)
        self.assertAlmostEqual(right - left, 0.1 * 1920 * 2, delta=2)
        self.assertEqual(right - left, bottom - top)
        with tempfile.TemporaryDirectory() as folder:
            embedder = SimpleNamespace(embed=lambda picture: REMOTE, close=lambda: None)
            seen = HeldLook(embedder, _things(folder)).detect(np.zeros((1080, 1920, 3), np.uint8), 2.0, (_hand(),), "kreo")
        self.assertEqual((seen.things[0].name, seen.camera, seen.things[0].picture.shape), ("remote", "kreo", (96, 96, 3)))

    def test_a_taught_thing_from_either_camera_comes_first(self):
        unknown = HeldObservation(1, "kreo", (_thing(side=512),))
        known = HeldObservation(1, "mac", (_thing("remote", 0.9, side=200),))
        self.assertEqual(best([unknown, known]), (known.things[0], "mac"))
        self.assertEqual(best([unknown, None]), (unknown.things[0], "kreo"))
        self.assertEqual(best([]), (None, None))


class DetailedLook(unittest.TestCase):
    def test_one_picture_low_detail_not_stored(self):
        sent = []

        def opener(request, timeout):
            sent.append(json.loads(request.data))
            return io.StringIO(json.dumps({"output": [{"type": "message", "content": [{"text": "a TV remote."}]}]}))

        self.assertEqual(name_held_thing(b"jpeg", "key", opener=opener), "a TV remote")
        body = sent[0]
        self.assertFalse(body["store"])
        image = body["input"][0]["content"][1]
        self.assertEqual((image["type"], image["detail"]), ("input_image", "low"))

    def test_nothing_is_sent_when_faces_cannot_be_looked_for(self):
        with mock.patch.object(vision, "name_held_thing") as send:
            look = vision.DetailedLook(np.zeros((64, 64, 3), np.uint8), Path("/no/such/model.onnx"), "key")
            for _ in range(100):
                if look.answer is not None:
                    break
                time.sleep(0.01)
        self.assertEqual(look.answer, "")
        send.assert_not_called()

    def test_where_the_face_model_saw_the_face_is_blurred_too(self):
        box = (0.4, 0.2, 0.6, 0.4)  # the close-up, in picture fractions
        face = vision.face_in_close_up([(0.45, 0.25), (0.5, 0.3)], box, 200)
        for got, want in zip(face, (50, 50, 50, 50)):
            self.assertAlmostEqual(got, want, places=4)
        self.assertIsNone(vision.face_in_close_up([(0.9, 0.9)], box, 200))  # a face outside the close-up
        picture = np.random.default_rng(1).integers(0, 255, (200, 200, 3), dtype=np.uint8)
        nobody = SimpleNamespace(detect=lambda frame: (1, None))
        with mock.patch.object(vision.cv2.FaceDetectorYN, "create", return_value=nobody), \
                mock.patch.object(Path, "exists", return_value=True):
            hidden = vision.blur_faces(picture, Path("face.onnx"), (face,))
        self.assertLess(hidden[50:100, 50:100].std(), picture[50:100, 50:100].std() / 3)

    def test_a_found_face_is_blurred(self):
        picture = np.random.default_rng(0).integers(0, 255, (200, 200, 3), dtype=np.uint8)
        detector = SimpleNamespace(detect=lambda frame: (1, np.array([[50, 50, 100, 100] + [0] * 11], np.float32)))
        with mock.patch.object(vision.cv2.FaceDetectorYN, "create", return_value=detector), \
                mock.patch.object(Path, "exists", return_value=True):
            hidden = vision.blur_faces(picture, Path("face.onnx"))
        self.assertLess(hidden[60:140, 60:140].std(), picture[60:140, 60:140].std() / 3)
        np.testing.assert_array_equal(hidden[:20, :20], picture[:20, :20])


class Words(unittest.TestCase):
    def test_teaching_and_forgetting_carry_the_name(self):
        self.assertEqual(thing_request("this is my remote"), (Command.TEACH_THING, "remote"))
        self.assertEqual(thing_request("this is my empty hand"), (Command.TEACH_THING, EMPTY))
        self.assertEqual(thing_request("forget my tv remote"), (Command.FORGET_THING, "tv remote"))
        self.assertIsNone(thing_request("forget my face"))

    def test_his_things_are_remembered_and_told_in_words(self):
        room = Room()
        room.take_objects("mac", ObjectsObservation(1, (ObjectSighting("cup", 0.8, 0.1, 0.1, 0.1, 0.1),)), (), 10.0)
        room.take_held(HeldObservation(2, "kreo", (_thing("remote", 0.9), _thing())), 105.0)
        words = room.words(106.0, {"mac": "the Mac's camera", "kreo": "the Kreo webcam"}.get)
        self.assertEqual(words, ["his remote: in a hand, through the Kreo webcam, just now",
                                 "cup: through the Mac's camera, 2 minutes ago"])
        self.assertEqual(room.seen(ROOM_MEMORY_S + 200), [])
        status = gesture_status(SimpleNamespace(two_hand=False, control=False, clicking=True, drag=False), 0, True,
                                SimpleNamespace(value="control"), "s1", 1, True, surroundings_seen=words)
        self.assertEqual(status["surroundings"], words)


class Card(unittest.TestCase):
    def test_the_card_draws_with_every_layer_off(self):
        frame = np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)
        base = dict(vertical="control", fps=29.0, ruby="listening")
        card = ("YOUR REMOTE", ("Taught · match 0.91", "In your hand"), np.zeros((96, 96, 3), np.uint8), (0.4, 0.4, 0.6, 0.6))
        plain = Hud(Layers(()), lambda: 0.0).render(frame, [], None, HudFacts(**base))
        shown = Hud(Layers(()), lambda: 0.0).render(frame, [], None, HudFacts(**base, thing=card))
        self.assertFalse(np.array_equal(plain[:HEIGHT - 60], shown[:HEIGHT - 60]))


class Check(unittest.TestCase):
    def test_the_check_counts_right_wrong_and_none(self):
        rows = [("remote", "kreo", "remote", {"remote": 0.9, EMPTY: 0.7}),
                ("remote", "kreo", None, {"remote": 0.78, EMPTY: 0.75}),
                (EMPTY, "kreo", None, {"remote": 0.72, EMPTY: 0.9}),
                (UNTAUGHT, "kreo", "remote", {"remote": 0.83, EMPTY: 0.6})]
        outcomes, right, wrong = tally(rows)
        self.assertEqual(outcomes[("remote", "kreo")], {"right": 1, "none": 1})
        self.assertEqual(outcomes[(EMPTY, "kreo")], {"right": 1})
        self.assertEqual(outcomes[(UNTAUGHT, "kreo")], {"wrong": 1})
        self.assertEqual((sorted(right["kreo"]), wrong["kreo"]), ([0.78, 0.9], 0.83))


if __name__ == "__main__":
    unittest.main()
