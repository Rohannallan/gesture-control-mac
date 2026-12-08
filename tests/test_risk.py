"""What a health profile changes (H1): only ever more careful, never guessed onto anyone."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.cards import CARDS
from gesture_control.config import CHECKIN_SEND_S, URGENT_SEND_S
from gesture_control.face_id import Person
from gesture_control.health_profile import HealthProfile
from gesture_control.risk import MATCHES, SOONER, USUAL, advice, reasons, timings
from gesture_control.sender import SimulatedSender

TODAY = date(2026, 12, 5)


def _profile(born="1990-01-01", conditions=(), share=("age", "conditions", "allergies"), allergies=""):
    return HealthProfile("Amma", "2026-12-05", born, list(conditions), allergies=allergies, share=list(share))


class Rules(unittest.TestCase):
    def test_age_or_a_matching_condition_makes_the_waits_shorter(self):
        self.assertEqual(timings(_profile("1950-01-01"), "lean", TODAY), SOONER)
        self.assertEqual(timings(_profile(conditions=["epilepsy"]), "shaking", TODAY), SOONER)
        self.assertEqual(reasons(_profile("1950-01-01", ["heart"]), "chest", TODAY), ["65 or over", "heart"])

    def test_a_condition_that_does_not_match_or_no_profile_keeps_the_usual_waits(self):
        self.assertEqual(timings(_profile(conditions=["epilepsy"]), "lean", TODAY), USUAL)
        self.assertEqual(timings(None, "collapse", TODAY), USUAL)
        self.assertEqual(timings(_profile(born=None), "collapse", TODAY), USUAL)

    def test_sooner_is_only_ever_sooner(self):
        self.assertTrue(all(fast <= usual for fast, usual in zip(SOONER, USUAL)))
        self.assertTrue(SOONER[0] < SOONER[1] < SOONER[2])

    def test_every_card_and_check_in_has_its_matches(self):
        self.assertTrue(set(CARDS) <= set(MATCHES))
        self.assertTrue({"collapse", "shaking", "arms", "lean", "drop"} <= set(MATCHES))

    def test_advice_adds_steps_only_from_what_was_agreed(self):
        child = _profile("2020-01-01", ["blood_thinner"], allergies="Penicillin")
        steps = advice(child, CARDS["choking"], TODAY)
        self.assertEqual(len(steps), 3)
        self.assertIn("written for adults", steps[0])
        self.assertIn("Penicillin", steps[2])
        self.assertEqual(advice(_profile("2020-01-01", ["blood_thinner"], share=()), CARDS["choking"], TODAY), [])
        self.assertEqual(advice(None, CARDS["choking"], TODAY), [])


def _scene(folder, profile):
    contacts = Path(folder) / "contacts.json"
    contacts.write_text(json.dumps({"name": "Rohan", "contacts": [{"name": "Nana", "whatsapp": "91980001"}]}),
                        encoding="utf-8")
    sender = SimulatedSender()
    asked = []

    def health(name):
        asked.append(name)
        return profile

    return SandboxAssist(sender, Path(folder) / "log", contacts, lab=False, health=health), sender, asked


class Incident(unittest.TestCase):
    def test_a_report_from_an_older_person_carries_what_they_shared(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender, _ = _scene(folder, _profile("1950-01-01", ["heart"], allergies="Penicillin"))
            box.see(Person("person_0", "named", "Rohan", 0.8))
            box.quiet(box.report("chest", False, 0)[0], 0)
            said = {second: box.step(second, armed=True, present=True, collapse=False, shaking=False)
                    for second in range(1, int(CHECKIN_SEND_S) + 1)}
            self.assertEqual([second for second, lines in said.items() if lines], [int(URGENT_SEND_S)])
            message = sender.jobs[0].message
            self.assertIn("About Rohan (as they told Ruby):", message)
            self.assertIn("Allergies: Penicillin", message)
            self.assertNotIn("Medicines", message)  # not agreed
            summary = box.summary()
            self.assertIn("Allergies: Penicillin", summary["health"])
            self.assertEqual(summary["waits"], "shorter: higher risk")
            self.assertIn("Tell the call taker about their allergies: Penicillin.", box.steps)
            self.assertEqual(box.steps[:len(CARDS["chest"].steps)], list(CARDS["chest"].steps))

    def test_the_card_says_where_the_incident_stands_and_whose_profile_it_has(self):
        with tempfile.TemporaryDirectory() as folder:
            box, _, _ = _scene(folder, _profile("1950-01-01", ["heart"], allergies="Penicillin"))
            self.assertIsNone(box.screen(0))
            box.see(Person("person_0", "named", "Rohan", 0.8))
            box.quiet(box.report("chest", False, 0)[0], 0)
            whose, title, status, shared = box.screen(4)
            self.assertEqual((whose, title), ("Amma", "URGENT REPORT"))
            self.assertIn(f"Alert in {int(URGENT_SEND_S) - 4} s.", status)
            self.assertIn("Allergies: Penicillin", shared)
            box.answer("confirm", 5)
            self.assertEqual(box.screen(6)[1:3], ("ALERT SENT", "Alert sent. Delivery not confirmed."))

    def test_nobody_unnamed_or_reported_about_gets_a_profile(self):
        for person, other in ((None, False), (Person("person_0", "uncertain"), False),
                              (Person("person_0", "body_only"), False), (Person("person_0", "named", "Rohan", 0.8), True)):
            with self.subTest(person=person, other=other), tempfile.TemporaryDirectory() as folder:
                box, sender, asked = _scene(folder, _profile("1950-01-01", ["heart"]))
                if person is not None:
                    box.see(person)
                box.report("chest", other, 0)
                self.assertEqual(asked, [])
                self.assertNotIn("health", box.summary())
                box.answer("confirm", 1)
                self.assertNotIn("About ", sender.jobs[0].message)


if __name__ == "__main__":
    unittest.main()
