"""Head tracking: the pose maths, its age, and that it can fail without touching hand control."""

import math
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from mediapipe.tasks.python import vision

import v0_harness as h
from v0_harness import CLICK, OPEN, ROOT, config, hand, live, script

from gesture_control import derive, perception, recording
from gesture_control.head import LatestHead
from gesture_control.mapping import Display
from gesture_control.pipeline import Pipeline
from gesture_control.signals import HeadObservation, Landmark, to_ns

DISPLAY = Display(0.0, 0.0, 1000.0, 800.0)


def rotation(yaw=0.0, pitch=0.0, roll=0.0, scale=1.0):
    """MediaPipe-style 4x4 matrix (row by row) for a face turned by these angles, in degrees."""
    y, p, r = (math.radians(a) for a in (yaw, pitch, roll))
    turn = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    tip = np.array([[1, 0, 0], [0, math.cos(p), math.sin(p)], [0, -math.sin(p), math.cos(p)]])  # positive tips up
    tilt = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = scale * (turn @ tip @ tilt)
    m[:3, 3] = (1.0, 2.0, -40.0)  # where the face is; pose must not depend on it
    return tuple(float(v) for v in m.flatten())


def face(center=(0.5, 0.4), tall=0.30, wide=0.20):
    """The five kept landmarks for a face of this size (fractions of the frame), in FACE_KEY_POINTS order."""
    x, y = center
    return (Landmark(x, y, 0.0), Landmark(x, y - tall / 2, 0.0), Landmark(x, y + tall / 2, 0.0),
            Landmark(x - wide / 2, y, 0.0), Landmark(x + wide / 2, y, 0.0))


def head_at(t, **pose):
    size = {k: pose.pop(k) for k in ("center", "tall", "wide") if k in pose}
    return HeadObservation(to_ns(t), face(**size), rotation(**pose), True)


def frame(i, head, t0=10.0):
    raw = recording.v1_frame(i, to_ns(t0 + i / 30), 640, 480, hand(**OPEN))
    return raw.__class__(**{**raw.__dict__, "head": head, "head_inference_ms": 4.0 if head else None})


class Pose(unittest.TestCase):
    def test_facing_the_camera_squarely_is_zero(self):
        for got in derive.head_pose(rotation()):
            self.assertAlmostEqual(got, 0.0, places=9)

    def test_each_turn_is_read_on_its_own_axis(self):
        for name, index in (("yaw", 0), ("pitch", 1), ("roll", 2)):
            for angle in (-30.0, 12.5, 40.0):
                got = derive.head_pose(rotation(**{name: angle}))
                self.assertAlmostEqual(got[index], angle, places=6, msg=name)
                self.assertTrue(all(abs(got[i]) < 1e-6 for i in range(3) if i != index), (name, got))

    def test_which_way_is_positive(self):
        """Stated here so a live check has something exact to confirm or contradict."""
        forward_toward_image_right = rotation(yaw=20)
        self.assertGreater(forward_toward_image_right[2], 0)  # the face's forward axis has a rightward x part
        self.assertGreater(derive.head_pose(forward_toward_image_right)[0], 0)
        self.assertGreater(rotation(pitch=20)[6], 0)  # forward axis points upward
        self.assertGreater(derive.head_pose(rotation(pitch=20))[1], 0)

    def test_yaw_and_pitch_together(self):
        yaw, pitch, _ = derive.head_pose(rotation(yaw=25, pitch=-10))
        self.assertAlmostEqual(yaw, 25.0, places=6)
        self.assertAlmostEqual(pitch, -10.0, places=6)

    def test_the_matrix_scale_and_position_do_not_matter(self):
        for a, b in zip(derive.head_pose(rotation(yaw=15, pitch=5, roll=-8)), derive.head_pose(rotation(yaw=15, pitch=5, roll=-8, scale=3.7))):
            self.assertAlmostEqual(a, b, places=9)

    def test_facing_score_falls_in_a_straight_line_to_the_turned_away_angles(self):
        self.assertEqual(derive.facing_screen(0.0, 0.0), 1.0)
        self.assertAlmostEqual(derive.facing_screen(config.HEAD_YAW_AWAY_DEG / 2, 0.0), 0.5)
        self.assertAlmostEqual(derive.facing_screen(0.0, -config.HEAD_PITCH_AWAY_DEG / 4), 0.75)
        self.assertEqual(derive.facing_screen(config.HEAD_YAW_AWAY_DEG + 10, 0.0), 0.0)
        self.assertAlmostEqual(derive.facing_screen(config.HEAD_YAW_AWAY_DEG / 2, config.HEAD_PITCH_AWAY_DEG / 4), 0.5)  # the worse of the two


class DerivedHead(unittest.TestCase):
    def derived(self, *frames):
        deriver = derive.SignalDeriver()
        return [deriver.update(f) for f in frames]

    def test_no_head_tracking_gives_no_head_and_no_age(self):
        (d,) = self.derived(frame(0, None))
        self.assertEqual((d.head, d.head_age_ms), (None, None))

    def test_pose_centre_and_size_come_from_the_observation(self):
        (d,) = self.derived(frame(0, head_at(10.0, yaw=10, pitch=-5, roll=3, center=(0.6, 0.35), tall=0.5, wide=0.2)))
        self.assertAlmostEqual(d.head.yaw_deg, 10.0, places=6)
        self.assertAlmostEqual(d.head.pitch_deg, -5.0, places=6)
        self.assertAlmostEqual(d.head.roll_deg, 3.0, places=6)
        self.assertAlmostEqual(d.head.center_x, 0.6)
        self.assertAlmostEqual(d.head.center_y, 0.35)
        self.assertAlmostEqual(d.head.relative_distance, 2.0)  # the face is half the frame high: two frame heights per face
        self.assertAlmostEqual(d.head.facing_screen_confidence, 1 - 10 / config.HEAD_YAW_AWAY_DEG)

    def test_a_head_twice_as_far_reads_twice_the_distance_whichever_way_it_is_turned(self):
        near, far = head_at(10.0, tall=0.4, wide=0.3), head_at(10.0, tall=0.2, wide=0.15)
        turned = head_at(10.0, tall=0.4, wide=0.1)  # turning narrows the face; it has not moved away
        d = [self.derived(frame(0, o))[0].head.relative_distance for o in (near, far, turned)]
        self.assertAlmostEqual(d[1], 2 * d[0])
        self.assertAlmostEqual(d[2], d[0])

    def test_age_is_how_far_behind_the_frame_the_observation_is(self):
        old = head_at(10.0)
        got = [d.head_age_ms for d in self.derived(frame(0, old), frame(1, old), frame(3, old))]
        for age, want in zip(got, (0.0, 1000 / 30, 100.0)):
            self.assertAlmostEqual(age, want, places=3)

    def test_rates_come_from_two_different_observations(self):
        first, second = head_at(10.0, yaw=0, pitch=0, tall=0.4), head_at(10.1, yaw=5, pitch=-2, tall=0.2, wide=0.1)
        a, b, c = self.derived(frame(0, first), frame(3, second), frame(4, second))
        self.assertIsNone(a.head.angular_velocity_yaw)  # nothing to compare the first one with
        self.assertAlmostEqual(b.head.angular_velocity_yaw, 50.0, places=4)
        self.assertAlmostEqual(b.head.angular_velocity_pitch, -20.0, places=4)
        self.assertAlmostEqual(b.head.distance_velocity, (5.0 - 2.5) / 0.1, places=4)
        self.assertIs(c.head, b.head)  # the same observation again is not derived again

    def test_an_angle_that_wraps_is_a_small_turn(self):
        self.assertAlmostEqual(derive._turn(-179.0 - 179.0), 2.0)
        self.assertAlmostEqual(derive._turn(179.0 - -179.0), -2.0)

    def test_losing_the_face_removes_the_head_signals_but_not_the_hand(self):
        lost = HeadObservation(to_ns(10.1), None, None, False)
        a, b = self.derived(frame(0, head_at(10.0)), frame(3, lost))
        self.assertIsNotNone(a.head)
        self.assertIsNone(b.head)
        self.assertEqual(b.head_age_ms, 0.0)  # "no face" is itself fresh knowledge
        self.assertEqual(len(b.hands), 1)

    def test_a_stall_keeps_the_last_head_and_ages_it(self):
        deriver = derive.SignalDeriver()
        deriver.update(frame(0, head_at(10.0)))
        d = deriver.no_frame(to_ns(10.2))
        self.assertIsNotNone(d.head)
        self.assertAlmostEqual(d.head_age_ms, 200.0)


class FaceModel(unittest.TestCase):
    def make(self, found=True):
        points = [types.SimpleNamespace(x=0.001 * i, y=0.002 * i, z=-0.0001 * i) for i in range(478)]
        matrix = np.arange(16, dtype=np.float32).reshape(4, 4)
        result = types.SimpleNamespace(face_landmarks=[points] if found else [],
                                       facial_transformation_matrixes=[matrix] if found else [], face_blendshapes=[])
        self.fake = mock.Mock()
        self.fake.detect_for_video.return_value = result
        with mock.patch.object(vision.FaceLandmarker, "create_from_options", return_value=self.fake) as create:
            landmarker = perception.FaceLandmarker(Path("/models/face.task"))
        self.options = create.call_args.args[0]
        return landmarker

    def test_one_face_with_its_matrix_and_its_expression_scores(self):
        # Expression scores were off through V2. The medical scope (4 December 2026) brings eyes
        # and face geometry into the medical layer; the control path still never reads them
        # (test_the_cursor_and_control_never_read_expressions_or_eyes).
        self.make()
        self.assertEqual((self.options.num_faces, self.options.output_facial_transformation_matrixes,
                          self.options.output_face_blendshapes), (1, True, True))
        self.assertEqual(self.options.running_mode, vision.RunningMode.VIDEO)

    def test_a_face_comes_back_as_five_points_and_a_matrix(self):
        head = self.make().detect(np.zeros((48, 64, 3), np.uint8), 12.5)
        self.assertEqual((head.valid, head.source_timestamp_ns), (True, to_ns(12.5)))
        self.assertEqual([round(p.x, 6) for p in head.face_landmarks], [0.001, 0.010, 0.152, 0.234, 0.454])
        self.assertEqual(head.transform_4x4, tuple(float(i) for i in range(16)))

    def test_no_face_is_said_outright(self):
        head = self.make(found=False).detect(np.zeros((48, 64, 3), np.uint8), 12.5)
        self.assertEqual((head.valid, head.face_landmarks, head.transform_4x4), (False, None, None))

    def test_the_cursor_and_control_never_read_expressions_or_eyes(self):
        for name in ("derive", "intent", "head", "pipeline", "interaction", "gestures", "output"):
            text = (Path(ROOT) / "gesture_control" / f"{name}.py").read_text().lower()
            for forbidden in ("blendshape", "gaze", "iris", "blink"):
                self.assertNotIn(forbidden, text, name)


class SlowModel:
    """A face model that takes as long as the test says, and counts what it was shown."""

    def __init__(self, fail=False):
        self.release, self.seen, self.closed, self.fail = threading.Event(), [], False, fail
        self.started = threading.Event()

    def detect(self, frame, stamp):
        self.seen.append(stamp)
        self.started.set()
        self.release.wait(2.0)
        if self.fail:
            raise RuntimeError("face model broke")
        return HeadObservation(to_ns(stamp), None, None, False)

    def close(self):
        self.closed = True


def settle(condition):
    deadline = time.monotonic() + 2.0
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.001)
    return condition()


class BesideTheLoop(unittest.TestCase):
    image = np.zeros((4, 4, 3), np.uint8)

    def test_offering_and_reading_never_wait_for_the_face_model(self):
        model = SlowModel()
        head = LatestHead(model)
        started = time.monotonic()
        for i in range(50):
            head.offer(self.image, 1.0 + i)
            self.assertEqual(head.latest(), (None, None))  # nothing has finished yet
        self.assertLess(time.monotonic() - started, 0.5)
        model.release.set()
        head.close()

    def test_only_the_newest_offered_frame_is_looked_at_next(self):
        model = SlowModel()
        head = LatestHead(model)
        head.offer(self.image, 1.0)
        self.assertTrue(model.started.wait(2.0))  # busy with the first
        for stamp in (2.0, 3.0, 4.0):
            head.offer(self.image, stamp)
        model.release.set()
        self.assertTrue(settle(lambda: head.latest()[0] is not None and head.latest()[0].source_timestamp_ns == to_ns(4.0)))
        self.assertEqual(model.seen, [1.0, 4.0])
        head.close()
        self.assertTrue(model.closed)

    def test_frames_closer_together_than_the_interval_are_not_taken(self):
        model = SlowModel()
        model.release.set()
        head = LatestHead(model)
        gap = config.HEAD_INTERVAL_S
        head.offer(self.image, 1.0)
        self.assertTrue(settle(lambda: len(model.seen) == 1))
        head.offer(self.image, 1.0 + gap / 2)  # too soon after the last one taken
        head.offer(self.image, 1.0 + gap * 1.01)
        self.assertTrue(settle(lambda: len(model.seen) == 2))
        head.offer(self.image, 1.0 + gap * 1.5)  # too soon again
        time.sleep(0.02)
        self.assertEqual(model.seen, [1.0, 1.0 + gap * 1.01])
        head.close()

    def test_the_offered_frame_is_copied_because_the_loop_goes_on_to_draw_on_it(self):
        shown = []
        model = types.SimpleNamespace(detect=lambda frame, stamp: shown.append(frame) or HeadObservation(0, None, None, False),
                                      close=lambda: None)
        head = LatestHead(model)
        image = np.zeros((4, 4, 3), np.uint8)
        head.offer(image, 1.0)
        image[:] = 255
        self.assertTrue(settle(lambda: shown))
        self.assertEqual(int(shown[0].max()), 0)
        head.close()

    def test_a_face_model_that_breaks_is_reported_and_harms_nothing(self):
        model = SlowModel(fail=True)
        model.release.set()
        head = LatestHead(model)
        head.offer(self.image, 1.0)
        self.assertTrue(settle(lambda: head.error is not None))
        self.assertEqual(str(head.error), "face model broke")
        head.offer(self.image, 2.0)  # still safe to call
        self.assertEqual(head.latest(), (None, None))
        head.close()


class FakeLatestHead:
    """Stands in for LatestHead in the app: a scripted head, with no thread."""

    def __init__(self, observations=(), error=None):
        self.observations, self.error, self.closed, self.offers = list(observations), error, False, 0

    def __call__(self, landmarker):
        return self

    def offer(self, frame, stamp):
        self.offers += 1

    def latest(self):
        if self.error or not self.observations:
            return None, None
        return self.observations[min(self.offers, len(self.observations)) - 1], 4.0

    def close(self):
        self.closed = True


class InTheApp(unittest.TestCase):
    FRAMES = script((10, hand(at=(0.4, 0.6), **OPEN)), (6, hand(at=(0.4, 0.6), **CLICK)), (4, hand(at=(0.4, 0.6), **OPEN)))

    def test_without_the_face_model_file_hands_work_and_the_preview_says_so(self):
        run = live(self.FRAMES)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertIn("Head tracking is off", run.output)
        self.assertEqual(run.overlays[-1][0][6], "head off (no model file)")

    def test_the_head_is_carried_into_every_frame_with_its_age(self):
        head = FakeLatestHead([head_at(100.0, yaw=12)])
        run = h.run_v0(self.FRAMES, head=head)
        self.assertEqual(head.offers, len(self.FRAMES))
        self.assertTrue(head.closed)
        last = run.results[-1].derived
        self.assertAlmostEqual(last.head.yaw_deg, 12.0, places=6)
        self.assertAlmostEqual(last.head_age_ms, 19 * 1000 / 30, places=3)
        self.assertRegex(run.overlays[-1][0][6], r"^head yaw  \+12  pitch   [+-]0  roll   [+-]0   facing 0\.73   distance \d\.\d\d   age  633 ms$")

    def test_hand_control_is_identical_with_and_without_a_head(self):
        plain = live(self.FRAMES)
        with_head = h.run_v0([(self.FRAMES[0][0] - 1 / 30, None)] + self.FRAMES, keys={0: "m"},
                             head=FakeLatestHead([head_at(100.0, yaw=40, pitch=30)]))
        self.assertEqual([(e.kind, e.frame, e.x, e.y, e.clicks) for e in with_head.events],
                         [(e.kind, e.frame, e.x, e.y, e.clicks) for e in plain.events])

    def test_a_broken_face_model_leaves_hand_control_running_and_is_reported(self):
        head = FakeLatestHead(error=RuntimeError("face model broke"))
        run = h.run_v0([(self.FRAMES[0][0] - 1 / 30, None)] + self.FRAMES, keys={0: "m"}, head=head)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.overlays[-1][0][6], "head FAILED (face model broke)")
        self.assertIn("Head tracking stopped early", run.output)
        self.assertIsNone(run.results[-1].derived.head)

    def test_the_head_is_recorded_with_the_frame(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            h.run_v0(self.FRAMES, argv=["--record", "take"], recordings_dir=folder, head=FakeLatestHead([head_at(100.0, yaw=12)]))
            take = recording.load(Path(folder) / "take")
        frames = [e for e in take.events if isinstance(e, recording.Frame)]
        self.assertEqual(frames[3].raw.head, head_at(100.0, yaw=12))
        self.assertEqual(frames[3].raw.head_inference_ms, 4.0)
        self.assertIn("face_landmarker", take.manifest["models"])


class HeadNeverReachesControl(unittest.TestCase):
    def test_the_commands_do_not_depend_on_the_head(self):
        def commands(head):
            pipeline = Pipeline(DISPLAY)
            pipeline.toggle("control")
            return [pipeline.step(frame(i, head)).commands for i in range(12)]

        self.assertEqual(commands(None), commands(head_at(10.0, yaw=60, pitch=-40)))


if __name__ == "__main__":
    unittest.main()
