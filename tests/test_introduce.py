"""An introduction uses one template and the relationship, then waits for his own words."""

import json
import tempfile
import unittest
from pathlib import Path

from gesture_control.introduce import SIGNATURE, signed
from gesture_control.mac_act import propose
from gesture_control.mac_people import Person

_TREE = {
    "people": [
        {"name": "Rohan", "to_rohan": "me", "nicknames": [], "facts": []},
        {"name": "Ada", "to_rohan": "mother", "nicknames": [], "facts": []},
        {"name": "Bea", "to_rohan": "friend", "nicknames": ["Bee"], "facts": []},
        {"name": "Circle", "to_rohan": "WhatsApp group", "nicknames": ["Circle"], "facts": []},
    ],
    "links": [],
}
_PEOPLE = {
    "whatsapp": [Person("Ada", "910000000001"), Person("Bea", "910000000002"),
                 Person("Priya", "910000000003")],
    "email": [Person("Ada", "ada@example.com")],
}


def _people(name, channel, home):
    wanted = name.casefold()
    return [person for person in _PEOPLE.get(channel, []) if person.name.casefold() == wanted]


class Introduction(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.vault = self.home / "vault"
        family = self.vault / "Family"
        family.mkdir(parents=True)
        (family / "family.json").write_text(json.dumps(_TREE), encoding="utf-8")

    def propose(self, text, groups=()):
        return propose(text, home=self.home, people=_people, family_root=self.vault, groups=list(groups))

    def test_the_relationship_changes_the_same_template(self):
        mother = self.propose("introduce yourself to ada")
        friend = self.propose("introduce yourself to bee")
        other = self.propose("introduce yourself to priya")
        self.assertEqual(mother.action.kind, "send-whatsapp")
        self.assertEqual(mother.action.data[0], "Ada")
        body = mother.action.data[2]
        self.assertTrue(body.startswith("Dear Ada,"))
        self.assertIn("one of the most important people in his life", body)
        self.assertIn("take care of things in his place", body)
        self.assertIn("my creator", body)
        self.assertIn("sign my messages as Ruby", body)
        self.assertIn("I'll take good care of him.", body)
        self.assertTrue(body.endswith("Warm regards,\n" + SIGNATURE))
        self.assertTrue(friend.action.data[2].startswith("Hi Bea,"))
        self.assertIn("keeping things moving for him", friend.action.data[2])
        self.assertNotIn("Warm regards", friend.action.data[2])
        self.assertTrue(friend.action.data[2].endswith("Good to meet you.\n\n" + SIGNATURE))
        self.assertTrue(other.action.data[2].startswith("Hello Priya,"))
        self.assertNotIn("most important people", other.action.data[2])
        self.assertIn("Ruby, send the message", mother.speech)
        self.assertIn("TO SEND THIS WHATSAPP", mother.action.shown())
        self.assertIn("Dear Ada,", mother.action.shown())

    def test_my_mother_uses_her_relationship_and_her_saved_name(self):
        asked = self.propose("introduce yourself to my mother")
        self.assertEqual(asked.action.data[:2], ("Ada", "910000000001"))
        self.assertIn("most important people in his life", asked.action.data[2])

    def test_the_group_is_not_a_person_and_instagram_is_refused(self):
        group = self.propose("introduce yourself to my friends",
                             groups=[{"name": "Circle Chat", "search": "Circle"}])
        self.assertEqual(group.action.kind, "send-whatsapp-group")
        self.assertEqual(group.action.data[:2], ("Circle Chat", "Circle"))
        self.assertTrue(group.action.data[2].startswith("Hello everyone,"))
        self.assertIn("post here on his behalf", group.action.data[2])
        self.assertTrue(group.action.data[2].endswith(SIGNATURE))
        self.assertIn("on WhatsApp", group.speech)
        instagram = self.propose("introduce yourself to ada on instagram")
        self.assertIsNone(instagram.action)
        self.assertIn("Instagram", instagram.speech)
        self.assertIn("who to", self.propose("introduce yourself").speech)

    def test_an_edited_template_is_what_she_sends(self):
        tones = ("family", "friend", "group", "other")
        edited = {part: {tone: "" for tone in tones} for part in ("greeting", "opening", "work", "signing", "close")}
        edited["greeting"]["family"] = "Dear {name},"
        edited["opening"]["family"] = "Edited for my {role}."
        edited["creator"] = "Mine."
        (self.vault / "Family" / "introduction.json").write_text(json.dumps(edited), encoding="utf-8")
        asked = self.propose("introduce yourself to ada by email")
        self.assertEqual(asked.action.kind, "send-mail")
        self.assertEqual(asked.action.data[3], "Dear Ada,\n\nEdited for my mother.\n\nMine.\n\n" + SIGNATURE)
        self.assertIn("send the email", asked.speech)

    def test_an_old_template_falls_back_to_the_default(self):
        old = {"opening": "{hello} Old.", "relation": {}, "talk": {}, "manner": {}, "close": {}}
        (self.vault / "Family" / "introduction.json").write_text(json.dumps(old), encoding="utf-8")
        asked = self.propose("introduce yourself to ada")
        self.assertNotIn("Old.", asked.action.data[2])
        self.assertTrue(asked.action.data[2].startswith("Dear Ada,"))

    def test_a_group_send_waits_when_whatsapp_is_busy(self):
        asked = self.propose("introduce yourself to circle", groups=[{"name": "Circle", "search": "Circle"}])
        sent = asked.action.perform(group=lambda route, message, wait: ("sent", ""))
        self.assertEqual(sent.report, "sent")
        self.assertIn("accepted", sent.speech)
        busy = asked.action.perform(group=lambda route, message, wait: ("busy", ""))
        self.assertEqual(busy.report, "busy")


class Signature(unittest.TestCase):
    def test_signed_once_under_the_message(self):
        self.assertEqual(signed("On my way."), "On my way.\n\n" + SIGNATURE)
        self.assertEqual(signed("Warm regards,"), "Warm regards,\n" + SIGNATURE)
        self.assertEqual(signed(signed("On my way.")), signed("On my way."))
        self.assertEqual(signed(""), "")

    def test_an_ordinary_send_is_signed_and_she_says_so(self):
        people = lambda name, channel, home: [Person("Amma", "910000000001")] if name == "amma" else []
        asked = propose("whatsapp amma saying on my way", raw="WhatsApp Amma saying On my way.",
                        home=Path(tempfile.mkdtemp()), people=people)
        self.assertEqual(asked.action.data[2], signed("On my way."))
        self.assertIn("sign it as Ruby", asked.speech)
        self.assertIn(SIGNATURE, asked.action.shown())


if __name__ == "__main__":
    unittest.main()
