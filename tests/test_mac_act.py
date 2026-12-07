"""Level 2: she says the action, a yes carries it out, and a file can be put back."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import ruby
from gesture_control.config import MAC_ACT_CONFIRM_S
from gesture_control.mac_act import Action, Proposal, Result, propose


def _apps(name):
    if name == "safari":
        return [Path("/Applications/Safari.app")]
    return []


def _search(words, home, timeout):
    folder = Path(home) / "Documents"
    return [path for path in folder.glob("*") if all(word in path.name.casefold() for word in words)]


class Proposals(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        (self.home / "Documents").mkdir()
        (self.home / "Downloads").mkdir()
        (self.home / "Documents" / "insurance.pdf").write_text("policy")
        (self.home / "Documents" / "passwords.txt").write_text("secret")

    def propose(self, text):
        return propose(text, home=self.home, apps=_apps, search=_search)

    def test_an_app_is_asked_and_not_opened(self):
        asked = self.propose("open safari")
        self.assertEqual(asked.speech, "I'll open Safari. Shall I?")
        self.assertEqual(asked.action.kind, "open")
        self.assertEqual(asked.action.data[0], "/Applications/Safari.app")

    def test_a_named_site_without_an_app_is_an_address(self):
        asked = self.propose("open instagram")
        self.assertEqual(asked.action.data[0], "https://www.instagram.com/")

    def test_only_an_http_address_is_opened(self):
        self.assertIsNone(self.propose("open file:///etc/passwd").action)
        self.assertIn("http", self.propose("open file:///etc/passwd").speech)
        asked = self.propose("open example.com/docs")
        self.assertEqual(asked.action.data[0], "https://example.com/docs")
        heard = self.propose("open instagram com")
        self.assertEqual(heard.action.data[0], "https://instagram.com")

    def test_one_file_is_named_before_she_opens_it(self):
        asked = self.propose("open the insurance pdf")
        self.assertIn("insurance.pdf", asked.speech)
        self.assertEqual(asked.action.data[0], str(self.home / "Documents" / "insurance.pdf"))

    def test_a_secret_file_is_not_an_action(self):
        asked = self.propose("open the passwords txt")
        self.assertIsNone(asked.action)
        self.assertIn("couldn't find", asked.speech)

    def test_a_note_and_a_reminder_wait_for_a_yes(self):
        self.assertIn("buy milk", self.propose("make a note buy milk").speech)
        self.assertEqual(self.propose("remind me to call mom").action.kind, "reminder")

    def test_an_event_needs_morning_or_afternoon(self):
        vague = self.propose("add an event dentist tomorrow at 3")
        self.assertIsNone(vague.action)
        self.assertIn("afternoon", vague.speech)
        sure = self.propose("add an event dentist tomorrow at 3 pm")
        self.assertEqual(sure.action.data[1:], (15, 0, True))

    def test_a_move_names_both_places(self):
        asked = self.propose("move the insurance pdf to downloads")
        self.assertIn("Downloads", asked.speech)
        self.assertEqual(asked.action.kind, "move")

    def test_delete_means_the_trash(self):
        asked = self.propose("delete the insurance pdf")
        self.assertEqual(asked.action.kind, "trash")
        self.assertIn("Trash", asked.speech)
        self.assertIn("put it back", asked.speech)

    def test_buying_and_sudo_are_never_hers(self):
        for sentence in ("buy the tickets", "pay for lunch", "run sudo ls"):
            asked = self.propose(sentence)
            self.assertIsNone(asked.action, sentence)
            self.assertIn("don't", asked.speech)

    def test_a_send_is_shown_and_waits_for_yes(self):
        asked = self.propose("send an email to a@b.co saying hello there")
        self.assertTrue(asked.action.serious)
        self.assertEqual(asked.action.kind, "send-mail")
        self.assertIn("a@b.co", asked.action.shown())
        self.assertIn("hello there", asked.action.shown())
        self.assertIn("Say yes", asked.speech)
        missing = self.propose("send an email to mom")
        self.assertIsNone(missing.action)

    def test_emptying_the_trash_is_permanent(self):
        trash = self.home / ".Trash"
        trash.mkdir()
        (trash / "gone.txt").write_text("x")
        asked = self.propose("empty the trash")
        self.assertEqual(asked.action.kind, "empty")
        self.assertIn("can't put it back", asked.speech)
        result = asked.action.perform(home=self.home)
        self.assertFalse((trash / "gone.txt").exists())
        self.assertIn("cannot be put back", result.speech)

    def test_a_command_is_the_words_he_said(self):
        asked = self.propose("run echo hello")
        self.assertEqual(asked.action.data, ("echo hello",))
        self.assertIn("echo hello", asked.action.shown())
        self.assertIsNone(self.propose("run rm secrets.txt").action)
        ran = []

        def run(args, timeout):
            ran.append(args)
            return type("Done", (), {"returncode": 0, "stdout": "hello\n"})()

        result = asked.action.perform(run=run, home=self.home)
        self.assertEqual(ran, [["/bin/zsh", "-c", "echo hello"]])
        self.assertIn("finished", result.speech)
        self.assertIn("hello", result.report)

    def test_the_lab_is_not_an_action_of_hers(self):
        self.assertIsNone(self.propose("open the lab"))

    def test_a_file_moves_and_comes_back(self):
        source = self.home / "Documents" / "insurance.pdf"
        dest = self.home / "Downloads"
        result = Action("move", (str(source), str(dest))).perform(home=self.home)
        self.assertEqual(result.speech, "I moved insurance.pdf to Downloads.")
        self.assertFalse(source.exists())
        moved = Path(result.undo[0])
        self.assertTrue(moved.exists())
        back = Action("undo", result.undo).perform(home=self.home)
        self.assertTrue((self.home / "Documents" / "insurance.pdf").exists())
        self.assertIn("back", back.speech)
        self.assertFalse(moved.exists())

    def test_the_trash_is_not_a_delete(self):
        source = self.home / "Documents" / "insurance.pdf"
        result = Action("trash", (str(source),)).perform(home=self.home)
        self.assertTrue(Path(result.undo[0]).exists())
        self.assertEqual(Path(result.undo[0]).parent, self.home / ".Trash")
        self.assertFalse(source.exists())


class YesCarriesItOut(unittest.TestCase):
    def _ask(self, listener, text, now):
        parser = ruby.CommandInterpreter(session=True)
        with listener._condition:
            return listener._command_from_transcript({"text": text}, now, None, parser)

    def test_yes_opens_and_no_does_not(self):
        listener = ruby.RubyListener()
        action = Action("open", ("/Applications/Safari.app", "Safari"))
        with mock.patch("gesture_control.ruby.mac_propose",
                        return_value=Proposal("I'll open Safari. Shall I?", action)):
            self.assertIsNone(self._ask(listener, "Ruby, open Safari", 5))
        self.assertEqual(listener._replies[-1].text, "I'll open Safari. Shall I?")
        self.assertEqual(list(listener._commands), [])
        with mock.patch.object(Action, "perform", return_value=Result("Safari is open.", "opened", None)) as act:
            self.assertIsNone(self._ask(listener, "yes", 6))
            for _ in range(50):
                if any(reply.text == "Safari is open." for reply in listener._replies):
                    break
                time.sleep(0.01)
        act.assert_called_once()
        self.assertEqual(listener._replies[-1].text, "Safari is open.")

    def test_a_late_yes_does_nothing(self):
        listener = ruby.RubyListener()
        action = Action("open", ("/Applications/Safari.app", "Safari"))
        with mock.patch("gesture_control.ruby.mac_propose",
                        return_value=Proposal("I'll open Safari. Shall I?", action)):
            self._ask(listener, "Ruby, open Safari", 1)
        with mock.patch.object(Action, "perform", side_effect=AssertionError("ran")) as act:
            self._ask(listener, "yes", 1 + MAC_ACT_CONFIRM_S + 1)
        act.assert_not_called()
        self.assertIn("expired", listener._replies[-1].text)

    def test_cancel_drops_the_offer(self):
        listener = ruby.RubyListener()
        action = Action("open", ("/Applications/Safari.app", "Safari"))
        with mock.patch("gesture_control.ruby.mac_propose",
                        return_value=Proposal("I'll open Safari. Shall I?", action)):
            self._ask(listener, "Ruby, open Safari", 1)
        self._ask(listener, "no", 2)
        self.assertIsNone(listener._mac_offer)
        with mock.patch.object(Action, "perform", side_effect=AssertionError("ran")):
            self._ask(listener, "yes", 3)


if __name__ == "__main__":
    unittest.main()
