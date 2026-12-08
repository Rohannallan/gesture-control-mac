"""Keeping a confirmed name while the face is hidden, by following the body (medical B7)."""

import unittest
from types import SimpleNamespace

from gesture_control.config import CONTINUITY_GAP_S, IDENTITY_LOST_S
from gesture_control.continuity import BodyContinuity, belongs, body_in_view
from gesture_control.face_id import PERSON_ID, IdentityTracker, Person
from gesture_control.signals import BodyJoint, BodyObservation, HeadObservation, Landmark


def _raw(face=True, body=True, face_nose=(0.5, 0.4)):
    joints = (BodyJoint("nose", Landmark(0.5, 0.4, 0.0, 0.99, 0.99)),
              BodyJoint("left_shoulder", Landmark(0.7, 0.7, 0.0, 0.99, 0.99)),
              BodyJoint("right_shoulder", Landmark(0.3, 0.7, 0.0, 0.99, 0.99)))
    head = HeadObservation(0, (Landmark(*face_nose, 0.0),) + (Landmark(0.5, 0.4, 0.0),) * 4, None, True) if face \
        else HeadObservation(0, None, None, False)
    return SimpleNamespace(body=BodyObservation(0, joints, True) if body else None, head=head,
                           camera=SimpleNamespace(width=640, height=480))


class Chain(unittest.TestCase):
    def test_the_body_seen_with_the_face_is_followed_while_it_stays(self):
        chain = BodyContinuity()
        self.assertFalse(chain.update(0.0, _raw(face=False)))  # a body alone starts nothing
        self.assertTrue(chain.update(0.1, _raw()))
        for step in range(1, 100):  # the head goes down for ten seconds; the shoulders stay
            self.assertTrue(chain.update(0.1 + step * 0.1, _raw(face=False)))

    def test_a_gap_longer_than_the_limit_breaks_it_until_the_face_is_seen_again(self):
        chain = BodyContinuity()
        chain.update(0.0, _raw())
        self.assertTrue(chain.update(CONTINUITY_GAP_S - 0.1, _raw(face=False, body=False)))  # a short loss
        chain.update(CONTINUITY_GAP_S, _raw(face=False))
        self.assertFalse(chain.update(2 * CONTINUITY_GAP_S + 0.2, _raw(face=False)))  # gone too long
        self.assertFalse(chain.update(2 * CONTINUITY_GAP_S + 0.3, _raw(face=False)))  # someone back: not enough
        self.assertTrue(chain.update(2 * CONTINUITY_GAP_S + 0.4, _raw()))

    def test_a_body_whose_nose_is_not_at_the_face_is_not_the_face_s(self):
        self.assertTrue(belongs(_raw()))
        self.assertFalse(belongs(_raw(face_nose=(0.95, 0.1))))
        self.assertFalse(belongs(_raw(body=False)))
        self.assertTrue(body_in_view(_raw(face=False)))
        self.assertFalse(body_in_view(_raw(body=False)))


class Naming(unittest.TestCase):
    def _named(self):
        tracker = IdentityTracker()
        tracker.face(0.0, True)
        tracker.person = Person(PERSON_ID, "named", "Rohan", 0.9)
        return tracker

    def test_a_name_is_kept_by_the_body_and_said_so_then_the_face_takes_over(self):
        tracker = self._named()
        tracker.face(IDENTITY_LOST_S + 0.5, False, body_holds=True)
        self.assertEqual((tracker.person.state, tracker.person.name, tracker.person.by_body), ("named", "Rohan", True))
        tracker.face(30.0, False, body_holds=True)
        self.assertEqual(tracker.person.name, "Rohan")
        tracker.face(31.0, True)
        self.assertFalse(tracker.person.by_body)

    def test_without_the_body_the_name_goes_as_before(self):
        tracker = self._named()
        tracker.face(IDENTITY_LOST_S + 0.5, False, body_holds=False)
        self.assertEqual(tracker.person.state, "no_face")

    def test_the_body_never_names_or_keeps_anyone_not_confirmed(self):
        tracker = IdentityTracker()
        tracker.face(0.0, True)  # checking: not yet named
        tracker.face(IDENTITY_LOST_S + 0.5, False, body_holds=True)
        self.assertEqual(tracker.person.state, "no_face")


class Words(unittest.TestCase):
    def test_ruby_says_when_a_name_is_held_by_the_body_and_never_names_a_body(self):
        from gesture_control.app import person_words, who_reply
        held = Person(PERSON_ID, "named", "Rohan", 0.9, by_body=True)
        self.assertEqual(person_words(held), "Rohan (face hidden, followed by body)")
        self.assertIn("not their face", who_reply(held))
        body = Person(PERSON_ID, "body_only", posture="up")
        self.assertEqual(person_words(body), "someone whose face I can't see (up)")
        self.assertEqual(who_reply(body), "I can see someone, but not their face, so I can't tell who it is.")


class WakeLook(unittest.TestCase):
    def _look(self, faces, body):
        from unittest import mock
        import numpy as np
        from gesture_control import face_id
        camera = mock.Mock()
        camera.read.return_value = (True, np.zeros((4, 4, 3), np.uint8))
        with mock.patch.object(face_id, "open_camera", return_value=camera), \
                mock.patch.object(face_id, "Faceprints", return_value=lambda *_: (None, faces)):
            return face_id.look({}, "d", "r", timeout=0.05, body=body)

    def test_no_face_but_a_body_is_someone_not_nobody(self):
        person = self._look(0, lambda frame: (True, "sitting"))
        self.assertEqual((person.state, person.posture, person.name), ("body_only", "sitting", None))

    def test_no_face_and_no_body_is_nobody_and_a_face_is_never_overridden(self):
        self.assertEqual(self._look(0, lambda frame: (False, None)).state, "no_face")
        self.assertEqual(self._look(0, None).state, "no_face")
        self.assertNotEqual(self._look(1, lambda frame: (True, "sitting")).state, "body_only")


if __name__ == "__main__":
    unittest.main()
