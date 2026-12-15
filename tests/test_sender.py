"""The sender delivers Ruby's note. It does not decide that a note should go out."""

import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from unittest.mock import patch

from gesture_control.sender import (
    DISARMED_ROUTES, Recipient, Route, SendJob, SenderAgent, SimulatedSender, _GROUP_SCRIPT, _PERSON_SCRIPT,
    job_from_contacts, send_email, send_sms, send_whatsapp,
)


def _people():
    return [{
        "name": "Amma",
        "whatsapp": "+91 98000 11111",
        "email": "amma@example.com",
        "sms": "+91 98000 22222",
    }]


def _groups():
    return [{"name": "House circle", "search": "house"}]


class Jobs(unittest.TestCase):
    def test_a_person_is_tried_whatsapp_then_email_then_text_and_a_group_is_separate(self):
        job = job_from_contacts("medical-1", "hello", _people(), _groups())
        self.assertEqual(
            [(person.name, [(route.channel, route.address, route.search) for route in person.routes])
             for person in job.recipients],
            [
                ("Amma", [
                    ("whatsapp", "919800011111", ""),
                    ("email", "amma@example.com", ""),
                    ("sms", "919800022222", ""),
                ]),
                ("House circle", [("whatsapp_group", "House circle", "house")]),
            ],
        )
        channels = [route.channel for person in job.recipients for route in person.routes]
        self.assertTrue(DISARMED_ROUTES.isdisjoint(channels))
        agent = SenderAgent(skills={
            name: lambda route, message: ("sent", "")
            for name in ("whatsapp", "whatsapp_group", "email", "sms")
        }, inline=True)
        self.addCleanup(agent.close)
        plan = agent.understand(job)
        self.assertEqual(
            [(action.recipient, action.skill, action.perform) for action in plan],
            [
                ("Amma", "whatsapp", True), ("Amma", "email", True), ("Amma", "sms", True),
                ("House circle", "whatsapp_group", True),
            ],
        )

    def test_the_words_are_delivered_unchanged_and_a_failed_route_falls_through(self):
        seen = []

        def whatsapp(route, message):
            seen.append((route.channel, message))
            return "failed", "no"

        def email(route, message):
            seen.append((route.channel, message))
            return "sent", ""

        def sms(route, message):
            seen.append((route.channel, message))
            return "sent", ""

        note = "Hi, I am Ruby, his PA. Exact wording."
        job = job_from_contacts("medical-2", note, _people(), [])
        sender = SenderAgent(skills={"whatsapp": whatsapp, "email": email, "sms": sms}, inline=True)
        self.addCleanup(sender.close)
        self.assertEqual(sender.submit(job), "queued")
        report = sender.take_report("medical-2")
        self.assertEqual(seen, [("whatsapp", note), ("email", note)])
        self.assertEqual(report.spoken(), "I've sent the alert to Amma by email.")

    def test_a_blank_note_is_refused_and_the_same_incident_is_not_sent_twice(self):
        calls = []

        def transport(route, message):
            calls.append(route.address)
            return "sent", ""

        sender = SenderAgent(skills={"whatsapp": transport}, inline=True)
        self.addCleanup(sender.close)
        blank = job_from_contacts("medical-3", "  ", _people(), [])
        self.assertEqual(sender.submit(blank), "refused")
        self.assertIn("did not provide a message", sender.take_report("medical-3").spoken())
        job = job_from_contacts("medical-4", "hello", _people(), [])
        sender.submit(job)
        self.assertEqual(sender.submit(job), "duplicate")
        self.assertEqual(calls, ["919800011111"])

    def test_a_later_phase_route_is_not_used(self):
        def boom(route, message):
            raise AssertionError(route.channel)

        job = SendJob("medical-5", "hello", (
            Recipient("Ada", (Route("emergency_call", "112"), Route("voice", "9198000"), Route("email", "a@b.c"))),
        ))
        sender = SenderAgent(skills={"email": lambda route, message: ("sent", ""), "voice": boom,
                                    "emergency_call": boom}, inline=True)
        self.addCleanup(sender.close)
        sender.submit(job)
        report = sender.take_report("medical-5")
        self.assertEqual([item.status for item in report.attempts], ["disarmed", "disarmed", "sent"])
        self.assertEqual([(action.skill, action.perform) for action in report.plan],
                         [("emergency_call", False), ("voice", False), ("email", True)])
        self.assertEqual(report.spoken(), "I've sent the alert to Ada by email.")

    def test_no_contacts_and_a_full_miss_are_spoken_plainly(self):
        empty = job_from_contacts("medical-6", "hello", [], [])
        sender = SenderAgent(skills={}, inline=True)
        self.addCleanup(sender.close)
        sender.submit(empty)
        self.assertEqual(sender.take_report("medical-6").spoken(), "There are no contacts listed. Nothing was sent.")
        job = SendJob("medical-7", "hello", (Recipient("Nana", (Route("sms", "9198"),)),))
        sender.submit(job)
        report = sender.take_report("medical-7")
        self.assertEqual(report.attempts[0].status, "unavailable")
        self.assertEqual(report.spoken(), "I couldn't reach Nana.")


class LabAlerts(unittest.TestCase):
    """A lab alert never leaves the Mac, by either path (scope §20 SYS16, §31 rule 10)."""

    def test_the_real_agent_refuses_a_lab_incident_and_calls_no_skill(self):
        def boom(route, message):
            raise AssertionError(f"a lab alert reached {route.channel}")

        sender = SenderAgent(skills={"whatsapp": boom, "whatsapp_group": boom, "email": boom, "sms": boom},
                             inline=True)
        self.addCleanup(sender.close)
        self.assertEqual(sender.submit(job_from_contacts("lab-collapse-1", "hello", _people(), _groups())),
                         "refused")
        report = sender.take_report("lab-collapse-1")
        self.assertEqual(report.attempts, ())
        self.assertEqual(report.spoken(), "That was a lab alert. Nothing was sent.")

    def test_the_lab_sender_rehearses_every_recipient_and_sends_nothing(self):
        lab = SimulatedSender()
        job = job_from_contacts("lab-manual-1", "hello", _people(), _groups())
        with patch.object(subprocess, "run", side_effect=AssertionError("the lab ran a command")):
            self.assertEqual(lab.submit(job), "queued")
        self.assertEqual(lab.submit(job), "duplicate")
        report = lab.take_report("lab-manual-1")
        self.assertEqual([(item.name, item.channel, item.status) for item in report.attempts],
                         [("Amma", "whatsapp", "simulated"), ("House circle", "whatsapp_group", "simulated")])
        self.assertTrue(all(not action.perform for action in report.plan))
        self.assertEqual(report.spoken(), "Lab alert: it would have gone to Amma and House circle. Nothing was sent.")


class Queue(unittest.TestCase):
    def test_one_job_finishes_before_the_next_starts(self):
        first_entered = threading.Event()
        release_first = threading.Event()
        second_entered = threading.Event()

        def transport(route, message):
            if route.address == "1":
                first_entered.set()
                self.assertTrue(release_first.wait(2))
            else:
                second_entered.set()
            return "sent", ""

        sender = SenderAgent(skills={"whatsapp": transport})
        self.addCleanup(sender.close)
        sender.submit(SendJob("a", "one", (Recipient("Nana", (Route("whatsapp", "1"),)),)))
        sender.submit(SendJob("b", "two", (Recipient("Amma", (Route("whatsapp", "2"),)),)))
        self.assertTrue(first_entered.wait(2))
        self.assertFalse(second_entered.is_set())
        release_first.set()
        self.assertTrue(sender.wait(2))
        self.assertTrue(second_entered.is_set())
        self.assertIn("Nana", sender.take_report("a").spoken())
        self.assertIn("Amma", sender.take_report("b").spoken())

    def test_cancel_skips_contacts_that_have_not_been_started(self):
        started = threading.Event()
        release = threading.Event()

        def transport(route, message):
            if route.address == "1":
                started.set()
                self.assertTrue(release.wait(2))
                return "sent", ""
            raise AssertionError("the second contact was started after cancel")

        sender = SenderAgent(skills={"whatsapp": transport})
        self.addCleanup(sender.close)
        job = SendJob("c", "hello", (
            Recipient("Nana", (Route("whatsapp", "1"),)),
            Recipient("Amma", (Route("whatsapp", "2"),)),
        ))
        sender.submit(job)
        self.assertTrue(started.wait(2))
        sender.cancel("c")
        release.set()
        self.assertTrue(sender.wait(2))
        report = sender.take_report("c")
        self.assertEqual([(item.name, item.status) for item in report.attempts],
                         [("Nana", "sent"), ("Amma", "cancelled")])
        self.assertIn("I've sent the alert to Nana on WhatsApp.", report.spoken())
        self.assertIn("I stopped before reaching Amma.", report.spoken())


class Routes(unittest.TestCase):
    def test_return_is_not_pressed_when_whatsapp_does_not_open(self):
        calls = []

        def fake_run(command, check=False, timeout=None):
            calls.append(list(command))
            return SimpleNamespace(returncode=1)

        with patch("gesture_control.sender.subprocess.run", fake_run):
            status, detail = send_whatsapp(Route("whatsapp", "9198000"), "hello")
        self.assertEqual(status, "failed")
        self.assertIn("did not open", detail)
        self.assertEqual(len(calls), 1)
        self.assertIn("/usr/bin/open", calls[0])
        self.assertIn("phone=9198000", calls[0][-1])
        self.assertNotIn("text=", calls[0][-1])
        self.assertNotIn("hello", calls[0][-1])
        self.assertIn('keystroke "a" using command down', _PERSON_SCRIPT)
        self.assertNotIn("set value of messageBox", _PERSON_SCRIPT)

    def test_the_group_script_compiles(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "group.scpt"
            result = subprocess.run(
                ["/usr/bin/osacompile", "-o", str(target), "-e", _GROUP_SCRIPT],
                check=False, capture_output=True, text=True, timeout=15,
            )
            person = subprocess.run(
                ["/usr/bin/osacompile", "-o", str(Path(folder) / "person.scpt"), "-e", _PERSON_SCRIPT],
                check=False, capture_output=True, text=True, timeout=15,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(person.returncode, 0, person.stderr)
        self.assertIn("chatButton", _GROUP_SCRIPT)
        # WhatsApp answers `entire contents` with nothing, so the chat list is walked level by level.
        self.assertNotIn("entire contents", _GROUP_SCRIPT)
        self.assertIn("character id 8206", _GROUP_SCRIPT)

    def test_email_without_a_saved_account_is_not_sent(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "sender_mail.json"
            status, detail = send_email(Route("email", "a@example.com"), "hello", missing)
            self.assertEqual(status, "unavailable")
            incomplete = Path(folder) / "half.json"
            incomplete.write_text(json.dumps({"host": "smtp.example.com", "user": "ruby"}), encoding="utf-8")
            status, detail = send_email(Route("email", "a@example.com"), "hello", incomplete)
            self.assertEqual(status, "unavailable")
            self.assertIn("not connected", detail)

    def test_text_message_is_left_for_the_android_phone(self):
        status, detail = send_sms(Route("sms", "9198000"), "hello")
        self.assertEqual(status, "unavailable")
        self.assertIn("Android", detail)


class WhatsAppTurn(unittest.TestCase):
    def test_ruby_does_not_wait_while_an_alert_types(self):
        from gesture_control.sender import whatsapp_turn
        with tempfile.TemporaryDirectory() as folder:
            lock = Path(folder) / "lock"
            with whatsapp_turn(True, lock) as alert:
                self.assertTrue(alert)
                with open(lock, "a") as other:  # a second process's handle on the same file
                    import fcntl
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with whatsapp_turn(False, lock) as ruby_turn:
                self.assertTrue(ruby_turn)

    def test_busy_whatsapp_sends_nothing(self):
        with mock.patch("gesture_control.sender.whatsapp_turn") as turn, \
                mock.patch("gesture_control.sender._send_whatsapp", side_effect=AssertionError("typed")):
            turn.return_value.__enter__.return_value = False
            status, _ = send_whatsapp(Route("whatsapp", "9198"), "hi", wait=False)
        self.assertEqual(status, "busy")


if __name__ == "__main__":
    unittest.main()
