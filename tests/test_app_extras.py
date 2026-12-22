# tests/test_app_extras.py
"""
The app-side extras:

  * core/usage.py: every AI call is counted (calls, tokens, an estimated
    price) by what it was for; Ollama is free; an unknown model is marked as an
    estimate; GET /api/usage
  * applier/telegram_actions.py: signed Approve / Skip buttons; only presses
    from your chat with a valid signature act; Approve is refused while a field
    is flagged; Skip moves the job to skipped; the notifier sends one message
    per application instead of the digest when the buttons are on

No network: Telegram is a fake HTTP client.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())


class UsageTests(unittest.TestCase):

    def setUp(self):
        from core.config import cfg
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = cfg.JOBS_DB_PATH
        cfg.JOBS_DB_PATH = Path(self.tmp.name) / "jobs.db"
        self.addCleanup(setattr, cfg, "JOBS_DB_PATH", self.saved)

    def test_record_and_summary(self):
        from core import usage
        d = date(2026, 12, 6)
        usage.record("openai", "gpt-5-mini", 1_000_000, 100_000, "Scoring jobs", today=d)
        usage.record("openai", "gpt-5-mini", 1_000_000, 0, "Scoring jobs", today=d)
        usage.record("ollama", "qwen3:8b", 5000, 500, "Job briefs", today=d)
        usage.record("custom", "mystery-model", 1000, 1000, "Reading application forms", today=d)
        s = usage.summary(7, today=d)
        self.assertEqual(s["calls"], 4)
        self.assertTrue(s["estimated"])                                    # the mystery model
        scoring = next(p for p in s["by_purpose"] if p["key"] == "Scoring jobs")
        self.assertEqual(scoring["calls"], 2)
        self.assertAlmostEqual(scoring["cost_usd"], 2 * 0.25 + 0.1 * 2.0, places=4)
        self.assertEqual(next(p for p in s["by_purpose"] if p["key"] == "Job briefs")["cost_usd"], 0)
        self.assertEqual(len(s["by_day"]), 7)
        self.assertEqual(s["by_day"][-1]["calls"], 4)
        self.assertEqual(usage.summary(7, today=date(2026, 12, 20))["calls"], 0)   # older than the window

    def test_every_chat_call_is_counted_with_its_purpose(self):
        from core import llm, usage
        cfg_ = {"type": "openai_compat", "provider": "openai", "model": "gpt-5-mini", "temperature": 0}
        with mock.patch.object(llm, "_settings", lambda: cfg_), \
             mock.patch.object(llm, "_call_openai", lambda *a: "x" * 400):
            from intelligence import scorer
            with mock.patch.object(scorer.LLM, "chat", wraps=llm.chat):
                llm.chat([{"role": "user", "content": "y" * 4000}])
        s = usage.summary(1)
        self.assertEqual(s["calls"], 1)
        self.assertEqual(s["prompt_tokens"], 1000)
        self.assertEqual(s["completion_tokens"], 100)

    def test_purpose_from_the_caller(self):
        from core import usage
        ns = {"__name__": "intelligence.briefer"}
        exec("def f(u):\n    return u.caller_purpose()", ns)
        self.assertEqual(ns["f"](usage), "Job briefs")
        ns2 = {"__name__": "something.else"}
        exec("def f(u):\n    return u.caller_purpose()", ns2)
        self.assertEqual(ns2["f"](usage), "Other")

    def test_a_broken_meter_never_breaks_the_call(self):
        from core import usage
        with mock.patch.object(usage, "_conn", side_effect=OSError("disk full")):
            usage.record("openai", "gpt-5", 10, 10, "x")                    # no exception
            self.assertEqual(usage.summary()["calls"], 0)


class FakeResp:
    def __init__(self, data=None, status=200):
        self.status_code, self._data = status, data or {"ok": True, "result": []}

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self, updates=None):
        self.calls, self.updates = [], updates or []

    def post(self, url, json=None, timeout=None):
        method = url.rsplit("/", 1)[1]
        self.calls.append((method, json))
        if method == "getUpdates":
            return FakeResp({"ok": True, "result": self.updates})
        return FakeResp()

    def methods(self):
        return [m for m, _ in self.calls]


class Settings:
    def __init__(self, **v):
        self.v = v

    def read(self, key, default=""):
        return self.v.get(key, default)

    def write(self, key, value):
        self.v[key] = value


CONF = {"notify_telegram_bot_token": "123456789:AAFakeTelegramBotTokenForTests_1234",
        "notify_telegram_chat_id": "424242", "notify_telegram_enabled": "true",
        "notify_telegram_actions_enabled": "true"}


class TelegramTests(unittest.TestCase):

    def setUp(self):
        from core.config import cfg
        from db.jobs_db import JobsDB
        from db.review_db import ReviewStore
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "jobs.db"
        self.jobs = JobsDB(path=self.path, user_id=1)
        self.reviews = ReviewStore(1, self.path)
        self.saved = cfg.SESSIONS_DIR
        cfg.SESSIONS_DIR = Path(self.tmp.name) / "sessions"
        cfg.SESSIONS_DIR.mkdir()
        self.addCleanup(setattr, cfg, "SESSIONS_DIR", self.saved)

    def review_job(self, flagged=False):
        self.n = getattr(self, "n", 0) + 1
        jid = self.jobs.add({"url": f"https://x.example/{self.n}", "title": f"Backend Engineer {self.n}",
                             "company": "Acme", "source": "linkedin"})
        self.jobs.transition(jid, "preparing")
        self.jobs.transition(jid, "ready_for_review")
        self.reviews.save(jid, {"version": 1, "job_id": jid, "url": "u", "resume": "", "screenshots": [],
                                "fields": [{"id": "a", "label": "Name", "type": "text", "value": "A", "source": "profile",
                                            "confidence": 1.0, "flagged": flagged, "reason": "x" if flagged else "",
                                            "required": True, "options": []}],
                                "built_at": "", "updated_at": ""})
        return jid

    def test_signatures(self):
        from applier import telegram_actions as tg
        data = tg.sign("a", "abc123")
        self.assertLessEqual(len(data.encode()), 64)                     # Telegram's limit
        self.assertEqual(tg.verify(data), ("a", "abc123"))
        self.assertIsNone(tg.verify(data.replace("abc123", "abc124")))
        self.assertIsNone(tg.verify(data[:-1] + ("0" if data[-1] != "0" else "1")))
        self.assertIsNone(tg.verify("apx:x:abc:123"))

    def test_skip_and_approve(self):
        from applier import telegram_actions as tg
        skip = self.review_job()
        self.assertEqual(tg.act("s", skip, 1, self.path), "Skipped.")
        self.assertEqual(self.jobs.get_stage(skip), "skipped")
        self.assertIn("Nothing done", tg.act("s", skip, 1, self.path))

        flagged = self.review_job(flagged=True)
        self.assertIn("flagged", tg.act("a", flagged, 1, self.path))
        self.assertEqual(self.jobs.get_stage(flagged), "ready_for_review")

        clean = self.review_job()
        with mock.patch("applier.session.ApplicationSession.load", return_value=object()), \
             mock.patch("applier.session.Orchestrator") as orch, \
             mock.patch("applier.job_lock.dry_run", return_value=True):
            reply = tg.act("a", clean, 1, self.path)
            import time
            for _ in range(50):
                if orch.return_value.submit.called:
                    break
                time.sleep(0.02)
        self.assertIn("Approved", reply)
        orch.return_value.submit.assert_called_once_with(None, None)

    def test_poll_only_acts_on_our_chat_and_our_buttons(self):
        from applier import telegram_actions as tg
        jid = "job1"
        updates = [
            {"update_id": 10, "callback_query": {"id": "q1", "data": tg.sign("s", jid),
                                                 "message": {"message_id": 5, "text": "Ready", "chat": {"id": 424242}}}},
            {"update_id": 11, "callback_query": {"id": "q2", "data": tg.sign("s", jid),
                                                 "message": {"message_id": 6, "chat": {"id": 999}}}},     # another chat
            {"update_id": 12, "callback_query": {"id": "q3", "data": "apx:s:job1:000000000000",
                                                 "message": {"message_id": 7, "chat": {"id": 424242}}}},  # forged
        ]
        http, done, settings = FakeHttp(updates), [], Settings()
        n = tg.poll(CONF, settings, 1, self.path, http=http, run=lambda a, j, u, p: done.append((a, j)) or "ok")
        self.assertEqual((n, done), (1, [("s", "job1")]))
        self.assertEqual(settings.v[tg.OFFSET_KEY], "12")
        answers = [p["text"] for m, p in http.calls if m == "answerCallbackQuery"]
        self.assertEqual(answers, ["ok", "Not from this Apex.", "Not from this Apex."])
        self.assertEqual(http.methods().count("editMessageText"), 1)
        # the next poll asks only for newer presses
        http2 = FakeHttp()
        tg.poll(CONF, settings, 1, self.path, http=http2)
        self.assertEqual(http2.calls[0][1]["offset"], 13)

    def test_review_messages_carry_buttons(self):
        from applier import telegram_actions as tg
        clean, flagged = self.review_job(), self.review_job(flagged=True)
        events = {e["job_id"]: e["id"] for j in (clean, flagged)
                  for e in self.jobs.get_application(j)["events"] if e["to_stage"] == "ready_for_review"}
        items = [{"item_key": f"event:{events[clean]}"}, {"item_key": f"event:{events[flagged]}"}]
        http = FakeHttp()
        self.assertTrue(tg.send_review_buttons(CONF, items, self.path, 1, http=http))
        sent = [p for m, p in http.calls if m == "sendMessage"]
        self.assertEqual([[b["text"] for b in p["reply_markup"]["inline_keyboard"][0]] for p in sent],
                         [["Approve", "Skip"], ["Skip"]])
        self.assertIn("1 flagged", sent[1]["text"])

    def test_the_notifier_uses_buttons_only_when_switched_on(self):
        from core.notifier import Notifier
        settings = Settings(**CONF, notify_event_ready_for_review="true")
        n = Notifier(self.path, settings=settings, transports={"telegram": lambda c, s, t: sent.append(s)})
        sent = []
        with mock.patch("applier.telegram_actions.send_review_buttons", return_value=True) as buttons:
            n.store().enqueue("ready_for_review", "event:1", "x is ready", __import__("datetime").datetime(2026, 1, 1))
            n.flush(__import__("datetime").datetime(2026, 1, 2))
        buttons.assert_called_once()
        self.assertEqual(sent, [])                                         # no plain digest on Telegram


if __name__ == "__main__":
    unittest.main()
