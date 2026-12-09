"""The product (emergency/) never reaches Ruby or the cursor, directly or through what it imports (AGENTS.md)."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = {"ruby", "openai_ruby", "whisper_ear", "ruby_wake", "theme", "interaction", "output", "mapping",
             "pipeline", "gestures", "dual_pinch", "mac_act", "mac_read", "mac_people", "whatsapp_chat",
             "whatsapp_reply", "family", "introduce", "aevron", "obsidian", "weather"}
# The known links, until the product reads its own recording format (docs/realworld/PLAN.md P2):
# the lab reads and replays recordings through gesture_control.recording and .replay, which load the
# cursor's modules.
# Their imports are not followed; nothing else may reach the cursor or Ruby.
KNOWN = {("gesture_control", "recording"), ("gesture_control", "replay")}


def imports(path):
    """Modules of gesture_control and emergency that `path` imports, as (package, name)."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            package, _, name = node.module.partition(".")
            if package in ("gesture_control", "emergency"):
                if name:
                    found.add((package, name.split(".")[0]))
                else:
                    found.update((package, alias.name) for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                package, _, name = alias.name.partition(".")
                if package in ("gesture_control", "emergency") and name:
                    found.add((package, name.split(".")[0]))
    return found


class Boundary(unittest.TestCase):
    def test_the_product_never_reaches_ruby_or_the_cursor(self):
        seen, queue = set(), [("emergency", path.stem) for path in (ROOT / "emergency").glob("*.py")]
        reached = {}
        while queue:
            module = queue.pop()
            if module in seen:
                continue
            seen.add(module)
            path = ROOT / module[0] / f"{module[1]}.py"
            if not path.exists() or module in KNOWN:
                continue
            for target in imports(path):
                reached.setdefault(target, module)
                queue.append(target)
        bad = sorted(f"{via[0]}.{via[1]} -> gesture_control.{name}" for (package, name), via in reached.items()
                     if package == "gesture_control" and name in FORBIDDEN)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
