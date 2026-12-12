"""The medical layer is built by us and stands alone: it never imports gesture_control, emergency or Ruby."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OTHER_VERTICALS = {"gesture_control", "emergency", "gesture_v0"}


class Boundary(unittest.TestCase):
    def test_the_medical_layer_imports_no_other_vertical(self):
        bad = []
        for path in sorted((ROOT / "medical_layer").rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else []
                bad += [f"{path.relative_to(ROOT)}: {name}" for name in names if name.split(".")[0] in OTHER_VERTICALS]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
