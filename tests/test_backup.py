# tests/test_backup.py
"""
tests/test_backup.py — backups (core/backup.py, server/routes/backups.py).

  * one .zip holds every database (a consistent copy, even while one is being written),
    the resume files and saved logins as they are stored, resume.pdf and a manifest -
    and never the encryption key, sessions or screenshots;
  * unzipped into an empty data folder it is a working copy of what was there;
  * the newest KEEP are kept; a name that is not a backup's is refused (no path tricks);
  * once a day while the app is open, unless turned off;
  * over HTTP: owner only, downloads come back as the zip.

No network, no LLM.
"""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

from core import backup
from core.config import cfg

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False


@contextmanager
def db(path):
    """A connection that commits and is closed (sqlite3's own `with` only commits)."""
    with closing(sqlite3.connect(path)) as c:
        with c:
            yield c


class FakeSettings:
    def __init__(self, **values):
        self.values = values

    def read(self, key, default=""):
        return self.values.get(key, default)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.data = self.home / "data"
        self.data.mkdir()
        self._saved = (cfg.DATA_DIR, cfg.RESUME_PATH)
        cfg.DATA_DIR, cfg.RESUME_PATH = self.data, self.home / "resume.pdf"
        with db(self.data / "jobs.db") as c:
            c.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT)")
            c.executemany("INSERT INTO jobs (title) VALUES (?)", [("Backend",), ("Data",)])
        with db(self.data / "settings.db") as c:
            c.execute("CREATE TABLE s (k TEXT, v TEXT)")
            c.execute("INSERT INTO s VALUES ('llm_provider', 'gemini')")
        (self.data / "resumes" / "1").mkdir(parents=True)
        (self.data / "resumes" / "1" / "abc.pdf.enc").write_bytes(b"gAAAAA-encrypted")
        (self.data / "cookies").mkdir()
        (self.data / "cookies" / "linkedin.json.enc").write_bytes(b"gAAAAA-cookie")
        (self.data / "sessions").mkdir()
        (self.data / "sessions" / "s.json").write_text("{}")
        (self.data / "screenshots").mkdir()
        (self.data / "screenshots" / "x.png").write_bytes(b"png")
        (self.data / ".master.key").write_bytes(b"the-key")
        (self.data / ".session_secret").write_bytes(b"secret")
        cfg.RESUME_PATH.write_bytes(b"%PDF-1.4 resume")

    def tearDown(self):
        cfg.DATA_DIR, cfg.RESUME_PATH = self._saved
        self.tmp.cleanup()


class MakeTests(Base):
    def test_what_is_in_it_and_what_is_not(self):
        entry = backup.make(now=datetime(2026, 12, 20, 3, 4, 5))
        self.assertEqual(entry["name"], "apex-backup-20261220-030405.zip")
        self.assertEqual(entry["created"], "2026-12-20T03:04:05")
        with zipfile.ZipFile(self.data / "backups" / entry["name"]) as z:
            names = set(z.namelist())
            manifest = json.loads(z.read("manifest.json"))
        self.assertEqual(names, {"data/jobs.db", "data/settings.db", "data/resumes/1/abc.pdf.enc",
                                 "data/cookies/linkedin.json.enc", "resume.pdf", "manifest.json"})
        self.assertEqual(set(manifest["files"]), names - {"manifest.json"})
        self.assertIn(".master.key", manifest["note"], "it says the key is not in it")
        self.assertFalse(list((self.data / "backups").glob("*.part")))

    def test_unzipped_it_is_a_working_copy(self):
        entry = backup.make()
        with db(self.data / "jobs.db") as c:          # changed afterwards: the backup keeps the old state
            c.execute("DELETE FROM jobs")
        restore = self.home / "restored"
        with zipfile.ZipFile(self.data / "backups" / entry["name"]) as z:
            z.extractall(restore)
        with db(restore / "data" / "jobs.db") as c:
            self.assertEqual([r[0] for r in c.execute("SELECT title FROM jobs ORDER BY id")], ["Backend", "Data"])
        self.assertEqual((restore / "resume.pdf").read_bytes(), b"%PDF-1.4 resume")

    def test_a_database_in_use_is_copied_consistently(self):
        live = sqlite3.connect(self.data / "jobs.db")
        live.execute("PRAGMA journal_mode=WAL")
        live.execute("INSERT INTO jobs (title) VALUES ('In the WAL only')")
        live.commit()                                               # committed, not yet checkpointed
        try:
            entry = backup.make()
        finally:
            live.close()
        restore = self.home / "r2"
        with zipfile.ZipFile(self.data / "backups" / entry["name"]) as z:
            z.extract("data/jobs.db", restore)
        with db(restore / "data" / "jobs.db") as c:
            self.assertIn("In the WAL only", [r[0] for r in c.execute("SELECT title FROM jobs")])

    def test_newest_kept_and_names_checked(self):
        t = datetime(2026, 12, 1, 9, 0, 0)
        for i in range(backup.KEEP + 3):
            backup.make(now=t + timedelta(days=i))
        listed = backup.list_backups()
        self.assertEqual(len(listed), backup.KEEP)
        self.assertEqual(listed[0]["name"], f"apex-backup-202612{1 + backup.KEEP + 2:02d}-090000.zip")
        for bad in ("../jobs.db", "apex-backup-20261201-090000.zip/../../x", "jobs.db", "", None,
                    "apex-backup-2026120-090000.zip"):
            self.assertIsNone(backup.path_of(bad), bad)
        self.assertIsNotNone(backup.path_of(listed[0]["name"]))

    def test_a_failure_leaves_nothing_behind(self):
        with mock.patch.object(backup, "_snapshot", side_effect=OSError("disk full")):
            with self.assertRaises(backup.BackupError):
                backup.make()
        self.assertEqual(backup.list_backups(), [])
        self.assertFalse(list((self.data / "backups").glob("*")))


class DailyTests(Base):
    def test_once_a_day_unless_off(self):
        now = datetime(2026, 12, 20, 10, 0, 0)
        on, off = FakeSettings(), FakeSettings(auto_backup="false")
        self.assertFalse(backup.due(off, now))
        self.assertTrue(backup.due(on, now), "none yet")
        self.assertIsNotNone(backup.tick(on, now))
        self.assertFalse(backup.due(on, now + timedelta(hours=23)))
        self.assertTrue(backup.due(on, now + timedelta(hours=24)))
        self.assertIsNone(backup.tick(on, now + timedelta(hours=1)))


@unittest.skipUnless(HAVE_FASTAPI, "fastapi not installed")
class HttpTests(Base):
    def setUp(self):
        super().setUp()
        import core.auth as auth
        from db.settings_db import SettingsDB
        from db.users_db import UsersDB
        self._saved_http = (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.APP_SECRET_KEY, cfg.ALLOW_SIGNUP,
                            UsersDB._instance, auth._serializer, SettingsDB._instance)
        cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR = self.data / "jobs.db", self.data / "profile.db", self.data / "sessions"
        cfg.APP_SECRET_KEY, cfg.ALLOW_SIGNUP = "test-signing-secret-" + "x" * 40, False
        UsersDB._instance = UsersDB(path=self.data / "users.db")
        SettingsDB._instance = SettingsDB(path=self.data / "settings2.db")
        auth._serializer = None
        from server.app import create_app
        app = create_app(ui_dir=self.home / "no-build", desktop_token="")
        self.client = TestClient(app, follow_redirects=False)
        self.client.post("/api/auth/signup", json={"email": "alice@example.com", "password": "correct-horse-battery"})
        cfg.ALLOW_SIGNUP = True
        self.bob = TestClient(app, follow_redirects=False)
        self.bob.post("/api/auth/signup", json={"email": "bob@example.com", "password": "correct-horse-battery"})

    def tearDown(self):
        import core.auth as auth
        from db.settings_db import SettingsDB
        from db.users_db import UsersDB
        (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.APP_SECRET_KEY, cfg.ALLOW_SIGNUP,
         UsersDB._instance, auth._serializer, SettingsDB._instance) = self._saved_http
        super().tearDown()

    def test_make_list_download_owner_only(self):
        r = self.client.get("/api/backups").json()
        self.assertEqual((r["backups"], r["auto"], r["keep"]), ([], True, backup.KEEP))
        self.assertEqual(r["key"]["where"], "env", "the tests set APP_ENCRYPTION_KEY")
        made = self.client.post("/api/backups").json()
        self.assertTrue(made["name"].startswith("apex-backup-"))
        got = self.client.get(f"/api/backups/{made['name']}")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.headers["content-type"], "application/zip")
        self.assertTrue(got.content.startswith(b"PK"))
        self.assertEqual(self.client.get("/api/backups/..%2Fjobs.db").status_code, 404)
        for method, url in (("get", "/api/backups"), ("post", "/api/backups"), ("get", f"/api/backups/{made['name']}")):
            self.assertEqual(getattr(self.bob, method)(url).status_code, 403, url)
        self.assertEqual(self.client.post("/api/settings", json={"auto_backup": "nope"}).status_code, 400)
        self.assertEqual(self.client.post("/api/settings", json={"auto_backup": "false"}).status_code, 200)
        self.assertFalse(self.client.get("/api/backups").json()["auto"])


if __name__ == "__main__":
    unittest.main()
