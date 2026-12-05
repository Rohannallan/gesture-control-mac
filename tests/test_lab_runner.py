"""Medical M4: the lab runner, the catalogue and the promotion gate."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gesture_control import assist, lab_runner
from gesture_control.lab_runner import Run, labelled, report, run
from gesture_control.recording import Frame, Heard, load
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
        self.assertEqual(by_hand, {"E04", "E05", "E06", "E09", "E10"})  # about the Mac, not the camera
        self.assertTrue({f"S{n}" for n in range(20)} <= set(CATALOGUE))  # the owner's S0–S19 (§21)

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
        self.assertIn("| rw01 | RW01 Faints forward onto the desk and stays | 90.0 s | E-SIM | OBS | none | none | **no** |", text)
        self.assertIn("Not recorded yet", text)
        self.assertIn("- E05: Wi-Fi down during an alert", text)
        self.assertIn("Emergencies no rule catches yet: RW02, RW04.", text)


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
