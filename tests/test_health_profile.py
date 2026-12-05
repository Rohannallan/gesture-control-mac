"""Each enrolled person's health profile (H1): entered locally, kept only with agreement."""

import json
import unittest
from datetime import date
from unittest import mock

from gesture_control import face_id
from gesture_control.health_profile import HealthProfile, KeychainHealth, form, main

from test_face_id import _FakeKeychain


def _answers(*replies):
    queue = list(replies)
    return lambda prompt: queue.pop(0)


TODAY = date(2026, 12, 5)
FULL = ("y", "1950-06-15", "y", "n", "n", "n", "n", "n", "n", "y", "", "Aspirin 75 mg", "Penicillin", "Dr Rao",
        "98450 00000", "B+", "Manipal", "Walking stick", "Lives alone", "y", "y", "y", "y", "n", "n")


class Form(unittest.TestCase):
    def test_a_full_profile_question_by_question(self):
        profile = form("Amma", ask=_answers(*FULL), today=TODAY)
        self.assertEqual(profile.age(TODAY), 76)
        self.assertEqual(profile.conditions, ["heart", "blood_thinner"])
        self.assertEqual(profile.share, ["age", "conditions", "medicines", "allergies"])
        self.assertEqual(profile.consented_on, "2026-12-05")
        lines = profile.lines(profile.share, TODAY)
        self.assertIn("Age: 76", lines)
        self.assertIn("Allergies: Penicillin", lines)
        self.assertFalse(any(line.startswith("Doctor") for line in lines))  # not agreed for alerts

    def test_no_agreement_no_profile(self):
        self.assertIsNone(form("Amma", ask=_answers("n"), today=TODAY))

    def test_enter_keeps_and_a_dash_clears(self):
        existing = HealthProfile("Amma", "2026-01-01", "1950-06-15", ["heart"], medicines="Aspirin", share=["age"])
        replies = ["", ""] + [""] * 8 + ["", "-"] + [""] * 8 + [""] * 6
        profile = form("Amma", existing, ask=_answers(*replies), today=TODAY)
        self.assertEqual((profile.born, profile.conditions, profile.medicines), ("1950-06-15", ["heart"], ""))
        self.assertEqual(profile.consented_on, "2026-01-01")

    def test_a_bad_date_is_asked_again(self):
        replies = ["y", "15/06/1950", "2090-01-01", "1950-06-15"] + ["n"] * 8 + [""] * 10 + ["n"] * 6
        self.assertEqual(form("Amma", ask=_answers(*replies), today=TODAY).born, "1950-06-15")


class Store(unittest.TestCase):
    def test_kept_in_pieces_read_back_and_deleted(self):
        keychain = _FakeKeychain()
        with mock.patch.object(face_id.subprocess, "run", side_effect=keychain):
            store = KeychainHealth("test health")
            profile = HealthProfile("Amma", "2026-12-05", "1950-06-15", ["heart"], notes="x" * 4500)
            store.save(profile)
            self.assertEqual(keychain.items["Amma"], "3")
            self.assertEqual(store.load("Amma"), profile)
            store.save(HealthProfile("Amma", "2026-12-05"))
            self.assertNotIn("Amma#2", keychain.items)  # a shorter profile leaves no old pieces
            store.forget("Amma")
            self.assertEqual(keychain.items, {})
            self.assertIsNone(store.load("Amma"))

    def test_never_kept_without_agreement(self):
        with self.assertRaises(ValueError):
            KeychainHealth("test health").save(HealthProfile("Amma"))


class Command(unittest.TestCase):
    def _main(self, argv, replies=(), stored=None, enrolled=("Amma",)):
        store = mock.Mock()
        store.load.return_value = stored
        faces = mock.Mock()
        faces.load.return_value = dict.fromkeys(enrolled)
        with mock.patch("builtins.print"):
            code = main(argv, store, faces, _answers(*replies))
        return code, store

    def test_only_for_someone_whose_face_ruby_knows(self):
        code, store = self._main(["edit", "Visitor"])
        self.assertEqual(code, 1)
        store.save.assert_not_called()

    def test_withdrawing_agreement_deletes_what_was_kept(self):
        _, store = self._main(["edit", "Amma"], ["n"], stored=HealthProfile("Amma", "2026-01-01"))
        store.forget.assert_called_once_with("Amma")
        store.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
