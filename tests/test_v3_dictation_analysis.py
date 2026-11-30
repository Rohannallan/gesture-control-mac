import tempfile
import unittest
from pathlib import Path
from unittest import mock

import Quartz
from v0_harness import Hands, OPEN, hand, run_v0, script

from gesture_control import output, recording, replay
from gesture_control.analysis import analyze
from gesture_control.interaction import DictationShortcut


def dictation_pose(at):
    points = hand(at=at)
    x, y, z = points[5]
    points[12] = points[0]  # middle finger curled
    points[20] = (x - 0.05, y - 0.12, z)  # little finger extended
    return points


def dictation_commands(run):
    return [command for result in run.results for command in result.commands
            if isinstance(command, DictationShortcut)]


class DictationAndRecording(unittest.TestCase):
    def test_either_hand_can_toggle_and_the_session_replays_exactly(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        calm = Hands([("Left", hand(at=left, **OPEN)), ("Right", hand(at=right, **OPEN))])
        left_pose = Hands([("Left", dictation_pose(left)), calm[1]])
        right_pose = Hands([calm[0], ("Right", dictation_pose(right))])
        frames = script((25, calm), (35, left_pose), (15, calm), (35, right_pose))
        with tempfile.TemporaryDirectory() as directory:
            run = run_v0(frames, argv=["--control-on", "--wispr-flow", "--analyze", "take"],
                         recordings_dir=directory)
            folder = Path(directory) / "take"
            self.assertEqual(dictation_commands(run), [DictationShortcut("hand_0"), DictationShortcut("hand_1")])
            self.assertEqual(run.buttons, [])
            self.assertEqual(replay.differences(replay.replay(recording.load(folder))), [])
            report = (folder / "analysis.md").read_text()
            self.assertIn("Dictation gestures** (2 total)", report)
            self.assertIn("Analyzed 110 processed camera frames", report)

    def test_short_hold_and_reappearing_in_pose_do_not_fire(self):
        neutral = hand()
        pose = dictation_pose((0.5, 0.5))
        frames = script((25, neutral), (12, pose), (3, None), (40, pose),
                        (15, neutral), (40, pose))
        result = run_v0(frames, argv=["--control-on", "--wispr-flow"])
        self.assertEqual(dictation_commands(result), [DictationShortcut("hand_0")])
        self.assertEqual(dictation_commands(run_v0(frames, argv=["--control-on"])), [])

    def test_both_hands_holding_the_pose_still_send_only_one_shortcut(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        calm = Hands([("Left", hand(at=left)), ("Right", hand(at=right))])
        both = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])
        result = run_v0(script((25, calm), (65, both)), argv=["--control-on", "--wispr-flow"])
        self.assertEqual(dictation_commands(result), [DictationShortcut("hand_0")])

    def test_pausing_control_during_a_hold_requires_a_fresh_gesture(self):
        neutral, pose = hand(), dictation_pose((0.5, 0.5))
        frames = script((25, neutral), (60, pose), (15, neutral), (35, pose))
        result = run_v0(frames, argv=["--control-on", "--wispr-flow"], shortcut={35, 55})
        self.assertEqual(dictation_commands(result), [DictationShortcut("hand_0")])
        firing_times = [frame.timestamp_ns for frame in result.results
                        if any(isinstance(command, DictationShortcut) for command in frame.commands)]
        self.assertGreater(firing_times[0], 103_000_000_000)

    def test_observation_mode_blocks_actions_and_keeps_annotations(self):
        frames = script((16, hand()), (30, dictation_pose((0.5, 0.5))))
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
