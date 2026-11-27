# tests/test_runner_app.py
"""
runner/app.py (what ApexRunner.exe starts): the sign-in file - where it is looked for,
what it must hold, the private copy the runner keeps - and the build recipe and workflow
that make the exe (runner/ApexRunner.spec, .github/workflows/runner-exe.yml).
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runner import app as APP                           # noqa: E402
from runner import runner as R                          # noqa: E402

GOOD = {"server": "https://apex.example.com", "token": "apxr_" + "x" * 43, "label": "My laptop"}


class SignInFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.program, self.cwd, self.home = self.d / "prog", self.d / "cwd", self.d / "home" / ".apex_runner"
        for p in (self.program, self.cwd):
            p.mkdir(parents=True)

    def write(self, folder, data, name=APP.CONFIG_NAME):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")
        return folder / name

    def test_where_it_is_looked_for(self):
        self.assertIsNone(APP.find_config(self.program, self.cwd, self.home))
        kept = self.write(self.home, GOOD, "config.json")
        self.assertEqual(APP.find_config(self.program, self.cwd, self.home), kept)
        here = self.write(self.cwd, GOOD)
        self.assertEqual(APP.find_config(self.program, self.cwd, self.home), here)
        beside = self.write(self.program, GOOD)
        self.assertEqual(APP.find_config(self.program, self.cwd, self.home), beside, "next to the program wins")

    def test_what_it_must_hold(self):
        self.assertEqual(APP.load_config(self.write(self.cwd, GOOD)), GOOD)
        self.assertEqual(APP.load_config(self.write(self.cwd, "﻿" + json.dumps(GOOD)))["token"], GOOD["token"], "Notepad's BOM is fine")
        for bad in ("not json", [], {**GOOD, "server": "ftp://x"}, {**GOOD, "token": "abc"}, {"token": GOOD["token"]}):
            with self.assertRaises(ValueError, msg=str(bad)):
                APP.load_config(self.write(self.cwd, bad))

    def test_the_copy_is_yours_only(self):
        path = APP.remember(GOOD, self.home)
        self.assertEqual(json.loads(path.read_text()), GOOD)
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def run_main(self, **kw):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(R, "main", side_effect=lambda argv: self.calls.append(argv) or 0):
            code = APP.main([], program=self.program, cwd=self.cwd, home=self.home, pause=lambda: self.paused.append(1), **kw)
        return code, out.getvalue()

    def test_double_click_with_the_file_next_to_it(self):
        self.calls, self.paused = [], []
        self.write(self.program, GOOD)
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, [["--server", GOOD["server"], "--token", GOOD["token"]]])
        self.assertIn("you can delete apex-runner.json now", out)
        self.assertNotIn(GOOD["token"], out, "the token is never printed")
        self.assertTrue((self.home / "config.json").is_file())
        self.assertEqual(self.paused, [1], "the window waits for Enter so you can read it")

    def test_double_click_without_one_says_what_to_do(self):
        self.calls, self.paused = [], []
        code, out = self.run_main()
        self.assertEqual(code, R.EXIT_AUTH)
        self.assertIn("Set up this computer", out)
        self.assertEqual(self.calls, [])

    def test_a_broken_file(self):
        self.calls, self.paused = [], []
        self.write(self.program, {"server": "https://x"})
        code, out = self.run_main()
        self.assertEqual(code, R.EXIT_AUTH)
        self.assertIn("has no runner token", out)

    def test_arguments_go_straight_to_the_runner(self):
        with mock.patch.object(R, "main", return_value=0) as m:
            APP.main(["--server", "https://x", "--token", "apxr_y"])
        m.assert_called_once_with(["--server", "https://x", "--token", "apxr_y"])


class BuildTests(unittest.TestCase):
    def test_the_recipe_lists_every_site_adapter_and_the_runner(self):
        spec = (ROOT / "runner" / "ApexRunner.spec").read_text(encoding="utf-8")
        self.assertIn('collect_submodules("applier.adapters")', spec)
        for mod in ("runner.runner", "runner.agent", "runner.browsers", "runner.bridge"):
            self.assertIn(mod, spec)
        self.assertIn('"browser_use"', spec)
        self.assertIn('name="ApexRunner", console=True', spec)
        compile(spec, "ApexRunner.spec", "exec")

    def test_the_workflow_builds_it_on_windows_by_hand(self):
        wf = (ROOT / ".github" / "workflows" / "runner-exe.yml").read_text(encoding="utf-8")
        self.assertIn("runs-on: windows-latest", wf)
        self.assertIn("pyinstaller --noconfirm runner/ApexRunner.spec", wf)
        self.assertIn("pip install -r requirements.txt pyinstaller", wf)
        self.assertNotIn("tags:", wf, "tagged releases build it in desktop-release.yml, onto the same release")

    def test_a_tagged_release_attaches_it_next_to_the_installers(self):
        wf = (ROOT / ".github" / "workflows" / "desktop-release.yml").read_text(encoding="utf-8")
        self.assertIn("pyinstaller --noconfirm runner/ApexRunner.spec", wf)
        self.assertIn('gh release upload "${{ github.ref_name }}" dist/ApexRunner.exe --repo $env:RELEASES_REPO', wf)
        try:
            import yaml
        except ImportError:
            return
        steps = yaml.safe_load(wf)["jobs"]["windows"]["steps"]
        names = [s.get("name") or s.get("uses") for s in steps]
        self.assertLess(names.index("Build, and publish a draft release"),
                        names.index("Attach ApexRunner.exe to the same draft release"),
                        "the draft release exists before the exe is attached to it")


if __name__ == "__main__":
    unittest.main()
