# tests/test_runner_agent.py
"""
The runner's browser agent (runner/agent.py): what it is told, the guard that holds
the final Submit (in a real Chromium page), how its report becomes the review (values
checked against your profile and answers here - anything else is the AI's and is
flagged), and one whole pass: the REAL browser-use agent in a real headless browser,
its AI calls going through the real hub (RunnerHub.llm) to a scripted fake provider.
Nothing reaches a real model or the network.
"""

import json
import re
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runner import agent as AG                        # noqa: E402
from tests import test_runner_client as TRC           # noqa: E402

HAVE_BU = AG.available() is None


def chromium_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


HAVE_CHROMIUM = chromium_ok()


FORM = """<!doctype html><html><head><title>Apply</title></head><body>
<button id=top type=button>Apply</button>
<h1>Backend Engineer at Acme</h1>
<form id=f action="/submitted" method=post enctype="multipart/form-data">
<label>Full name <input name=name required></label><br>
<label>Email <input name=email type=email required></label><br>
<label>Resume <input name=resume type=file></label><br>
<label>Why do you want to join Acme? <textarea name=why></textarea></label><br>
<button type=button id=next>Next</button>
<button type=button id=spa onclick="fetch('/spa', {method: 'POST', body: 'x'})">Send application</button>
<button type=submit id=go>Submit application</button></form></body></html>"""


class VersionTests(unittest.TestCase):
    """browser-use 1.0 is a rewrite with a different API: the agent says so and the built-ins run."""

    def test_a_1x_browser_use_is_turned_down_by_name(self):
        with mock.patch.dict("sys.modules", {"browser_use": object()}), mock.patch.object(AG, "_bu_version", lambda: "1.0.9"):
            why = AG.available()
        self.assertIn("1.0.9", why)
        self.assertIn("<1.0", why)

    def test_a_0x_browser_use_is_fine(self):
        with mock.patch.dict("sys.modules", {"browser_use": object()}), mock.patch.object(AG, "_bu_version", lambda: "0.13.14"):
            self.assertIsNone(AG.available())


class FormSite:
    """A job application page on 127.0.0.1 that records every POST (a submission)."""

    def __init__(self):
        self.posts = []
        site = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = FORM.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                site.posts.append(self.path)
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<p>Thank you for applying</p>")
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/job"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TaskTests(unittest.TestCase):
    JOB = {"title": "Backend Engineer", "company": "Acme", "url": "https://boards.greenhouse.io/acme/jobs/1"}

    def test_an_apply_pass_never_submits(self):
        t = AG.build_task("apply", self.JOB, {"full_name": "Priya Sharma", "email": "p@example.com"},
                          [{"question": "Notice period?", "answer": "30 days"}], {}, {"cover_letter": "Dear Acme"}, "cv.pdf")
        self.assertIn("NEVER press the final Submit", t)
        self.assertIn("- Full name: Priya Sharma", t)
        self.assertIn("- Notice period?: 30 days", t)
        self.assertIn('Upload the resume file "cv.pdf"', t)
        self.assertIn("never type a password", t)
        self.assertIn("drafted=true", t)
        self.assertIn("Dear Acme", t)

    def test_an_approved_submit_and_a_practice_one(self):
        t = AG.build_task("submit", self.JOB, {}, [], {"notice period": "45 days"}, None, None)
        self.assertIn("APPROVED", t)
        self.assertIn("press the final submit / send button once", t)
        self.assertIn("- notice period: 45 days", t)
        p = AG.build_task("submit", self.JOB, {}, [], {}, None, None, dry_run=True)
        self.assertIn("STOP before the final submit button", p)

    def test_domains(self):
        self.assertEqual(AG.site_of("boards.greenhouse.io"), "greenhouse.io")
        self.assertEqual(AG.site_of("jobs.tata.co.in"), "tata.co.in")
        d = AG.allowed_domains("https://careers.acme.com/jobs/1")
        self.assertEqual(d[0], "*.acme.com")
        self.assertEqual(d[-1], "careers.acme.com")
        self.assertIn("*.myworkdayjobs.com", d)
        self.assertNotIn("google.com", d)
        self.assertIn("search", AG.EXCLUDED_ACTIONS)
        self.assertIn("evaluate", AG.EXCLUDED_ACTIONS)


class ReviewTests(unittest.TestCase):
    def test_where_each_value_came_from_is_checked_here(self):
        fields = [{"label": "Full name", "value": "Priya Sharma", "required": True},
                  {"label": "Email", "value": "priya@example.com"},
                  {"label": "Notice period", "value": "30 days"},
                  {"label": "Expected CTC", "value": "28 LPA"},
                  {"label": "Why Acme?", "value": "I like robots", "type": "textarea", "drafted": True},
                  {"label": "Years of Python", "value": "9"},                     # claimed, but nothing says so
                  {"label": "Willing to relocate?", "value": "Yes"},
                  {"label": "Do you have a criminal record?", "value": "Yes"},                 # a short value, another question
                  {"label": "Willing to relocate to Pune?", "value": "Yes", "drafted": True},   # the agent says it guessed
                  {"label": "Resume", "type": "file", "value": "cv.pdf"}, {"label": "", "value": "x"}]
        out = AG.review_fields(fields, {"full_name": "Priya Sharma", "email": "priya@example.com", "willing_to_relocate": "Yes"},
                               [{"id": 7, "question": "Notice period?", "answer": "30 days"}], {"expected_ctc": "28 LPA"})
        by = {f["label"]: f for f in out}
        self.assertEqual(set(by), {"Full name", "Email", "Notice period", "Expected CTC", "Why Acme?", "Years of Python",
                                   "Willing to relocate?", "Do you have a criminal record?", "Willing to relocate to Pune?"})
        self.assertEqual(by["Willing to relocate?"]["hit"]["source"], "profile")
        self.assertIsNone(by["Do you have a criminal record?"]["hit"], "a 'Yes' is not backed by a fact about something else")
        self.assertIsNone(by["Willing to relocate to Pune?"]["hit"], "a draft stays a draft")
        self.assertEqual(by["Full name"]["hit"]["source"], "profile")
        self.assertEqual((by["Notice period"]["hit"]["source"], by["Notice period"]["hit"]["entry_id"]), ("answer_bank", 7))
        self.assertEqual(by["Expected CTC"]["hit"]["source"], "application")
        self.assertIsNone(by["Why Acme?"]["hit"])
        self.assertIsNone(by["Years of Python"]["hit"])
        from applier import review
        packet = {f["label"]: f for f in review.build_fields(out)}
        self.assertFalse(packet["Full name"]["flagged"])
        self.assertTrue(packet["Why Acme?"]["flagged"], "a draft is flagged for you")
        self.assertTrue(packet["Years of Python"]["flagged"], "a value nothing backs is flagged too")
        self.assertEqual(packet["Notice period"]["source"], "answer_bank")


class FakeHistory:
    def __init__(self, report=None, errors=()):
        self.structured_output, self._errors = report, list(errors)

    def errors(self):
        return self._errors

    def final_result(self):
        return None


class ResultTests(unittest.TestCase):
    def setUp(self):
        _, self.Report = AG.report_models()
        self.ctx = SimpleNamespace(pages=[SimpleNamespace(url="https://boards.greenhouse.io/acme/jobs/1", is_closed=lambda: False)])

    def result(self, kind="apply", report=None, errors=(), hold=None, dry_run=False, sent=False):
        with mock.patch.object(AG, "held_in", lambda page: hold), mock.patch.object(AG, "_looks_sent", lambda p: sent):
            return AG.AgentEngine()._result(kind, self.ctx, FakeHistory(report, errors), self.Report, {}, [], {}, dry_run)

    def rep(self, status, fields=None, message=""):
        return self.Report(status=status, message=message, fields=fields or [{"label": "Email", "value": "a@b.co"}])

    def test_ready_is_a_review(self):
        r = self.result(report=self.rep("ready"), hold={"label": "Submit application", "url": "u"})
        self.assertTrue(r["success"])
        self.assertEqual(r["review"]["fields"][0]["label"], "Email")
        self.assertEqual(r["held"]["label"], "Submit application")

    def test_a_person_is_needed(self):
        for status, words in (("login_required", "Login wall"), ("captcha", "CAPTCHA"), ("closed", "no longer accepting")):
            r = self.result(report=self.rep(status))
            self.assertFalse(r["success"])
            self.assertIn(words, r["error"])
        from applier import failures
        self.assertEqual(failures.classify(AG.STATUS_ERRORS["login_required"]), "login_required")
        self.assertEqual(failures.classify(AG.STATUS_ERRORS["captcha"]), "captcha")
        self.assertEqual(failures.classify(AG.STATUS_ERRORS["closed"]), "job_closed")

    def test_giving_up_lets_the_built_ins_try(self):
        with self.assertRaises(AG.AgentGaveUp) as ctx:
            self.result(report=None, errors=["this application reached its AI budget of $0.25"])
        self.assertIn("AI budget", str(ctx.exception))
        with self.assertRaises(AG.AgentGaveUp):
            self.result(report=self.rep("stuck", message="the date picker would not open"))

    def test_an_apply_pass_that_sent_anyway_is_loud(self):
        r = self.result(report=self.rep("submitted"))
        self.assertFalse(r["success"])
        self.assertIn("may have received the application already", r["error"])
        r = self.result(report=self.rep("ready"), sent=True)
        self.assertFalse(r["success"])

    def test_submit(self):
        self.assertTrue(self.result("submit", report=self.rep("submitted"))["success"])
        self.assertTrue(self.result("submit", report=self.rep("ready"), dry_run=True)["dry_run"])
        with self.assertRaises(AG.AgentGaveUp):
            self.result("submit", report=self.rep("ready"))


@unittest.skipUnless(HAVE_CHROMIUM, "no usable Chromium for Playwright")
class GuardTests(unittest.TestCase):
    """GUARD_JS in a real page: the final button and a form submission are held."""

    @classmethod
    def setUpClass(cls):
        cls.site = FormSite()
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.site.close()

    def page(self, allow=False):
        ctx = self.browser.new_context()
        self.addCleanup(ctx.close)
        AG.install_guard(ctx, allow=allow)
        p = ctx.new_page()
        p.goto(self.site.url)
        return ctx, p

    def fill(self, p):
        p.fill("[name=name]", "Priya Sharma")
        p.fill("[name=email]", "priya@example.com")

    def test_the_final_button_is_held_on_a_filled_form(self):
        before = len(self.site.posts)
        ctx, p = self.page()
        self.fill(p)
        p.click("#go")
        p.wait_for_selector("#apex-held")
        self.assertEqual(len(self.site.posts), before, "nothing was sent")
        self.assertEqual(p.get_attribute("#go", "data-apex-final"), "1")
        self.assertEqual(AG.held(ctx)["label"], "Submit application")
        self.assertIn("held for your review", p.inner_text("#apex-held"))

    def test_a_script_driven_send_button_is_held(self):
        before = len(self.site.posts)
        ctx, p = self.page()
        self.fill(p)
        p.click("#spa")
        p.wait_for_selector("#apex-held")
        time.sleep(0.3)
        self.assertEqual(len(self.site.posts), before, "the button's own script never ran")
        self.assertEqual(p.get_attribute("#spa", "data-apex-final"), "1")

    def test_moving_on_is_not_held(self):
        ctx, p = self.page()
        self.fill(p)
        p.click("#next")
        p.click("#top")                                       # an "Apply" outside the form
        self.assertIsNone(AG.held(ctx))

    def test_a_script_submit_is_held_too(self):
        before = len(self.site.posts)
        ctx, p = self.page()
        self.fill(p)
        p.evaluate("document.getElementById('f').submit()")
        p.evaluate("document.getElementById('f').requestSubmit()")
        time.sleep(0.3)
        self.assertEqual(len(self.site.posts), before)
        self.assertIsNotNone(AG.held(ctx))

    def test_an_approved_submit_goes_through(self):
        before = len(self.site.posts)
        ctx, p = self.page(allow=True)
        self.fill(p)
        with p.expect_navigation():
            p.click("#go")
        self.assertEqual(len(self.site.posts), before + 1)

    def test_an_empty_form_is_not_mistaken_for_an_application(self):
        ctx, p = self.page()
        p.evaluate("document.getElementById('f').submit()")
        p.wait_for_load_state()
        self.assertIn("Thank you", p.inner_text("body"))


# ── one whole pass with the real browser-use agent ────────────────

class ScriptedProvider:
    """The 'AI provider' behind RunnerHub.llm: reads the page browser-use describes and
    answers with browser-use actions - fill, upload, try to submit, then report."""

    def __init__(self):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def factory(self, cfg):
        return self

    @staticmethod
    def text(messages):
        out = []
        for m in messages:
            c = m["content"]
            out.append(c if isinstance(c, str) else " ".join(p.get("text", "") for p in c if p.get("type") == "text"))
        return "\n".join(out)

    phase = 0
    saw_banner = False

    def create(self, **kw):
        self.calls.append(kw)
        page = self.text(kw["messages"])
        idx = lambda rx: int(re.findall(rx, page)[-1])            # the latest page description
        self.phase += 1
        n = self.phase
        if n == 1:
            # the path browser-use offers for uploads: /tmp/... here, C:\Users\... on Windows (spaces allowed)
            pdf = re.findall(r"<available_file_paths>([^\n<]+?\.pdf)\s*\n", self.text(kw["messages"]))[-1]
            actions = [{"input": {"index": idx(r"\[(\d+)\]<input name=name"), "text": "Priya Sharma"}},
                       {"input": {"index": idx(r"\[(\d+)\]<input name=email"), "text": "priya@example.com"}},
                       {"input": {"index": idx(r"\[(\d+)\]<textarea name=why"), "text": "I build robots"}},
                       {"upload_file": {"index": idx(r"\[(\d+)\]<input name=resume"), "path": pdf}}]
        elif n == 2:
            actions = [{"click": {"index": idx(r"\[(\d+)\]<button type=submit")}}]
        else:
            self.saw_banner = "held for your review" in page
            actions = [{"done": {"success": True, "data": {"status": "ready", "message": "Filled; submit held", "fields": [
                {"label": "Full name", "type": "text", "value": "Priya Sharma", "required": True, "options": [], "drafted": False},
                {"label": "Email", "type": "text", "value": "priya@example.com", "required": True, "options": [], "drafted": False},
                {"label": "Why do you want to join Acme?", "type": "textarea", "value": "I build robots", "required": False,
                 "options": [], "drafted": True}]}}}]
        body = {"thinking": "", "evaluation_previous_goal": "ok", "memory": "", "next_goal": f"step {n}", "action": actions}
        usage = SimpleNamespace(prompt_tokens=3000, completion_tokens=100)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(body)), finish_reason="stop")], usage=usage)


@unittest.skipUnless(HAVE_BU and HAVE_CHROMIUM, "browser-use or Chromium not available")
class WholePassTests(TRC.Base):
    def setUp(self):
        super().setUp()
        from applier.runner_hub import RunnerHub
        from applier.session import ApplicationSession
        from core.config import cfg
        from db.jobs_db import JobsDB
        from db.runner_db import RunnerTokenStore
        from db.settings_db import SettingsDB
        from tests.test_agent_llm import FakeSettings
        self.path = self.dir / "jobs.db"
        saved = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=self.dir / "settings.db")
        self.addCleanup(setattr, SettingsDB, "_instance", saved)
        resume = self.dir / "Priya Resume.pdf"
        resume.write_bytes(TRC.PDF)
        self._sessions = cfg.SESSIONS_DIR
        cfg.SESSIONS_DIR = self.dir / "sessions"
        cfg.SESSIONS_DIR.mkdir()
        self.addCleanup(lambda: setattr(cfg, "SESSIONS_DIR", self._sessions))
        for p in (mock.patch.object(cfg, "JOBS_DB_PATH", self.path), mock.patch.object(cfg, "DATA_DIR", self.dir),
                  mock.patch.object(cfg, "RESUME_PATH", resume), mock.patch.object(cfg, "SCREENSHOTS_DIR", self.dir / "shots"),
                  mock.patch.object(cfg, "opera_exe", lambda: ""),
                  mock.patch("applier.session.Orchestrator._settings", staticmethod(lambda: TRC.Settings())),
                  mock.patch("applier.session.Orchestrator._dry_run_enabled", staticmethod(lambda: False)),
                  mock.patch("applier.preflight.fetch_page", lambda url: (200, ""))):
            p.start()
            self.addCleanup(p.stop)
        (self.dir / "shots").mkdir()
        self.site = FormSite()
        self.addCleanup(self.site.close)
        self.db = JobsDB(path=self.path, user_id=1)
        self.profile_db = TRC.FakeProfileDB()
        self.token = {"id": RunnerTokenStore(1, self.path).builtin_id()}
        self.provider = ScriptedProvider()

        def orchestrator(job):
            from applier.session import Orchestrator
            o = Orchestrator.__new__(Orchestrator)
            o.job_id, o.job = job["job_id"], self.db.get_by_id(job["job_id"])
            o.profile_db, o.jobs_db = self.profile_db, JobsDB(path=self.path)
            o.session = ApplicationSession.load(job["job_id"]) or ApplicationSession(
                job_id=job["job_id"], job_url=job["url"], job_title=job["title"], company=job["company"], source="linkedin")
            return o
        self.hub = RunnerHub(1, self.path, orchestrator_factory=orchestrator, profile_provider=lambda u: {"_flat": TRC.PROFILE},
                             screenshots_dir=self.dir / "server-shots", root=self.dir / "resumes",
                             settings_db=FakeSettings(llm_provider="openai"), llm_client=self.provider.factory,
                             waiter=lambda s: time.sleep(min(s, 0.05)))

    def test_the_agent_fills_the_form_holds_submit_and_the_review_flags_its_draft(self):
        from runner import runner as R
        from tests.test_runner_browsers import FakeProbe
        jid = self.db.add({"url": self.site.url, "title": "Backend Engineer", "company": "Acme", "source": "linkedin",
                           "description": "Build services."})
        self.db.transition(jid, "preparing")
        task, _ = self.hub.enqueue(self.db.get_by_id(jid), "apply", {})
        chooser = R.BrowserChooser(self.dir / "profile", probe=FakeProbe("linux"), headless=True)
        runner = R.Runner(R.LocalBackend(self.hub, self.token["id"]), None, chooser=chooser,
                          agent=AG.AgentEngine(max_steps=6), sleep=lambda s: None)

        def until_done():
            while self.db.get_by_id(jid)["stage"] == "preparing":
                time.sleep(0.2)
            runner.stop()
        threading.Thread(target=until_done, daemon=True).start()
        self.after(240, runner.stop)
        runner.run()

        job = self.db.get_by_id(jid)
        steps = [e["detail"].get("step") for e in self.db.get_application(jid)["events"] if e["kind"] == "step"]
        self.assertEqual(job["stage"], "ready_for_review", steps)
        self.assertEqual(self.site.posts, [], "the agent's click on Submit application was held: nothing was sent")
        self.assertTrue(self.provider.saw_banner, "the agent was shown that the submit is held")
        self.assertIn("agent_started", steps)
        self.assertNotIn("agent_fallback", steps)
        from db.review_db import ReviewStore
        from db.answer_bank_db import PROFILE_OWNER_ID
        packet = None
        for owner in (1, PROFILE_OWNER_ID):
            packet = packet or ReviewStore(owner, self.path).get(jid)
        fields = {f["label"]: f for f in packet["fields"]}
        self.assertEqual(fields["Full name"]["source"], "profile")
        self.assertFalse(fields["Email"]["flagged"])
        self.assertTrue(fields["Why do you want to join Acme?"]["flagged"], "the agent's draft is flagged in yellow")
        t = self.hub.tasks.get(task["id"])
        self.assertEqual(t["llm_calls"], 3)
        first = self.provider.calls[0]
        self.assertEqual(first["model"], "gpt-4.1", "the server's agent model, not what the runner said")
        self.assertIn("NEVER press the final Submit", json.dumps(first["messages"]))


if __name__ == "__main__":
    unittest.main()


# ── when the runner uses the agent, and when the built-ins ────────

class FakeAgent:
    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    def run(self, kind, ctx, cdp_url, job, payload, emit, resume_path, llm, dry_run=False, page=None, refill_open=False):
        self.calls.append({"kind": kind, "cdp_url": cdp_url, "llm": llm, "dry_run": dry_run, "url": job["url"],
                           "page": page, "refill_open": refill_open})
        if isinstance(self.outcome, Exception):
            raise self.outcome
        emit("step", {"step": "agent_started", "message": "The browser agent is filling the form"})
        return self.outcome


class FakeChooser:
    def __init__(self, browser):
        self.browser, self.cdp_url = browser, None

    def report(self, config):
        return {"os": "linux", "found": [], "default": None, "custom": None}

    @__import__("contextlib").contextmanager
    def open(self, config, emit):
        with self.browser() as ctx:
            self.cdp_url = "http://127.0.0.1:9"
            yield ctx
        self.cdp_url = None


class RunnerChoiceTests(TRC.Base):
    OK = {"success": True, "error": "", "screenshots": [], "missing_fields": [],
          "review": {"fields": [{"label": "Email", "value": "a@b.co", "type": "text"}], "url": "u"}}

    def go(self, agent, *, enabled=True, site_type="greenhouse", chat="llm", kind="apply", params=None):
        task = TRC.make_task(kind, site_type=site_type, params=params)
        task["agent"] = {"enabled": enabled, "max_steps": 40}
        self.queue(task)
        backend = self.backend()
        backend.agent_chat = lambda task_id: chat
        r = self.runner(backend, chooser=FakeChooser(self.browser), agent=agent)
        if AG.available.__name__ == "available":                # not patched by the test: pretend browser-use is here
            with mock.patch.object(AG, "available", lambda: None):
                self.run_until_result(r)
        else:
            self.run_until_result(r)
        return self.server.results[0]["body"], self.server.step_codes()

    def test_the_agent_does_the_pass_and_the_built_ins_are_not_run(self):
        agent = FakeAgent(self.OK)
        body, steps = self.go(agent)
        self.assertEqual(body["review"]["fields"][0]["label"], "Email")
        self.assertEqual(self.fake_pass.calls, [])
        self.assertEqual(agent.calls[0]["cdp_url"], "http://127.0.0.1:9")
        self.assertEqual(agent.calls[0]["llm"], "llm")
        self.assertIn("agent_started", steps)

    def test_an_agent_that_gives_up_hands_over_to_the_built_ins(self):
        body, steps = self.go(FakeAgent(AG.AgentGaveUp("the date picker would not open")))
        self.assertEqual(len(self.fake_pass.calls), 1)
        self.assertIn("agent_fallback", steps)
        msg = next(e["data"]["message"] for e in self.server.sent_events if e["data"]["step"] == "agent_fallback")
        self.assertIn("the date picker would not open", msg)

    def test_an_agent_that_crashes_too(self):
        self.go(FakeAgent(RuntimeError("boom")))
        self.assertEqual(len(self.fake_pass.calls), 1)

    def test_off_in_settings_naukri_or_no_model_means_the_built_ins(self):
        agent = FakeAgent(self.OK)
        self.go(agent, enabled=False)
        self.assertEqual((agent.calls, len(self.fake_pass.calls)), ([], 1))

    def test_naukri(self):
        agent = FakeAgent(self.OK)
        self.go(agent, site_type="naukri_apply")
        self.assertEqual(agent.calls, [], "a click on Naukri's Apply is the application itself")

    def test_no_model(self):
        agent = FakeAgent(self.OK)
        body, steps = self.go(agent, chat=None)
        self.assertEqual(agent.calls, [])
        self.assertIn("agent_fallback", steps)

    def test_a_practice_submit_says_so(self):
        agent = FakeAgent(self.OK)
        self.go(agent, kind="submit", params={"dry_run": True})
        self.assertTrue(agent.calls[0]["dry_run"])

    def test_without_browser_use_the_built_ins_run(self):
        agent = FakeAgent(self.OK)
        with mock.patch.object(AG, "available", lambda: "browser-use is not installed on this computer"):
            body, steps = self.go(agent)
        self.assertEqual(agent.calls, [])
        msg = next(e["data"]["message"] for e in self.server.sent_events if e["data"]["step"] == "agent_fallback")
        self.assertIn("not installed", msg)
