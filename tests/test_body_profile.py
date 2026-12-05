"""A person's own body profile (medical B6): learned only for a named person, from sure readings."""

import json
import unittest
from types import SimpleNamespace
from unittest import mock

from gesture_control import face_id
from gesture_control.body_profile import BodyProfiles, KeychainBodies, describe, fold, summarise, values
from gesture_control.config import PROFILE_MAX_COUNT, PROFILE_SAVE_S
from gesture_control.signals import BodyJoint, BodyObservation, BodyDerivedSignals, Landmark

from test_face_id import _FakeKeychain


def _raw(stamp, visibility=0.95):
    names = ("left_shoulder", "right_shoulder", "left_ear", "right_ear", "nose")
    return BodyObservation(stamp, tuple(BodyJoint(name, Landmark(0.5, 0.5, 0.0, visibility, 0.9)) for name in names),
                           True)


def _derived(shoulders=0.33, left_arm=0.28, right_arm=None):
    return BodyDerivedSignals(0, 0, shoulder_width_m=shoulders, left_upper_arm_m=left_arm,
                              right_upper_arm_m=right_arm, head_width_widths=0.55)


class _Store:
    def __init__(self, saved=None):
        self.saved = dict(saved or {})
        self.forgotten = []

    def load(self, name):
        return self.saved.get(name, {})

    def save(self, name, profile):
        self.saved[name] = profile

    def forget(self, name):
        self.forgotten.append(name)
        self.saved.pop(name, None)


class Learning(unittest.TestCase):
    def test_only_a_named_person_and_only_sure_new_readings(self):
        profiles = BodyProfiles(_Store())
        profiles.learn(None, _raw(1), _derived())  # nobody named: a visitor gets nothing
        profiles.learn("Rohan", _raw(2, visibility=0.6), _derived())  # unsure
        self.assertEqual(profiles.profile("Rohan"), {})
        profiles.learn("Rohan", _raw(3), _derived(0.32))
        profiles.learn("Rohan", _raw(3), _derived(0.50))  # the same reading on the next frame
        profiles.learn("Rohan", _raw(4), _derived(0.34))
        self.assertEqual(profiles.profile("Rohan")["shoulder_width_m"][3], 2)
        self.assertAlmostEqual(profiles.profile("Rohan")["shoulder_width_m"][0], 0.33)
        self.assertEqual(profiles.profile("Asha"), {})  # never merged across people

    def test_left_and_right_together_and_unseen_fields_absent(self):
        found = values(_derived(left_arm=0.26, right_arm=0.30))
        self.assertAlmostEqual(found["upper_arm_m"], 0.28)
        self.assertNotIn("forearm_m", found)

    def test_saving_folds_the_session_in_and_forgetting_deletes_it(self):
        store = _Store({"Rohan": {"shoulder_width_m": [0.30, 0.29, 0.31, 100]}})
        profiles = BodyProfiles(store, ("Rohan",))
        for stamp in range(100):
            profiles.learn("Rohan", _raw(stamp), _derived(0.34))
        profiles.save()
        self.assertAlmostEqual(store.saved["Rohan"]["shoulder_width_m"][0], 0.32)
        self.assertEqual(store.saved["Rohan"]["shoulder_width_m"][3], 200)
        profiles.save()  # nothing new: the saved profile is not counted twice
        self.assertEqual(store.saved["Rohan"]["shoulder_width_m"][3], 200)
        profiles.forget("Rohan")
        self.assertEqual(store.forgotten, ["Rohan"])
        self.assertEqual(profiles.profile("Rohan"), {})

    def test_the_count_stops_so_the_profile_keeps_following_the_person(self):
        merged = fold({"torso_m": [0.5, 0.4, 0.6, PROFILE_MAX_COUNT]}, summarise({"torso_m": [0.6] * 10}))
        self.assertEqual(merged["torso_m"][3], PROFILE_MAX_COUNT)

    def test_saves_are_due_every_few_minutes(self):
        profiles = BodyProfiles(_Store())
        self.assertFalse(profiles.save_due(10.0))
        self.assertFalse(profiles.save_due(10.0 + PROFILE_SAVE_S - 1))
        self.assertTrue(profiles.save_due(10.0 + PROFILE_SAVE_S))
        self.assertFalse(profiles.save_due(11.0 + PROFILE_SAVE_S))

    def test_the_lab_line(self):
        self.assertEqual(describe("Rohan", {}), "Body profile, Rohan: learning")
        line = describe("Rohan", {"shoulder_width_m": [0.33, 0.32, 0.34, 40]})
        self.assertIn("40 readings", line)
        self.assertIn("shoulders 0.33 m", line)


class Keychain(unittest.TestCase):
    def test_one_item_per_person_kept_and_deleted(self):
        keychain = _FakeKeychain()
        with mock.patch.object(face_id.subprocess, "run", side_effect=keychain):
            store = KeychainBodies("test bodies")
            store.save("Rohan", {"torso_m": [0.51234567, 0.5, 0.52, 7]})
            self.assertEqual(json.loads(keychain.items["Rohan"]), {"torso_m": [0.5123, 0.5, 0.52, 7]})
            self.assertEqual(store.load("Rohan")["torso_m"][3], 7)
            keychain.items["Asha"] = "not json"
            self.assertEqual(store.load("Asha"), {})
            store.forget("Rohan")
            self.assertEqual(store.load("Rohan"), {})


if __name__ == "__main__":
    unittest.main()
