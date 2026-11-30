import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_v3_dictation_analysis import dictation_commands, dictation_pose
from v0_harness import CLICK, OPEN, SCROLL, Hands, hand, run_v0, script

from gesture_control import dictation, edits, recording, replay
from gesture_control.dual_pinch import ClipTransform
from gesture_control.interaction import DictationShortcut


class _EditsOutput:
    token = 1

    def send(self, command, token=None):
        pass

    def close(self):
        pass


def _pair(a=(0.30, 0.50), b=(0.67, 0.50), index=(1.0, 1.0)):
    return Hands([("Left", hand(at=a, index=index[0])), ("Right", hand(at=b, index=index[1]))])


def _run(frames, *arguments, **kwargs):
    with mock.patch.object(edits, "EditsTransformOutput", _EditsOutput):
        return run_v0(frames, argv=["--control-on", "--two-hand-transform", *arguments], **kwargs)


def _transforms(run):
    return [command for frame in run.results for command in frame.commands
            if isinstance(command, ClipTransform)]


class DesktopTransformTests(unittest.TestCase):
    def test_wispr_fist_read_does_not_interrupt_supporting_hand_scroll(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        palms = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])

        def scroll(frame):
            return Hands([palms[0], ("Right", hand(at=(0.75, 0.38 + frame * 0.012), **SCROLL))])

        frames = script((15, palms), (22, scroll), (8, palms))
        original_pose = dictation._pose

        def one_noisy_read(observation, width, height):
            if observation.handedness_label == "Right" and 100.70 <= observation.source_timestamp_ns / 1e9 <= 100.76:
                return "fist"
            return original_pose(observation, width, height)

        with mock.patch.object(dictation, "_pose", side_effect=one_noisy_read):
            combined = _run(frames, "--wispr-flow")
        baseline = run_v0(frames, argv=["--control-on"])
        self.assertTrue(baseline.of("scroll"))
        self.assertEqual(combined.of("scroll"), baseline.of("scroll"))
        self.assertEqual(dictation_commands(combined.results), [])

    def test_supporting_hand_can_dictate_with_desktop_transform_enabled(self):
        left, right = (0.25, 0.5), (0.75, 0.5)
        palms = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])
        fist = Hands([palms[0], ("Right", dictation_pose(right, fist=True))])
        result = _run(script((15, palms), (28, fist), (15, palms)), "--wispr-flow")
        self.assertEqual(dictation_commands(result.results),
                         [DictationShortcut("hand_1", True), DictationShortcut("hand_1", False)])
        self.assertEqual(_transforms(result), [])

    def test_one_hand_mouse_and_drag_match_v2(self):
        frames = script((16, hand(**OPEN)), (5, hand(**CLICK)), (5, hand(**OPEN)), (5, hand(**CLICK)),
                        (18, hand(**OPEN)), (15, hand(**CLICK, at=(0.58, 0.50))),
                        (12, hand(**OPEN)), (15, lambda i: hand(**SCROLL, at=(0.58, 0.45 + i / 120))),
                        (8, hand(**OPEN)))
        keys = {39: "d"}
        baseline = run_v0(frames, argv=["--control-on"], keys=keys)
        changed = _run(frames, keys=keys)
        self.assertEqual(changed.events, baseline.events)
        self.assertEqual(_transforms(changed), [])

    def test_open_second_hand_keeps_the_owners_double_click(self):
        frames = script((12, _pair()), (4, _pair(index=(0.1, 1.0))), (5, _pair()),
                        (4, _pair(index=(0.1, 1.0))), (6, _pair()))
        run = _run(frames)
        self.assertEqual(run.events, run_v0(frames, argv=["--control-on"]).events)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1), ("down", 2), ("up", 2)])

    def test_joint_pinch_scales_rotates_and_does_not_click(self):
        frames = script((12, _pair()), (2, _pair(index=(0.1, 0.33))), (12, _pair(index=(0.1, 0.1))),
                        (20, _pair((0.26, 0.35), (0.74, 0.62), index=(0.1, 0.1))), (8, _pair()))
        with tempfile.TemporaryDirectory() as folder:
            run = _run(frames, "--record", "edits", recordings_dir=folder)
            actions = _transforms(run)
            self.assertEqual(run.buttons, [])
            self.assertEqual(actions[0].phase, "begin")
            self.assertEqual(actions[-1].phase, "end")
            self.assertGreater(actions[-2].scale, 1.34)
            self.assertGreater(actions[-2].degrees, 15)
            take = recording.load(Path(folder) / "edits")
            self.assertEqual(replay.differences(replay.replay(take)), [])

    def test_loss_ends_once_and_a_still_closed_grip_does_not_click(self):
        closed = _pair(index=(0.1, 0.1))
        frames = script((12, _pair()), (12, closed), (5, Hands([closed[0]])), (4, closed), (12, _pair()))
        run = _run(frames)
        self.assertEqual([event.phase for event in _transforms(run) if event.phase != "update"], ["begin", "end"])
        self.assertEqual(run.buttons, [])

    def test_table_writes_absolute_values_against_the_starting_clip(self):
        ax = mock.Mock()
        ax.scalar.side_effect = lambda node, key: {"AXMinValue": 10, "AXMaxValue": 500}.get(key) if node == 1 else None
        ax.write.return_value = True
        target = SimpleNamespace(scale=1, rotation=2)
        result = edits._write_transform(ax, target, (120, -10), (120, -10), ClipTransform("update", 0.5, 30))
        self.assertEqual(result, (60, 20))
        self.assertEqual(ax.write.call_args_list, [mock.call(1, 60), mock.call(2, 20)])
