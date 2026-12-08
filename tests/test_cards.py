"""Medical M3a: a reported acute symptom gets guidance at once, then an offer to alert contacts."""

import json
import tempfile
import unittest
from pathlib import Path

from gesture_control.assist import SandboxAssist
from gesture_control.cards import CARDS, REVIEW, urgent_report
from gesture_control.config import URGENT_SEND_S, URGENT_SPEECH_MAX_S
from gesture_control.places import NearbyPlaces
from gesture_control.recording import Heard, load
from gesture_control.ruby import Command, CommandInterpreter, CommandRequest, RubyListener, _request
from gesture_control.sender import SimulatedSender
from v0_harness import OPEN, hand, run_v0, script


def _report(text):
    return urgent_report(_request(text)[1])


class Matching(unittest.TestCase):
    def test_reports_about_oneself_and_about_someone_else(self):
        for text, card, other in (
                ("Ruby, my chest hurts", "chest", False),
                ("Ruby, I can't breathe", "breathing", False),
                ("Ruby, I have sudden weakness in my arm", "stroke", False),
                ("Ruby, my face feels numb", "stroke", False),
                ("Ruby, it's the worst headache of my life", "stroke", False),
                ("Ruby, I'm choking", "choking", False),
                ("Ruby, I fell", "fall", False),
                ("Ruby, my father just collapsed", "unresponsive", True),
                ("Ruby, my father is not responding", "unresponsive", True),
                ("Ruby, she passed out", "unresponsive", True),
                ("Ruby, he's having a seizure", "seizure", True),
                ("Ruby, my mom fell", "fall", True),
                ("Ruby, my chest hurts, what if it gets worse", "chest", False)):
            with self.subTest(text=text):
                report = _report(text)
                self.assertEqual((report.card, report.about_other), (card, other))

    def test_the_ways_people_really_say_it(self):  # docs/medical/REAL_WORLD.md
        for text, card, other in (
                ("I cant breathe", "breathing", False),  # speech-to-text drops the apostrophe
                ("can't breathe", "breathing", False),
                ("im having an asthma attack", "breathing", False),
                ("my throat is closing", "breathing", False),
                ("I can't catch my breath", "breathing", False),
                ("I can't get up", "fall", False),
                ("dad is unconscious", "unresponsive", True),
                ("Amma fell", "fall", True)):
            with self.subTest(text=text):
                report = _report(text)
                self.assertEqual((report.card, report.about_other), (card, other))

    def test_denials_what_ifs_and_things_that_are_not_people_are_not_reports(self):  # §23
        for text in ("Ruby, my chest doesn't hurt", "Ruby, I'm not responding to that question",
                     "Ruby, the app is not responding", "Ruby, what if my chest hurts",
                     "Ruby, I don't think he collapsed", "Ruby, no he isn't choking", "Ruby, I'm fine",
                     "Ruby, this is a simulation, my chest hurts"):
            with self.subTest(text=text):
                self.assertIsNone(_report(text))


class Cards(unittest.TestCase):
    def test_every_card_starts_with_112_names_a_source_and_promises_nothing(self):
        for card in CARDS.values():
            with self.subTest(card=card.key):
                self.assertTrue(card.spoken.startswith("Call 112 now"))
                self.assertTrue(card.steps[0].startswith("Call 112 now"))
                self.assertTrue(card.source and card.revised)
                text = " ".join((card.spoken, *card.steps, card.said_self, card.said_other)).lower()
                for claim in ("help is coming", "on the way", "is on its way", "heart attack", "unconscious"):
                    self.assertNotIn(claim, text)  # §26: no promise, no diagnosis
        self.assertEqual(REVIEW, "Awaiting medical review.")


class Ruby(unittest.TestCase):
    def test_the_card_is_spoken_at_once_and_the_session_gets_the_report(self):
        listener = RubyListener()
        with listener._condition:
            request = listener._command_from_transcript({"text": "Ruby, my chest hurts"}, 5, None,
                                                        CommandInterpreter(session=True))
        self.assertEqual((request.command, request.argument), (Command.URGENT, "chest:self"))
        self.assertEqual(listener._replies[-1].text, CARDS["chest"].spoken)
        self.assertEqual(listener._replies[-1].label, "URGENT")
        self.assertEqual(CommandRequest.decode(request.encode()), request)

    def test_without_her_name_outside_a_session_nothing_is_heard(self):
        listener = RubyListener()
        with listener._condition:
            self.assertIsNone(listener._command_from_transcript({"text": "my chest hurts"}, 5, None,
                                                                CommandInterpreter(session=False)))


def _scene(folder, lab=False):
    contacts = Path(folder) / "contacts.json"
    contacts.write_text(json.dumps({"name": "Rohan", "contacts": [{"name": "Nana", "whatsapp": "91980001"}]}),
                        encoding="utf-8")
    sender = SimulatedSender()
    return SandboxAssist(sender, Path(folder) / "log", contacts, lab=lab), sender


class Scene(unittest.TestCase):
    def test_a_report_offers_the_alert_and_send_sends_what_was_said(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            self.assertEqual(box.report("chest", False, 1), ["I'll message your emergency contacts in 10 seconds. Say I'm okay to stop me."])
            self.assertEqual(box.phase, "urgent")
            self.assertEqual(sender.jobs, [])  # not at once: room to cancel a misheard report
            self.assertEqual(box.summary()["noticed"], "They said they have chest pain or pressure.")
            box.answer("confirm", 2)
            message = sender.jobs[0].message
            self.assertIn("Rohan may need help.", message)
            self.assertIn("They told me to send this. They said they have chest pain or pressure.", message)
            self.assertEqual(box.card.key, "chest")  # the card stays on screen while the alert goes out

    def test_a_camera_reading_never_cancels_a_report_but_okay_ends_it_without_judging(self):  # §31 rule 6
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            box.quiet(box.report("stroke", False, 1)[0], 6)
            for second in range(2, 16):
                box.step(second, armed=True, present=True, collapse=False, shaking=False)
            self.assertEqual(box.phase, "urgent")
            self.assertEqual(box.answer("okay", 15.5), ["All right. If it comes back or gets worse, call 112."])
            self.assertIsNone(box.card)
            self.assertEqual(sender.jobs, [])

    def test_a_report_sends_on_its_own_unless_they_say_okay(self):  # owner, 9 December 2026
        """Someone who just said they can't breathe is not asked to speak a command."""
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            offer = box.report("breathing", False, 0)[0]
            box.quiet("Call 112 now from your phone. Sit upright and loosen anything tight.", 4)  # the card
            box.quiet(offer, 8)  # the wait counts from the end of her offer: "I'm okay" over her is not heard
            said = {}
            for second in range(1, 20):
                said[second] = box.step(second, armed=True, present=True, collapse=False, shaking=False)
            self.assertEqual([second for second, lines in said.items() if lines], [18])
            self.assertEqual(len(sender.jobs), 1)
            self.assertIn("They said they cannot breathe properly. They did not tell me they were okay.",
                          sender.jobs[0].message)

    def test_if_ruby_never_says_she_has_finished_the_report_still_sends(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            box.report("chest", False, 0)
            sent = [second for second in range(1, 40)
                    if box.step(second, armed=True, present=True, collapse=False, shaking=False)]
            self.assertEqual(sent, [int(URGENT_SPEECH_MAX_S + URGENT_SEND_S)])
            self.assertEqual(len(sender.jobs), 1)

    def test_a_raised_palm_or_the_help_sign_sends_a_report_at_once(self):  # signs: lab only until M4
        for sign in ("palm_warn", "help_signal"):
            with self.subTest(sign=sign), tempfile.TemporaryDirectory() as folder:
                box, sender = _scene(folder, lab=True)
                box.report("breathing", False, 0)
                box.sign(sign, 3)
                self.assertEqual(len(sender.jobs), 1)
                self.assertIn("They made a silent help sign.", sender.jobs[0].message)

    def test_okay_during_the_warning_stops_the_alert(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            box.quiet(box.report("breathing", False, 0)[0], 6)
            for second in range(1, 15):
                box.step(second, armed=True, present=True, collapse=False, shaking=False)
            box.answer("okay", 15)
            for second in range(16, 60):
                box.step(second, armed=True, present=True, collapse=False, shaking=False)
            self.assertEqual(sender.jobs, [])

    def test_a_report_about_someone_else_is_not_about_the_speaker(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            box.report("unresponsive", True, 1)
            box.answer("help", 2)
            message = sender.jobs[0].message
            self.assertIn("Someone near Rohan's computer may need help.", message)
            self.assertIn("Someone told me another person collapsed or is not responding.", message)
            self.assertNotIn("Rohan may need help.", message)

    def test_a_report_after_the_alert_went_out_does_not_send_again(self):
        with tempfile.TemporaryDirectory() as folder:
            box, sender = _scene(folder)
            box.answer("help", 1)
            box.step(2, armed=True, present=True, collapse=False, shaking=False)
            self.assertEqual(box.report("breathing", False, 3),
                             ["Your contacts already have the alert. Keep calling 112."])
            self.assertEqual(len(sender.jobs), 1)


class Places(unittest.TestCase):
    def test_the_alert_never_waits_for_the_map(self):  # §24
        places = NearbyPlaces(locate=lambda: None, fetch=lambda *_: [])
        self.assertEqual(places.facts_now(), {"position": "", "pin": "", "hospital": None, "hospital_map": ""})


class Session(unittest.TestCase):
    def test_a_report_in_the_medical_layer_opens_an_incident_and_shows_the_card(self):
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(CommandRequest(Command.URGENT, 1, argument="seizure:other").encode() + "\n")

            run = run_v0(script((30, hand(**OPEN))), argv=["--vertical", "medical", "--ruby-session", bridge],
                          keys={2: send})
            replies = Path(bridge, "replies").read_text(encoding="utf-8")
        self.assertIn("I'll message your emergency contacts in 10 seconds. Say I'm okay to stop me.", replies)
        overlay = "\n".join(run.overlays[-1][0])
        self.assertIn("URGENT: Seizure reported", overlay)
        self.assertIn("Do not hold them down.", overlay)
        self.assertIn(REVIEW, overlay)
        self.assertEqual(run.senders[0].jobs, [])

    def test_a_recorded_session_keeps_the_report_and_the_answer_as_words(self):  # medical M4
        with tempfile.TemporaryDirectory() as bridge, tempfile.TemporaryDirectory() as saved:
            commands = Path(bridge) / "commands"
            commands.touch()

            def say(command, argument=None):
                def send():
                    with commands.open("a", encoding="ascii") as stream:
                        stream.write(CommandRequest(command, 1, argument=argument).encode() + "\n")
                return send

            run_v0(script((30, hand(**OPEN))), recordings_dir=Path(saved),
                   argv=["--vertical", "lab", "--record", "take", "--label", "RW08", "--ruby-session", bridge],
                   keys={2: say(Command.URGENT, "chest:self"), 10: say(Command.OKAY)})
            heard = [event for event in load(Path(saved) / "take").events if isinstance(event, Heard)]
        self.assertEqual([(event.kind, event.argument) for event in heard], [("report", "chest:self"), ("okay", None)])


if __name__ == "__main__":
    unittest.main()
