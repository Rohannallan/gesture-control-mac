"""The global shortcut: which key presses count, and what switching control off from any app does."""

import tempfile
import unittest
from pathlib import Path

import Quartz

import v0_harness as h
from v0_harness import CLICK, OPEN, ROOT, STALL, config, hand, live, script

from gesture_control import hotkey, recording

A = (0.40, 0.60)
ALL_THREE = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate | Quartz.kCGEventFlagMaskCommand
HELD = script((10, hand(at=A, **OPEN)), (20, hand(at=A, **CLICK)))  # an established drag


def key(code=config.HOTKEY_KEYCODE, flags=ALL_THREE, repeat=False):
    event = Quartz.CGEventCreateKeyboardEvent(None, code, True)  # made, never posted
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventSetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat, int(repeat))
    return event


class WhichPressesCount(unittest.TestCase):
    def test_the_shortcut_itself(self):
        self.assertTrue(hotkey.is_shortcut(key()))

    def test_m_alone_or_with_fewer_modifiers_does_not(self):
        for flags in (0, Quartz.kCGEventFlagMaskCommand, Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate):
            self.assertFalse(hotkey.is_shortcut(key(flags=flags)))

    def test_another_key_with_all_three_modifiers_does_not(self):
        self.assertFalse(hotkey.is_shortcut(key(code=45)))

    def test_shift_as_well_does_not(self):
        self.assertFalse(hotkey.is_shortcut(key(flags=ALL_THREE | Quartz.kCGEventFlagMaskShift)))

    def test_caps_lock_being_on_does_not_matter(self):
        self.assertTrue(hotkey.is_shortcut(key(flags=ALL_THREE | Quartz.kCGEventFlagMaskAlphaShift)))

    def test_holding_it_down_counts_once(self):
        self.assertFalse(hotkey.is_shortcut(key(repeat=True)))


class Counting(unittest.TestCase):
    def listener(self):
        made = hotkey.GlobalHotkey.__new__(hotkey.GlobalHotkey)  # the counting, without asking macOS for a listener
        made._presses, made._lock, made._tap = 0, __import__("threading").Lock(), None
        return made

    def test_presses_are_counted_and_handed_over_once(self):
        listener = self.listener()
        for event in (key(), key(code=12), key(), key(repeat=True)):
            listener._on_event(None, Quartz.kCGEventKeyDown, event, None)
        self.assertEqual((listener.pressed(), listener.pressed()), (2, 0))

    def test_every_event_is_passed_on_untouched(self):
        event = key(code=12)
        self.assertIs(self.listener()._on_event(None, Quartz.kCGEventKeyDown, event, None), event)

    def test_it_listens_only_and_keeps_nothing_but_a_count(self):
        source = (Path(ROOT) / "gesture_control" / "hotkey.py").read_text()
        self.assertIn("kCGEventTapOptionListenOnly", source)
        self.assertNotIn("kCGEventTapOptionDefault", source)
        for forbidden in ("CGEventPost", "CGEventKeyboardGetUnicodeString", "open(", "print("):
            self.assertNotIn(forbidden, source)


class FromAnyApp(unittest.TestCase):
    def test_the_shortcut_switches_control_on_and_off(self):
        run = h.run_v0(script((12, hand(at=A, **OPEN))), shortcut={2, 7})
        texts = [banner[0] for _, banner in run.overlays]
        self.assertEqual(texts, ["MOUSE CONTROL OFF"] * 3 + ["MOUSE CONTROL ON"] * 5 + ["MOUSE CONTROL OFF"] * 4)
        self.assertEqual({e.frame for e in run.of("move")}, {3, 4, 5, 6, 7})
        self.assertIn("Mouse control ON (Control+Option+Command+M)", run.output)

    def test_switching_off_mid_drag_releases_the_button_once(self):
        run = live(HELD + script((5, hand(at=A, **CLICK)), start=HELD[-1][0] + 1 / 30), setup="md", keys=None)
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])  # for comparison: released only at the end
        frames = HELD + script((5, hand(at=A, **CLICK)), (5, hand(at=A, **OPEN)), start=HELD[-1][0] + 1 / 30)
        lead = [(HELD[0][0] - 2 / 30, None), (HELD[0][0] - 1 / 30, None)]
        run = h.run_v0(lead + frames, keys={0: "m", 1: "d"}, shortcut={2 + 24})
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].frame, 2 + 25)  # as the next frame arrives
        self.assertEqual([e for e in run.events if e.frame > 2 + 25], [])  # and nothing more is sent

    def test_switching_off_mid_press_before_it_is_a_drag_also_releases(self):
        frames = script((10, hand(at=A, **OPEN)), (8, hand(at=A, **CLICK)))
        lead = [(frames[0][0] - 2 / 30, None), (frames[0][0] - 1 / 30, None)]
        run = h.run_v0(lead + frames, keys={0: "m", 1: "d"}, shortcut={2 + 13})
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].frame, 2 + 14)

    def test_it_is_noticed_even_while_the_camera_delivers_nothing(self):
        gap = [(HELD[-1][0] + 0.1, STALL)]
        lead = [(HELD[0][0] - 2 / 30, None), (HELD[0][0] - 1 / 30, None)]
        after = script((3, hand(at=A, **CLICK)), start=gap[-1][0] + 1 / 30)
        run = h.run_v0(lead + HELD + gap + after, keys={0: "m", 1: "d"}, shortcut={2 + 29})
        self.assertEqual(run.buttons, [("down", 1), ("up", 1)])
        self.assertEqual(run.of("up")[0].t, gap[0][0])  # at the stall, well inside the drag's grace period

    def test_recording_carries_on_and_notes_the_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            run = h.run_v0(script((12, hand(at=A, **OPEN))), shortcut={2, 7}, argv=["--record", "take"], recordings_dir=folder)
            events = recording.load(Path(folder) / "take").events
        self.assertEqual(sum(isinstance(e, recording.Frame) for e in events), 12)
        placed = [(i, e.name) for i, e in enumerate(events) if isinstance(e, recording.Toggle)]
        self.assertEqual(placed, [(3, "control"), (9, "control")])
        self.assertIn("Saved 12 frames", run.output)

    def test_without_permission_the_program_says_so_and_runs(self):
        run = h.run_v0(HELD, keys={0: "m"}, shortcut_available=False)
        self.assertIn("Control+Option+Command+M is not available", run.output)
        self.assertGreater(len(run.of("move")), 10)

    def test_the_listener_is_shut_down_on_the_way_out(self):
        self.assertTrue(h.run_v0(script((3, hand(at=A, **OPEN)))).hotkey_closed)


if __name__ == "__main__":
    unittest.main()
