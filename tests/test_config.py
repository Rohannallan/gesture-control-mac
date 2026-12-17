"""Tuning values have one home: gesture_control/config.py."""

import re
import unittest
from pathlib import Path

from v0_harness import ROOT, config, g

from emergency import (observations, assist, hand_signs, drop, posture, continuity, face_signs, breathing,
                       activity, health_profile, risk, rooms)
from gesture_control import (analysis, body, capture, derive, diagnostics, dictation, dual_pinch, edits, face_id, gestures,
                             head, hotkey, identity, posture_report, body_profile, skeleton, surroundings, proof_report, held,
                             room, held_check, things, vision, languages, heat, mac_read, mac_act, aevron, obsidian, family,
                             voice_id, body_scan, identity_ask, body_measure, body_check, scale, intent, interaction, lab,
                             lab_view, mapping, output, perception, pipeline, recording, replay, signals, theme, tracking,
                             views, watch_camera, hand_rig, lead, workshop_words, workshop_sound, manipulate, workshop, calibrate, lens, assembly, depth,
                             viewpoint, practice, reach, table_view, workshop_voice, swipe, model_file, cutaway, challenge, bench, circuit_ask, circuit_shop, robot_floor,
                             workshop_ruby, workshop_words)

TUNING = sorted(name for name in vars(config) if name.isupper())


class SingleSource(unittest.TestCase):
    def test_every_module_uses_the_config_values_themselves(self):
        modules = [g, analysis, body, capture, derive, diagnostics, dictation, dual_pinch, edits, face_id, gestures, head, hotkey, identity, intent, observations, assist, hand_signs, drop, posture_report, body_profile, skeleton, posture, continuity, face_signs, surroundings, breathing, activity, proof_report, health_profile, risk, held, room, held_check, things, vision, rooms, languages, heat, mac_read, mac_act, aevron, obsidian, family, voice_id, body_scan, identity_ask, body_measure, body_check, scale,
                   interaction, lab, lab_view, mapping, output, perception, pipeline, recording, replay, signals, theme, tracking, views, watch_camera, hand_rig, lead, workshop_words, workshop_sound, manipulate, workshop, calibrate, lens, assembly, depth, viewpoint, practice, reach, table_view, workshop_voice, swipe, model_file, cutaway, challenge, bench, circuit_ask, circuit_shop, robot_floor, workshop_ruby,
                   workshop_words]
        used = set()
        for module in modules:
            for name in TUNING:
                if hasattr(module, name):
                    self.assertIs(getattr(module, name), getattr(config, name), (module.__name__, name))
                    used.add(name)
        self.assertEqual(sorted(used), TUNING)  # and nothing in the config is unused

    def test_no_other_module_defines_a_tuning_value_of_its_own(self):
        sources = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py")),
                   *sorted((Path(ROOT) / "emergency").glob("*.py"))]
        redefined = [(path.name, name) for path in sources if path.name != "config.py" for name in TUNING
                     if re.search(rf"(?m)^\s*{name}\b[^=\n]*=[^=]", path.read_text())]
        self.assertEqual(redefined, [])

    def test_history_is_long_enough_for_the_click_lookback(self):
        self.assertGreater(config.CURSOR_HISTORY_S, config.CLICK_LOOKBACK_S)

    def test_values_added_while_centralising_match_what_v0_had_inline(self):
        self.assertEqual((config.SMOOTH_D_CUTOFF, config.CURSOR_HISTORY_S), (1.0, 0.5))


if __name__ == "__main__":
    unittest.main()
