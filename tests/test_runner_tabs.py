# tests/test_runner_tabs.py
"""
Tabs kept open for you (runner/runner.py, applier/runner_hub.py tab()): a form the agent
filled waits in its tab with its Submit held; approving presses that same Submit in that
same tab (the agent checks it over first when answers were changed in review); pressing
Submit there yourself is noticed and the application is marked applied; old tabs are
closed; with MAX_OPEN_TABS waiting the runner takes only submits. Real headless Chromium
against a local form; the "agent" is a stand-in that fills the form with Playwright.
"""

import contextlib
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runner import agent as AG                         # noqa: E402
from runner import runner as R                         # noqa: E402
from tests import test_runner as TR                    # noqa: E402
from tests import test_runner_client as TRC            # noqa: E402
from tests.test_runner_agent import HAVE_CHROMIUM, FormSite    # noqa: E402
from tests.test_runner_browsers import FakeProbe       # noqa: E402


class FillingAgent:
    """Fills the form like the agent would (in the page it is given), presses Submit -
    which the guard holds - and reports the form ready."""

    def __init__(self, user_clicks_after=None):
        self.calls, self.user_clicks_after = [], user_clicks_after

    def run(self, kind, ctx, cdp_url, job, payload, emit, resume_path, llm, dry_run=False, page=None, refill_open=False):
        self.calls.append({"kind": kind, "page": page, "refill_open": refill_open})
        AG.install_guard(ctx)
        if kind == "submit":
            page.evaluate(AG.ALLOW_JS)
            if not refill_open:
                page.goto(job["url"])
                page.fill("[name=name]", "Priya Sharma")
                page.fill("[name=email]", "priya@example.com")
            with page.expect_navigation():
                page.click("#go")
            return {"success": True, "error": "", "screenshots": [], "missing_fields": []}
        page.goto(job["url"])
        page.fill("[name=name]", "Priya Sharma")
        page.fill("[name=email]", "priya@example.com")
        page.click("#go")                                   # held by the guard
        page.wait_for_selector("#apex-held")
        if self.user_clicks_after:
            page.evaluate(f"setTimeout(() => document.getElementById('go').click(), {int(self.user_clicks_after * 1000)})")
        return {"success": True, "error": "", "screenshots": [], "missing_fields": [], "held": AG.held_in(page),
                "review": {"fields": [{"label": "Email", "value": "priya@example.com", "type": "text"}], "url": page.url}}


@unittest.skipUnless(HAVE_CHROMIUM, "no usable Chromium for Playwright")
class KeptTabTests(TRC.Base):
    def setUp(self):
        super().setUp()
        self.site = FormSite()
        self.addCleanup(self.site.close)
        self.tabs = []
        for p in (mock.patch.object(AG, "available", lambda: None), mock.patch.object(R, "HELD_POLL", 0.2),
                  mock.patch.object(R.cfg, "SCREENSHOTS_DIR", self.dir / "shots"), mock.patch.object(R.cfg, "opera_exe", lambda: "")):
            p.start()
            self.addCleanup(p.stop)

    def task(self, kind="apply", job="job-1", task_id="a" * 32, **extra):
        t = TRC.make_task(kind, task_id=task_id, job_id=job, url=self.site.url, site_type="generic",
                          params=extra.pop("params", None))
        t["agent"] = {"enabled": True, "max_steps": 40}
        t.update(extra)
        return t

    def make(self, agent):
        backend = self.backend()
        backend.agent_chat = lambda task_id: "llm"
        backend.tab = lambda job_id, event: self.tabs.append((job_id, event))
        chooser = R.BrowserChooser(self.dir / "profile", probe=FakeProbe("linux"), headless=True)
        self.r = R.Runner(backend, None, chooser=chooser, agent=agent, sleep=lambda s: time.sleep(min(s, 0.2)))
        return self.r

    def stop_when(self, cond, timeout=90):
        def poll():
            end = time.time() + timeout
            while time.time() < end and not cond():
                time.sleep(0.1)
            self.r.stop()
        import threading
        threading.Thread(target=poll, daemon=True).start()

    def test_approving_presses_the_held_submit_in_the_same_tab(self):
        agent = FillingAgent()
        self.make(agent)
        self.queue(self.task())
        self.server.on_result = lambda tid, data: tid == "a" * 32 and self.server.tasks.append(self.task("submit", task_id="b" * 32))
        self.stop_when(lambda: len(self.server.results) >= 2)
        self.r.run()
        self.assertEqual([r["body"]["success"] for r in self.server.results], [True, True])
        self.assertEqual(self.site.posts, ["/submitted"], "sent exactly once - by the approval")
        self.assertEqual(len(agent.calls), 1, "no second fill: the kept tab was used")
        self.assertEqual(self.tabs, [("job-1", "kept")])
        steps = self.server.step_codes()
        self.assertIn("runner_tab_submit", steps)
        self.assertIn("runner_tab_sent", steps)
        self.assertIsNone(self.r._open, "nothing waits any more: the browser is closed")

    def test_answers_changed_in_review_are_checked_over_by_the_agent_in_that_tab(self):
        agent = FillingAgent()
        self.make(agent)
        self.queue(self.task())
        self.server.on_result = lambda tid, data: tid == "a" * 32 and self.server.tasks.append(
            self.task("submit", task_id="b" * 32, review_edited=True))
        self.stop_when(lambda: len(self.server.results) >= 2)
        self.r.run()
        self.assertEqual([c["kind"] for c in agent.calls], ["apply", "submit"])
        self.assertTrue(agent.calls[1]["refill_open"])
        self.assertIs(agent.calls[1]["page"], agent.calls[0]["page"], "the same tab")
        self.assertEqual(self.site.posts, ["/submitted"])

    def test_practice_mode_never_presses_it(self):
        self.make(FillingAgent())
        self.queue(self.task())
        self.server.on_result = lambda tid, data: tid == "a" * 32 and self.server.tasks.append(
            self.task("submit", task_id="b" * 32, params={"dry_run": True}))
        self.stop_when(lambda: len(self.server.results) >= 2)
        self.r.run()
        self.assertTrue(self.server.results[1]["body"]["dry_run"])
        self.assertEqual(self.site.posts, [])

    def test_your_own_submit_in_the_tab_is_noticed(self):
        self.make(FillingAgent(user_clicks_after=1.0))
        self.queue(self.task())
        self.stop_when(lambda: ("job-1", "submitted") in self.tabs)
        self.r.run()
        self.assertEqual(self.tabs, [("job-1", "kept"), ("job-1", "submitted")])
        self.assertEqual(self.site.posts, ["/submitted"], "your click went through - the guard lets YOU submit")

    def test_a_tab_that_waits_too_long_is_closed(self):
        with mock.patch.object(R, "TAB_MAX_AGE", 0.5):
            self.make(FillingAgent())
            self.queue(self.task())
            self.stop_when(lambda: ("job-1", "expired") in self.tabs)
            self.r.run()
        self.assertEqual(self.tabs, [("job-1", "kept"), ("job-1", "expired")])
        self.assertEqual(self.site.posts, [])

    def test_with_every_slot_taken_only_submits_are_claimed(self):
        self.make(FillingAgent())
        for i in range(R.MAX_OPEN_TABS):
            self.queue(self.task(job=f"job-{i}", task_id=str(i) * 32))
        self.stop_when(lambda: len(self.server.results) >= R.MAX_OPEN_TABS and len(self.server.endpoint_hits("claim")) > R.MAX_OPEN_TABS + 1)
        self.r.run()
        import json
        bodies = [json.loads(r["body"] or b"{}") for r in self.server.endpoint_hits("claim")]
        self.assertNotIn("kinds", bodies[0])
        self.assertEqual(bodies[-1].get("kinds"), ["submit"])
        self.assertEqual(len(self.tabs), R.MAX_OPEN_TABS)


@unittest.skipUnless(HAVE_CHROMIUM, "no usable Chromium for Playwright")
class LockTests(KeptTabTests):
    """While an agent works on the next application, the tabs kept for you are guarded again."""

    def test_the_agent_can_never_press_submit_in_a_kept_tab(self):
        first = {}

        class Sneaky(FillingAgent):
            def run(self, kind, ctx, cdp_url, job, payload, emit, resume_path, llm, dry_run=False, page=None, refill_open=False):
                if not first:
                    first["page"] = page
                    return super().run(kind, ctx, cdp_url, job, payload, emit, resume_path, llm, dry_run, page, refill_open)
                first["page"].click("#go")                       # the kept tab of the FIRST application
                time.sleep(0.5)
                return super().run(kind, ctx, cdp_url, job, payload, emit, resume_path, llm, dry_run, page, refill_open)
        self.make(Sneaky())
        self.queue(self.task())
        self.queue(self.task(job="job-2", task_id="c" * 32))
        self.stop_when(lambda: len(self.server.results) >= 2)
        self.r.run()
        self.assertEqual(self.site.posts, [], "held: the agent's click in someone else's tab did nothing")
        self.assertEqual(self.tabs, [("job-1", "kept"), ("job-2", "kept")])

    test_approving_presses_the_held_submit_in_the_same_tab = None
    test_answers_changed_in_review_are_checked_over_by_the_agent_in_that_tab = None
    test_practice_mode_never_presses_it = None
    test_your_own_submit_in_the_tab_is_noticed = None
    test_a_tab_that_waits_too_long_is_closed = None
    test_with_every_slot_taken_only_submits_are_claimed = None


class WatchTests(unittest.TestCase):
    def test_a_tab_you_closed(self):
        events, closed = [], []
        backend = SimpleNamespace(tab=lambda j, e: events.append((j, e)))
        r = R.Runner(backend, None)
        files = contextlib.ExitStack()
        files.callback(lambda: closed.append(True))
        r._held["job-9"] = {"page": SimpleNamespace(is_closed=lambda: True), "since": time.monotonic(), "files": files, "label": {}}
        r._watch_tabs()
        self.assertEqual((events, closed, r._held), ([("job-9", "closed")], [True], {}))


class HubTabTests(TR.HubBase):
    def setUp(self):
        super().setUp()
        from db.settings_db import SettingsDB
        saved = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=self.dir / "settings.db")
        self.addCleanup(setattr, SettingsDB, "_instance", saved)
        self.token = self.make_token()
        self.job_ = self.job()
        self.queue(self.job_)
        self.claim(self.token)

    def review(self):
        self.db().transition(self.job_["job_id"], "ready_for_review")

    def test_claiming_only_submits(self):
        other = self.job()
        self.queue(other)
        self.assertIsNone(self.hub().claim(self.token["id"], 0, ["submit"]))
        self.assertEqual(self.hub().claim(self.token["id"], 0, ["apply"])["application"]["job_id"], other["job_id"])
        for bad in ([], ["delete"], "submit"):
            with self.assertRaises(TR.RunnerError):
                self.hub().claim(self.token["id"], 0, bad)

    def test_kept_and_your_own_submit(self):
        self.review()
        self.hub().tab(self.token["id"], self.job_["job_id"], "kept", "Laptop")
        steps = [e["detail"].get("step") for e in self.events(self.job_)]
        self.assertIn("runner_tab_kept", steps)
        self.queue(self.db().get_by_id(self.job_["job_id"]), kind="submit")        # you had approved it too
        out = self.hub().tab(self.token["id"], self.job_["job_id"], "submitted", "Laptop")
        self.assertEqual(out["application"], "submitted")
        self.assertIsNone(self.tasks().open_task_for(self.job_["job_id"]), "the approval's submit is no longer needed")
        ev = [e for e in self.events(self.job_) if e["to_stage"] == "submitted"][-1]
        self.assertIn("You pressed Submit in the tab on Laptop", str(ev["detail"]))
        self.assertEqual(ev["actor"], "user")

    def test_only_for_the_runner_that_filled_it(self):
        self.review()
        other = self.make_token(label="desk")
        with self.assertRaises(TR.RunnerError) as ctx:
            self.hub().tab(other["id"], self.job_["job_id"], "submitted")
        self.assertEqual(ctx.exception.status, 409)
        with self.assertRaises(TR.RunnerError) as ctx:
            self.hub(2).tab(self.token["id"], self.job_["job_id"], "submitted")
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(TR.RunnerError):
            self.hub().tab(self.token["id"], self.job_["job_id"], "deleted")
        self.assertEqual(self.db().get_by_id(self.job_["job_id"])["stage"], "ready_for_review")

    def test_not_while_it_is_still_being_filled(self):
        with self.assertRaises(TR.RunnerError) as ctx:
            self.hub().tab(self.token["id"], self.job_["job_id"], "submitted")
        self.assertEqual(ctx.exception.status, 409)

    def test_a_submit_task_says_whether_review_changed_anything(self):
        self.review()
        from applier import review
        from db.review_db import ReviewStore
        store = ReviewStore(1, self.path)
        store.save(self.job_["job_id"], review.build_packet(self.job_["job_id"], "u", "", [], review.build_fields(
            [{"label": "Email", "type": "text", "value": "a@b.co", "hit": {"source": "profile"}}])))
        sub = {**self.tasks().open_task_for(self.job_["job_id"]), "kind": "submit"}
        p = self.hub().payload(sub)
        self.assertFalse(p["review_edited"])
        store.update(self.job_["job_id"], lambda packet: review.apply_edit(packet, packet["fields"][0]["id"], "me@b.co"))
        self.assertTrue(self.hub().payload(sub)["review_edited"])
        self.assertTrue(self.hub().payload({**sub, "params": {"corrections": ["say 30 days"]}})["review_edited"])


if __name__ == "__main__":
    unittest.main()
