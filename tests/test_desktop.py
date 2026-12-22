# tests/test_desktop.py
"""
Apex is a desktop app:

  * the engine answers only the Apex window: /desktop/enter with the launch
    token sets the cookie, everything else without it gets 403 (pages, the
    API, the live-updates socket); a wrong token gets nothing
  * python main.py refuses to start the server without the app's token
    (unless APEX_DEV_BROWSER=1), and the engine binds 127.0.0.1 only
  * the daily search (core/daily_search.py) runs once a day after its time,
    catches up a missed day once, and is off when no time is set
"""

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "a" * 64

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False


@unittest.skipUnless(HAVE_FASTAPI, "fastapi + httpx not installed")
class GateTests(unittest.TestCase):

    def setUp(self):
        from core.config import cfg
        import core.auth as auth
        from db.users_db import UsersDB
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.saved = (cfg.JOBS_DB_PATH, cfg.APP_SECRET_KEY, UsersDB._instance, auth._serializer, cfg.DESKTOP_TOKEN)
        cfg.JOBS_DB_PATH, cfg.APP_SECRET_KEY = tmp / "jobs.db", "s" * 48
        cfg.DESKTOP_TOKEN = TOKEN
        UsersDB._instance, auth._serializer = UsersDB(path=tmp / "users.db"), None
        from server.app import create_app
        self.app = create_app(ui_dir=tmp / "no-build", desktop_token=TOKEN)

    def tearDown(self):
        from core.config import cfg
        import core.auth as auth
        from db.users_db import UsersDB
        (cfg.JOBS_DB_PATH, cfg.APP_SECRET_KEY, UsersDB._instance, auth._serializer, cfg.DESKTOP_TOKEN) = self.saved
        self.tmp.cleanup()

    def test_a_normal_browser_gets_told_to_open_the_app(self):
        c = TestClient(self.app, follow_redirects=False)
        r = c.get("/")
        self.assertEqual(r.status_code, 403)
        self.assertIn("runs in its own window", r.text)
        self.assertEqual(c.get("/api/auth/me").status_code, 403)
        self.assertEqual(c.post("/api/auth/signup", json={"email": "a@example.com", "password": "x" * 20}).status_code, 403)

    def test_a_wrong_token_gets_nothing(self):
        c = TestClient(self.app, follow_redirects=False)
        r = c.get("/desktop/enter", params={"t": "b" * 64})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("apex_desktop", r.headers.get("set-cookie", ""))
        c.cookies.set("apex_desktop", "b" * 64)
        self.assertEqual(c.get("/api/auth/me").status_code, 403)

    def test_the_window_gets_in_and_then_signs_in_as_usual(self):
        c = TestClient(self.app, follow_redirects=False)
        r = c.get("/desktop/enter", params={"t": TOKEN})
        self.assertEqual((r.status_code, r.headers["location"]), (303, "/"))
        cookie = r.headers["set-cookie"].lower()
        for part in ("apex_desktop=", "httponly", "samesite=strict", "path=/"):
            self.assertIn(part, cookie)
        self.assertEqual(c.get("/api/stats").status_code, 401)              # in the app, not signed in yet
        self.assertEqual(c.post("/api/auth/signup", json={"email": "a@example.com",
                                                          "password": "correct-horse-battery"}).status_code, 200)
        self.assertEqual(c.get("/api/stats").status_code, 200)

    def test_the_live_socket_needs_the_window_too(self):
        from server.desktop_gate import websocket_allowed
        self.assertFalse(websocket_allowed(TOKEN, {}))
        self.assertFalse(websocket_allowed(TOKEN, {"apex_desktop": "x"}))
        self.assertTrue(websocket_allowed(TOKEN, {"apex_desktop": TOKEN}))
        self.assertTrue(websocket_allowed("", {}))                           # no gate (developer mode)

    def test_no_api_docs_are_served(self):
        c = TestClient(self.app, follow_redirects=False)
        c.get("/desktop/enter", params={"t": TOKEN})
        self.assertIn(c.get("/docs").status_code, (401, 403, 404, 303))
        self.assertNotEqual(c.get("/openapi.json").headers.get("content-type", ""), "application/json")


class MainTests(unittest.TestCase):

    def test_plain_main_refuses_without_the_app(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("APEX_", "APP_"))}
        with tempfile.TemporaryDirectory() as d:
            env.update(APEX_HOME=d, APEX_NO_DOTENV="1", APP_ENCRYPTION_KEY=Fernet.generate_key().decode())
            r = subprocess.run([sys.executable, str(ROOT / "main.py")], env=env, capture_output=True, text=True,
                               timeout=120)
        self.assertEqual(r.returncode, 2, r.stderr[-2000:])
        self.assertIn("desktop app", r.stderr)


class Settings:
    def __init__(self, **v):
        self.v = v

    def read(self, k, d=""):
        return self.v.get(k, d)

    def write(self, k, v):
        self.v[k] = v


class DailySearchTests(unittest.TestCase):

    def test_once_a_day_after_its_time(self):
        from core import daily_search as ds
        s, started = Settings(daily_search_time="09:00"), []
        start = lambda uid: started.append(uid) or True
        self.assertFalse(ds.tick(s, start, datetime(2026, 12, 6, 8, 59)))
        self.assertTrue(ds.tick(s, start, datetime(2026, 12, 6, 9, 0)))
        self.assertFalse(ds.tick(s, start, datetime(2026, 12, 6, 18, 0)))       # not twice
        self.assertTrue(ds.tick(s, start, datetime(2026, 12, 8, 23, 0)))        # a missed day: once, when back
        self.assertEqual(len(started), 2)

    def test_off_and_failures(self):
        from core import daily_search as ds
        self.assertFalse(ds.tick(Settings(), lambda uid: True, datetime(2026, 12, 6, 12, 0)))
        s = Settings(daily_search_time="09:00")
        self.assertFalse(ds.tick(s, lambda uid: False, datetime(2026, 12, 6, 12, 0)))
        self.assertNotIn(ds.LAST_KEY, s.v)                                        # tried again next minute

    def test_clean_time(self):
        from core.daily_search import clean_time
        self.assertEqual(clean_time(" 07:30 "), "07:30")
        self.assertEqual(clean_time(""), "")
        for bad in ("7:30", "24:00", "noon"):
            self.assertRaises(ValueError, clean_time, bad)


if __name__ == "__main__":
    unittest.main()
