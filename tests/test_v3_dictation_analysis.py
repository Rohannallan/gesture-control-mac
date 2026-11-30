import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import Quartz
from v0_harness import Hands, hand, run_v0, script

from gesture_control import output, recording, replay
from gesture_control.analysis import SessionAnalysis, analyze, latest_spoken_summary
from gesture_control.interaction import DictationShortcut


def dictation_pose(at=(0.5, 0.5), *, fist=False):
    points = hand(at=at)
    x, y, z = points[5]
    joints = ((0, 0), (0, -0.055), (0.015, -0.015), (0.01, 0.02)) if fist else (
        (0, 0), (0, -0.05), (0, -0.10), (0, -0.15))
    for finger, base in enumerate((5, 9, 13, 17)):
        for index, (dx, dy) in enumerate(joints):
            points[base + index] = (x + finger * 0.025 + dx, y + dy, z)
    if fist:
        points[4] = points[12]  # an apparent scroll pinch must be suppressed on the fist
    return points


def dictation_commands(results):
    return [command for result in results for command in result.commands
            if isinstance(command, DictationShortcut)]


class ActivityReview(unittest.TestCase):
    def test_ranked_review_uses_pose_changes_and_records_tracking_interruptions(self):
        session = SessionAnalysis({})
        session.origin = 0
        events = ((1, 1, 0, "transform_started"), (3, 2, 30, "transform_finished"),
                  (4, 2, 30, "transform_started"), (5, 1, 0, "tracking_interrupted"))
        for seconds, scale, degrees, event in events:
            session._lab({"mode": "transform", "object_pose": {
                "scale": scale, "angle": math.radians(degrees), "center": [0.5, 0.5]},
                "events": [{"name": event, "tracks": ["hand_0", "hand_1"]}]}, seconds * 1_000_000_000)
        report = "\n".join(session._activity_review())
        self.assertIn("You started 2 square transforms and finished 1", report)
        self.assertIn("+1.00 s to +3.00 s", report)
        self.assertIn("1.00× → 2.00× (+100%). Net rotation +30°.", report)
        self.assertIn("+4.00 s to +5.00 s", report)
        self.assertIn("interrupted before a normal finish", report)


class SpokenSessionReview(unittest.TestCase):
    def test_uses_latest_finished_report_and_skips_active_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, completed, stamp in (("previous", True, 100), ("last", True, 200), ("active", False, 300)):
                folder = root / name
                folder.mkdir()
                manifest = {"format": recording.FORMAT, "version": recording.VERSION}
                if completed:
                    manifest["frames"] = 30
                    (folder / "analysis.md").write_text(f"# Test\n\n## Spoken summary\n\nReview {name}.\n\n## Other")
                manifest_path = folder / recording.MANIFEST
                manifest_path.write_text(json.dumps(manifest))
                os.utime(manifest_path, (stamp, stamp))
                (folder / recording.SIGNALS).touch()
            self.assertEqual(latest_spoken_summary(root), ("Review last.", root / "last" / "analysis.md"))

    def test_saved_signals_can_generate_a_report_when_asked(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "take"
            frames = script((12, hand()))
            run_v0(frames, argv=["--control-on", "--record", "take"], recordings_dir=directory)
            self.assertFalse((folder / "analysis.md").exists())
            summary, report = latest_spoken_summary(directory)
            self.assertIn("pointer moves", summary)
            self.assertEqual(report, folder / "analysis.md")
            self.assertIn(summary, report.read_text())
            self.assertEqual(latest_spoken_summary(directory), (summary, report))

class DictationAndRecording(unittest.TestCase):
    def test_either_hand_can_start_and_its_open_palm_stops(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        palms = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])
        left_fist = Hands([("Left", dictation_pose(left, fist=True)), palms[1]])
        right_fist = Hands([palms[0], ("Right", dictation_pose(right, fist=True))])
        frames = script((15, palms), (30, left_fist), (15, palms), (30, right_fist), (15, palms))
        with tempfile.TemporaryDirectory() as directory:
            run = run_v0(frames, argv=["--control-on", "--wispr-flow", "--analyze", "take"],
                         recordings_dir=directory)
            folder = Path(directory) / "take"
            self.assertEqual(dictation_commands(run.results), [DictationShortcut("hand_0", True), DictationShortcut("hand_0", False),
                                                       DictationShortcut("hand_1", True), DictationShortcut("hand_1", False)])
            self.assertEqual(run.buttons, [])
            self.assertEqual(run.scroll_total, 0)
            self.assertEqual(replay.differences(replay.replay(recording.load(folder))), [])
            report = (folder / "analysis.md").read_text()
            self.assertIn("Dictation gestures** (4 total)", report)
            self.assertIn("`hand_1` released Fn.", report)

    def test_short_hold_and_reappearing_in_fist_do_not_press_fn(self):
        palm, fist = dictation_pose(), dictation_pose(fist=True)
        frames = script((15, palm), (6, fist), (3, None), (25, fist),
                        (12, palm), (25, fist), (12, palm))
        result = run_v0(frames, argv=["--control-on", "--wispr-flow"])
        self.assertEqual(dictation_commands(result.results), [DictationShortcut("hand_0", True), DictationShortcut("hand_0", False)])
        self.assertEqual(dictation_commands(run_v0(frames, argv=["--control-on"]).results), [])

    def test_both_fists_hold_only_one_key_and_the_other_palm_cannot_release_it(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        palms = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])
        both = Hands([("Left", dictation_pose(left, fist=True)), ("Right", dictation_pose(right, fist=True))])
        left_only = Hands([both[0], palms[1]])
        result = run_v0(script((15, palms), (25, both), (30, left_only), (10, palms)),
                        argv=["--control-on", "--wispr-flow"])
        self.assertEqual(dictation_commands(result.results), [DictationShortcut("hand_0", True), DictationShortcut("hand_0", False)])
        self.assertEqual(dictation_commands(result.results[:70]), [DictationShortcut("hand_0", True)])

    def test_tracking_loss_debounces_and_releases_only_once(self):
        palm, fist = dictation_pose(), dictation_pose(fist=True)
        for lost in (None, hand()):
            with self.subTest(hand_still_visible=lost is not None):
                frames = script((15, palm), (25, fist), (5, None), (20, fist), (30, lost), (25, fist))
                result = run_v0(frames, argv=["--control-on", "--wispr-flow"])
                self.assertEqual(dictation_commands(result.results),
                                 [DictationShortcut("hand_0", True), DictationShortcut("hand_0", False)])
                self.assertEqual(dictation_commands(result.results[65:95]), [DictationShortcut("hand_0", False)])

    def test_pause_and_shutdown_release_fn_once(self):
        palm, fist = dictation_pose(), dictation_pose(fist=True)
        frames = script((15, palm), (40, fist))
        for shortcut in ((), (41, 47)):
            with self.subTest(shortcut=shortcut):
                with mock.patch.object(output, "_dictation_events", wraps=output._dictation_events) as sent:
                    run_v0(frames, argv=["--control-on", "--wispr-flow"], shortcut=shortcut)
                self.assertEqual(sent.call_args_list, [mock.call(True), mock.call(False)])

    def test_observation_mode_blocks_actions_and_keeps_annotations(self):
        frames = script((16, dictation_pose()), (30, dictation_pose(fist=True)))
        with tempfile.TemporaryDirectory() as directory:
            run = run_v0(frames, keys={1: "m", 3: "v", 5: "i"}, shortcut={2},
                         argv=["--observe", "--analyze", "take"], recordings_dir=directory)
            folder = Path(directory) / "take"
            self.assertEqual(run.events, [])
            report = analyze(folder)
            self.assertIn("voluntary_movement", report)
            self.assertIn("involuntary_movement", report)
            self.assertIn("The pipeline produced no commands", report)
            self.assertIn("leaves unlabeled movement open to interpretation", report)

    def test_the_system_output_posts_a_complete_fn_space_chord(self):
        events = []
        with mock.patch.object(Quartz, "CGEventPost", lambda tap, event: events.append(event)):
            output.QuartzMouseOutput.send(None, DictationShortcut("hand_0"))
        posted = [(Quartz.CGEventGetType(e),
                   Quartz.CGEventGetIntegerValueField(e, Quartz.kCGKeyboardEventKeycode),
                   Quartz.CGEventGetFlags(e)) for e in events]
        fn = Quartz.kCGEventFlagMaskSecondaryFn
        self.assertEqual(posted, [(Quartz.kCGEventFlagsChanged, 0x3F, fn),
                                  (Quartz.kCGEventKeyDown, 0x31, fn),
                                  (Quartz.kCGEventKeyUp, 0x31, fn),
                                  (Quartz.kCGEventFlagsChanged, 0x3F, 0)])

    def test_fist_and_palm_post_only_fn_down_and_up(self):
        events = []
        with mock.patch.object(Quartz, "CGEventPost", lambda tap, event: events.append(event)):
            output.QuartzMouseOutput.send(None, DictationShortcut("hand_0", True))
            output.QuartzMouseOutput.send(None, DictationShortcut("hand_0", False))
        posted = [(Quartz.CGEventGetType(e),
                   Quartz.CGEventGetIntegerValueField(e, Quartz.kCGKeyboardEventKeycode),
                   Quartz.CGEventGetFlags(e)) for e in events]
        self.assertEqual(posted, [(Quartz.kCGEventFlagsChanged, 0x3F, Quartz.kCGEventFlagMaskSecondaryFn),
                                  (Quartz.kCGEventFlagsChanged, 0x3F, 0)])
