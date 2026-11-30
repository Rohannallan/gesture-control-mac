"""Unified launch, voice requests, and native output for non-Edits apps."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import Quartz
from AppKit import (
    NSEvent, NSEventPhaseBegan, NSEventPhaseCancelled, NSEventPhaseChanged, NSEventPhaseEnded,
    NSEventTypeMagnify, NSEventTypeRotate,
)

from gesture_control import desktop_transform, edits, hotkey, output, recording, replay
from gesture_control.dual_pinch import ClipTransform
from gesture_control.interaction import DictationShortcut
from test_dual_pinch import _EditsOutput, _pair, _transforms
from test_hotkey import key
from test_v3_dictation_analysis import dictation_commands, dictation_pose
from v0_harness import Hands, run_v0, script


class UnifiedProfile(unittest.TestCase):
    def test_voice_gate_controls_transforms_and_replays_the_switches(self):
        closed = _pair(index=(0.1, 0.1))
        spread = _pair((0.23, 0.37), (0.75, 0.60), index=(0.1, 0.1))
        frames = script((10, _pair()), (6, closed), (10, _pair()), (9, closed),
                        (20, spread), (10, _pair()), (6, closed), (8, _pair()))
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(edits, "EditsTransformOutput", _EditsOutput), \
                mock.patch.object(desktop_transform.DesktopTransforms, "target", return_value=(99, None)), \
                mock.patch.object(Quartz, "CGEventPostToPid") as posted:
            run = run_v0(frames, argv=["--unified", "--record", "take"], recordings_dir=folder,
                         mode_requests={16: True, 24: True, 49: False})
            take = recording.load(Path(folder) / "take")
            self.assertFalse(take.manifest["control_profile"]["two_hand"])
            steps = replay.replay(take)
            self.assertEqual(replay.differences(steps), [])
            self.assertEqual([event.name for event in take.events if isinstance(event, recording.Toggle)],
                             ["two_hand", "two_hand"])
            self.assertEqual(run.buttons, [("down", 1), ("up", 1), ("down", 1), ("up", 1)])
            actions = [command for step in steps for command in step.commands if isinstance(command, ClipTransform)]
            self.assertEqual([action.phase for action in actions if action.phase != "update"], ["begin", "cancel"])
            self.assertTrue(any(action.scale > 1.25 for action in actions))
            self.assertEqual(run.output.count("V3 two-hand mode"), 1)
            self.assertTrue(posted.called)
            self.assertTrue(all(call.args[0] == 99 for call in posted.call_args_list))

    def test_wispr_from_the_supporting_hand_in_each_mode(self):
        left, right = (0.25, 0.50), (0.75, 0.50)
        palms = Hands([("Left", dictation_pose(left)), ("Right", dictation_pose(right))])
        fist = Hands([palms[0], ("Right", dictation_pose(right, fist=True))])
        frames = script((14, palms), (27, fist), (15, palms), (27, fist), (15, palms))
        with mock.patch.object(edits, "EditsTransformOutput", _EditsOutput), \
                mock.patch.object(desktop_transform.DesktopTransforms, "target", return_value=(99, None)):
            run = run_v0(frames, argv=["--unified"], mode_requests={47: True})
        self.assertEqual(dictation_commands(run.results),
                         [DictationShortcut("hand_1", True), DictationShortcut("hand_1", False)] * 2)
        self.assertEqual(_transforms(run), [])


class ModeShortcuts(unittest.TestCase):
    def test_only_unified_listener_accepts_explicit_mode_shortcuts(self):
        with mock.patch.object(hotkey.GlobalHotkey, "_run", lambda self, ready: ready.set()):
            ordinary = hotkey.GlobalHotkey()
            listener = hotkey.GlobalHotkey(voice_control=True)
        try:
            for target in (ordinary, listener):
                target._on_event(None, Quartz.kCGEventKeyDown, key(code=0x20), None)
            self.assertIsNone(ordinary.requested_mode())
            self.assertIs(listener.requested_mode(), True)
            listener._on_event(None, Quartz.kCGEventKeyDown, key(code=0x26, repeat=True), None)
            self.assertIsNone(listener.requested_mode())
            listener._on_event(None, Quartz.kCGEventKeyDown, key(code=0x26), None)
            self.assertIs(listener.requested_mode(), False)
            self.assertIsNone(listener.requested_mode())
            self.assertEqual(listener.pressed(), 0)
        finally:
            ordinary.close()
            listener.close()


class DesktopRouting(unittest.TestCase):
    def test_edits_adapter_and_native_output_are_latched_until_release(self):
        def app(pid, bundle):
            return SimpleNamespace(processIdentifier=lambda: pid, bundleIdentifier=lambda: bundle)

        special = mock.Mock(token=42)
        ordinary = app(87, "com.apple.Preview")
        editor = app(57, edits.EDITS_BUNDLE_ID)
        workspace = mock.Mock()
        workspace.sharedWorkspace.return_value.frontmostApplication.side_effect = [editor, ordinary, ordinary]
        with mock.patch.object(desktop_transform, "NSWorkspace", workspace), \
                mock.patch.object(desktop_transform, "TrackpadOutput") as native:
            router = desktop_transform.DesktopTransforms(special)
            old_target = router.target()
            router.send(ClipTransform("begin"), old_target)
            new_target = router.target()
            self.assertFalse(router.ready(new_target))
            router.send(ClipTransform("cancel"))
            self.assertTrue(router.ready(new_target))
            router.send(ClipTransform("begin"), router.target())
        self.assertEqual(special.send.call_args_list,
                         [mock.call(ClipTransform("begin"), 42), mock.call(ClipTransform("cancel"), 42)])
        native.return_value.send.assert_called_once_with(ClipTransform("begin"), 87)


class NativeTrackpadEvents(unittest.TestCase):
    def collect(self, *commands):
        with mock.patch.object(Quartz, "CGEventPostToPid") as post:
            trackpad = output.TrackpadOutput()
            for command in commands:
                trackpad.send(command, 42)
            trackpad.close()
        observed = []
        for call in post.call_args_list:
            pid, raw = call.args
            self.assertEqual(pid, 42)
            event = NSEvent.eventWithCGEvent_(raw)
            value = event.magnification() if event.type() == NSEventTypeMagnify else event.rotation()
            observed.append((event.type(), event.phase(), round(value, 3)))
        return observed

    def test_appkit_decodes_zoom_in_out_and_ignores_small_angular_jitter(self):
        events = self.collect(ClipTransform("begin"), ClipTransform("update", 1.02, 1),
                              ClipTransform("update", 1.25, 2), ClipTransform("update", 1.0, -1),
                              ClipTransform("end"))
        self.assertEqual(events, [
            (NSEventTypeMagnify, NSEventPhaseBegan, 0.0),
            (NSEventTypeMagnify, NSEventPhaseChanged, 0.25),
            (NSEventTypeMagnify, NSEventPhaseChanged, -0.2),
            (NSEventTypeMagnify, NSEventPhaseEnded, 0.0),
        ])

    def test_appkit_decodes_clockwise_rotation_through_wrap_and_cancellation(self):
        events = self.collect(ClipTransform("begin"), ClipTransform("update", 1, 174),
                              ClipTransform("update", 1, -176), ClipTransform("cancel"))
        self.assertEqual(events, [
            (NSEventTypeRotate, NSEventPhaseBegan, 0.0),
            (NSEventTypeRotate, NSEventPhaseChanged, -174.0),
            (NSEventTypeRotate, NSEventPhaseChanged, -10.0),
            (NSEventTypeRotate, NSEventPhaseCancelled, 0.0),
        ])


if __name__ == "__main__":
    unittest.main()
