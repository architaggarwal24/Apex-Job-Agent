"""
tests/test_audit_fixes.py - regression tests for the findings in docs/security-audit/.

Each test names the finding it guards. They run against the real app (FastAPI
TestClient) or the real stores with throwaway SQLite files, like the rest of the suite.
"""

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False

if HAVE_FASTAPI:
    from tests import test_http_auth as _http   # its setUp/tearDown, without collecting its tests

PW = "correct-horse-battery"


@unittest.skipUnless(HAVE_FASTAPI, "fastapi + httpx not installed")
class OwnerBoundaryTests(unittest.TestCase):
    """Findings 3, 4, 6, 7, 12, 13: a second account never reaches the owner's data."""

    def setUp(self):
        _http.HttpAuthTests.setUp(self)
        from core.config import cfg
        self._saved_paths = (cfg.RESUME_PATH, cfg.SCREENSHOTS_DIR)
        cfg.RESUME_PATH = self.tmp_path / "resume.pdf"
        cfg.SCREENSHOTS_DIR = self.tmp_path / "shots"
        cfg.SCREENSHOTS_DIR.mkdir()
        self.owner = self._client("owner@example.com")
        cfg.ALLOW_SIGNUP = True
        self.bob = self._client("bob@example.com")

    def tearDown(self):
        from core.config import cfg
        cfg.RESUME_PATH, cfg.SCREENSHOTS_DIR = self._saved_paths
        _http.HttpAuthTests.tearDown(self)

    def _client(self, email):
        c = TestClient(self.app, follow_redirects=False)
        self.assertEqual(c.post("/api/auth/signup", json={"email": email, "password": PW}).status_code, 200)
        return c

    def _owner_job(self):
        from db.jobs_db import JobsDB
        return JobsDB(user_id=1).add({"url": "https://jobs.example/owner/1", "title": "Engineer",
                                      "company": "Acme", "source": "linkedin"})

    def test_profile_resume_prefs_and_status_are_owner_only(self):
        for method, path, kw in (("get", "/api/profile", {}), ("get", "/api/profile/flat", {}),
                                 ("post", "/api/profile", {"json": {"phone": "1"}}),
                                 ("get", "/api/search-prefs", {}),
                                 ("post", "/api/search-prefs", {"json": {"positions": ["x"]}}),
                                 ("get", "/api/status", {}),
                                 ("post", "/api/setup/upload-resume",
                                  {"files": {"file": ("r.pdf", b"%PDF-1.4 x", "application/pdf")}})):
            self.assertEqual(getattr(self.bob, method)(path, **kw).status_code, 403, path)
        self.assertEqual(self.owner.get("/api/profile/flat").status_code, 200)

    def test_resume_upload_is_bounded_and_checked(self):
        from db.resumes_db import MAX_BYTES
        big = b"%PDF-1.4\n" + b"0" * (MAX_BYTES + 10)
        r = self.owner.post("/api/setup/upload-resume", files={"file": ("r.pdf", big, "application/pdf")})
        self.assertEqual(r.status_code, 413)
        r = self.owner.post("/api/setup/upload-resume", files={"file": ("r.pdf", b"not a pdf", "application/pdf")})
        self.assertEqual(r.status_code, 400)
        from core.config import cfg
        self.assertFalse(cfg.RESUME_PATH.exists(), "a refused upload leaves nothing behind")

    def test_ghostwriter_is_owner_only(self):
        jid = self._owner_job()
        self.assertEqual(self.bob.get(f"/api/ghostwriter/context/{jid}").status_code, 403)
        self.assertEqual(self.bob.post(f"/api/ghostwriter/chat/{jid}", json={"message": "hi"}).status_code, 403)
        self.assertEqual(self.owner.get(f"/api/ghostwriter/context/{jid}").status_code, 200)

    def test_apply_status_and_limits_are_not_readable_by_another_user(self):
        jid = self._owner_job()
        self.assertEqual(self.bob.get(f"/api/apply/status/{jid}").status_code, 404)
        self.assertEqual(self.bob.get("/api/apply/limits").status_code, 403)
        self.assertEqual(self.owner.get("/api/apply/limits").status_code, 200)

    def test_screenshots_are_served_only_to_the_jobs_owner(self):
        from core.config import cfg
        jid = self._owner_job()
        (cfg.SCREENSHOTS_DIR / f"{jid}_submitted_1.png").write_bytes(b"\x89PNG fake")
        self.assertEqual(self.owner.get(f"/screenshots/{jid}_submitted_1.png").status_code, 200)
        self.assertEqual(self.bob.get(f"/screenshots/{jid}_submitted_1.png").status_code, 404)
        for bad in ("..%2Fjobs.db", "x.png", f"{jid}_a.txt"):
            self.assertEqual(self.owner.get(f"/screenshots/{bad}").status_code, 404, bad)
        anon = TestClient(self.app, follow_redirects=False)
        self.assertEqual(anon.get(f"/screenshots/{jid}_submitted_1.png").status_code, 303, "signed out: sent to sign in")

    def test_settings_reads_hide_notification_addresses_and_secrets_from_non_owners(self):
        from db.settings_db import SettingsDB
        SettingsDB.get().write("notify_email_to", "owner-inbox@example.com")
        mine = self.owner.get("/api/settings").json()["settings"]
        theirs = self.bob.get("/api/settings").json()["settings"]
        self.assertEqual(mine.get("notify_email_to"), "owner-inbox@example.com")
        self.assertNotIn("notify_email_to", theirs)
        self.assertEqual(self.bob.get("/api/settings/raw/notify_email_to").status_code, 403)


@unittest.skipUnless(HAVE_FASTAPI, "fastapi + httpx not installed")
class RunnerUploadGuardTests(unittest.TestCase):
    """Unverified lead: the screenshot body was spooled before the token was checked."""

    def setUp(self):
        _http.HttpAuthTests.setUp(self)

    def tearDown(self):
        _http.HttpAuthTests.tearDown(self)

    def test_no_token_is_refused_before_the_body_is_read(self):
        r = self.client.post("/api/runner/abc/screenshot", files={"file": ("a.png", b"x" * 100, "image/png")})
        self.assertEqual(r.status_code, 401)

    def test_an_oversized_declared_body_is_refused(self):
        r = self.client.post("/api/runner/abc/screenshot", content=b"x" * 10,
                             headers={"content-length": str(50 * 1024 * 1024),
                                      "authorization": "Bearer apxr_whatever"})
        self.assertEqual(r.status_code, 413)


class ProxyHeaderTests(unittest.TestCase):
    """Finding 5: uvicorn must not trust X-Forwarded-For unless a proxy is named."""

    def test_main_turns_proxy_headers_off_by_default(self):
        src = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
        self.assertIn("proxy_headers=bool(trusted)", src)
        self.assertIn('os.getenv("TRUSTED_PROXY_IPS", "")', src)


class SseRevocationTests(unittest.TestCase):
    """Finding 8: an open stream ends once its session is revoked."""

    def test_stream_stops_when_the_session_is_no_longer_allowed(self):
        from server import sse
        db = SimpleNamespace(event_head=lambda: 0, events_since=lambda last: [])
        allowed = iter([True, False])

        async def run():
            out = []
            async for frame in sse.stream(db, None, poll=0.0, still_allowed=lambda: next(allowed), recheck=0.0):
                out.append(frame)
                if len(out) > 50:
                    break
            return out

        frames = asyncio.run(run())
        self.assertTrue(frames[0].startswith("retry:"))
        self.assertLess(len(frames), 50, "the stream ended instead of running on")


class ScoreFailsClosedTests(unittest.TestCase):
    """Finding 11: a failed score is left empty, never stored as 50."""

    JOB = {"job_id": "j1", "title": "Backend Engineer", "company": "Acme", "description": "Python APIs"}

    def _score(self, **llm):
        from intelligence import scorer
        with mock.patch.object(scorer, "_heuristic_prefilter", return_value=None), \
             mock.patch.object(scorer.LLM, "chat_json", **llm):
            return scorer.score_job(dict(self.JOB), {})

    def test_an_exception_or_a_bad_reply_leaves_no_score(self):
        for llm in ({"side_effect": RuntimeError("down")}, {"return_value": {}},
                    {"return_value": {"score": "high"}}, {"return_value": {"score": True}},
                    {"return_value": {"score": float("nan")}}, {"return_value": None}):
            self.assertIsNone(self._score(**llm)["score"], llm)

    def test_a_good_reply_is_clamped(self):
        self.assertEqual(self._score(return_value={"score": 140, "reason": "x"})["score"], 100)

    def test_the_batch_does_not_store_a_failed_score(self):
        from intelligence import scorer
        db = mock.Mock()
        with mock.patch.object(scorer, "_llm_scoring_enabled", return_value=True), \
             mock.patch.object(scorer, "_heuristic_prefilter", return_value=None), \
             mock.patch.object(scorer, "_save_quick_fit"), \
             mock.patch.object(scorer.LLM, "chat_json", side_effect=RuntimeError("down")):
            out = scorer.score_jobs_batch([dict(self.JOB)], {}, jobs_db=db)
        db.update_score.assert_not_called()
        self.assertIsNone(out[0].get("ai_score"))


class DailyCapCountsRunnerSubmitsTests(unittest.TestCase):
    """Finding 10: approved submits waiting for a runner count toward the cap."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "jobs.db"

    def test_open_real_submits_are_counted_and_dry_runs_are_not(self):
        from applier.queue_worker import applied_or_in_flight
        from db.jobs_db import JobsDB
        from db.runner_db import RunnerTaskStore
        jobs = JobsDB(path=self.path, user_id=1)
        tasks = RunnerTaskStore(1, self.path)
        self.assertEqual(applied_or_in_flight(jobs), 0)
        tasks.enqueue("a", "submit", {"dry_run": False}, now=0)
        tasks.enqueue("b", "submit", {"dry_run": True}, now=0)
        tasks.enqueue("c", "apply", {}, now=0)
        self.assertEqual(applied_or_in_flight(jobs), 1)
        self.assertEqual(RunnerTaskStore(2, self.path).count_open_real_submits(), 0, "per user")


class SubmitHeldToReviewTests(unittest.TestCase):
    """Finding 9: the submit pass refuses values that were not in the approved packet."""

    @staticmethod
    def field(label, value, kind="text"):
        from applier.form_analyzer import FormField
        return FormField(label=label, field_key="k", selector="#x", field_type=kind, options=[],
                         is_required=False, db_value=value, needs_manual=False, placeholder="")

    def test_unreviewed_or_changed_values_are_reported(self):
        from applier.form_analyzer import FormAnalysis
        from applier.universal import unreviewed_fields
        approved = {"email": "me@example.com", "notice period": "30 days"}
        same = FormAnalysis("u", "j", [self.field("Email", "me@example.com"), self.field("Resume", "/r.pdf", "file")])
        self.assertEqual(unreviewed_fields(same, approved), [])
        changed = FormAnalysis("u", "j", [self.field("Email", "me@example.com"),
                                          self.field("Date of birth", "1990-01-01"),
                                          self.field("Notice period", "60 days")])
        self.assertEqual(unreviewed_fields(changed, approved), ["Date of birth", "Notice period"])
        self.assertEqual(unreviewed_fields(changed, None), [], "no packet: nothing to hold it to")


if __name__ == "__main__":
    unittest.main()
