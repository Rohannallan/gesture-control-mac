"""Lab-only assist. A pose or a spoken request hands Ruby's note to the sender."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from emergency.assist import (
    ARMS_HOLD_S, COLLAPSE_HOLD_S, LEAN_HOLD_S, SHAKE_HOLD_S,
    SandboxAssist, follow_up_message,
    load_contacts, practice_message, what_ruby_noticed,
)
from gesture_control.config import CHECKIN_SEND_S, RECOVER_S
from gesture_control.ruby import EMERGENCY_REPLY, Command, CommandInterpreter
from gesture_control.sender import Attempt, DeliveryReport, job_from_contacts
from v0_harness import OPEN, hand, run_v0, script


class _RecordingSender:
    """Finishes inside submit, so the lab can read the report on the same frame."""

    def __init__(self):
        self.jobs = []
        self.cancelled = []
        self._report = None

    def submit(self, job):
        self.jobs.append(job)
        if not str(job.message or "").strip():
            self._report = DeliveryReport(job.incident_id, (), len(job.recipients), refused="empty")
            return "refused"
        if not job.recipients:
            self._report = DeliveryReport(job.incident_id, (), 0)
            return "empty"
        attempts = tuple(
            Attempt(person.name, person.routes[0].channel, "sent", "") for person in job.recipients)
        self._report = DeliveryReport(job.incident_id, attempts, len(job.recipients))
        return "queued"

    def take_report(self, incident_id):
        report = self._report
        self._report = None
        if report is not None and report.incident_id == incident_id:
            return report
        return None

    def cancel(self, incident_id):
        self.cancelled.append(incident_id)


def _box(folder, contacts=None, sender=None, *, lab=True):
    path = Path(folder) / "contacts.json"
    path.write_text(json.dumps({"name": "Rohan", "contacts": contacts or []}), encoding="utf-8")
    recorder = sender or _RecordingSender()
    return SandboxAssist(recorder, Path(folder) / "log", path, lab=lab), recorder


def _step(box, now, **flags):
    values = {"armed": True, "present": True, "collapse": False, "shaking": False}
    values.update(flags)
    return box.step(now, **values)


def _wait(box, asked_at, **flags):
    """Step once a second from the question until the alert is due; every line said on the way."""
    lines = []
    for second in range(1, int(CHECKIN_SEND_S) + 1):
        lines += _step(box, asked_at + second, **flags)
    return lines


REASK = "Are you okay? Say I'm okay, or I need help."
ANNOUNCE = "I haven't heard from you. I'll message your emergency contacts in 10 seconds. Say I'm okay to stop me."


class Scene(unittest.TestCase):
    def test_a_collapse_asks_then_opens_the_map_if_the_pose_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            self.assertEqual(_step(box, 0, armed=False, collapse=True), [])
            self.assertEqual(_step(box, COLLAPSE_HOLD_S, armed=False, collapse=True), [])
            self.assertEqual(box.phase, "idle")
            self.assertEqual(_step(box, 0, collapse=True), [])
            asked = _step(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertEqual(asked, ["Are you okay? Do you need help?"])
            self.assertEqual(opened.jobs, [])
            shown = _wait(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertEqual(shown[:2], [REASK, ANNOUNCE])
            self.assertIn("112", shown[2])
            self.assertIn("Nothing was sent", shown[-1])
            self.assertEqual(opened.jobs[0].recipients, ())
            log = Path(folder, "log", "sandbox.jsonl").read_text(encoding="utf-8")
            self.assertIn('"sandbox": true', log)

    def test_the_cursor_is_held_only_while_a_noticed_event_has_no_answer(self):  # combined mode, REAL_WORLD.md
        with tempfile.TemporaryDirectory() as folder:
            box, _ = _box(folder)
            self.assertFalse(box.holds_cursor)
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertTrue(box.holds_cursor)  # asked, no answer: a slumped hand must not click
            _wait(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertTrue(box.holds_cursor)  # sent because nobody answered
            box.answer("okay", COLLAPSE_HOLD_S + 100)
            self.assertFalse(box.holds_cursor)
        for opening in (lambda box: box.report("chest", False, 0), lambda box: box.answer("help", 0),
                        lambda box: box.sign("help_signal", 0)):
            with tempfile.TemporaryDirectory() as folder:
                box, _ = _box(folder)
                opening(box)
                self.assertNotEqual(box.phase, "idle")
                self.assertFalse(box.holds_cursor)  # awake and speaking or signing: may need the Mac

    def test_ruby_s_conversation_is_told_where_an_incident_stands(self):
        with tempfile.TemporaryDirectory() as folder:
            box, _sender = _box(folder, [{"name": "Ada", "whatsapp": "+91 98 000", "email": ""}])
            self.assertIsNone(box.summary())
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertEqual(box.summary(), {"phase": "asking if they are okay",
                                             "noticed": "Their chin stayed down and their hands stayed still.",
                                             "person": "Rohan"})
            box.answer("help", COLLAPSE_HOLD_S + 1)
            self.assertEqual(box.summary(), {
                "phase": "alert sent; delivery not confirmed",
                "noticed": "They asked me for help. Their chin stayed down and their hands stayed still.",
                "person": "Rohan", "reached": ["Ada"]})
            box.answer("okay", COLLAPSE_HOLD_S + 2)
            self.assertIsNone(box.summary())

    def test_moving_is_not_an_answer(self):
        # Owner, 8 December 2026: someone in trouble may struggle in and out of the pose. Until
        # 8 December leaving the pose for 1 s cancelled the question; it no longer does.
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            said = []
            for tenth in range(1, int(CHECKIN_SEND_S * 10) + 2):  # in and out of the pose, never upright
                said += _step(box, COLLAPSE_HOLD_S + tenth / 10, collapse=tenth % 20 < 10)
            self.assertNotIn("You're back upright. I'll keep watching.", said)
            self.assertTrue(opened.jobs)

    def test_back_upright_for_a_while_ends_the_question(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            _step(box, COLLAPSE_HOLD_S + 0.5, recovered=True)
            self.assertEqual(box.phase, "checkin")  # not yet: a moment upright is not recovery
            _step(box, COLLAPSE_HOLD_S + 2, collapse=True)  # down again: the wait starts over
            _step(box, COLLAPSE_HOLD_S + 3, recovered=True)
            self.assertEqual(_step(box, COLLAPSE_HOLD_S + 3 + RECOVER_S - 1, recovered=True), [])
            ended = _step(box, COLLAPSE_HOLD_S + 3 + RECOVER_S, recovered=True)
            self.assertEqual(ended, ["You're back upright. I'll keep watching."])
            self.assertEqual(box.phase, "idle")
            self.assertEqual(opened.jobs, [])

    def test_losing_the_picture_does_not_advance_the_scene(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertEqual(_step(box, COLLAPSE_HOLD_S + 1, present=False, collapse=False),
                             ["I can't see you."])
            self.assertEqual(_step(box, COLLAPSE_HOLD_S + 15, present=False), [])
            self.assertEqual(box.phase, "checkin")
            self.assertEqual(opened.jobs, [])
            sent = _wait(box, COLLAPSE_HOLD_S, present=False)
            self.assertIn("Nothing was sent", sent[-1])
            self.assertEqual(box.phase, "opened")
            self.assertIn("left the camera", opened.jobs[0].message)
            self.assertIn("chin stayed down", opened.jobs[0].message)

    def test_every_check_in_waits_45_seconds_and_out_of_view_does_not_hurry_it(self):  # §31 rule 8
        for drill, hold in (("collapse", COLLAPSE_HOLD_S), ("shaking", SHAKE_HOLD_S), ("arms", ARMS_HOLD_S),
                            ("lean", LEAN_HOLD_S)):
            with self.subTest(drill=drill), tempfile.TemporaryDirectory() as folder:
                box, opened = _box(folder)
                _step(box, 0, **{drill: True})
                _step(box, hold, **{drill: True})
                self.assertEqual(box.phase, "checkin")
                for second in range(1, int(CHECKIN_SEND_S)):
                    _step(box, hold + second, present=second < 10, **{drill: True})
                self.assertEqual(opened.jobs, [])
                _step(box, hold + CHECKIN_SEND_S, present=False)
                self.assertEqual(len(opened.jobs), 1)

    def test_shaking_both_hands_asks_and_one_hand_does_not(self):
        with tempfile.TemporaryDirectory() as folder:
            box, _opened = _box(folder)
            self.assertEqual(_step(box, 0, shaking=True), [])
            asked = _step(box, SHAKE_HOLD_S, shaking=True)
            self.assertIn("shaking", asked[0])
            quiet, _opened = _box(folder)
            self.assertEqual(_step(quiet, 0, shaking=False), [])
            self.assertEqual(_step(quiet, SHAKE_HOLD_S + 1, shaking=False), [])
            self.assertEqual(quiet.phase, "idle")

    def test_both_arms_up_is_its_own_check(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            self.assertEqual(_step(box, 0, arms=True), [])
            asked = _step(box, ARMS_HOLD_S, arms=True)
            self.assertEqual(asked, ["Both arms are up. Are you okay? Do you need help?"])
            self.assertEqual(opened.jobs, [])
            self.assertIn("Both of their arms stayed up.", what_ruby_noticed("arms", "stayed"))

    def test_tilted_shoulders_are_their_own_check(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            self.assertEqual(_step(box, 0, lean=True), [])
            asked = _step(box, LEAN_HOLD_S, lean=True)
            self.assertEqual(asked, ["Your shoulders are tilted. Are you okay? Do you need help?"])
            self.assertEqual(opened.jobs, [])
            self.assertIn("Their shoulders stayed tilted.", what_ruby_noticed("lean", "stayed"))

    def test_saying_you_need_help_opens_the_map_and_send_opens_the_message(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, [{"name": "Ada", "whatsapp": "+91 98 000", "email": ""}])
            told = box.answer("help", 1)
            self.assertIn("112", told[0])
            self.assertIn("I've sent the alert", told[-1])
            note = practice_message(
                "Rohan", "They asked me for help.",
                hospital={"name": "City Hospital", "phone": "+91 40 0000 0000", "meters": 400},
            )
            self.assertIn("Hi, I am Ruby. Rohan's assistant.", note)
            self.assertIn("What happened: They asked me for help.", note)
            self.assertIn("Nearest emergency department: City Hospital, +91 40 0000 0000, 400 m.", note)
            located = practice_message(
                "Rohan", "They asked me for help.",
                position="17.56320, 78.47572",
                pin="https://www.google.com/maps?q=17.56320,78.47572&z=17",
                hospital_map="https://www.google.com/maps/search/hospital/@17.56320,78.47572,15z",
            )
            self.assertIn("Rohan's location: 17.56320, 78.47572", located)
            self.assertIn("https://www.google.com/maps?q=17.56320,78.47572&z=17", located)
            self.assertIn("search/hospital/@17.56320,78.47572,15z", located)
            self.assertNotIn("approx", located)
            self.assertNotIn("near+me", note)
            self.assertEqual(len(opened.jobs), 1)
            job = opened.jobs[0]
            noticed = what_ruby_noticed("manual", "asked")
            self.assertEqual(job.message, practice_message(
                "Rohan", noticed, contacts=[{"name": "Ada", "whatsapp": "9198000"}], lab=True))
            self.assertIn("They asked me for help.", job.message)
            self.assertIn("call Ada, +9198000 or 112.", job.message)
            self.assertEqual(job.recipients[0].name, "Ada")
            self.assertEqual(job.recipients[0].routes[0].channel, "whatsapp")
            self.assertEqual(job.recipients[0].routes[0].address, "9198000")

    def test_okay_ends_the_scene_without_opening_anything(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            self.assertEqual(box.answer("okay", 7), ["All right. I'm here."])
            self.assertEqual(box.phase, "idle")
            self.assertEqual(opened.jobs, [])

    def test_saying_you_are_okay_after_the_alert_tells_the_contacts(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, [{"name": "Ada", "whatsapp": "919800011111", "email": ""}])
            box.answer("help", 1)
            told = box.answer("okay", 2)
            # In the lab nothing reaches anyone, so Ruby says what she would have done (M0).
            self.assertEqual(told, ["Lab: I'd have told your contacts that you are okay. Nothing was sent."])
            self.assertEqual(len(opened.jobs), 2)
            self.assertEqual(opened.jobs[1].message, follow_up_message("Rohan", lab=True))
            self.assertNotIn("emergency situation", opened.jobs[1].message)
            self.assertEqual(opened.jobs[1].recipients[0].name, "Ada")
            self.assertEqual(box.phase, "idle")
            self.assertEqual(box.answer("okay", 3), ["I'm glad. I'm watching."])
            self.assertEqual(len(opened.jobs), 2)

    def test_okay_after_nothing_was_sent_does_not_message_again(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder)
            box.answer("help", 1)
            self.assertEqual(box.phase, "opened")
            self.assertEqual(box.answer("okay", 2), ["All right. I'm here."])
            self.assertEqual(len(opened.jobs), 1)

    def test_the_draft_gives_the_reason_without_measurements(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, [{"name": "Ada", "whatsapp": "9198000"}])
            _step(box, 0, collapse=True)
            _step(box, COLLAPSE_HOLD_S, collapse=True)
            _wait(box, COLLAPSE_HOLD_S, collapse=True)
            message = opened.jobs[0].message
            self.assertIn("Hi, I am Ruby. Rohan's assistant.", message)
            self.assertIn(
                "What happened: Their chin stayed down and their hands stayed still. "
                "They stayed like that and did not answer.",
                message,
            )
            self.assertNotIn("degree", message)
            self.assertNotIn("speed", message)
            self.assertIn("Rohan's location: not available.", message)
            self.assertNotIn("approx", message)
            self.assertIn("Nearest emergency department: not available.", message)
            self.assertIn("Ruby will message again if Rohan responds.", message)

    def test_asking_for_help_during_a_check_keeps_the_pose_that_started_it(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, [{"name": "Ada", "whatsapp": "9198000"}])
            _step(box, 0, shaking=True)
            _step(box, SHAKE_HOLD_S, shaking=True)
            box.answer("help", SHAKE_HOLD_S + 1)
            message = opened.jobs[0].message
            self.assertIn("They asked me for help.", message)
            self.assertIn("Both of their hands kept moving fast.", message)
            self.assertNotIn("degree", message)
            self.assertNotIn("speed", message)


class Production(unittest.TestCase):
    """The medical layer acts only on rules that passed the lab. In M0 none has (PLAN.md)."""

    def test_a_held_pose_is_never_a_check_in_in_production(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, lab=False)
            for name in ("collapse", "shaking", "arms", "lean"):
                for second in range(0, 60, 2):
                    self.assertEqual(_step(box, second, **{name: True}), [])
            self.assertEqual(_step(box, 61, present=False), [])
            self.assertEqual(box.phase, "idle")
            self.assertEqual(opened.jobs, [])

    def test_asking_for_help_sends_a_production_note_that_claims_nothing_unseen(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, [{"name": "Ada", "whatsapp": "9198000"}], lab=False)
            told = box.answer("help", 1)
            self.assertIn("I've sent the alert", told[-1])
            job = opened.jobs[0]
            self.assertEqual(job.incident_id, "medical-manual-1")
            self.assertNotIn("LAB TEST", job.message)
            self.assertIn("Rohan may need help.", job.message)
            self.assertIn("What happened: They asked me for help.", job.message)
            self.assertNotIn("not able to respond", job.message)
            log = Path(folder, "log", "medical.jsonl").read_text(encoding="utf-8")
            self.assertIn('"sandbox": false', log)

    def test_the_follow_up_passes_on_his_word_without_judging_it(self):
        note = follow_up_message("Rohan")
        self.assertIn("has responded and says they are okay.", note)
        self.assertNotIn("112", note)
        self.assertNotIn("no need", note)
        self.assertTrue(practice_message("Rohan", lab=True).startswith("LAB TEST. This is not a real alert."))
        self.assertNotIn("LAB TEST", practice_message("Rohan"))

    def test_send_the_alert_needs_a_request_first_in_production(self):
        with tempfile.TemporaryDirectory() as folder:
            box, opened = _box(folder, lab=False)
            self.assertEqual(box.answer("confirm", 1), ["Tell me that you need help first."])
            self.assertEqual(opened.jobs, [])


class Recipients(unittest.TestCase):
    def test_a_named_group_is_on_the_same_send_as_the_people(self):
        note = practice_message("Rohan")
        job = job_from_contacts(
            "lab-1", note,
            [{"name": "Amma", "whatsapp": "919800011111", "email": ""}],
            [{"name": "House circle", "search": "house"}],
        )
        self.assertEqual(job.message, note)
        self.assertEqual(
            [(person.name, person.routes[0].channel, person.routes[0].address, person.routes[0].search)
             for person in job.recipients],
            [("Amma", "whatsapp", "919800011111", ""), ("House circle", "whatsapp_group", "House circle", "house")],
        )

    def test_a_contacts_file_keeps_people_and_a_group(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "contacts.json"
            path.write_text(json.dumps({
                "name": "Alex",
                "contacts": [{"name": "Sam", "whatsapp": "919800011111", "email": ""}],
                "groups": [{"name": "House circle", "search": "house"}],
            }), encoding="utf-8")
            name, people, groups, _others = load_contacts(path)
        self.assertEqual(name, "Alex")
        self.assertEqual([person["name"] for person in people], ["Sam"])
        self.assertEqual([group["name"] for group in groups], ["House circle"])

    def test_a_contact_can_carry_a_text_number(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "contacts.json"
            path.write_text(json.dumps({
                "name": "Rohan",
                "contacts": [{"name": "Nana", "whatsapp": "", "email": "", "sms": "+91 98000 11111"}],
            }), encoding="utf-8")
            _name, people, _groups, _others = load_contacts(path)
            self.assertEqual(people[0]["sms"], "919800011111")


class Sending(unittest.TestCase):
    def test_a_slow_sender_is_reported_on_a_later_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            class Slow:
                def __init__(self):
                    self.job = None
                    self._ready = None

                def submit(self, job):
                    self.job = job
                    return "queued"

                def take_report(self, incident_id):
                    report = self._ready
                    self._ready = None
                    if report is not None and report.incident_id == incident_id:
                        return report
                    return None

                def cancel(self, incident_id):
                    return None

            slow = Slow()
            box, _sender = _box(folder, [{"name": "Ada", "whatsapp": "9198000", "email": ""}], slow)
            told = box.answer("help", 1)
            self.assertEqual(told[-1], "I'm sending the alert.")
            self.assertEqual(box.phase, "sending")
            self.assertEqual(_step(box, 2), [])
            slow._ready = DeliveryReport(
                slow.job.incident_id, (Attempt("Ada", "whatsapp", "sent", ""),), 1)
            done = _step(box, 3)
            self.assertEqual(done, ["I've sent the alert to Ada on WhatsApp."])
            self.assertEqual(box.phase, "opened")

    def test_okay_while_sending_stops_the_contacts_still_waiting(self):
        with tempfile.TemporaryDirectory() as folder:
            class Waiting:
                def submit(self, job):
                    return "queued"

                def take_report(self, incident_id):
                    return None

                def cancel(self, incident_id):
                    self.cancelled = incident_id

            waiting = Waiting()
            box, _sender = _box(folder, [{"name": "Ada", "whatsapp": "9198000"}], waiting)
            box.answer("help", 1)
            self.assertEqual(
                box.answer("okay", 2),
                ["All right. I'll stop the contacts that have not been reached."],
            )
            self.assertEqual(waiting.cancelled, "lab-manual-1")
            self.assertEqual(box.phase, "sending")


class Commands(unittest.TestCase):
    def test_the_lab_answers_are_exact_phrases(self):
        parser = CommandInterpreter()
        self.assertIs(parser.accept({"text": "Ruby, I am okay"}, 1), Command.OKAY)
        self.assertIs(parser.accept({"text": "Ruby, I'm okay"}, 1), Command.OKAY)
        self.assertIs(parser.accept({"text": "Ruby, I need help"}, 1), Command.HELP)
        self.assertIs(parser.accept({"text": "Ruby, send the alert"}, 1), Command.CONFIRM)

    def test_help_outside_the_lab_does_not_open_a_map(self):
        frames = script((8, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.HELP.name}\n")

            run_v0(frames, argv=["--unified", "--ruby-session", bridge], keys={2: send})
            # Help outside the lab used to get "That is for the medical layer". It now gets
            # the emergency line, because a person asking for help should never hear a refusal.
            self.assertIn(EMERGENCY_REPLY, Path(bridge, "replies").read_text(encoding="utf-8"))

    def test_okay_in_the_lab_is_answered(self):
        frames = script((8, hand(**OPEN)))
        with tempfile.TemporaryDirectory() as bridge:
            commands = Path(bridge) / "commands"
            commands.touch()

            def send():
                with commands.open("a", encoding="ascii") as stream:
                    stream.write(f"{Command.OKAY.name}\n")

            run_v0(frames, argv=["--vertical", "medical", "--ruby-session", bridge], keys={2: send})
            self.assertIn("I'm glad. I'm watching.", Path(bridge, "replies").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
