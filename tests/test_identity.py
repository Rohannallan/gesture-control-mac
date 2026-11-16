"""Hand identity: each hand keeps its track, whatever order the hand model lists them in."""

import unittest

from v0_harness import DT, OPEN, RECORDINGS, config, hand

from gesture_control import recording
from gesture_control.identity import HandIdentities
from gesture_control.perception import HandDetection
from gesture_control.signals import Landmark, to_ns

W, H = 640, 480
LEFT_SIDE, RIGHT_SIDE = (0.2, 0.5), (0.8, 0.5)


def seen(at, label=None, score=0.99):
    return HandDetection(tuple(Landmark(*p) for p in hand(at=at, **OPEN)), None, label, score if label else None)


class Feed:
    """Feeds frames of detections at 30 FPS and keeps what each was called."""

    def __init__(self):
        self.identities, self.t = HandIdentities(), 20.0

    def __call__(self, *detections, wait=DT):
        self.t += wait
        return self.identities.assign(detections, W, H, to_ns(self.t))

    def ids(self, *detections, wait=DT):
        """Track ids in the order the detections were given."""
        out = self(*detections, wait=wait)
        by_points = {o.image_landmarks: o.track_id for o in out}
        return [by_points[d.image_landmarks] for d in detections]


class OneHand(unittest.TestCase):
    def test_the_first_hand_is_hand_0_and_stays_hand_0_as_it_moves(self):
        feed = Feed()
        for i in range(30):
            (o,) = feed(seen((0.2 + 0.02 * i, 0.5), "Right"))
            self.assertEqual((o.track_id, o.identity_confidence), ("hand_0", 1.0))

    def test_what_the_hand_model_said_is_passed_on(self):
        (o,) = Feed()(seen(LEFT_SIDE, "Left", 0.93))
        self.assertEqual((o.handedness_label, o.handedness_confidence, o.detection_valid), ("Left", 0.93, True))
        self.assertEqual(o.source_timestamp_ns, to_ns(20.0 + DT))

    def test_it_is_the_same_track_after_a_flicker_and_after_a_long_absence(self):
        feed = Feed()
        feed(seen(LEFT_SIDE, "Right"))
        self.assertEqual(feed.ids(seen(RIGHT_SIDE, "Right"), wait=0.3), ["hand_0"])
        self.assertEqual(feed.ids(seen(LEFT_SIDE, "Right"), wait=5.0), ["hand_0"])

    def test_a_jump_no_hand_could_make_keeps_the_track_but_says_it_is_unsure(self):
        feed = Feed()
        feed(seen(LEFT_SIDE))
        (o,) = feed(seen(RIGHT_SIDE))  # across the frame in one frame, as a tracking glitch does
        self.assertEqual(o.track_id, "hand_0")
        self.assertLess(o.identity_confidence, 0.5)

    def test_a_wrong_left_or_right_on_one_frame_does_not_move_a_hand_that_is_being_followed(self):
        feed = Feed()
        for label in ("Right", "Right", "Left", "Right"):
            self.assertEqual(feed.ids(seen(LEFT_SIDE, label)), ["hand_0"])

    def test_every_recorded_one_hand_take_is_hand_0_throughout(self):
        for path in sorted(RECORDINGS.glob("*.jsonl")):
            identities = HandIdentities()
            take = recording.load(path)
            for event in take.events:
                if isinstance(event, recording.Frame) and event.raw.hands:
                    detection = HandDetection(event.raw.hands[0].image_landmarks, None, None, None)
                    (o,) = identities.assign((detection,), take.width, take.height, event.raw.processed_timestamp_ns)
                    self.assertEqual(o.track_id, "hand_0", path.name)


class TwoHands(unittest.TestCase):
    def test_a_second_hand_gets_the_other_track(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"))
        self.assertEqual(feed.ids(seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left")), ["hand_0", "hand_1"])

    def test_the_order_the_hand_model_lists_them_in_never_matters(self):
        feed = Feed()
        right, left = seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left")
        feed(right)
        for i in range(20):
            order = (right, left) if i % 2 else (left, right)
            got = dict(zip(order, feed.ids(*order)))
            self.assertEqual((got[right], got[left]), ("hand_0", "hand_1"))

    def test_observations_come_back_in_track_order(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"))
        out = feed(seen(LEFT_SIDE, "Left"), seen(RIGHT_SIDE, "Right"))
        self.assertEqual([o.track_id for o in out], ["hand_0", "hand_1"])

    def test_two_hands_far_apart_are_certain(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE), seen(LEFT_SIDE))
        self.assertTrue(all(o.identity_confidence > 0.95 for o in feed(seen(RIGHT_SIDE), seen(LEFT_SIDE))))

    def test_hands_that_cannot_be_told_apart_as_they_cross_are_marked_unsure(self):
        feed = Feed()  # no left or right from the hand model, so position is all there is
        feed(seen((0.45, 0.5)), seen((0.55, 0.5)))
        out = feed(seen((0.49, 0.5)), seen((0.51, 0.5)))
        self.assertTrue(all(o.identity_confidence < 0.5 for o in out))

    def test_left_and_right_tell_crossing_hands_apart_when_position_cannot(self):
        feed = Feed()
        feed(seen((0.45, 0.5), "Right"), seen((0.55, 0.5), "Left"))
        out = feed(seen((0.49, 0.5), "Right"), seen((0.51, 0.5), "Left"))
        self.assertEqual([(o.track_id, o.handedness_label, o.identity_confidence) for o in out],
                         [("hand_0", "Right", 1.0), ("hand_1", "Left", 1.0)])

    def test_hands_that_swap_sides_while_hidden_come_back_as_themselves(self):
        """Crossing hands hide each other. When both reappear on the other side, where they
        were says the wrong thing and which hand they are says the right one."""
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left"))
        ids = feed.ids(seen(LEFT_SIDE, "Right"), seen(RIGHT_SIDE, "Left"), wait=0.3)
        self.assertEqual(ids, ["hand_0", "hand_1"])

    def test_without_left_and_right_the_nearest_track_is_picked_up(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE), seen(LEFT_SIDE))
        self.assertEqual(feed.ids(seen(LEFT_SIDE), wait=0.3), ["hand_1"])

    def test_when_one_hand_leaves_the_other_keeps_its_track(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left"))
        for _ in range(40):  # the right hand is gone; the left carries on
            self.assertEqual(feed.ids(seen(LEFT_SIDE, "Left")), ["hand_1"])

    def test_a_hand_that_comes_back_much_later_gets_its_own_track_back(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left"))
        for _ in range(60):
            feed(seen(LEFT_SIDE, "Left"))
        self.assertEqual(feed.ids(seen(LEFT_SIDE, "Left"), seen((0.6, 0.3), "Right")), ["hand_1", "hand_0"])

    def test_the_other_hand_appearing_as_the_first_vanishes_is_not_taken_for_it(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"))
        self.assertEqual(feed.ids(seen(LEFT_SIDE, "Left")), ["hand_1"])  # a jump, and the other hand

    def test_an_unsure_left_or_right_is_not_used(self):
        feed = Feed()
        feed(seen(RIGHT_SIDE, "Right"), seen(LEFT_SIDE, "Left"))
        unsure = config.HANDEDNESS_CONFIDENT - 0.1
        ids = feed.ids(seen(LEFT_SIDE, "Right", unsure), seen(RIGHT_SIDE, "Left", unsure), wait=0.3)
        self.assertEqual(ids, ["hand_1", "hand_0"])  # falls back to where the tracks were


if __name__ == "__main__":
    unittest.main()
