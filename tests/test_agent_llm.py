# tests/test_agent_llm.py
"""
core/agent_llm.py and the hub's llm() - the browser agent's AI calls through the
server: which models can see pages, what a runner may send, what is forwarded (the
saved key and the agent's model, never the key back), the per-application budget,
and Test agent. Every provider here is a fake client: nothing reaches a model.
"""

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import agent_llm as A                       # noqa: E402
from tests import test_runner as TR                   # noqa: E402

KEY = "sk-live-SECRET-key-123456789"
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 40).decode()


def cfg(provider="openai", model="gpt-4.1-mini", type_="openai_compat"):
    return {"provider": provider, "model": model, "type": type_, "api_key": KEY, "base_url": "https://api.example.com/v1", "label": provider}


class FakeClient:
    """openai.OpenAI's chat.completions.create, recorded; answers `reply` or raises `error`."""

    def __init__(self, reply='{"ok": true}', usage=(1000, 100), error=None):
        self.calls, self.reply, self.usage, self.error, self.cfgs = [], reply, usage, error, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def factory(self, c):
        self.cfgs.append(dict(c))
        return self

    def create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        usage = SimpleNamespace(prompt_tokens=self.usage[0], completion_tokens=self.usage[1]) if self.usage else None
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply), finish_reason="stop")], usage=usage)


def request(**kw):
    body = {"model": "whatever-the-runner-says", "messages": [
        {"role": "system", "content": "You are a browser agent."},
        {"role": "user", "content": [{"type": "text", "text": "Fill the form"},
                                     {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PNG}", "detail": "auto"}}]}],
        "temperature": 0.2, "max_completion_tokens": 4096,
        "response_format": {"type": "json_schema", "json_schema": {"name": "agent_output", "strict": True,
                                                                    "schema": {"type": "object", "properties": {"x": {"type": "string"}}}}}}
    body.update(kw)
    return body


class CapabilityTests(unittest.TestCase):
    CASES = {
        "gpt-4o": (True, "good"), "gpt-4o-mini": (True, "ok"), "gpt-4.1": (True, "good"), "gpt-4.1-mini": (True, "ok"),
        "gpt-5.6-terra": (True, "good"), "gpt-5-nano": (True, "ok"), "o3": (True, "good"), "o4-mini": (True, "good"),
        "claude-sonnet-5": (True, "good"), "claude-haiku-4-5-20251001": (True, "good"), "claude-3-5-sonnet-latest": (True, "good"),
        "gemini-3-flash-preview": (True, "good"), "gemini-2.0-flash-lite": (True, "ok"), "google/gemini-2.5-pro": (True, "good"),
        "qwen/qwen2.5-vl-72b-instruct": (True, "ok"), "qwen3-vl:8b": (True, "ok"), "meta-llama/llama-4-maverick": (True, "ok"),
        "llava:13b": (True, "no"), "deepseek-ai/deepseek-v3.2": (False, "no"), "deepseek/deepseek-v3.2": (False, "no"),
        "qwen3:8b": (False, "no"), "meta/llama-3.3-70b-instruct": (False, "no"), "openai/gpt-oss-120b": (False, "no"),
        "my-own-model": (None, "unknown"), "pro3": (None, "unknown"),
    }

    def test_the_known_list(self):
        for model, (vision, agent) in self.CASES.items():
            c = A.capabilities(model)
            self.assertEqual((c["vision"], c["agent"]), (vision, agent), model)

    def test_the_words(self):
        self.assertIn("cannot see pages", A.capabilities("qwen3:8b")["words"])
        self.assertIn("too small", A.capabilities("llava")["words"])
        self.assertIn("Test agent", A.capabilities("my-own-model")["words"])
        self.assertIn("good for the browser agent", A.capabilities("gpt-4o")["words"])


class RequestTests(unittest.TestCase):
    def test_what_is_kept(self):
        r = A.clean_request(request(user="x", seed=3, stream=False))
        self.assertNotIn("model", r)
        self.assertNotIn("user", r)
        self.assertEqual((r["temperature"], r["seed"], r["max_tokens"]), (0.2, 3, 4096))
        self.assertEqual(r["messages"][1]["content"][1]["image_url"]["detail"], "auto")
        self.assertEqual(A.clean_request(request(max_completion_tokens=999999))["max_tokens"], A.MAX_OUT_TOKENS)
        dev = A.clean_request(request(messages=[{"role": "developer", "content": "x"}, {"role": "assistant", "content": None}]))
        self.assertEqual([m["role"] for m in dev["messages"]], ["system", "assistant"])

    def test_what_is_refused(self):
        link = {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "http://169.254.169.254/latest/meta-data"}}]}
        many = {"role": "user", "content": [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PNG}"}}] * 9}
        for bad in (None, [], request(stream=True), request(tools=[{"type": "function"}]), request(messages=[]),
                    request(messages=[link]), request(messages=[many]), request(messages=[{"role": "tool", "content": "x"}]),
                    request(messages=[{"role": "user", "content": [{"type": "input_audio"}]}]),
                    request(response_format={"type": "json_schema", "json_schema": {}}), request(response_format={"type": "xml"}),
                    request(messages=[{"role": "user", "content": "x" * (A.MAX_TEXT + 1)}])):
            with self.assertRaises(A.BadRequest, msg=str(bad)[:80]):
                A.clean_request(bad)

    def test_json_from_a_chatty_answer(self):
        self.assertEqual(A.just_the_json('```json\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(A.just_the_json('Sure! {"a": {"b": 2}} Hope that helps'), '{"a": {"b": 2}}')
        self.assertEqual(A.just_the_json('{"a": 1}'), '{"a": 1}')


class ForwardTests(unittest.TestCase):
    def test_openai_gets_the_strict_schema_the_agents_model_and_the_saved_key(self):
        fake = FakeClient()
        out = A.forward(cfg(), A.clean_request(request()), client_factory=fake.factory)
        call = fake.calls[0]
        self.assertEqual(call["model"], "gpt-4.1-mini")
        self.assertEqual(call["response_format"]["type"], "json_schema")
        self.assertEqual(fake.cfgs[0]["api_key"], KEY)
        self.assertEqual(out["choices"][0]["message"], {"role": "assistant", "content": '{"ok": true}'})
        self.assertEqual(out["usage"], {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100})
        self.assertNotIn(KEY, json.dumps(out))

    def test_other_providers_get_the_schema_in_the_prompt_and_a_clean_answer(self):
        fake = FakeClient(reply='Here you go:\n```json\n{"x": "1"}\n```')
        out = A.forward(cfg("anthropic", "claude-sonnet-5", "anthropic"), A.clean_request(request()), client_factory=fake.factory)
        call = fake.calls[0]
        self.assertNotIn("response_format", call)
        self.assertIn('"properties":{"x"', call["messages"][0]["content"])
        self.assertEqual(out["choices"][0]["message"]["content"], '{"x": "1"}')
        self.assertEqual(A.openai_base(cfg("anthropic", type_="anthropic")), A.ANTHROPIC_OPENAI_BASE)
        self.assertEqual(A.openai_base(cfg("gemini", type_="gemini")), A.GEMINI_OPENAI_BASE)
        self.assertEqual(A.openai_base(cfg("ollama")), "https://api.example.com/v1")

    def test_a_provider_error_is_readable_and_never_carries_the_key(self):
        e = RuntimeError(f"bad key {KEY} rejected")
        e.status_code = 401
        with self.assertRaises(A.ProviderError) as ctx:
            A.forward(cfg(), A.clean_request(request()), client_factory=FakeClient(error=e).factory)
        self.assertNotIn(KEY, str(ctx.exception))
        self.assertIn("rejected the API key", str(ctx.exception))
        limited = RuntimeError("slow down")
        limited.status_code = 429
        with self.assertRaises(A.ProviderError) as ctx:
            A.forward(cfg(), A.clean_request(request()), client_factory=FakeClient(error=limited).factory)
        self.assertEqual(ctx.exception.status, 429)

    def test_no_model_no_call(self):
        with self.assertRaises(A.ProviderError):
            A.forward(cfg(model=""), A.clean_request(request()), client_factory=FakeClient().factory)

    def test_usage_is_estimated_when_the_provider_does_not_say(self):
        out = A.forward(cfg(), A.clean_request(request()), client_factory=FakeClient(usage=None).factory)
        self.assertGreater(out["usage"]["prompt_tokens"], 1500)        # an image counts


class CostTests(unittest.TestCase):
    def test_prices(self):
        self.assertEqual(A.price(cfg("ollama", "qwen3-vl:8b")), (0.0, 0.0, True))
        self.assertEqual(A.price(cfg(model="gpt-4o-mini"))[:2], (0.15, 0.6))
        self.assertEqual(A.price(cfg(model="mystery-1"))[2], False)
        self.assertAlmostEqual(A.cost(cfg(model="gpt-4o"), {"prompt_tokens": 1_000_000, "completion_tokens": 100_000}), 3.5)

    def test_the_cap(self):
        self.assertEqual(A.clean_cap(" 0.5 "), "0.5")
        for bad in ("0", "6", "abc", ""):
            with self.assertRaises(ValueError):
                A.clean_cap(bad)
        self.assertEqual(A.cap(SimpleNamespace(read=lambda k, d="": "nonsense")), A.DEFAULT_CAP)


class FakeSettings:
    def __init__(self, **v):
        self.v = v

    def read(self, k, d=""):
        return self.v.get(k, d)

    def known_provider(self, pid):
        return pid in ("openai", "anthropic", "nvidia")

    def llm_config(self, pid=None):
        pid = pid or self.v.get("llm_provider", "nvidia")
        return cfg(pid, {"openai": "gpt-4.1", "anthropic": "claude-sonnet-5", "nvidia": "deepseek-ai/deepseek-v3.2"}[pid])


class AgentConfigTests(unittest.TestCase):
    def test_default_is_the_active_provider_and_its_model(self):
        self.assertEqual(A.agent_config(FakeSettings(llm_provider="nvidia"))["model"], "deepseek-ai/deepseek-v3.2")

    def test_its_own_provider_and_model(self):
        c = A.agent_config(FakeSettings(llm_provider="nvidia", agent_llm_provider="openai"))
        self.assertEqual((c["provider"], c["model"]), ("openai", "gpt-4.1"))
        c = A.agent_config(FakeSettings(llm_provider="nvidia", agent_llm_provider="openai", agent_llm_model="gpt-4o"))
        self.assertEqual(c["model"], "gpt-4o")
        c = A.agent_config(FakeSettings(llm_provider="nvidia", agent_llm_provider="gone"))
        self.assertEqual(c["provider"], "nvidia", "a deleted provider falls back to the active one")


class TestAgentTests(unittest.TestCase):
    def run_test(self, reply):
        fake = FakeClient(reply=reply)
        out = A.test_agent(cfg(), render=lambda: b"\x89PNG\r\n\x1a\nfake", client_factory=fake.factory)
        return out, fake

    def test_a_model_that_reads_the_form(self):
        out, fake = self.run_test('{"notice_period": "45 days", "empty_field": "Expected CTC (LPA)", "button": "Send application"}')
        self.assertTrue(out["ok"], out)
        parts = fake.calls[0]["messages"][0]["content"]
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_a_model_that_cannot_see(self):
        out, _ = self.run_test('{"notice_period": "unknown", "empty_field": "", "button": "Submit"}')
        self.assertFalse(out["ok"])
        self.assertIn("misread the notice period, the empty field, the button", out["detail"])

    def test_a_model_that_does_not_answer_in_format(self):
        out, _ = self.run_test("I cannot view images.")
        self.assertFalse(out["ok"])
        self.assertIn("did not answer in the agent's JSON format", out["detail"])

    def test_the_real_test_page_renders(self):
        try:
            png = A.render_test_image()
        except Exception as e:
            self.skipTest(f"no usable Chromium ({type(e).__name__})")
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")


class HubLlmTests(TR.HubBase):
    def setUp(self):
        super().setUp()
        from db.settings_db import SettingsDB
        saved = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=self.dir / "settings.db")
        self.addCleanup(setattr, SettingsDB, "_instance", saved)
        self.settings = FakeSettings(llm_provider="openai")
        self.fake = FakeClient(usage=(100_000, 10_000))            # gpt-4.1: $0.28 a call
        self.token = self.make_token()
        self.job_ = self.job()
        self.task = self.queue(self.job_)
        self.claim(self.token)

    def lhub(self, uid=1):
        return self.hub(uid, settings_db=self.settings, llm_client=self.fake.factory)

    def test_a_call_for_the_task_this_runner_holds_is_forwarded_and_counted(self):
        out = self.lhub().llm(self.token["id"], self.task["id"], request())
        self.assertEqual(out["model"], "gpt-4.1")
        t = self.tasks().get(self.task["id"])
        self.assertEqual(t["llm_calls"], 1)
        self.assertAlmostEqual(t["llm_cost"], 0.28)

    def test_only_a_task_this_runner_holds(self):
        other = self.make_token(label="desk")
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub().llm(other["id"], self.task["id"], request())
        self.assertEqual(ctx.exception.status, 409)
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub(2).llm(self.token["id"], self.task["id"], request())
        self.assertEqual(ctx.exception.status, 404, "another user's task does not exist for them")
        self.assertEqual(self.fake.calls, [])

    def test_the_budget_stops_it(self):
        self.settings.v["agent_cost_cap_usd"] = "0.25"
        self.lhub().llm(self.token["id"], self.task["id"], request())             # $0.28: over after this one
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub().llm(self.token["id"], self.task["id"], request())
        self.assertEqual(ctx.exception.status, 429)
        self.assertIn("AI budget of $0.25", str(ctx.exception))
        self.assertEqual(len(self.fake.calls), 1)

    def test_the_call_count_stops_it(self):
        from applier import runner_hub
        self.settings.v["agent_cost_cap_usd"] = "5"
        self.fake.usage = (10, 1)
        for _ in range(runner_hub.MAX_AGENT_CALLS):
            self.lhub().llm(self.token["id"], self.task["id"], request())
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub().llm(self.token["id"], self.task["id"], request())
        self.assertIn(f"{runner_hub.MAX_AGENT_CALLS} AI calls", str(ctx.exception))

    def test_a_bad_request_and_a_provider_failure(self):
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub().llm(self.token["id"], self.task["id"], request(stream=True))
        self.assertEqual(ctx.exception.status, 400)
        e = RuntimeError(f"no {KEY}")
        e.status_code = 500
        self.fake.error = e
        with self.assertRaises(TR.RunnerError) as ctx:
            self.lhub().llm(self.token["id"], self.task["id"], request())
        self.assertEqual(ctx.exception.status, 502)
        self.assertNotIn(KEY, str(ctx.exception))
        self.assertEqual(self.tasks().get(self.task["id"])["llm_calls"], 0, "a failed call is not counted")

    def test_a_call_renews_the_lease(self):
        before = self.tasks().get(self.task["id"])["lease_until"]
        self.clock.t += 60
        self.lhub().llm(self.token["id"], self.task["id"], request())
        self.assertEqual(self.tasks().get(self.task["id"])["lease_until"], before + 60)


if __name__ == "__main__":
    unittest.main()


import shutil        # noqa: E402
import subprocess    # noqa: E402


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class ScreenParityTests(unittest.TestCase):
    """frontend/src/lib/agentModel.js reads the same RULES the server does - and says the same."""

    def test_the_settings_screen_agrees_with_the_server(self):
        info = {"rules": A.RULES, "words": A.AGENT_WORDS, "test": {"provider": "openai", "model": "gpt-4o", "ok": False, "detail": "misread"}}
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "agentModel.mjs").write_text((ROOT / "frontend" / "src" / "lib" / "agentModel.js").read_text(encoding="utf-8"), encoding="utf-8")
            (tmp / "check.mjs").write_text((ROOT / "tests" / "fixtures" / "agent_model_check.mjs").read_text(encoding="utf-8"), encoding="utf-8")
            r = subprocess.run(["node", str(tmp / "check.mjs")], input=json.dumps({"rules": A.RULES, "words": A.AGENT_WORDS,
                               "models": list(CapabilityTests.CASES), "info": info}), capture_output=True, text=True,
                               encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout)
        for model in CapabilityTests.CASES:
            self.assertEqual(out["caps"][model], A.capabilities(model), model)
        self.assertEqual(out["tested"], {"tone": "bad", "vision": True, "text": "✗ Agent test failed · misread"})
        self.assertEqual(out["other"]["tone"], "good", "a test result belongs to its own provider + model")
        self.assertIsNone(out["none"])
