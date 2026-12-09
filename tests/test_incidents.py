"""Incidents (real-world plan P4): one per person and event, many at once, each with its own check-in."""

import unittest

import numpy as np

from emergency.down import DownWatch
from emergency.health_profile import HealthProfile
from emergency.incidents import DOWN, HELP, Incidents
from gesture_control.config import (CHECKIN_ANNOUNCE_S, CHECKIN_HIGHER_SEND_S, CHECKIN_REASK_S, CHECKIN_SEND_S,
                                    DOWN_HOLD_S, INCIDENT_SAME_START_S)
from tests.test_down import CORNER, DESK, _SITTING, _STANDING, _lying, seen

RED, BLUE = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])


def whats(actions):
    return [what for _, what in actions]


class OnePerPerson(unittest.TestCase):
    def test_a_sign_seen_again_is_the_same_incident(self):
        engine = Incidents()
        self.assertEqual(whats(engine.sign(0, "kreo", 1, DOWN)), ["ask"])
        self.assertEqual(engine.sign(1, "kreo", 1, DOWN), [])
        self.assertEqual(len(engine.incidents), 1)

    def test_two_people_down_at_once_on_one_camera_are_two_incidents(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN, look=RED)
        engine.sign(0.5, "kreo", 2, DOWN, look=RED)  # even alike: two tracks on one camera are two people
        self.assertEqual(len(engine.incidents), 2)

    def test_one_event_seen_by_two_cameras_is_one_incident(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0, look=RED)
        engine.sign(11, "mac", 9, DOWN, start=1, look=RED)
        self.assertEqual(len(engine.incidents), 1)
        self.assertEqual({item.camera for item in engine.incidents[0].evidence}, {"kreo", "mac"})

    def test_unlike_looks_on_two_cameras_are_two_people(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0, look=RED)
        engine.sign(11, "mac", 9, DOWN, start=1, look=BLUE)
        self.assertEqual(len(engine.incidents), 2)

    def test_far_apart_in_time_are_two_events(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0, look=RED)
        engine.sign(30, "mac", 9, DOWN, start=INCIDENT_SAME_START_S + 5, look=RED)
        self.assertEqual(len(engine.incidents), 2)

    def test_a_doubt_splits_never_merges(self):
        engine = Incidents()
        engine.sign(10, "kreo", 1, DOWN, start=0, look=RED)
        engine.sign(10, "kreo", 2, DOWN, start=0.5, look=RED)
        engine.sign(11, "mac", 7, DOWN, start=1, look=RED)  # which of the two? not guessed
        self.assertEqual(len(engine.incidents), 3)

    def test_without_looks_two_cameras_do_not_join(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0)
        engine.sign(11, "mac", 9, DOWN, start=1)
        self.assertEqual(len(engine.incidents), 2)

    def test_a_name_joins_its_own_incident_and_no_other(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0, person="Asha", look=RED)
        engine.sign(11, "mac", 9, DOWN, start=1, person="Asha", look=BLUE)
        engine.sign(12, "mac", 3, DOWN, start=1, person="Kiran", look=RED)
        self.assertEqual([incident.person for incident in engine.incidents], ["Asha", "Kiran"])


class CheckIns(unittest.TestCase):
    def test_each_incident_runs_on_its_own_clock(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        engine.sign(3, "kreo", 2, DOWN)
        actions = engine.tick(CHECKIN_REASK_S)
        self.assertEqual(actions, [(1, "ask again")])
        actions = engine.tick(CHECKIN_REASK_S + 3)
        self.assertEqual(actions, [(2, "ask again")])
        self.assertEqual(engine.tick(CHECKIN_ANNOUNCE_S), [(1, "alert coming")])
        self.assertEqual(engine.tick(CHECKIN_ANNOUNCE_S + 3), [(2, "alert coming")])
        self.assertEqual(engine.tick(CHECKIN_SEND_S), [(1, "alert")])
        self.assertEqual(engine.incidents[0].alerted_because, "no answer")
        self.assertEqual(engine.incidents[1].phase, "checking")

    def test_okay_ends_only_that_persons_check_in(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        engine.sign(0, "kreo", 2, DOWN)
        engine.answer(5, 1, "okay")
        self.assertEqual([incident.phase for incident in engine.incidents], ["closed", "checking"])

    def test_a_request_for_help_alerts_at_once_and_needs_no_pose(self):
        engine = Incidents()
        self.assertEqual(whats(engine.sign(0, "kreo", 3, HELP)), ["alert"])
        engine.sign(0, "kreo", 1, DOWN)
        self.assertEqual(whats(engine.answer(2, 2, "help")), ["alert"])

    def test_getting_up_ends_a_check_in_but_not_an_alert(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        self.assertEqual(whats(engine.ended(5, "kreo", 1, DOWN)), ["closed"])
        engine.sign(100, "kreo", 2, DOWN)
        engine.tick(100 + CHECKIN_SEND_S)
        self.assertEqual(whats(engine.ended(200, "kreo", 2, DOWN)), ["up again"])
        self.assertEqual(engine.incidents[1].phase, "alerted")
        self.assertEqual(whats(engine.close(210, 2, "site staff")), ["closed"])

    def test_up_on_one_camera_while_down_on_another_is_still_down(self):
        engine = Incidents()
        engine.sign(10, "kreo", 4, DOWN, start=0, look=RED)
        engine.sign(11, "mac", 9, DOWN, start=1, look=RED)
        self.assertEqual(engine.ended(12, "kreo", 4, DOWN), [])
        self.assertEqual(engine.incidents[0].phase, "checking")

    def test_okay_after_an_alert_is_passed_on(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        engine.tick(CHECKIN_SEND_S)
        self.assertEqual(whats(engine.answer(60, 1, "okay")), ["okay after alert", "closed"])

    def test_a_named_person_at_higher_risk_gets_the_sooner_waits_and_nobody_else(self):
        profile = HealthProfile(name="Asha", conditions=["falls"])
        engine = Incidents(profiles={"Asha": profile})
        engine.sign(0, "kreo", 1, DOWN, person="Asha")
        engine.sign(0, "kreo", 2, DOWN)
        actions = engine.tick(CHECKIN_HIGHER_SEND_S)
        self.assertIn((1, "alert"), actions)
        self.assertNotIn((2, "alert"), actions)


class Heard(unittest.TestCase):
    def test_help_heard_answers_the_one_check_in_there(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        self.assertEqual(whats(engine.heard(3, "mic-hall", {"kreo"}, "help", people_in_view=3)), ["alert"])
        self.assertEqual(engine.incidents[0].alerted_because, "asked")

    def test_help_heard_with_no_one_down_is_a_call_for_help_from_that_room(self):
        engine = Incidents()
        self.assertEqual(whats(engine.heard(3, "mic-hall", {"kreo"}, "help", people_in_view=5)), ["alert"])
        self.assertEqual(engine.incidents[0].kind, HELP)
        self.assertEqual(engine.heard(4, "mic-hall", {"kreo"}, "help", people_in_view=5), [])  # the same call

    def test_help_heard_with_two_down_does_not_guess_whose(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        engine.sign(0, "kreo", 2, DOWN)
        engine.heard(3, "mic-hall", {"kreo"}, "help", people_in_view=2)
        self.assertEqual([incident.kind for incident in engine.incidents], [DOWN, DOWN, HELP])
        self.assertEqual([incident.phase for incident in engine.incidents][:2], ["checking", "checking"])

    def test_okay_ends_a_check_in_only_when_they_are_alone(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        self.assertEqual(engine.heard(3, "mic-hall", {"kreo"}, "okay", people_in_view=2), [])
        self.assertEqual(engine.incidents[0].phase, "checking")
        self.assertEqual(whats(engine.heard(4, "mic-hall", {"kreo"}, "okay", people_in_view=1)), ["closed"])

    def test_a_microphone_hears_only_its_own_cameras(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, DOWN)
        engine.heard(3, "mic-office", {"mac"}, "okay", people_in_view=1)
        self.assertEqual(engine.incidents[0].phase, "checking")


class Order(unittest.TestCase):
    def test_no_answer_then_down_then_help(self):
        engine = Incidents()
        engine.sign(0, "kreo", 1, HELP)  # 1: help asked
        engine.sign(1, "kreo", 2, DOWN)  # 2: down, will go unanswered
        engine.sign(30, "kreo", 3, DOWN)  # 3: down, just asked
        engine.tick(1 + CHECKIN_REASK_S)
        self.assertEqual([incident.number for incident in engine.open_incidents()], [2, 3, 1])


STEP = 0.2


class FromBodies(unittest.TestCase):
    """The plan's three scenes, from bodies on a floor through down.py into the engine."""

    def run_scene(self, scene, seconds):
        watch, engine, opened = DownWatch(CORNER), Incidents(), set()
        for index in range(int(seconds / STEP)):
            now = index * STEP
            for track, (body, across, ahead) in scene(now).items():
                watch.step(track, seen(CORNER, body, across, ahead), now)
            for episode in watch.episodes:
                engine.sign(now, "corner", episode["track"], DOWN, start=episode["start"])
                opened.add(episode["track"])
            engine.tick(now)
        return engine, opened

    def test_two_down_at_once(self):
        engine, opened = self.run_scene(lambda now: {1: (_lying((0, 1)), -0.8, 3.5), 2: (_lying((0, 1)), 0.8, 3.0)},
                                        DOWN_HOLD_S + 2)
        self.assertEqual(opened, {1, 2})
        self.assertEqual(len(engine.incidents), 2)

    def test_one_down_and_one_helping(self):
        def scene(now):
            helper = _STANDING if now < 3 else _SITTING  # comes over and kneels beside them
            return {1: (_lying((0, 1)), 0.0, 3.0), 2: (helper, 0.5, 3.0)}
        engine, opened = self.run_scene(scene, DOWN_HOLD_S + 2)
        self.assertEqual(opened, {1})
        self.assertEqual(len(engine.incidents), 1)

    def test_one_down_among_many_moving(self):
        def scene(now):
            people = {track: (_STANDING, -1.5 + 0.4 * track + 0.3 * (now % 2), 2.5 + 0.3 * track) for track in range(2, 8)}
            people[1] = (_lying((0, 1)), 0.2, 3.2)
            return people
        engine, opened = self.run_scene(scene, DOWN_HOLD_S + 2)
        self.assertEqual(opened, {1})
        self.assertEqual(len(engine.incidents), 1)


if __name__ == "__main__":
    unittest.main()
