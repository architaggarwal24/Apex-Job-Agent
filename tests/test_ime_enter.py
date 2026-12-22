# tests/test_ime_enter.py
"""
tests/test_ime_enter.py — Enter that saves, sends or runs never fires while a word is
still being typed with an input method (Japanese, Chinese, Korean…), where Enter only
confirms the word:

  * lib/keys.js isEnter under Node: a plain Enter counts; one with isComposing, or with
    keyCode 229 (Safari/WebKit ends the composition first), does not; other keys never;
    a React event is read through its nativeEvent;
  * every text field with its own Enter handler goes through isEnter.

No network, no LLM. The Node part is skipped when Node.js is not installed.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "src"


def _is_enter_source() -> str:
    text = (SRC / "lib" / "keys.js").read_text(encoding="utf-8")
    m = re.search(r"export function isEnter\(e\) \{.*?\n\}", text, re.S)
    assert m, "isEnter is missing from lib/keys.js"
    return m.group(0).replace("export ", "")


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class IsEnterTests(unittest.TestCase):
    def test_only_an_enter_outside_a_composition_counts(self):
        script = _is_enter_source() + """
const cases = {
  plain: {key: 'Enter'},
  composing: {key: 'Enter', isComposing: true},
  webkit: {key: 'Enter', keyCode: 229},
  react_plain: {key: 'Enter', nativeEvent: {key: 'Enter'}},
  react_composing: {key: 'Enter', nativeEvent: {isComposing: true}},
  other: {key: 'a'},
}
console.log(JSON.stringify(Object.fromEntries(Object.entries(cases).map(([k, e]) => [k, isEnter(e)]))))
"""
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout), {"plain": True, "composing": False, "webkit": False,
                                                "react_plain": True, "react_composing": False, "other": False})


class WiringTests(unittest.TestCase):
    def test_text_fields_with_their_own_enter_use_is_enter(self):
        bare = []
        for f in sorted(SRC.rglob("*.jsx")):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                # a field acting on Enter by itself; a card that is a button (role="button") keeps plain e.key
                if re.search(r"onKeyDown=\{.*e\.key === 'Enter'", line) and 'role="button"' not in line:
                    bare.append(f"{f.relative_to(ROOT)}:{n}")
        self.assertEqual(bare, [])
        palette = (SRC / "components" / "layout" / "CommandPalette.jsx").read_text(encoding="utf-8")
        self.assertIn("if (isEnter(e)) run(flat[at])", palette)


if __name__ == "__main__":
    unittest.main()
