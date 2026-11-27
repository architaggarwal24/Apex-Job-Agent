"""
tests/test_cloud.py - the optional cloud sync (core/cloud.py) against a fake Supabase.

Checks what is sent (and, above all, what never is), that only a rotating refresh token
is kept, and that the routes are owner-only.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

import httpx

from core.cloud import CloudClient, CloudError, CloudSync, job_key, profile_payload
from db.jobs_db import JobsDB
from db.profile_db import ProfileDB
from db.settings_db import SettingsDB

URL, KEY = "https://example.supabase.co", "anon-key"


class FakeSupabase:
    def __init__(self):
        self.requests = []
        self.refresh_n = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"null")
        self.requests.append((request.method, request.url.path, dict(request.url.params), body, dict(request.headers)))
        if request.url.path == "/auth/v1/token":
            grant = request.url.params["grant_type"]
            if grant == "password" and body["password"] != "right":
                return httpx.Response(400, json={"error": "invalid_grant"})
            if grant == "refresh_token" and not body["refresh_token"].startswith("rt-"):
                return httpx.Response(401, json={"error": "bad"})
            self.refresh_n += 1
            return httpx.Response(200, json={"access_token": f"at-{self.refresh_n}", "refresh_token": f"rt-{self.refresh_n}",
                                             "user": {"id": "user-1", "email": body.get("email", "me@example.com")}})
        return httpx.Response(201)

    def sent(self, table):
        return [b for m, p, _, b, _ in self.requests if m == "POST" and p == f"/rest/v1/{table}"]


class CloudSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.settings = SettingsDB(path=d / "settings.db")
        self.profile = ProfileDB(path=d / "profile.db")
        self.profile.set_many({"full_name": "Asha Rao", "email": "asha@example.com", "phone": "+91 1",
                               "ethnicity": "secret", "authorized_to_work": "Yes"}, source="test")
        self.jobs = JobsDB(path=d / "jobs.db", user_id=1)
        self.jid = self.jobs.add({"url": "https://jobs.example/1", "title": "Engineer", "company": "Acme",
                                  "source": "linkedin", "description": "LONG DESCRIPTION"})
        self.fake = FakeSupabase()
        client = CloudClient(URL, KEY, transport=httpx.MockTransport(self.fake))
        self.sync = CloudSync(self.settings, client=client, profile_db=self.profile, jobs_db=self.jobs)
        os.environ["APEX_CLOUD_URL"], os.environ["APEX_CLOUD_ANON_KEY"] = URL, KEY
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("APEX_CLOUD_URL", "APEX_CLOUD_ANON_KEY")])

    def test_connect_keeps_only_an_encrypted_refresh_token(self):
        st = self.sync.connect("Me@Example.com", "right")
        self.assertTrue(st["connected"])
        self.assertEqual(self.settings.read("cloud_refresh_token"), "rt-1")
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(str(self.settings.path))) as db:    # closed: Windows cannot delete an open file
            raw = db.execute("SELECT value FROM settings WHERE key='cloud_refresh_token'").fetchone()[0]
        self.assertNotIn("rt-1", raw, "the token is encrypted at rest")
        self.assertNotIn("right", json.dumps([r[3] for r in self.fake.requests[1:]]), "the password is used once")

    def test_a_wrong_password_is_a_clear_error_and_nothing_is_stored(self):
        with self.assertRaisesRegex(CloudError, "wrong"):
            self.sync.connect("me@example.com", "nope")
        self.assertEqual(self.settings.read("cloud_refresh_token"), "")

    def test_sync_sends_the_summary_and_never_the_private_parts(self):
        self.sync.connect("me@example.com", "right")
        out = self.sync.sync()
        self.assertEqual(out["sent"]["applications"], 1)
        (profile,) = self.fake.sent("synced_profiles")[0]
        self.assertEqual(profile["data"]["full_name"], "Asha Rao")
        for private in ("ethnicity", "authorized_to_work", "search_positions", "skills_raw"):
            self.assertNotIn(private, profile["data"])
        (app,) = self.fake.sent("synced_applications")[0]
        self.assertEqual((app["title"], app["company"], app["stage"]), ("Engineer", "Acme", "found"))
        self.assertEqual(app["job_key"], job_key(self.jid))
        everything = json.dumps([r[3] for r in self.fake.requests])
        self.assertNotIn("LONG DESCRIPTION", everything)
        self.assertNotIn(self.jid, everything, "the local job id is never sent")
        self.assertEqual(self.settings.read("cloud_refresh_token"), "rt-2", "the rotated token replaces the old one")
        self.assertTrue(self.settings.read("cloud_last_sync"))
        (prune,) = [r for r in self.fake.requests if r[0] == "DELETE"]
        self.assertEqual(prune[2]["synced_at"], "lt." + app["synced_at"], "rows this sync did not touch are pruned")

    def test_every_rest_call_uses_the_users_token_not_the_anon_key(self):
        self.sync.connect("me@example.com", "right")
        self.sync.sync()
        for m, path, _, _, headers in self.fake.requests:
            if path.startswith("/rest/"):
                self.assertEqual(headers["authorization"], "Bearer at-2", path)

    def test_sync_needs_a_sign_in_and_disconnect_forgets(self):
        with self.assertRaisesRegex(CloudError, "Sign in"):
            self.sync.sync()
        self.sync.connect("me@example.com", "right")
        self.assertFalse(self.sync.disconnect()["connected"])
        self.assertEqual(self.settings.read("cloud_refresh_token"), "")

    def test_an_insecure_url_is_refused(self):
        with self.assertRaises(CloudError):
            CloudClient("http://evil.example", KEY)
        with self.assertRaises(CloudError):
            CloudClient("", "")


class ApplicationRowTests(unittest.TestCase):
    def test_values_fit_the_website_columns_so_one_odd_job_cannot_fail_the_whole_sync(self):
        from core.cloud import TEXT_LIMITS, application_rows
        job = {"job_id": "j1", "title": "T" * 900, "company": "C" * 900, "location": "L" * 900,
               "source": "S" * 99, "stage": "applied", "ai_score": 87, "found_at": "", "applied_at": None}
        row = application_rows([job], "u", "d", "2026-11-28T00:00:00+00:00")[0]
        for k, limit in TEXT_LIMITS.items():
            self.assertLessEqual(len(row[k]), limit, k)
        self.assertEqual((row["ai_score"], row["found_at"], row["location"][:3]), (87, None, "LLL"))

    def test_a_score_outside_0_to_100_is_left_out_not_sent(self):
        from core.cloud import application_rows
        for bad in (-1, 101, True, 55.5, "80"):
            row = application_rows([{"job_id": "j", "ai_score": bad}], "u", "d")[0]
            self.assertIsNone(row["ai_score"], repr(bad))
        self.assertIsNone(application_rows([{"job_id": "j"}], "u", "d")[0]["title"])


class ProfilePayloadTests(unittest.TestCase):
    def test_private_categories_are_dropped(self):
        fake = mock.Mock()
        fake.get_by_category.return_value = {
            "personal": [{"key": "email", "value": "a@b.c"}], "identity": [{"key": "ethnicity", "value": "x"}],
            "meta": [{"key": "resume_summary", "value": "y"}], "search": [{"key": "search_positions", "value": "[]"}]}
        self.assertEqual(profile_payload(fake), {"email": "a@b.c"})

    def test_only_the_summary_the_privacy_policy_lists_is_sent(self):
        """The real profile, every field filled: sensitive and unused fields stay on the computer."""
        import tempfile
        from db.profile_db import ProfileDB
        with tempfile.TemporaryDirectory() as d:
            db = ProfileDB(path=Path(d) / "profile.db")
            for fields in db.get_by_category().values():
                for f in fields:
                    db.set(f["key"], "2000" if f["key"].endswith(("_year", "_years")) else "x")
            sent = profile_payload(db)
        from core.cloud import SYNCED_PROFILE_FIELDS
        self.assertEqual(set(sent), set(SYNCED_PROFILE_FIELDS))
        for never in ("date_of_birth", "gender", "nationality", "current_ctc_lpa", "expected_ctc_lpa",
                      "salary_expectation", "cover_letter", "tenth_score", "graduation_score", "ethnicity",
                      "require_sponsorship", "disability_status", "resume_summary"):
            self.assertNotIn(never, sent)
        root = Path(__file__).resolve().parent.parent
        for policy in (root / "site" / "src" / "app" / "privacy" / "page.jsx",       # the website, when it is checked
                       root.parent / "site" / "src" / "app" / "privacy" / "page.jsx"):  # out inside or beside the app
            if not policy.exists():
                continue
            text = policy.read_text(encoding="utf-8").lower()
            for words in ("date of birth", "gender", "salary", "cover letters"):
                self.assertIn(words, text, f"the privacy policy says {words} are never synced")


try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False


@unittest.skipUnless(HAVE_FASTAPI, "fastapi not installed")
class CloudRouteTests(unittest.TestCase):
    def setUp(self):
        from tests import test_http_auth as _http
        self._h = _http
        _http.HttpAuthTests.setUp(self)

    def tearDown(self):
        self._h.HttpAuthTests.tearDown(self)

    def test_cloud_routes_are_owner_only(self):
        from core.config import cfg
        owner = TestClient(self.app)
        owner.post("/api/auth/signup", json={"email": "o@example.com", "password": "correct-horse-battery"})
        cfg.ALLOW_SIGNUP = True
        bob = TestClient(self.app)
        bob.post("/api/auth/signup", json={"email": "b@example.com", "password": "correct-horse-battery"})
        for path in ("/api/cloud/status",):
            self.assertEqual(bob.get(path).status_code, 403)
        for path in ("/api/cloud/connect", "/api/cloud/sync", "/api/cloud/disconnect"):
            self.assertEqual(bob.post(path, json={}).status_code, 403, path)
        st = owner.get("/api/cloud/status")
        self.assertEqual(st.status_code, 200)
        self.assertIn("configured", st.json())


if __name__ == "__main__":
    unittest.main()
