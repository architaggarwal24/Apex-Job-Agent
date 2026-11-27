"""
tests/test_desktop.py - what the desktop app (desktop/) relies on from the engine:
APEX_HOME moves every piece of user data out of the code folder, and the engine
stops itself when the app that started it is gone.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class ApexHomeTests(unittest.TestCase):
    def test_every_user_path_moves_under_apex_home(self):
        with tempfile.TemporaryDirectory() as home:
            code = ("import json; from core.config import cfg; print(json.dumps({k: str(getattr(cfg, k)) for k in "
                    "('DATA_DIR','LOGS_DIR','SESSIONS_DIR','SCREENSHOTS_DIR','COOKIES_DIR','RESUME_PATH','JOBS_DB_PATH','PROFILE_DB_PATH','ROOT_DIR')}))")
            env = {**os.environ, "APEX_HOME": home}
            out = json.loads(subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                                            text=True, check=True).stdout)
            for key, value in out.items():
                if key == "ROOT_DIR":
                    self.assertEqual(Path(value), ROOT, "the code stays where it is")
                else:
                    self.assertTrue(Path(value).is_relative_to(Path(home)), f"{key} = {value}")

    def test_without_apex_home_everything_stays_in_the_project(self):
        code = "from core.config import cfg; print(cfg.DATA_DIR)"
        env = {k: v for k, v in os.environ.items() if k != "APEX_HOME"}
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout
        self.assertEqual(Path(out.strip()), ROOT / "data")


class ParentWatchTests(unittest.TestCase):
    def test_engine_stops_when_the_app_is_gone(self):
        from core import shutdown
        shutdown.shutdown_event.clear()
        self.addCleanup(shutdown.shutdown_event.clear)
        alive = iter([True, True, False])
        exited = threading.Event()
        t = shutdown.watch_parent(1234, interval=0.01, grace=0.01, alive=lambda pid: next(alive), exit_fn=lambda code: exited.set())
        t.join(2)
        self.assertTrue(exited.is_set())
        self.assertTrue(shutdown.shutdown_event.is_set(), "background work is told to stop first")

    def test_this_process_counts_as_alive_and_a_bad_pid_does_not(self):
        from core.shutdown import parent_alive
        self.assertTrue(parent_alive(os.getpid()))
        self.assertFalse(parent_alive(0))


class DesktopConfigTests(unittest.TestCase):
    def test_the_installer_bundles_the_engine_and_keeps_the_ui_away_from_tauri_commands(self):
        conf = json.loads((ROOT / "desktop" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
        self.assertIn("engine/**/*", conf["bundle"]["resources"])
        self.assertFalse(conf["app"]["withGlobalTauri"])
        caps = json.loads((ROOT / "desktop" / "src-tauri" / "capabilities" / "default.json").read_text(encoding="utf-8"))
        self.assertNotIn("remote", caps, "the engine's pages must not reach Tauri commands")

    def test_a_fresh_install_knows_the_apex_account_project_without_a_env(self):
        engine = (ROOT / "desktop" / "src-tauri" / "src" / "engine.rs").read_text(encoding="utf-8")
        build = (ROOT / "desktop" / "src-tauri" / "build.rs").read_text(encoding="utf-8")
        wf = (ROOT / ".github" / "workflows" / "desktop-release.yml").read_text(encoding="utf-8")
        for name in ("APEX_CLOUD_URL", "APEX_CLOUD_ANON_KEY"):
            self.assertIn(f'option_env!("{name}")', engine, "built in at compile time")
            self.assertIn(f"cargo:rerun-if-env-changed={name}", build)
            self.assertIn(f"{name}: ${{{{ vars.{name} }}}}", wf, "the release build gets it from a repository variable")

    def test_one_version_everywhere(self):
        from core.config import VERSION
        src = ROOT / "desktop" / "src-tauri"
        conf = json.loads((src / "tauri.conf.json").read_text(encoding="utf-8"))
        pkg = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
        cargo = (src / "Cargo.toml").read_text(encoding="utf-8")
        self.assertEqual(conf["version"], VERSION, "tauri.conf.json")
        self.assertEqual(pkg["version"], VERSION, "desktop/package.json")
        self.assertIn(f'\nversion = "{VERSION}"\n', cargo.replace("\r\n", "\n"), "Cargo.toml")

    def test_updates_come_from_the_public_releases_repository(self):
        wf = (ROOT / ".github" / "workflows" / "desktop-release.yml").read_text(encoding="utf-8")
        self.assertIn("RELEASES_REPO: ${{ vars.RELEASES_REPO || github.repository }}", wf)
        self.assertIn('"https://github.com/$env:RELEASES_REPO/releases/latest/download/latest.json"', wf)
        self.assertIn("--config ${{ github.workspace }}/desktop/src-tauri/tauri.release.conf.json", wf)
        self.assertIn("owner: ${{ steps.rel.outputs.owner }}", wf)
        self.assertIn("repo: ${{ steps.rel.outputs.name }}", wf)


if __name__ == "__main__":
    unittest.main()
