"""Medical M4: the lab runner, the catalogue and the promotion gate."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import assist, lab_runner
from gesture_control.lab_runner import Run, labelled, report, run
from gesture_control.medical import MedicalWatch
from gesture_control.recording import ONSET, Annotation, Frame, Heard, Placed, Seen, SessionRecorder, load
from gesture_control.signals import BodyJoint, BodyObservation, Landmark
from gesture_control.scenarios import CATALOGUE, CHECK, E_SIM, OBS, REPORTS, RULES, URGENT
from gesture_control.sender import SimulatedSender

FIXTURES = Path(__file__).parent / "fixtures" / "recordings"


class Catalogue(unittest.TestCase):
    def test_every_scenario_in_scenarios_md_is_in_the_catalogue(self):
        import re
        text = (Path(__file__).parent.parent / "docs" / "medical" / "SCENARIOS.md").read_text(encoding="utf-8")
        ids = set(re.findall(r"^\| (RW\d\d|HS\d\d|D\d\d|E\d\d) \|", text, re.M))
        self.assertEqual(ids - set(CATALOGUE), set())  # owner, 5 December 2026: nothing is skipped
        by_hand = {id for id, scenario in CATALOGUE.items() if not scenario.replay}
        self.assertEqual(by_hand, {"E04", "E05", "E06", "E09", "E10", "E13", "E14", "E17", "MED39"})  # about the Mac
        self.assertTrue({f"S{n}" for n in range(20)} <= set(CATALOGUE))  # the owner's S0–S19 (§21)

    def test_every_research_card_is_in_the_catalogue(self):  # medical-emergency-research, 9 December 2026
        self.assertEqual({id for id in CATALOGUE if id.startswith("MED")}, {f"MED{n:02d}" for n in range(1, 47)})

    def test_rules_are_known_and_results_are_known(self):
        for scenario in CATALOGUE.values():
            self.assertIn(scenario.rule, (None, *RULES, REPORTS), scenario.id)
            self.assertTrue(scenario.expected <= {OBS, CHECK, URGENT, E_SIM}, scenario.id)


class Replay(unittest.TestCase):
    def test_real_clicks_replayed_through_the_medical_engine_never_raise_anything(self):  # D24
        for name in ("index_pinch_front_a.jsonl", "double_pinch_drag_mode.jsonl", "drag_window.jsonl"):
            with self.subTest(name=name):
                result = run(load(FIXTURES / name), name, "D24")
                self.assertEqual(result.outcome, OBS)
                self.assertGreater(result.seconds, 1)

    def test_what_ruby_heard_is_replayed_at_the_moment_she_heard_it(self):
        take = load(FIXTURES / "index_pinch_front_a.jsonl")
        first = next(event for event in take.events if isinstance(event, Frame)).raw.processed_timestamp_ns
        for heard, outcome in (((Heard(first + 10**9, "report", "chest:self"),), URGENT),
                               ((Heard(first + 10**9, "report", "chest:self"), Heard(first + 2 * 10**9, "confirm")), E_SIM),
                               ((Heard(first + 10**9, "okay"),), OBS)):
            with self.subTest(heard=heard):
                events = sorted((*take.events, *heard), key=lambda event: getattr(
                    event, "timestamp_ns", None) or event.raw.processed_timestamp_ns)
                result = run(dataclasses.replace(take, events=tuple(events)), "take", "RW08")
                self.assertEqual(result.outcome, outcome)

    def test_the_onset_key_is_read_back_from_the_recording(self):
        take = load(FIXTURES / "index_pinch_front_a.jsonl")
        first = next(event for event in take.events if isinstance(event, Frame)).raw.processed_timestamp_ns
        marked = dataclasses.replace(take, annotations=(Annotation(first + 2 * 10**9, ONSET),))
        self.assertEqual(run(marked, "take", "D24").onset_at, 2.0)
        self.assertIsNone(run(take, "take", "D24").onset_at)

    def test_only_labels_in_the_catalogue_are_replayed(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, label in (("a", "rw05"), ("b", "my experiment"), ("c", None)):
                (Path(folder) / name).mkdir()
                (Path(folder) / name / "manifest.json").write_text(json.dumps({"experiment_label": label}))
            found = list(labelled(sorted(Path(folder).iterdir())))
        self.assertEqual([(path.name, scenario) for path, scenario in found], [("a", "RW05")])


class Report(unittest.TestCase):
    def test_each_rule_gets_its_own_numbers(self):  # §30
        runs = [Run("rw05", "RW05", 120.0, E_SIM, ((8.0, "collapse"),), 53.0),
                Run("rw01", "RW01", 90.0, OBS, (), None),
                Run("evening", "NORMAL", 3600.0, CHECK, ((100.0, "collapse"), (900.0, "collapse")), None),
                Run("reading", "D01", 1800.0, OBS, (), None)]
        text = report(runs)
        self.assertIn("| collapse | 1 of 1 | 1.50 h | 2 | 1.3 | not set | no |", text)
        self.assertIn("| drop | 0 of 1 | 1.50 h | 0 | 0.0 | not set | no |", text)  # RW01 is the drop rule's
        self.assertIn("| rw01 | RW01 Faints forward onto the desk and stays | 90.0 s | E-SIM | OBS | none | none | no mark | **no** |",
                      text)
        self.assertIn("Not recorded yet", text)
        self.assertIn("- E05: Wi-Fi down during an alert", text)
        self.assertIn("Emergencies no rule catches yet: MED26, MED29, MED31, MED32, RW02, RW04, RW26, RW38, RW39.", text)

    def test_a_take_that_ends_before_its_check_in_could_send_is_too_short_not_a_miss(self):
        short = Run("rw01", "RW01", 65.6, CHECK, ((39.3, "lean"),), None, opened_at=39.3)
        long = Run("rw01-2", "RW01", 174.1, CHECK, ((19.2, "collapse"),), None, opened_at=19.2)
        text = report([short, long])
        self.assertIn("| rw01 | RW01 Faints forward onto the desk and stays | 65.6 s | E-SIM | CHECK | lean at 39.3 s | "
                      "none | no mark | too short |", text)
        self.assertIn("collapse at 19.2 s | none | no mark | **no** |", text)

    def test_the_check_in_and_the_alert_are_timed_from_the_onset_mark(self):
        item = Run("rw42", "MED42", 125.0, E_SIM, ((26.5, "drop"),), 71.5, onset_at=20.0, opened_at=26.5)
        self.assertIn("| opened +6.5 s, alert +51.5 s | yes |", report([item]))


class TwoCameras(unittest.TestCase):
    """Both cameras' recordings of one take, replayed together (owner, 8 December 2026)."""

    MAC, KREO = "camera:MacBook Air Camera", "camera:Kreo Owl Camera"
    BODY = BodyObservation(1, (BodyJoint("left_shoulder", Landmark(0.65, 0.6, 0.0)),
                               BodyJoint("right_shoulder", Landmark(0.35, 0.6, 0.0))), True)

    def _camera(self, take, source, view, name, body):
        frames = [event for event in take.events if isinstance(event, Frame)]
        first = frames[0].raw.processed_timestamp_ns
        said = (Placed(first - 2, view), *((Seen(first - 1, name),) if name else ()))
        return dataclasses.replace(take, events=(*said, *(Frame(dataclasses.replace(
            event.raw, camera=dataclasses.replace(event.raw.camera, source_name=source),
            body=self.BODY if body else None), event.recorded) for event in frames)))

    def _replay(self, mac_name, kreo_name, *, mac_body=True):
        take = load(FIXTURES / "index_pinch_front_a.jsonl")
        control = self._camera(take, self.MAC, "front", mac_name, mac_body)
        watching = self._camera(take, self.KREO, "right", kreo_name, True)
        given = []

        def frame(self_, scene, now, raw, derived, *, armed, view, upright=None, person=None, also=None):
            given.append((raw.camera.source_name, view, person, also is not None))
            return []

        with mock.patch.object(MedicalWatch, "frame", frame):
            result = run(control, "take", "D24", watching)
        return result, given

    def test_the_front_camera_is_read_and_the_side_one_adds_its_flags_for_the_same_person(self):
        result, given = self._replay("Rohan", "Rohan")
        self.assertEqual(result.cameras, 2)
        self.assertEqual({item[:3] for item in given}, {(self.MAC, "front", "Rohan")})
        self.assertTrue(given[-1][3])

    def test_another_person_or_no_name_never_adds(self):
        for kreo in ("Amma", None):
            with self.subTest(kreo=kreo):
                _, given = self._replay("Rohan", kreo)
                self.assertFalse(any(item[3] for item in given))
        _, given = self._replay(None, None)
        self.assertFalse(any(item[3] for item in given))

    def test_without_a_body_on_the_front_camera_the_watching_one_is_read_as_live(self):
        _, given = self._replay("Rohan", "Rohan", mac_body=False)
        self.assertEqual({item[:2] for item in given}, {(self.KREO, "right")})

    def test_who_a_camera_named_is_written_and_read_back(self):
        with tempfile.TemporaryDirectory() as folder:
            recorder = SessionRecorder(Path(folder) / "take", {"format": "gesture-control-recording", "version": 2,
                                                                "camera": {"width": 640, "height": 480},
                                                                "display": {"x": 0, "y": 0, "width": 1, "height": 1}})
            recorder.person(5, "Rohan")
            recorder.person(9, None)
            recorder.close()
            self.assertEqual(load(Path(folder) / "take").events, (Seen(5, "Rohan"), Seen(9, None)))

    def test_the_report_says_which_takes_had_both_cameras(self):
        text = report([Run("rw05", "RW05", 120.0, E_SIM, ((8.0, "collapse"),), 53.0, cameras=2)])
        self.assertIn("| rw05 (2 cameras) | RW05", text)


class Gate(unittest.TestCase):
    def _scene(self, folder):
        contacts = Path(folder) / "contacts.json"
        contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
        return assist.SandboxAssist(SimulatedSender(), Path(folder) / "log", contacts, lab=False)

    def _hold(self, scene):
        for second in range(0, 60):
            scene.step(second, armed=True, present=True, collapse=True, shaking=False)

    def test_production_ignores_the_drop_rule_until_it_is_promoted(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = self._scene(folder)
            for second in range(0, 60):
                scene.step(second, armed=True, present=True, collapse=False, shaking=False, drop=True)
            self.assertEqual(scene.phase, "idle")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(assist, "PROMOTED_RULES", ("drop",)):
            scene = self._scene(folder)
            said = [scene.step(second, armed=True, present=True, collapse=False, shaking=False, drop=True)
                    for second in range(0, 5)]
            self.assertIn(["You went down suddenly. Are you okay? Do you need help?"], said)

    def test_production_ignores_a_rule_until_the_owner_promotes_it(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = self._scene(folder)
            self._hold(scene)
            self.assertEqual(scene.phase, "idle")
            self.assertEqual(scene.sign("help_signal", 61), [])
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(assist, "PROMOTED_RULES", ("collapse", "signs")):
            scene = self._scene(folder)
            self._hold(scene)
            self.assertNotEqual(scene.phase, "idle")
            self.assertTrue(scene._incident is None or not scene._incident.startswith("lab-"))


if __name__ == "__main__":
    unittest.main()
