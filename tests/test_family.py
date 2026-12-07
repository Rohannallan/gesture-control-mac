"""The family tree is a JSON file in the vault, and a turn attaches only the people it names."""

import json
import tempfile
import unittest
from pathlib import Path

from gesture_control.config import FAMILY_CONTEXT_CHARS
from gesture_control.family import context, load, place

_TREE = {
    "people": [
        {"name": "Rohan", "to_rohan": "me", "nicknames": [], "facts": ["Master of Ruby."]},
        {"name": "Ruby", "to_rohan": "personal assistant", "nicknames": [], "facts": ["Rohan is her master."]},
        {"name": "Ada", "to_rohan": "mother", "nicknames": [], "facts": ["Staying in the lab."]},
        {"name": "Bea", "to_rohan": "friend", "nicknames": ["Bee"], "facts": ["From the north."]},
        {"name": "Cleo", "to_rohan": "friend", "nicknames": [], "facts": ["Has a sister, Bea."]},
        {"name": "Circle", "to_rohan": "WhatsApp group", "nicknames": ["Circle"], "facts": [
            "All of Rohan's friends are in this group."]},
    ],
    "links": [
        {"from": "Rohan", "to": "Ada", "as": "mother"},
        {"from": "Rohan", "to": "Ruby", "as": "personal assistant"},
        {"from": "Rohan", "to": "Bea", "as": "friend"},
        {"from": "Rohan", "to": "Cleo", "as": "friend"},
        {"from": "Cleo", "to": "Bea", "as": "elder sister"},
        {"from": "Rohan", "to": "Circle", "as": "WhatsApp group"},
        {"from": "Circle", "to": "Bea", "as": "member"},
        {"from": "Circle", "to": "Cleo", "as": "member"},
    ],
}


class FamilyTree(unittest.TestCase):
    def test_a_named_person_is_attached_and_the_rest_of_the_tree_is_not(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNotNone(place(_TREE, root))
            found = context("Ruby, how is Ada", root=root)
            self.assertIn("Ada is Rohan's mother", found)
            self.assertIn("Staying in the lab", found)
            self.assertNotIn("Bea", found)
            self.assertNotIn("personal assistant", found)
            self.assertLessEqual(len(found), FAMILY_CONTEXT_CHARS + 6)
            self.assertEqual(context("how are you", root=root), "")
            self.assertIn("Elder sister of Cleo", context("say hello to Bee", root=root))
            self.assertIn("Member of Circle", context("say hello to Bee", root=root))
            self.assertNotIn("Circle", context("how is Ada", root=root))
            self.assertIn("Ada is Rohan's mother", context("call my mother", root=root))

    def test_notes_stay_inside_the_vault_and_a_second_import_does_not_repeat_them(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Welcome.md").write_text("keep this\n")
            self.assertIsNone(place({"people": [{"name": "../escape", "to_rohan": "friend"}]}, root))
            self.assertIsNotNone(place(_TREE, root))
            ada = (root / "Family" / "Ada.md").read_text()
            self.assertIn("[[Rohan]]", ada)
            self.assertIn("[[Ada]]", (root / "Family" / "Rohan.md").read_text())
            self.assertIn("[[Bea]]", (root / "Family" / "Cleo.md").read_text())
            self.assertEqual(ada.lower().count("[[rohan]]"), 1)
            saved = json.loads((root / "Family" / "family.json").read_text())
            self.assertEqual(load(root)["people"][2]["name"], "Ada")
            self.assertEqual(saved["links"][0]["as"], "mother")
            (root / "Family" / "Ada.md").write_text("A handwritten line.\n\n" + ada)
            place(_TREE, root)
            again = (root / "Family" / "Ada.md").read_text()
            self.assertIn("A handwritten line.", again)
            self.assertEqual(again.lower().count("[[rohan]]"), 1)
            self.assertEqual((root / "Welcome.md").read_text(), "keep this\n")
            self.assertEqual(set(root.glob("*.md")), {root / "Welcome.md"})

    def test_a_missing_tree_is_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(context("how is Ada", root=Path(folder)), "")
            self.assertIsNone(load(Path(folder)))


if __name__ == "__main__":
    unittest.main()
