"""Tuning values have one home: gesture_control/config.py."""

import re
import unittest
from pathlib import Path

from v0_harness import ROOT, config, g

TUNING = sorted(name for name in vars(config) if name.isupper())


class SingleSource(unittest.TestCase):
    def test_v0_uses_the_config_values_themselves(self):
        used = [name for name in TUNING if hasattr(g, name)]
        self.assertGreater(len(used), 15)  # the rest have moved to other modules with their code
        for name in used:
            self.assertIs(getattr(g, name), getattr(config, name), name)

    def test_no_other_module_defines_a_tuning_value_of_its_own(self):
        sources = [Path(ROOT) / "gesture_v0.py", *sorted((Path(ROOT) / "gesture_control").glob("*.py"))]
        redefined = [(path.name, name) for path in sources if path.name != "config.py" for name in TUNING
                     if re.search(rf"(?m)^\s*{name}\b[^=\n]*=[^=]", path.read_text())]
        self.assertEqual(redefined, [])

    def test_history_is_long_enough_for_the_click_lookback(self):
        self.assertGreater(config.CURSOR_HISTORY_S, config.CLICK_LOOKBACK_S)

    def test_values_added_while_centralising_match_what_v0_had_inline(self):
        self.assertEqual((config.SMOOTH_D_CUTOFF, config.CURSOR_HISTORY_S), (1.0, 0.5))


if __name__ == "__main__":
    unittest.main()
