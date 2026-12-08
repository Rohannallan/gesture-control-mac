"""Medical M3c: silent signs. Told apart from gesture control's shapes; lab only until M4."""

import json
import tempfile
import unittest
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.config import SIGN_REPEAT_S, SOS_PALM_SEND_S, SOS_PALM_WARN_S
from gesture_control.hand_signs import SignWatcher, shape
from gesture_control.sender import SimulatedSender
from gesture_control.signals import Landmark

# An upright hand: wrist at the bottom, knuckles 0.1 above it (one hand size).
_KNUCKLES = {5: 0.47, 9: 0.49, 13: 0.51, 17: 0.53}
_THUMB = {"out": (0.40, 0.72), "in": (0.50, 0.71), "up": (0.45, 0.55)}


def _hand(fingers, thumb, spread=True):
    """fingers: "straight" or "folded"; thumb: out, in or up."""
    points = [Landmark(0.5, 0.8, 0.0)] * 21
    tips_x = {5: 0.44, 9: 0.48, 13: 0.52, 17: 0.56} if spread else {5: 0.485, 9: 0.495, 13: 0.505, 17: 0.515}
    for knuckle, x in _KNUCKLES.items():
        points[knuckle] = Landmark(x, 0.70, 0.0)
        points[knuckle + 1] = Landmark(x, 0.65, 0.0)
        tip = (tips_x[knuckle], 0.58) if fingers == "straight" else (x, 0.71)
        points[knuckle + 3] = Landmark(*tip, 0.0)
    points[4] = Landmark(*_THUMB[thumb], 0.0)
    return points


OPEN = _hand("straight", "out")
TUCKED_PALM = _hand("straight", "in")
TUCKED_FIST = _hand("folded", "in")
WISPR_FIST = _hand("folded", "out")
THUMBS_UP = _hand("folded", "up")
FACE = (0.55, 0.85)  # forehead and chin heights: the open hand above is level with the face


class Shapes(unittest.TestCase):
    def test_each_shape_and_the_thumb_tells_them_apart(self):
        self.assertEqual(shape(OPEN), "open")
        self.assertEqual(shape(TUCKED_PALM), "tucked_palm")
        self.assertEqual(shape(TUCKED_FIST), "tucked_fist")
        self.assertEqual(shape(WISPR_FIST), "fist")  # Wispr Flow's fist keeps the thumb outside (D23)
        self.assertEqual(shape(THUMBS_UP), "thumbs_up")
        self.assertIsNone(shape(_hand("straight", "out", spread=False)))


def _run(watcher, frames, *, start=0.0, step=0.1, face=FACE, speed=0.0, checking=False):
    signs, now = [], start
    for points in frames:
        signs += [(round(now, 1), sign) for sign in watcher.update(now, points, speed, face, checking=checking)]
        now += step
    return signs, now


def _signal():
    return [TUCKED_PALM] * 5 + [TUCKED_FIST] * 5 + [OPEN] * 2


class SignalForHelp(unittest.TestCase):
    def test_once_asks_again_twice_sends(self):  # HS01
        watcher = SignWatcher()
        first, now = _run(watcher, _signal())
        self.assertEqual([sign for _, sign in first], ["help_again"])
        second, _ = _run(watcher, _signal(), start=now + 5)
        self.assertEqual([sign for _, sign in second], ["help_signal"])

    def test_during_a_check_in_once_is_enough(self):  # HS02
        signs, _ = _run(SignWatcher(), _signal(), checking=True)
        self.assertEqual([sign for _, sign in signs], ["help_signal"])

    def test_any_hand_can_make_it_and_the_count_is_shared(self):  # RW09, 8 December 2026
        def both(watcher, signing, frames, start):
            signs, now = [], start
            for points in frames:  # the other hand rests open the whole time
                hands = [("hand_0", OPEN, 0.5), (signing, points, 0.0)] if signing != "hand_0" else \
                    [("hand_0", points, 0.0), ("hand_1", OPEN, 0.5)]
                signs += watcher.update_all(now, hands, None, checking=False)
                now += 0.1
            return signs, now

        watcher = SignWatcher()
        first, now = both(watcher, "hand_1", _signal(), 0.0)
        self.assertEqual(first, ["help_again"])
        second, _ = both(watcher, "hand_0", _signal(), now + 5)  # the other hand finishes it
        self.assertEqual(second, ["help_signal"])

    def test_a_held_palm_is_cancelled_when_its_hand_leaves(self):  # HS08
        watcher = SignWatcher()
        signs, now = [], 0.0
        for _ in range(60):
            signs += watcher.update_all(now, [("hand_1", OPEN, 0.0)], FACE, checking=False)
            now += 0.1
        signs += watcher.update_all(now, [], FACE, checking=False)
        self.assertEqual(signs, ["palm_warn", "palm_cancel"])

    def test_two_signals_far_apart_do_not_add_up(self):
        watcher = SignWatcher()
        _, now = _run(watcher, _signal())
        signs, _ = _run(watcher, _signal(), start=now + SIGN_REPEAT_S + 1)
        self.assertEqual([sign for _, sign in signs], ["help_again"])

    def test_an_abandoned_sign_and_wispr_flow_are_nothing(self):  # HS04, D23
        self.assertEqual(_run(SignWatcher(), [TUCKED_PALM] * 5 + [OPEN] * 10)[0], [])
        self.assertEqual(_run(SignWatcher(), [OPEN] * 5 + [WISPR_FIST] * 10)[0], [])


class HeldPalm(unittest.TestCase):
    def test_warn_then_send(self):  # HS07
        frames = [OPEN] * int((SOS_PALM_WARN_S + SOS_PALM_SEND_S) * 10 + 2)
        signs, _ = _run(SignWatcher(), frames)
        self.assertEqual(signs, [(SOS_PALM_WARN_S, "palm_warn"), (SOS_PALM_WARN_S + SOS_PALM_SEND_S, "palm_send")])

    def test_lowering_it_cancels(self):  # HS08
        signs, _ = _run(SignWatcher(), [OPEN] * 60 + [None] * 3)
        self.assertEqual([sign for _, sign in signs], ["palm_warn", "palm_cancel"])

    def test_a_moving_hand_a_low_hand_or_no_face_is_never_an_sos(self):  # HS09
        self.assertEqual(_run(SignWatcher(), [OPEN] * 100, speed=1.0)[0], [])
        self.assertEqual(_run(SignWatcher(), [OPEN] * 100, face=(0.1, 0.2))[0], [])
        self.assertEqual(_run(SignWatcher(), [OPEN] * 100, face=None)[0], [])


class ThumbsUp(unittest.TestCase):
    def test_answers_a_check_in_only(self):  # HS03, D25
        self.assertEqual([s for _, s in _run(SignWatcher(), [THUMBS_UP] * 15, checking=True)[0]], ["thumbs_up"])
        self.assertEqual(_run(SignWatcher(), [THUMBS_UP] * 15)[0], [])


def _box(folder, lab):
    contacts = Path(folder) / "contacts.json"
    contacts.write_text(json.dumps({"name": "Rohan", "contacts": [{"name": "Nana", "whatsapp": "91980001"}]}),
                        encoding="utf-8")
    sender = SimulatedSender()
    return SandboxAssist(sender, Path(folder) / "log", contacts, lab=lab), sender


class Scene(unittest.TestCase):
    def test_a_sign_sends_in_the_lab_and_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _box(folder, lab=True)
            self.assertEqual(box.sign("help_again", 1), ["I see the help signal. Do it once more to send."])
            self.assertEqual(sender.jobs, [])
            box.sign("help_signal", 2)
            self.assertIn("They made a silent help sign.", sender.jobs[0].message)

    def test_signs_do_nothing_in_production_until_they_pass_the_lab(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _box(folder, lab=False)
            for sign in ("help_signal", "palm_warn", "palm_send", "thumbs_up"):
                self.assertEqual(box.sign(sign, 1), [])
            self.assertEqual(sender.jobs, [])

    def test_thumbs_up_answers_a_check_in_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as folder:
            box, _ = _box(folder, lab=True)
            self.assertEqual(box.sign("thumbs_up", 1), [])
            box.report("chest", False, 2)
            self.assertEqual(box.sign("thumbs_up", 3), [])  # a sign never dismisses a reported symptom
            self.assertEqual(box.phase, "urgent")


if __name__ == "__main__":
    unittest.main()
