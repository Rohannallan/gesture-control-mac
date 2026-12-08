"""Where each camera sits (owner, 6 December 2026): a rule reads only the view it was set for.

The side take of 6 December (Kreo on his right, watching) raised "lean" for a forward fall: the
pose rules were all set from the front. From any other view, or a camera whose place he has not
said, they give nothing, never a wrong reading.
"""

import dataclasses
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from gesture_control import views
from gesture_control.assist import SandboxAssist
from gesture_control.config import FRONT_UPRIGHT, VIEW_MIN_READINGS, VIEW_SIDE_YAW_DEG
from gesture_control.lab_runner import run
from gesture_control.medical import MedicalWatch, combine, linked_flags
from gesture_control.recording import Frame, Placed, load
from gesture_control.replay import replay
from gesture_control.ruby import Command, CommandRequest, camera_place, camera_where, idle_place
from gesture_control.scenarios import OBS
from gesture_control.sender import SimulatedSender
from gesture_control.signals import (
    BodyDerivedSignals, BodyJoint, BodyObservation, DerivedSignalFrame, Landmark,
)

FIXTURES = Path(__file__).parent / "fixtures" / "recordings"
FPS = 10


def _body(stamp, y=0.6, *, side=False):
    """Shoulders in the picture at height `y`, and in 3D: level and square to the camera, or turned
    away from it as from a side camera."""
    picture = (BodyJoint("left_shoulder", Landmark(0.65, y, 0.0)), BodyJoint("right_shoulder", Landmark(0.35, y, 0.0)))
    depth = 0.15 if side else 0.0
    world = (BodyJoint("left_shoulder", Landmark(0.15, -0.4, -depth)),
             BodyJoint("right_shoulder", Landmark(-0.15 if not side else 0.0, -0.4, depth)))
    return BodyObservation(stamp, picture, True, world)


def _frame(stamp, *, tilt=0.0, y=0.6, face=True, side=False):
    """One camera reading and its derived frame: someone sitting, shoulders tilted `tilt` degrees."""
    body = BodyDerivedSignals(0, 0, shoulder_tilt_deg=tilt, arms_raised=False, shoulders_visible=True,
                              hips_visible=False, head_rise_widths=0.6, head_offset_widths=0.0,
                              shoulder_span=0.5, shoulder_mid_y=y)
    raw = SimpleNamespace(head=SimpleNamespace(valid=True, face_mesh=None, face_landmarks=None) if face else None,
                          hands=(), body=_body(stamp, y, side=side), camera=SimpleNamespace(width=640, height=480))
    return raw, DerivedSignalFrame(1, stamp, (), None, None, None, body)


def _lab(folder):
    contacts = Path(folder) / "contacts.json"
    contacts.write_text('{"name": "Rohan"}', encoding="utf-8")
    return SandboxAssist(SimulatedSender(), Path(folder) / "log", contacts, lab=True)


def _watch(view, frames, upright=None, also=None):
    """Run (seconds, frame keywords) through the lab scene from a camera at `view`."""
    medical = MedicalWatch()
    with tempfile.TemporaryDirectory() as folder:
        scene = _lab(folder)
        scene.observations = medical.observations
        now = 0.0
        for seconds, keywords in frames:
            for _ in range(int(seconds * FPS)):
                raw, derived = _frame(int(now * 1e9), **keywords)
                medical.frame(scene, now, raw, derived, armed=True, view=view, upright=upright, also=also)
                now += 1 / FPS
        return scene, medical


_FINE = {"present": True, "collapse": False, "shaking": False, "arms": False, "lean": False, "drop": False,
         "recovered": True}


class RulesReadTheirOwnView(unittest.TestCase):
    def test_tilted_shoulders_start_a_check_in_only_from_the_front(self):
        scene, _ = _watch("front", [(6, {"tilt": 20.0})])
        self.assertEqual((scene.phase, scene.drill), ("checkin", "lean"))
        for view in ("right", "left", "high", None):
            with self.subTest(view=view):
                scene, medical = _watch(view, [(6, {"tilt": 20.0})])
                self.assertEqual(scene.phase, "idle")
                # Unavailable, never "clear": the sign was not measured.
                self.assertIn(medical.observations.state("shoulders_tilted").state, ("missing", "not_evaluated"))
                self.assertTrue(medical.observations.in_view)  # someone is there; that still counts

    def test_a_sudden_drop_counts_only_from_the_front(self):
        fall = [(3, {"y": 0.6}), (10, {"y": 0.8, "face": False})]
        scene, _ = _watch("front", fall)
        self.assertEqual((scene.phase, scene.drill), ("checkin", "drop"))
        scene, medical = _watch("right", fall)
        self.assertEqual(scene.phase, "idle")
        self.assertFalse(medical.drop.down)

    def test_no_posture_is_named_from_a_side_view(self):
        _, medical = _watch("front", [(3, {})])
        self.assertEqual(medical.posture.posture, "sitting")
        _, medical = _watch("right", [(3, {})])
        self.assertIsNone(medical.posture.posture)


class EitherCamera(unittest.TestCase):
    def test_a_fall_seen_by_one_camera_counts_when_the_other_reads_fine(self):
        fallen = {**_FINE, "lean": True}
        self.assertTrue(combine([fallen, _FINE])["lean"])
        self.assertFalse(combine([_FINE, fallen])["drop"])
        self.assertTrue(combine([fallen, None])["lean"])  # the other camera is not this person: it does not vote
        self.assertTrue(combine([_FINE, {**_FINE, "present": False}])["present"])
        self.assertFalse(combine([None, None])["present"])

    def test_the_other_camera_counts_only_when_it_confirms_the_same_person(self):
        rohan = SimpleNamespace(state="named", name="Rohan")
        self.assertEqual(linked_flags(_FINE, rohan, "Rohan"), _FINE)
        self.assertIsNone(linked_flags(_FINE, SimpleNamespace(state="named", name="Amma"), "Rohan"))
        self.assertIsNone(linked_flags(_FINE, SimpleNamespace(state="unknown", name=None), "Rohan"))
        self.assertIsNone(linked_flags(_FINE, rohan, None))
        self.assertIsNone(linked_flags(None, rohan, "Rohan"))

    def test_a_linked_cameras_lean_starts_the_check_in_and_its_all_clear_does_not_stop_one(self):
        self.assertEqual(_watch("front", [(6, {"tilt": 0.0})], also={**_FINE, "lean": True})[0].phase, "checkin")
        self.assertEqual(_watch("front", [(6, {"tilt": 20.0})], also=_FINE)[0].phase, "checkin")


class Calibration(unittest.TestCase):
    def test_a_tilt_is_read_from_his_own_upright(self):
        # 13 degrees is past LEAN_TILT_DEG (12) as read. Sitting upright at 5 degrees on this camera,
        # it is 9.5 from the front upright the rule was set at: no lean.
        tilted = {**FRONT_UPRIGHT, "shoulder_tilt_deg": 5.0}
        self.assertEqual(_watch("front", [(6, {"tilt": 13.0})])[0].phase, "checkin")
        self.assertEqual(_watch("front", [(6, {"tilt": 13.0})], upright=tilted)[0].phase, "idle")
        # 9 degrees the other way, read from that upright, is 12.5: past it.
        self.assertEqual(_watch("front", [(6, {"tilt": -9.0})], upright=tilted)[0].phase, "checkin")

    def test_shifting_moves_only_a_copy_for_the_rules(self):
        _, derived = _frame(0, tilt=13.0)
        upright = {"shoulder_tilt_deg": 5.0, "head_offset_widths": 0.1, "head_rise_widths": 0.5}
        moved = views.shifted(derived, upright)
        self.assertAlmostEqual(moved.body.shoulder_tilt_deg, 13.0 - (5.0 - FRONT_UPRIGHT["shoulder_tilt_deg"]))
        self.assertAlmostEqual(moved.body.head_rise_widths, 0.6 - (0.5 - FRONT_UPRIGHT["head_rise_widths"]))
        self.assertEqual(derived.body.shoulder_tilt_deg, 13.0)  # the frame itself is untouched
        self.assertIs(views.shifted(derived, None), derived)

    def test_a_look_needs_enough_readings_and_keeps_the_middle(self):
        look = views.Look("kreo", 0.0, person="Rohan")
        for n in range(VIEW_MIN_READINGS - 1):
            raw, derived = _frame(n, tilt=2.0, side=True)
            look.add(raw.body, derived.body)
        self.assertIsNone(look.upright())
        self.assertIsNone(look.yaw())
        raw, derived = _frame(99, tilt=2.0, side=True)
        look.add(raw.body, derived.body)
        self.assertEqual(look.upright()["shoulder_tilt_deg"], 2.0)
        self.assertEqual(views.looks(look.yaw()), "side")

    def test_each_person_has_their_own_per_camera_and_forgetting_deletes_it(self):
        store = {}
        fake = SimpleNamespace(load=lambda name: store.get(name, {}),
                               save=lambda name, uprights: store.__setitem__(name, uprights),
                               forget=lambda name: store.pop(name, None))
        kept = views.Uprights(fake, ["Rohan", "Amma"])
        kept.keep("Rohan", "kreo", dict(FRONT_UPRIGHT))
        self.assertEqual(kept.of("Rohan", "kreo"), FRONT_UPRIGHT)
        self.assertIsNone(kept.of("Rohan", "mac"))
        self.assertIsNone(kept.of("Amma", "kreo"))  # never another person's
        self.assertIsNone(kept.of(None, "kreo"))  # nobody named: none
        kept.forget("Rohan")
        self.assertIsNone(kept.of("Rohan", "kreo"))

    def test_the_keychain_keeps_only_whole_known_entries(self):
        stored = json.dumps({"kreo": dict(FRONT_UPRIGHT), "mac": {"shoulder_tilt_deg": 1.0}, "canon": dict(FRONT_UPRIGHT)})
        with mock.patch.object(views, "keychain_read", return_value=stored):
            self.assertEqual(views.KeychainUprights().load("Rohan"), {"kreo": FRONT_UPRIGHT})
        with mock.patch.object(views, "keychain_read", return_value="not json"):
            self.assertEqual(views.KeychainUprights().load("Rohan"), {})


class Places(unittest.TestCase):
    def test_a_place_is_kept_per_camera_and_a_bad_file_means_none(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "views.json"
            self.assertEqual(views.views(path), {})
            views.place("kreo", "right", path)
            views.place("mac", "front", path)
            self.assertEqual(views.views(path), {"kreo": "right", "mac": "front"})
            views.place("kreo", None, path)
            self.assertEqual(views.views(path), {"mac": "front"})
            path.write_text('{"kreo": "under the desk", "canon": "front"}')
            self.assertEqual(views.views(path), {})

    def test_old_recordings_from_the_macs_only_camera_were_front_and_others_are_unknown(self):
        self.assertEqual(views.recorded_view("camera:0"), "front")
        self.assertEqual(views.recorded_view("v1-recording"), "front")
        self.assertIsNone(views.recorded_view("camera:Kreo Owl Camera"))
        self.assertIsNone(views.recorded_view("camera:MacBook Air Camera"))  # since the Kreo: could be anywhere

    def test_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(views, "VIEWS_PATH", Path(folder) / "v.json"), \
                mock.patch("builtins.print"):
            self.assertEqual(views.main(["kreo", "right"]), 0)
            self.assertEqual(views.views(), {"kreo": "right"})
            self.assertEqual(views.main(["kreo", "under"]), 2)
            self.assertEqual(views.main(["kreo", "--clear"]), 0)
            self.assertEqual(views.views(), {})


class TheCheck(unittest.TestCase):
    def test_shoulder_yaw_tells_a_side_view_from_a_front_one(self):
        self.assertLess(views.shoulder_yaw(_body(0)), 1.0)
        self.assertGreater(views.shoulder_yaw(_body(0, side=True)), VIEW_SIDE_YAW_DEG)
        self.assertIsNone(views.shoulder_yaw(BodyObservation(0, (), True)))  # no 3D: no answer
        self.assertIsNone(views.looks(None))

    def test_ruby_asks_when_unplaced_or_when_what_she_sees_disagrees(self):
        side, front = VIEW_SIDE_YAW_DEG + 10, VIEW_SIDE_YAW_DEG - 10
        self.assertIn("looks like a side view", views.check_words("kreo", None, side))
        self.assertIn("I don't know where the Kreo webcam is", views.check_words("kreo", None, None))
        self.assertIn("left or your right", views.check_words("kreo", "front", side))
        self.assertIn("Is it in front of you?", views.check_words("kreo", "right", front))
        self.assertIsNone(views.check_words("kreo", "right", side))
        self.assertIsNone(views.check_words("mac", "front", front))
        self.assertIsNone(views.check_words("kreo", "high", side))  # a corner can look either way
        self.assertIsNone(views.check_words("kreo", "front", None))  # nothing seen: nothing to say


class Hearing(unittest.TestCase):
    def test_she_hears_where_a_camera_is(self):
        for phrase, heard in (("the kreo is on my right", ("kreo", "right")), ("kreo is on the left", ("kreo", "left")),
                              ("the mac s camera is in front of me", ("mac", "front")),
                              ("the webcam is high in the corner", ("kreo", "high")),
                              ("the kreo is not on my right", None), ("the kreo is on", None)):
            with self.subTest(phrase=phrase):
                self.assertEqual(camera_place(phrase), heard)
        self.assertEqual(camera_where("where is the kreo"), "kreo")
        self.assertIsNone(camera_where("where is my phone"))

    def test_with_nothing_running_the_place_is_kept_and_said(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(views, "VIEWS_PATH", Path(folder) / "v.json"):
            said = idle_place(CommandRequest(Command.CAMERA_PLACE, 1, argument="kreo:right"))
            self.assertIn("the Kreo webcam is on your right", said)
            self.assertIn("won't read your posture through it", said)
            self.assertEqual(views.views(), {"kreo": "right"})
            said = idle_place(CommandRequest(Command.CAMERA_WHERE, 2))
            self.assertIn("haven't told me where the Mac's camera is", said)


class Recorded(unittest.TestCase):
    def _take(self, *placed):
        take = load(FIXTURES / "index_pinch_front_a.jsonl")
        first = next(event for event in take.events if isinstance(event, Frame)).raw.processed_timestamp_ns
        return dataclasses.replace(take, events=(*placed, *take.events)), first

    def test_a_place_is_written_and_read_back_and_the_cursor_replay_ignores_it(self):
        from gesture_control.recording import SessionRecorder
        with tempfile.TemporaryDirectory() as folder:
            recorder = SessionRecorder(Path(folder) / "take", {"format": "gesture-control-recording", "version": 2,
                                                                "camera": {"width": 640, "height": 480},
                                                                "display": {"x": 0, "y": 0, "width": 1, "height": 1}})
            recorder.place(5, "right", dict(FRONT_UPRIGHT))
            recorder.close()
            with gzip.open(Path(folder) / "take" / "signals.jsonl.gz", "rt") as signals:
                self.assertEqual(json.loads(signals.readline())["record_type"], "camera_place")
            self.assertEqual(load(Path(folder) / "take").events, (Placed(5, "right", FRONT_UPRIGHT),))
        take, first = self._take(Placed(0, "right"))
        plain, _ = self._take()
        self.assertEqual([step.commands for step in replay(take)], [step.commands for step in replay(plain)])

    def test_the_lab_runner_gives_the_rules_the_recorded_place(self):
        given = []

        def frame(self_, scene, now, raw, derived, *, armed, view, upright=None, person=None, also=None):
            given.append((view, upright))
            return []

        plain, _ = self._take()
        with mock.patch.object(MedicalWatch, "frame", frame):
            self.assertEqual(run(plain, "take", "D24").outcome, OBS)
            self.assertEqual({view for view, _ in given}, {"front"})  # V1: the Mac's only camera, from the front
            given.clear()
            middle = len(plain.events) // 2
            moved = dataclasses.replace(plain, events=(*plain.events[:middle], Placed(0, "right", dict(FRONT_UPRIGHT)),
                                                       *plain.events[middle:]))
            run(moved, "take", "D24")
        self.assertEqual(given[0], ("front", None))
        self.assertEqual(given[-1], ("right", FRONT_UPRIGHT))
        given.clear()
        with mock.patch.object(MedicalWatch, "frame", frame):
            run(self._take(Placed(0, None))[0], "take", "D24")
        self.assertEqual({view for view, _ in given}, {None})  # said to be unknown: never guessed front


if __name__ == "__main__":
    unittest.main()
