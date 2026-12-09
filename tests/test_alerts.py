"""The alert ladder (real-world plan P5): every path, a responder who never answers, a channel that fails."""

import unittest
from datetime import time
from pathlib import Path

from emergency.alerts import (CONTACTS, DELIVERED, EMERGENCY, FAILED, SENT, SITE, AlertManager, ChannelError,
                              LabChannel, emergency_script)
from emergency.incidents import DOWN, HELP, Incidents
from emergency.site import Reachable, Site
from gesture_control.config import ALERT_ACK_NO_ANSWER_S, ALERT_ACK_S, CHECKIN_SEND_S

RAVI = Reachable("Ravi", (("call", "+91-1"), ("whatsapp", "+91-1")), "trainer", ("kreo",), (("06:00", "14:00"),))
NIGHT = Reachable("Uma", (("sms", "+91-2"),), "guard", "all", (("22:00", "06:00"),))
MONITOR = Reachable("Monitor", (("app", "monitor-1"),), "monitor")
KIRAN = Reachable("Kiran", (("call", "+91-3"),), "contact")


def site(**changes):
    values = dict(name="Sunrise Gym", place="gym", address="12 MG Road", landmark="opposite the bank",
                  cameras={"kreo": {"room": "main floor"}}, responders=[RAVI, NIGHT], monitor=MONITOR,
                  contacts={"Asha": [KIRAN]})
    values.update(changes)
    return Site(**values)


class FailingChannel(LabChannel):
    def __init__(self, failing):
        super().__init__()
        self.failing = failing

    def send(self, kind, address, text):
        if address in self.failing:
            raise ChannelError("no network")
        return super().send(kind, address, text)


def alerted(person=None, kind=DOWN, answered=False):
    """An engine with one incident that has alerted, at the time it alerted."""
    engine = Incidents()
    actions = engine.sign(0, "kreo", 1, kind, person=person)
    now = 0.0
    if kind == DOWN:
        if answered:
            actions = engine.answer(5, 1, "help")
            now = 5.0
        else:
            for second in range(int(CHECKIN_SEND_S) + 1):
                actions = engine.tick(second)
                now = second
                if ("1", "alert") in [(str(n), w) for n, w in actions]:
                    break
    return engine, actions, now


def manager(at=time(9, 0), **changes):
    channel = changes.pop("channel", None) or LabChannel()
    return AlertManager(site(**changes), channel, lab=True, clock=lambda: at), channel


def names(alerts, step):
    return sorted({d.name for d in alerts.deliveries if d.step == step and d.state != FAILED})


class Ladder(unittest.TestCase):
    def test_site_first_then_contacts_then_112_when_nobody_accepts(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        self.assertEqual(names(alerts, SITE), ["Monitor", "Ravi"])  # Uma is off duty in the morning
        wait = ALERT_ACK_NO_ANSWER_S  # Asha did not answer the check-in
        alerts.tick(now + wait - 1)
        self.assertEqual(names(alerts, CONTACTS), [])
        alerts.tick(now + wait)
        self.assertEqual(names(alerts, CONTACTS), ["Kiran", "Monitor"])
        alerts.tick(now + 2 * wait)
        self.assertEqual(names(alerts, EMERGENCY), ["Kiran", "Monitor", "Ravi"])
        self.assertIn("Call 112", alerts.deliveries[-1].text)

    def test_a_request_for_help_waits_the_usual_time(self):
        engine, actions, now = alerted(person="Asha", answered=True)
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        alerts.tick(now + ALERT_ACK_NO_ANSWER_S)
        self.assertEqual(names(alerts, CONTACTS), [])
        alerts.tick(now + ALERT_ACK_S)
        self.assertEqual(names(alerts, CONTACTS), ["Kiran", "Monitor"])

    def test_accepting_stops_the_ladder_and_tells_the_others(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        reply = alerts.accept(1, "Ravi", now + 10)
        self.assertIn("112", reply)
        told = [d for d in alerts.deliveries if "has accepted" in d.text]
        self.assertEqual({d.name for d in told}, {"Monitor"})
        alerts.tick(now + 10 * ALERT_ACK_S)
        self.assertEqual(names(alerts, CONTACTS), [])
        self.assertIsNone(alerts.accept(1, "Monitor", now + 20))  # one acceptance

    def test_an_unknown_person_has_no_contacts_so_112_follows_the_site(self):
        engine, actions, now = alerted()
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        alerts.tick(now + ALERT_ACK_NO_ANSWER_S)
        self.assertEqual(names(alerts, CONTACTS), [])
        self.assertEqual(names(alerts, EMERGENCY), ["Monitor", "Ravi"])
        self.assertIn("an unknown person", alerts.deliveries[0].text)

    def test_nobody_on_duty_and_no_monitor_goes_straight_to_contacts(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager(at=time(16, 0), monitor=None)
        alerts.handle(actions, engine, now)
        self.assertEqual(names(alerts, SITE), [])
        self.assertEqual(names(alerts, CONTACTS), ["Kiran"])

    def test_a_night_shift_crosses_midnight(self):
        self.assertTrue(NIGHT.on_duty_at(time(23, 30)))
        self.assertTrue(NIGHT.on_duty_at(time(2, 0)))
        self.assertFalse(NIGHT.on_duty_at(time(12, 0)))

    def test_a_responder_covers_only_their_cameras(self):
        self.assertEqual(site().on_duty({"mac"}, time(9, 0)), [])
        self.assertEqual(site().on_duty({"kreo"}, time(9, 0)), [RAVI])


class FailingChannels(unittest.TestCase):
    def test_a_failed_channel_is_failed_and_the_others_still_go(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager(channel=FailingChannel({"+91-1"}))
        alerts.handle(actions, engine, now)
        states = {(d.name, d.kind): d.state for d in alerts.deliveries}
        self.assertEqual(states[("Ravi", "call")], FAILED)
        self.assertEqual(states[("Monitor", "app")], SENT)

    def test_a_step_where_every_delivery_fails_passes_on_at_once(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager(channel=FailingChannel({"+91-1", "monitor-1"}))
        alerts.handle(actions, engine, now)
        self.assertEqual(names(alerts, CONTACTS), ["Kiran"])

    def test_a_failure_reported_later_passes_the_step_on(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager(monitor=None)
        alerts.handle(actions, engine, now)
        for delivery in list(alerts.deliveries):
            alerts.failed(delivery.receipt, now + 3, "not delivered")
        self.assertEqual(names(alerts, CONTACTS), ["Kiran"])

    def test_every_channel_failing_everywhere_still_reaches_the_112_step(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager(channel=FailingChannel({"+91-1", "monitor-1", "+91-3"}))
        alerts.handle(actions, engine, now)
        self.assertIn((now, 1, "nobody reachable at step 112"), alerts.log)


class States(unittest.TestCase):
    def test_sent_delivered_and_accepted_are_kept_apart(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        first = alerts.deliveries[0]
        self.assertEqual(first.state, SENT)
        alerts.delivered(first.receipt, now + 1)
        self.assertEqual(first.state, DELIVERED)
        self.assertIsNone(alerts.states(1)["accepted_by"])
        alerts.accept(1, "Ravi", now + 2)
        self.assertEqual(alerts.states(1)["accepted_by"], "Ravi")

    def test_no_message_claims_help_is_coming_or_names_a_cause(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        alerts.tick(now + 3 * ALERT_ACK_S)
        for delivery in alerts.deliveries:
            for words in ("help is coming", "on the way", "heart", "stroke", "faint", "unconscious", "fell"):
                self.assertNotIn(words, delivery.text.lower())

    def test_news_after_the_alert_reaches_everyone_reached(self):
        engine, actions, now = alerted(person="Asha")
        alerts, _ = manager()
        alerts.handle(actions, engine, now)
        alerts.handle(engine.ended(now + 5, "kreo", 1, DOWN), engine, now + 5)
        alerts.handle(engine.answer(now + 6, 1, "okay"), engine, now + 6)
        texts = [d.text for d in alerts.deliveries if d.name == "Ravi"]
        self.assertTrue(any("up again" in text for text in texts))
        self.assertTrue(any("said they are okay" in text for text in texts))
        self.assertTrue(any("is closed" in text for text in texts))

    def test_two_incidents_have_their_own_ladders(self):
        engine = Incidents()
        alerts, _ = manager()
        alerts.handle(engine.sign(0, "kreo", 1, HELP), engine, 0)
        alerts.handle(engine.sign(20, "kreo", 2, HELP), engine, 20)
        alerts.accept(1, "Ravi", 25)
        alerts.tick(20 + ALERT_ACK_S)
        self.assertEqual({d.incident for d in alerts.deliveries if d.step == CONTACTS}, set())
        self.assertEqual(alerts.ladders[2].step, EMERGENCY)  # unknown person: no contacts, on to 112


class Emergency(unittest.TestCase):
    def test_112_is_called_by_a_human_who_agreed_with_the_script(self):
        engine, actions, now = alerted(person="Asha")
        alerts, channel = manager()
        alerts.handle(actions, engine, now)
        alerts.accept(1, "Ravi", now + 5)
        script = alerts.agree_112(1, "Ravi", "+91-1", now + 70, open_count=1)
        for part in ("12 MG Road", "opposite the bank", "main floor", "Callback number: +91-1",
                     "nothing is known about the cause"):
            self.assertIn(part, script)
        self.assertIn((now + 70, 1, "112 to be called by Ravi"), alerts.log)
        self.assertFalse(any(address in ("112", "108") for _, address, _ in channel.sent))

    def test_a_missing_address_is_said_unavailable(self):
        engine, _, now = alerted()
        script = emergency_script(site(address="", landmark=""), engine.incidents[0], now, open_count=1,
                                  callback="+91-1")
        self.assertIn("Address: unavailable", script)


class Lab(unittest.TestCase):
    def test_a_lab_manager_takes_only_a_lab_channel_and_says_so(self):
        class Real:
            lab = False

            def send(self, kind, address, text):
                raise AssertionError("a lab incident reached a real channel")

        with self.assertRaises(ValueError):
            AlertManager(site(), Real(), lab=True, clock=lambda: time(9, 0))
        with self.assertRaises(ValueError):
            AlertManager(site(), LabChannel(), lab=False, clock=lambda: time(9, 0))
        engine, actions, now = alerted(person="Asha")
        alerts, channel = manager()
        alerts.handle(actions, engine, now)
        self.assertTrue(all(text.startswith("LAB PRACTICE") for _, _, text in channel.sent))


class Replay(unittest.TestCase):
    def test_a_replay_is_drawn_from_body_points_only(self):
        import json
        import tempfile

        import cv2

        from emergency.skeleton_replay import render
        from emergency.track_take import FORMAT

        with tempfile.TemporaryDirectory() as folder:
            tracks = Path(folder) / "tracks-kreo.jsonl"
            points = [[100 + i, 100 + 10 * i, 0.9] for i in range(17)]
            lines = [{"format": FORMAT}] + [
                {"frame": i, "timestamp_ns": int((10 + i / 10) * 1e9),
                 "people": [{"track": 4, "box": [90, 90, 130, 280], "score": 0.9, "points": points}]}
                for i in range(30)]
            tracks.write_text("\n".join(json.dumps(line) for line in lines) + "\n")
            out = Path(folder) / "replay.mp4"
            self.assertEqual(render(tracks, 4, 10.5, 12.0, out, (640, 480)), 16)
            self.assertEqual(int(cv2.VideoCapture(str(out)).get(cv2.CAP_PROP_FRAME_COUNT)), 16)
            self.assertEqual(render(tracks, 4, 50, 60, out, (640, 480)), 0)


if __name__ == "__main__":
    unittest.main()
