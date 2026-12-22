# tests/test_board.py
"""
tests/test_board.py — the Applications board's own logic (frontend/src/lib/board.js), run
under Node (skipped if Node is absent): every stage is in one group with a label and a
reason, times read like a board, an application's trail says only what its events say, and
the sound cues (lib/sound.js) stay short and quiet, and the Insights flow chart (lib/flow.js)
counts every sent application exactly once.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "frontend" / "src" / "lib"


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class BoardUnderNodeTests(unittest.TestCase):
    def test_board_logic(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name in ("stages", "sound", "board", "flow"):
                src = (LIB / f"{name}.js").read_text(encoding="utf-8").replace("'@/lib/stages'", "'./stages.mjs'")
                (tmp / f"{name}.mjs").write_text(src, encoding="utf-8")
            (tmp / "check.mjs").write_text((ROOT / "tests" / "fixtures" / "board_check.mjs").read_text(encoding="utf-8"), encoding="utf-8")
            r = subprocess.run(["node", str(tmp / "check.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
