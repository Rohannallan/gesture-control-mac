"""An introduction uses one template and the relationship, then waits for his own words."""

import json
import tempfile
import unittest
from pathlib import Path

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
        self.assertIn("Hi Ada.", mother.action.data[2])
        self.assertIn("You are his mother.", mother.action.data[2])
        self.assertIn("respectful", mother.action.data[2])
        self.assertNotIn("witty", mother.action.data[2])
        self.assertIn("You are his friend.", friend.action.data[2])
        self.assertIn("witty", friend.action.data[2])
        self.assertIn("Hi Bea.", friend.action.data[2])
        self.assertIn("who I am", other.action.data[2])
        self.assertNotIn("his mother", other.action.data[2])
        self.assertIn("Ruby, send the message", mother.speech)
        self.assertIn("TO SEND THIS WHATSAPP", mother.action.shown())
        self.assertIn("Hi Ada.", mother.action.shown())

    def test_my_mother_uses_her_relationship_and_her_saved_name(self):
        asked = self.propose("introduce yourself to my mother")
        self.assertEqual(asked.action.data[:2], ("Ada", "910000000001"))
        self.assertIn("You are his mother.", asked.action.data[2])

    def test_the_group_is_not_a_person_and_instagram_is_refused(self):
        group = self.propose("introduce yourself to my friends",
                             groups=[{"name": "Circle Chat", "search": "Circle"}])
        self.assertEqual(group.action.kind, "send-whatsapp-group")
        self.assertEqual(group.action.data[:2], ("Circle Chat", "Circle"))
        self.assertIn("his friends", group.action.data[2])
        self.assertIn("his circle", group.action.data[2])
        self.assertNotIn("Hi Circle", group.action.data[2])
        self.assertIn("on WhatsApp", group.speech)
        instagram = self.propose("introduce yourself to ada on instagram")
        self.assertIsNone(instagram.action)
        self.assertIn("Instagram", instagram.speech)
        self.assertIn("who to", self.propose("introduce yourself").speech)

    def test_an_edited_template_is_what_she_sends(self):
        edited = {
            "opening": "{hello} Edited.",
            "relation": {"family": "ROLE {role}", "friend": "", "group": "", "other": ""},
            "talk": {"family": "", "friend": "", "group": "", "other": ""},
            "manner": {"family": "", "friend": "", "group": "", "other": ""},
            "close": {"family": "End {name}.", "friend": "", "group": "", "other": ""},
        }
        (self.vault / "Family" / "introduction.json").write_text(json.dumps(edited), encoding="utf-8")
        asked = self.propose("introduce yourself to ada by email")
        self.assertEqual(asked.action.kind, "send-mail")
        self.assertIn("Hi Ada. Edited.", asked.action.data[3])
        self.assertIn("ROLE mother", asked.action.data[3])
        self.assertIn("send the email", asked.speech)

    def test_a_group_send_waits_when_whatsapp_is_busy(self):
        asked = self.propose("introduce yourself to circle", groups=[{"name": "Circle", "search": "Circle"}])
        sent = asked.action.perform(group=lambda route, message, wait: ("sent", ""))
        self.assertEqual(sent.report, "sent")
        self.assertIn("accepted", sent.speech)
        busy = asked.action.perform(group=lambda route, message, wait: ("busy", ""))
        self.assertEqual(busy.report, "busy")


if __name__ == "__main__":
    unittest.main()
