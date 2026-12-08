"""Level 2: she says the action, a yes carries it out, and a file can be put back."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import ruby
from gesture_control.config import MAC_ACT_CONFIRM_S
from gesture_control.mac_act import Action, Proposal, Result, confirms, pick, propose
from gesture_control.mac_people import Person
from gesture_control.introduce import SIGNATURE, signed


def _apps(name):
    if name == "safari":
        return [Path("/Applications/Safari.app")]
    return []


_PEOPLE = {
    "whatsapp": [Person("Amma", "919800000001"), Person("Priya Sharma", "919800000002"),
                 Person("Priya Rao", "919800000003")],
    "email": [Person("Priya Sharma", "priya@example.com")],
}


def _people(name, channel, home):
    wanted = name.casefold()
    found = [person for person in _PEOPLE.get(channel, []) if person.name.casefold() == wanted]
    return found or [person for person in _PEOPLE.get(channel, []) if wanted in person.name.casefold().split()]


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

    def propose(self, text, raw=None):
        return propose(text, raw=raw, home=self.home, apps=_apps, search=_search, people=_people)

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

    def test_a_send_is_shown_and_waits_for_his_words(self):
        asked = self.propose("send an email to a@b.co saying hello there")
        self.assertTrue(asked.action.serious)
        self.assertEqual(asked.action.kind, "send-mail")
        self.assertIn("a@b.co", asked.action.shown())
        self.assertIn("hello there", asked.action.shown())
        self.assertIn("Say Ruby, send the email", asked.speech)
        missing = self.propose("send an email to mom")
        self.assertIsNone(missing.action)

    def test_a_named_app_and_a_name_need_no_number(self):
        asked = self.propose("send a whatsapp to amma saying i m on my way",
                             raw="Ruby, send a WhatsApp to Amma saying I'm on my way.")
        self.assertEqual(asked.action.kind, "send-whatsapp")
        self.assertEqual(asked.action.data, ("Amma", "919800000001", signed("I'm on my way.")))
        self.assertIn("+919800000001", asked.action.shown())
        self.assertIn("Ruby, send the message", asked.speech)
        self.assertEqual(self.propose("whatsapp amma saying hi").action.kind, "send-whatsapp")
        self.assertEqual(self.propose("message amma on whatsapp saying hi").action.kind, "send-whatsapp")
        self.assertEqual(self.propose("send amma a whatsapp saying hi").action.kind, "send-whatsapp")

    def test_the_words_the_name_and_the_app_in_any_order(self):
        cases = (
            ("send i m on my way to amma on whatsapp", "Send I'm on my way to Amma on WhatsApp."),
            ("message amma i m on my way on whatsapp", "Message Amma I'm on my way on WhatsApp."),
            ("i m on my way send it to amma on whatsapp", "I'm on my way, send it to Amma on WhatsApp."),
            ("whatsapp amma i m on my way", "WhatsApp Amma, I'm on my way."),
            ("send amma a whatsapp saying i m on my way", "Send Amma a WhatsApp saying I'm on my way."),
            ("send to amma i m on my way via whatsapp", "Send to Amma I'm on my way via WhatsApp."),
        )
        for plain, raw in cases:
            asked = self.propose(plain, raw=raw)
            self.assertEqual(asked.action.kind, "send-whatsapp", plain)
            self.assertEqual(asked.action.data[:2], ("Amma", "919800000001"), plain)
            self.assertEqual(asked.action.data[2].removesuffix("\n\n" + SIGNATURE).rstrip("."), "I'm on my way", plain)

    def test_the_longest_name_found_wins(self):
        asked = self.propose("whatsapp priya sharma i ll be late", raw="WhatsApp Priya Sharma I'll be late")
        self.assertEqual(asked.action.data, ("Priya Sharma", "919800000002", signed("I'll be late")))

    def test_with_no_app_and_no_saying_she_still_asks_which_app(self):
        asked = self.propose("tell priya sharma i ll be late")
        self.assertEqual(asked.action.kind, "choose")
        self.assertEqual(asked.speech, "On WhatsApp or by email?")

    def test_please_inside_the_message_is_kept(self):
        asked = self.propose("whatsapp amma saying please call me", raw="WhatsApp Amma saying please call me.")
        self.assertEqual(asked.action.data[2], signed("please call me."))

    def test_ordinary_talk_is_not_a_send(self):
        for sentence in ("tell me a joke", "tell me about my day", "send me the weather"):
            self.assertIsNone(self.propose(sentence), sentence)

    def test_a_plain_send_to_someone_unknown_is_said(self):
        asked = self.propose("send the report to my manager")
        self.assertIsNone(asked.action)
        self.assertIn("can't find manager", asked.speech)

    def test_a_named_app_is_not_asked_again(self):
        asked = self.propose("email priya sharma about the trip saying see you friday")
        self.assertEqual(asked.action.kind, "send-mail")
        self.assertEqual(asked.action.data, ("Priya Sharma", "priya@example.com", "the trip", signed("see you friday")))

    def test_no_app_named_is_a_question_when_there_are_two_ways(self):
        asked = self.propose("send a message to priya sharma saying hello")
        self.assertEqual(asked.action.kind, "choose")
        self.assertEqual(asked.speech, "On WhatsApp or by email?")
        self.assertEqual(pick(asked.action, "whatsapp").action.kind, "send-whatsapp")
        self.assertEqual(pick(asked.action, "by email").action.kind, "send-mail")
        self.assertIsNone(pick(asked.action, "tomorrow"))

    def test_one_way_to_reach_him_is_shown_with_the_app(self):
        asked = self.propose("message amma saying hello")
        self.assertEqual(asked.action.kind, "send-whatsapp")
        self.assertIn("WhatsApp", asked.speech)

    def test_two_people_with_one_name_are_a_question(self):
        asked = self.propose("whatsapp priya saying hello")
        self.assertEqual(asked.action.kind, "choose")
        self.assertIn("Priya Sharma", asked.speech)
        self.assertIn("Priya Rao", asked.speech)
        self.assertEqual(pick(asked.action, "priya rao").action.data[1], "919800000003")
        self.assertEqual(pick(asked.action, "the second one").action.data[1], "919800000003")
        self.assertIsNone(pick(asked.action, "priya"))

    def test_nobody_by_that_name_is_said(self):
        asked = self.propose("whatsapp zed saying hello")
        self.assertIsNone(asked.action)
        self.assertIn("can't find zed", asked.speech)

    def test_a_message_about_a_payment_is_still_a_message(self):
        self.assertEqual(self.propose("whatsapp amma saying the payment went through").action.kind,
                         "send-whatsapp")

    def test_only_his_own_words_confirm_a_serious_action(self):
        action = self.propose("whatsapp amma saying hi").action
        self.assertTrue(confirms(action, "send the message"))
        self.assertTrue(confirms(action, "send this message"))
        self.assertTrue(confirms(action, "send that message"))
        for phrase in ("yes", "okay", "sure", "send it", "send the email", "send this"):
            self.assertFalse(confirms(action, phrase), phrase)

    def test_whatsapp_goes_through_the_alerts_step_without_waiting(self):
        sent = []

        def whatsapp(route, message, wait):
            sent.append((route.address, message, wait))
            return "sent", "ok"

        result = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True).perform(whatsapp=whatsapp)
        self.assertEqual(sent, [("9198", "hi", False)])
        self.assertIn("can't tell whether it was delivered", result.speech)
        busy = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True).perform(
            whatsapp=lambda route, message, wait: ("busy", ""))
        self.assertIn("busy", busy.speech)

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
        for command in ("run find . -name x -delete", "run ls rm", "run python3 -c print",
                        "run osascript tell", "run unlink notes.txt"):
            self.assertIsNone(self.propose(command).action, command)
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

    def test_the_trash_is_finders_and_can_come_back(self):
        source = self.home / "Documents" / "insurance.pdf"
        asked = []

        def finder(args, timeout):  # stands in for Finder: never the real Trash in a test
            asked.append(args)
            trash = self.home / ".Trash"
            trash.mkdir(exist_ok=True)
            Path(args[-1]).rename(trash / Path(args[-1]).name)
            return type("Done", (), {"returncode": 0, "stdout": f"{trash / Path(args[-1]).name}\n".encode()})()

        result = Action("trash", (str(source),)).perform(run=finder, home=self.home)
        self.assertEqual(asked[0][:2], ["/usr/bin/osascript", "-e"])
        self.assertIn('"Finder"', asked[0][2])
        self.assertEqual(Path(result.undo[0]).parent, self.home / ".Trash")
        self.assertFalse(source.exists())
        Action("undo", result.undo).perform(home=self.home)
        self.assertTrue(source.exists())

    def test_finder_refusing_moves_nothing(self):
        source = self.home / "Documents" / "insurance.pdf"
        result = Action("trash", (str(source),)).perform(
            run=lambda args, timeout: type("Done", (), {"returncode": 1, "stdout": b""})(), home=self.home)
        self.assertTrue(source.exists())
        self.assertIsNone(result.undo)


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

    def test_the_yes_starts_again_when_she_finishes_a_long_message(self):
        listener = ruby.RubyListener()
        action = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True)
        speech = "I'll introduce myself to Amma on WhatsApp.\n\n" + ("Hello. " * 40)
        self._offer(listener, action, speech)
        late = 1 + MAC_ACT_CONFIRM_S + 30
        listener._offer_clock(speech, late)
        done = Result("WhatsApp accepted it for Amma.", "sent", None)
        with mock.patch.object(Action, "perform", return_value=done) as act:
            self._ask(listener, "Ruby, send the message", late + 1)
            self._wait_for(listener, done.speech)
        act.assert_called_once()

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

    def _offer(self, listener, action, speech="I'll send this WhatsApp to Amma: hi."):
        with mock.patch("gesture_control.ruby.mac_propose", return_value=Proposal(speech, action)):
            self._ask(listener, "Ruby, whatsapp Amma saying hi", 1)

    def _wait_for(self, listener, text):
        for _ in range(50):
            if any(reply.text == text for reply in listener._replies):
                return
            time.sleep(0.01)

    def test_a_plain_yes_does_not_send(self):
        listener = ruby.RubyListener()
        action = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True)
        self._offer(listener, action)
        with mock.patch.object(Action, "perform", side_effect=AssertionError("sent")) as act:
            for phrase in ("yes", "okay", "sure"):
                self._ask(listener, phrase, 2)
                self.assertIn("Ruby, send the message", listener._replies[-1].text)
            self._ask(listener, "send the message", 3)  # from the room, without her name
        act.assert_not_called()
        self.assertIsNotNone(listener._mac_offer)

    def test_send_this_message_is_the_same_yes(self):
        listener = ruby.RubyListener()
        action = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True)
        self._offer(listener, action)
        done = Result("WhatsApp accepted it for Amma.", "sent", None)
        with mock.patch.object(Action, "perform", return_value=done) as act:
            self._ask(listener, "Ruby, send this message", 2)
            self._wait_for(listener, done.speech)
        act.assert_called_once()

    def test_his_words_to_her_send(self):
        listener = ruby.RubyListener()
        action = Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True)
        self._offer(listener, action)
        done = Result("WhatsApp accepted it for Amma.", "sent", None)
        with mock.patch.object(Action, "perform", return_value=done) as act:
            self._ask(listener, "Ruby, send the message", 2)
            self._wait_for(listener, done.speech)
        act.assert_called_once()

    def test_send_it_stays_the_alerts_words(self):
        listener = ruby.RubyListener()
        self._offer(listener, Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True))
        with mock.patch.object(Action, "perform", side_effect=AssertionError("sent")) as act:
            self._ask(listener, "Ruby, send it", 2)
        act.assert_not_called()

    def test_her_question_takes_a_one_word_answer(self):
        listener = ruby.RubyListener()
        whatsapp = Proposal("I'll send this WhatsApp to Amma: hi.",
                            Action("send-whatsapp", ("Amma", "9198", "hi"), serious=True))
        email = Proposal("I'll send this email to Amma: hi.",
                         Action("send-mail", ("Amma", "a@b.co", "hi", "hi"), serious=True))
        question = "On WhatsApp or by email?"
        choose = Action("choose", (question, ((("whatsapp",), whatsapp), (("email",), email))))
        self._offer(listener, choose, question)
        self._ask(listener, "whatsapp", 2)
        self.assertEqual(listener._replies[-1].text, whatsapp.speech)
        self.assertEqual(listener._mac_offer[0].kind, "send-whatsapp")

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
