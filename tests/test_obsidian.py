"""The open Obsidian vault is searched like Aevron, and only a short extract is kept."""

import json
import tempfile
import unittest
from pathlib import Path

from gesture_control.config import OBSIDIAN_CONTEXT_CHARS
from gesture_control.mac_act import propose
from gesture_control.obsidian import context, link_notes, open_vault, search, write_note


class Vault(unittest.TestCase):
    def test_the_open_vault_is_the_one_obsidian_has_open(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            closed = root / "old"
            opened = root / "current"
            closed.mkdir()
            opened.mkdir()
            config = root / "obsidian.json"
            config.write_text(json.dumps({"vaults": {
                "a": {"path": str(closed), "open": False},
                "b": {"path": str(opened), "open": True},
            }}))
            self.assertEqual(open_vault(config), opened)

    def test_a_matching_note_is_cut_and_a_miss_is_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".obsidian").mkdir()
            (root / ".obsidian" / "hidden.md").write_text("side camera secret marker")
            (root / "side camera.md").write_text("The threshold is unset. " + ("x" * 5000))
            (root / "other.md").write_text("Nothing about this topic.")
            found = search("side camera", root)
            self.assertEqual(found.count, 1)
            self.assertIn("threshold is unset", found.text)
            self.assertNotIn("secret marker", found.text)
            self.assertLessEqual(len(found.text), OBSIDIAN_CONTEXT_CHARS + 6)
            self.assertIsNone(search("zzzzqqqq", root))

    def test_a_note_can_be_written_and_linked_inside_the_vault(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            outside = Path(tempfile.mkdtemp())
            self.assertIsNone(write_note("../escape", "no", root=root))
            saved = write_note("Side camera", "The threshold is unset.", ("Gesture",), root=root)
            self.assertEqual(saved, root / "Side camera.md")
            self.assertIn("[[Gesture]]", saved.read_text())
            linked = link_notes("Side camera", "Gesture", root=root)
            self.assertEqual(linked, saved)
            self.assertIn("[[Side camera]]", (root / "Gesture.md").read_text())
            self.assertEqual((saved.read_text().lower().count("[[gesture]]")), 1)
            self.assertFalse(any(outside.rglob("*.md")))
            asked = propose("link side camera to gesture in obsidian")
            self.assertEqual(asked.action.kind, "obsidian-link")
            self.assertIn("Shall I?", asked.speech)

    def test_small_talk_does_not_open_the_vault(self):
        self.assertEqual(context("how are you", root=Path("/no/such/vault")), "")


if __name__ == "__main__":
    unittest.main()
