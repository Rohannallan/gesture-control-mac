"""Tracks: one number per person, kept through crossing and short hiding (real-world plan P2)."""

import unittest

import numpy as np

from emergency.people import Detection, one_each
from emergency.tracker import KalmanTrack, Track, Tracker, iou
from gesture_control.config import (TRACK_CONFIRM_FRAMES, TRACK_CROWD_SURE_SCORE, TRACK_CROWD_TENTATIVE_S,
                                    TRACK_KEEP_S, TRACK_SURE_SCORE)

STEP = 1 / 30


def person(x, score=0.9, width=100, height=300):
    return Detection((x, 100, x + width, 100 + height), score)


class FixedLooks:
    """Each box's look, from a name painted at its x position by the test."""

    def __init__(self):
        self.where = []

    def __call__(self, frame, box):
        centre = (box[0] + box[2]) / 2
        name = min(self.where, key=lambda item: abs(item[0] - centre))[1]
        vector = np.zeros(4)
        vector[name] = 1
        return vector


def run(tracker, frames, start=0.0, looks=None):
    """Steps the tracker through frames (lists of (x, name, score)); returns the numbers per frame."""
    out = []
    for index, people in enumerate(frames):
        if looks is not None:
            looks.where = [(x + 50, name) for x, name, _ in people]
        seen = tracker.step([person(x, score) for x, _, score in people], start + index * STEP, frame=object())
        out.append({number: (detection.box[0] + detection.box[2]) / 2 for number, detection in seen.items()})
    return out


class Overlap(unittest.TestCase):
    def test_iou(self):
        self.assertEqual(iou((0, 0, 10, 10), (0, 0, 10, 10)), 1.0)
        self.assertEqual(iou((0, 0, 10, 10), (20, 20, 30, 30)), 0.0)
        self.assertAlmostEqual(iou((0, 0, 10, 10), (5, 0, 15, 10)), 50 / 150)


class Numbers(unittest.TestCase):
    def test_a_new_person_is_counted_after_frames_in_a_row(self):
        seen = run(Tracker(), [[(100, 0, 0.9)]] * TRACK_CONFIRM_FRAMES)
        self.assertEqual(seen[TRACK_CONFIRM_FRAMES - 2], {})
        self.assertEqual(list(seen[-1]), [1])

    def test_a_flash_of_one_frame_gets_no_number(self):
        seen = run(Tracker(), [[(100, 0, 0.9)], [], [], []])
        self.assertTrue(all(frame == {} for frame in seen))

    def test_an_unsure_box_never_starts_a_track(self):
        seen = run(Tracker(), [[(100, 0, 0.35)]] * 10)
        self.assertTrue(all(frame == {} for frame in seen))

    def test_an_unsure_box_keeps_a_seen_track_going(self):
        tracker = Tracker()
        run(tracker, [[(100, 0, 0.9)]] * 5)
        seen = run(tracker, [[(102, 0, 0.35)]] * 5, start=5 * STEP)
        self.assertTrue(all(list(frame) == [1] for frame in seen))

    def test_a_walking_person_keeps_one_number(self):
        seen = run(Tracker(), [[(100 + 8 * i, 0, 0.9)] for i in range(60)])
        self.assertEqual({number for frame in seen for number in frame}, {1})


class Hiding(unittest.TestCase):
    def test_short_hiding_keeps_the_number_when_the_look_matches(self):
        looks, tracker = FixedLooks(), None
        tracker = Tracker(looks)
        run(tracker, [[(100, 0, 0.9)]] * 10, looks=looks)
        hidden = 30  # one second out of sight
        seen = run(tracker, [[(130, 0, 0.9)]] * 5, start=(10 + hidden) * STEP, looks=looks)
        self.assertEqual(list(seen[-1]), [1])

    def test_a_long_absence_ends_the_track(self):
        tracker = Tracker()
        run(tracker, [[(100, 0, 0.9)]] * 10)
        later = 10 * STEP + TRACK_KEEP_S + 1
        seen = run(tracker, [[(100, 0, 0.9)]] * 5, start=later)
        self.assertEqual(list(seen[-1]), [2])

    def test_someone_else_where_a_person_was_gets_a_new_number(self):
        looks = FixedLooks()
        tracker = Tracker(looks)
        run(tracker, [[(100, 0, 0.9)]] * 10, looks=looks)
        seen = run(tracker, [[(100, 1, 0.9)]] * 5, start=11 * STEP, looks=looks)
        self.assertEqual(list(seen[-1]), [2])


class Crossing(unittest.TestCase):
    def test_two_people_crossing_keep_their_numbers(self):
        looks = FixedLooks()
        tracker = Tracker(looks)
        frames = [[(100 + 10 * i, 0, 0.9), (500 - 10 * i, 1, 0.9)] for i in range(41)]
        seen = run(tracker, frames, looks=looks)
        first, last = seen[5], seen[-1]
        left_then = min(first, key=first.get)
        self.assertEqual(max(last, key=last.get), left_then)  # the one who started on the left ends on the right
        self.assertEqual(len({number for frame in seen for number in frame}), 2)


class CrowdMode(unittest.TestCase):
    """A crowd camera's tracker: stricter starts, Kalman motion; the same behaviour otherwise."""

    def test_a_box_sure_enough_for_a_room_does_not_start_a_crowd_track(self):
        score = (TRACK_SURE_SCORE + TRACK_CROWD_SURE_SCORE) / 2
        self.assertTrue(run(Tracker(), [[(100, 0, score)]] * 5)[-1])
        self.assertEqual(run(Tracker(crowd=True), [[(100, 0, score)]] * 5)[-1], {})

    def test_crowd_tracks_move_by_the_kalman_filter_and_room_tracks_do_not(self):
        crowd, room = Tracker(crowd=True), Tracker()
        run(crowd, [[(100, 0, 0.9)]])
        run(room, [[(100, 0, 0.9)]])
        self.assertIsInstance(crowd.tracks[0], KalmanTrack)
        self.assertIs(type(room.tracks[0]), Track)

    def test_the_kalman_track_predicts_a_walk(self):
        track = KalmanTrack(0, (100, 100, 200, 400), 0.0)
        for i in range(30):
            track.update((100 + 5 * i, 100, 200 + 5 * i, 400), i * STEP, None)
        ahead = track.where(29 * STEP + 10 * STEP)
        self.assertAlmostEqual(ahead[0], 100 + 5 * 39, delta=5)  # ten frames on at 5 px a frame
        self.assertAlmostEqual(ahead[3] - ahead[1], 300, delta=3)

    def test_a_walking_person_keeps_one_number(self):
        seen = run(Tracker(crowd=True), [[(100 + 8 * i, 0, 0.9)] for i in range(60)])
        self.assertEqual({number for frame in seen for number in frame}, {1})

    def test_two_people_crossing_keep_their_numbers(self):
        looks = FixedLooks()
        seen = run(Tracker(looks, crowd=True),
                   [[(100 + 10 * i, 0, 0.9), (500 - 10 * i, 1, 0.9)] for i in range(41)], looks=looks)
        first, last = seen[5], seen[-1]
        self.assertEqual(max(last, key=last.get), min(first, key=first.get))
        self.assertEqual(len({number for frame in seen for number in frame}), 2)


class CrowdCrossing(unittest.TestCase):
    """A crowd tracker matches a box to where a track is going, not where it was (11 December 2026)."""

    def walk_then_someone_steps_in(self, tracker):
        for i in range(10):  # a person walks right at 20 px a frame
            tracker.step([person(100 + 20 * i)], i * STEP, frame=object())
        # the walker is now out of sight; someone else stands exactly where the walker was last seen
        return tracker.step([person(100 + 20 * 9)], 12 * STEP, frame=object())

    def test_where_a_crowd_track_was_is_not_where_it_is(self):
        walker = Tracker(crowd=True)
        seen = self.walk_then_someone_steps_in(walker)
        self.assertNotIn(1, seen)  # the box three frames behind the walker is not the walker

    def test_a_room_track_still_matches_where_it_was_last_seen(self):
        self.assertIn(1, self.walk_then_someone_steps_in(Tracker()))  # a bend can throw a room track's movement off


class CrowdTentative(unittest.TestCase):
    """A crowd track not yet numbered survives short gaps (11 December 2026); a room's does not."""

    def now_and_then(self, tracker):
        # sure every 3rd frame, unsure (faint) between: a person lying, seen surely only now and then
        return run(tracker, [[(100, 0, 0.9 if i % 3 == 0 else 0.4)] for i in range(12)])

    def test_a_person_seen_surely_only_now_and_then_gets_a_crowd_number(self):
        self.assertTrue(self.now_and_then(Tracker(crowd=True))[-1])

    def test_a_room_track_still_needs_sure_boxes_frame_after_frame(self):
        self.assertEqual(self.now_and_then(Tracker())[-1], {})

    def test_faint_boxes_alone_never_start_or_number_a_crowd_track(self):
        self.assertEqual(run(Tracker(crowd=True), [[(100, 0, 0.4)]] * 30)[-1], {})

    def test_a_crowd_flash_still_gets_no_number(self):
        frames = [[(100, 0, 0.9)]] * 2 + [[]] * 30
        self.assertFalse(any(run(Tracker(crowd=True), frames)))

    def test_a_tentative_crowd_track_ends_after_the_window(self):
        tracker = Tracker(crowd=True)
        run(tracker, [[(100, 0, 0.9)]])
        tracker.step([], (TRACK_CROWD_TENTATIVE_S + 0.1), frame=object())
        self.assertEqual(tracker.tracks, [])


class LooksReadBeforehand(unittest.TestCase):
    def test_looks_given_to_step_track_as_looks_read_inside_it(self):
        frames = [[(100 + 10 * i, 0, 0.9), (500 - 10 * i, 1, 0.9), (300, 2, 0.4)] for i in range(41)]
        looks = FixedLooks()
        inside = run(Tracker(looks, crowd=True), frames, looks=looks)
        tracker, given = Tracker(looks, crowd=True), []
        for index, people in enumerate(frames):
            looks.where = [(x + 50, name) for x, name, _ in people]
            found = [person(x, score) for x, _, score in people]
            read = [looks(None, d.box) for d in tracker.sure(found)]
            seen = tracker.step(found, index * STEP, frame=object(), looks=read)
            given.append({n: (d.box[0] + d.box[2]) / 2 for n, d in seen.items()})
        self.assertEqual(inside, given)

    def test_only_sure_boxes_have_looks_read(self):
        tracker = Tracker(crowd=True)
        found = [person(100, 0.9), person(300, TRACK_CROWD_SURE_SCORE - 0.1)]
        self.assertEqual(tracker.sure(found), [found[0]])


class OneBoxEach(unittest.TestCase):
    def _body(self, box, score, offset=0.0):
        points = np.array([[150 + offset, 120 + 20 * i] for i in range(17)], float)
        return Detection(box, score, points, np.full(17, 0.9))

    def test_a_second_box_on_the_same_body_is_dropped(self):
        whole = self._body((100, 100, 200, 450), 0.9)
        part = self._body((110, 100, 200, 300), 0.6, offset=2)
        self.assertEqual(one_each([part, whole]), [whole])

    def test_two_people_side_by_side_are_both_kept(self):
        one = self._body((100, 100, 200, 450), 0.9)
        other = self._body((220, 100, 320, 450), 0.8, offset=120)
        self.assertEqual(len(one_each([one, other])), 2)

    def test_a_box_without_a_body_is_kept(self):
        self.assertEqual(len(one_each([Detection((0, 0, 10, 10), 0.2), self._body((100, 100, 200, 450), 0.9)])), 2)


if __name__ == "__main__":
    unittest.main()
