import io
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from v0_harness import CLICK, OPEN, Hands, hand, run_v0, script

from gesture_control.lab import ObjectPose, _Grab, _transform
from gesture_control.recording import load
from gesture_control.replay import differences, main as replay_main, replay


def pair(a=(0.36, 0.50), b=(0.64, 0.50), *, pinches=(False, False)):
    return Hands([(label, hand(at=point, **(CLICK if pinched else OPEN)))
                  for label, point, pinched in zip(("Left", "Right"), (a, b), pinches)])


def events(run):
    return [event for result in run.results for event in result.lab.events]


class TwoHandLabTests(unittest.TestCase):
    def test_similarity_transform_preserves_grab_anchor(self):
        initial = ObjectPose((0.40, 0.55))
        grab = _Grab(((0.40, 0.40), (0.60, 0.40)), initial)
        moved = _transform(grab, ((0.60, 0.30), (0.60, 0.60)))
        self.assertAlmostEqual(moved.scale, 1.5)
        self.assertAlmostEqual(moved.angle, math.pi / 2)
        self.assertAlmostEqual(moved.center[0], 0.375)
        self.assertAlmostEqual(moved.center[1], 0.30)

    def test_transform_freezes_on_loss_and_replays(self):
        joined = pair(pinches=(True, True))
        shifted = pair((0.34, 0.34), (0.72, 0.57), pinches=(True, True))
        late = pair((0.30, 0.35), (0.78, 0.61), pinches=(True, True))
        frames = script((10, pair()), (10, joined), (20, shifted),
                        (5, Hands([shifted[0]])), (20, late), (15, pair()))
        with tempfile.TemporaryDirectory() as folder:
            run = run_v0(frames, argv=["--two-hand-lab", "--control-on", "--analyze", "take"],
                         recordings_dir=folder)
            self.assertEqual(run.events, [])
            self.assertEqual([event.name for event in events(run)], ["transform_started", "tracking_interrupted"])
            before, after = run.results[39].lab.object_pose, run.results[-1].lab.object_pose
            self.assertGreater(before.scale, 1.15)
            self.assertGreater(before.angle, 0.2)
            self.assertEqual(before, after)
            take = Path(folder) / "take"
            self.assertEqual(differences(replay(load(take))), [])
            self.assertIn("Final square", (take / "analysis.md").read_text())

    def test_adjust_changes_scale_while_anchor_stays_fixed(self):
        a, b = (0.45, 0.50), (0.80, 0.70)
        frames = script((10, pair(a, b)), (12, pair(a, b, pinches=(True, True))),
                        (20, pair(a, (0.80, 0.45), pinches=(True, True))), (8, pair(a, b)))
        run = run_v0(frames, argv=["--two-hand-lab", "adjust"])
        pose = run.results[-1].lab.object_pose
        self.assertEqual(pose.center, (0.5, 0.5))
        self.assertGreater(pose.scale, 1.2)
        self.assertEqual([event.name for event in events(run)], ["adjust_started", "adjust_finished"])

    def test_frame_requires_both_open_and_does_not_commit_after_loss(self):
        a, b = (0.24, 0.26), (0.73, 0.76)
        held = pair(a, b, pinches=(True, True))
        frames = script((10, pair(a, b)), (10, held), (4, Hands([held[0]])),
                        (20, pair(a, b)), (10, held), (7, pair(a, b, pinches=(False, True))),
                        (8, pair(a, b)))
        run = run_v0(frames, argv=["--two-hand-lab", "frame"])
        self.assertIsNone(run.results[-9].lab.selected)
        self.assertIsNotNone(run.results[-1].lab.selected)
        self.assertEqual([event.name for event in events(run)],
                         ["frame_started", "tracking_interrupted", "frame_started", "region_selected"])

    def test_aim_only_clicks_on_secondary_pinch(self):
        frames = script((12, pair()), (8, pair(pinches=(True, False))), (8, pair()),
                        (12, pair(pinches=(False, True))), (10, pair()))
        run = run_v0(frames, argv=["--control-on", "--two-hand-lab", "aim"])
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertGreater(run.of("down")[0].frame, 27)
        self.assertEqual([event.name for event in events(run)], ["aim_confirmed"])
        self.assertEqual(run_v0(frames, argv=["--two-hand-lab", "aim"]).events, [])

    def test_coordination_reports_camera_frame_lag_and_no_system_output(self):
        frames = script((10, pair()), (5, pair(pinches=(True, False))),
                        (6, pair(pinches=(False, True))), (8, pair()))
        with tempfile.TemporaryDirectory() as folder:
            run = run_v0(frames, argv=["--observe", "--two-hand-lab", "coordination", "--analyze", "taps"],
                         recordings_dir=folder)
            self.assertEqual(run.events, [])
            taps = events(run)
            self.assertEqual([event.name for event in taps], ["tap", "tap", "tap_pair"])
            self.assertEqual(taps[-1].tracks, ("hand_0", "hand_1"))
            self.assertAlmostEqual(taps[-1].lag_ms, 1000 / 6, places=4)
            report = (Path(folder) / "taps" / "analysis.md").read_text()
            self.assertIn("1 paired tap events and 0 unpaired taps", report)
            self.assertIn("led `hand_1` by 167 ms", report)
            output = io.StringIO()
            with redirect_stdout(output):
                replay_main([str(Path(folder) / "taps"), "--events", "--verify"])
            self.assertIn("Lab tap pair (hand_0, hand_1) · 167 ms apart", output.getvalue())

    def test_coordination_identifies_the_moving_and_steady_hands(self):
        def moving(i):
            return pair((0.36 + i * 0.02, 0.5), (0.72, 0.5))

        frames = script((10, pair((0.36, 0.5), (0.72, 0.5))), (10, moving))
        run = run_v0(frames, argv=["--observe", "--two-hand-lab", "coordination"])
        self.assertEqual([(event.name, event.tracks) for event in events(run)],
                         [("independent_motion", ("hand_0", "hand_1"))])
