"""
tests/test_llm_helpers.py — error translation, unsaved-config connection testing,
and model listing. No network: SDK clients are faked.

Run from the project root:   python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import llm
from core.llm import LLMTestError, friendly_llm_error


def exc(name, message="boom", status=None):
    """An exception whose CLASS NAME matches the SDK's (that's what the translator keys on)."""
    e = type(name, (Exception,), {})(message)
    if status is not None:
        e.status_code = status
    return e


CFG = {"type": "openai_compat", "provider": "custom-cc", "api_key": "cc_supersecretkey123",
       "base_url": "https://codecraftapi.com/v1", "model": "claude-opus-4.8"}


class FriendlyErrorTests(unittest.TestCase):
    def msg(self, e, **over):
        return friendly_llm_error(e, {**CFG, **over})

    def test_each_common_failure_says_what_to_fix(self):
        self.assertIn("API key", self.msg(exc("AuthenticationError", status=401)))
        self.assertIn("API key", self.msg(exc("Whatever", status=401)))
        self.assertIn("403", self.msg(exc("PermissionDeniedError", status=403)))
        nf = self.msg(exc("NotFoundError", status=404))
        self.assertIn("claude-opus-4.8", nf); self.assertIn("/v1", nf); self.assertIn("Fetch models", nf)
        self.assertIn("429", self.msg(exc("RateLimitError", status=429)))
        self.assertIn("codecraftapi.com", self.msg(exc("APIConnectionError", "Connection error.")))
        self.assertIn("Timed out", self.msg(exc("APITimeoutError", "Request timed out.")))
        self.assertIn("400", self.msg(exc("BadRequestError", "max_tokens too large", status=400)))
        self.assertIn("max_tokens too large", self.msg(exc("BadRequestError", "max_tokens too large", status=400)))
        self.assertIn("internal error (503)", self.msg(exc("InternalServerError", status=503)))

    def test_unknown_errors_fall_through_to_their_own_text(self):
        self.assertEqual(self.msg(exc("Weird", "something odd")), "something odd")

    def test_the_api_key_is_never_echoed_back_to_the_user(self):
        leaky = exc("BadRequestError", "bad request for key cc_supersecretkey123 here", status=400)
        self.assertNotIn("cc_supersecretkey123", self.msg(leaky))
        self.assertIn("***", self.msg(leaky))

    def test_very_long_provider_messages_are_truncated(self):
        self.assertLessEqual(len(self.msg(exc("BadRequestError", "x" * 5000, status=400))), 400)

    def test_missing_base_url_and_model_dont_crash_the_translator(self):
        self.assertIsInstance(friendly_llm_error(exc("NotFoundError", status=404), {"type": "gemini"}), str)


class TestConnectionTests(unittest.TestCase):
    def fake_client(self, text="OK", raises=None):
        create = mock.Mock(side_effect=raises) if raises else mock.Mock(
            return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))]))
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), create

    def setUp(self):
        llm.reset_clients()

    def test_success_uses_the_given_config_and_never_touches_the_cached_client(self):
        client, create = self.fake_client("OK")
        with mock.patch.object(llm, "_openai_client_for", return_value=client) as make:
            out = llm.test_connection(CFG)
        self.assertEqual(out["response"], "OK"); self.assertEqual(out["note"], "")
        self.assertIsInstance(out["latency_ms"], int)
        make.assert_called_once_with(CFG)
        self.assertEqual(create.call_args.kwargs["model"], "claude-opus-4.8")
        self.assertGreaterEqual(create.call_args.kwargs["max_tokens"], 256, "reasoning models need headroom")
        self.assertIsNone(llm._openai_client, "a test must not populate the live client cache")

    def test_empty_reply_is_reported_as_connected_with_an_explanation_not_a_failure(self):
        client, _ = self.fake_client("")
        with mock.patch.object(llm, "_openai_client_for", return_value=client):
            out = llm.test_connection(CFG)
        self.assertEqual(out["response"], ""); self.assertIn("reasoning", out["note"])

    def test_sdk_errors_become_friendly_messages(self):
        client, _ = self.fake_client(raises=exc("AuthenticationError", "nope", status=401))
        with mock.patch.object(llm, "_openai_client_for", return_value=client):
            with self.assertRaises(LLMTestError) as cm:
                llm.test_connection(CFG)
        self.assertIn("API key", str(cm.exception))

    def test_missing_model_or_key_is_caught_before_any_network_call(self):
        with mock.patch.object(llm, "_openai_client_for") as make:
            with self.assertRaises(LLMTestError):
                llm.test_connection({**CFG, "model": ""})
            with self.assertRaises(LLMTestError):
                llm.test_connection({**CFG, "api_key": ""})
            with self.assertRaises(LLMTestError):
                llm.test_connection({**CFG, "type": "anthropic", "api_key": ""})
            make.assert_not_called()

    def test_ollama_needs_no_key(self):
        client, _ = self.fake_client("OK")
        cfg = {**CFG, "provider": "ollama", "api_key": "ollama", "base_url": "http://localhost:11434/v1"}
        with mock.patch.object(llm, "_openai_client_for", return_value=client):
            self.assertEqual(llm.test_connection(cfg)["response"], "OK")


class ListModelsTests(unittest.TestCase):
    def test_returns_sorted_unique_ids(self):
        models = SimpleNamespace(list=lambda: [SimpleNamespace(id=i) for i in ["b", "a", "b", "", "c/d"]])
        with mock.patch.object(llm, "_openai_client_for", return_value=SimpleNamespace(models=models)):
            self.assertEqual(llm.list_models(CFG), ["a", "b", "c/d"])

    def test_failures_are_friendly(self):
        def boom(): raise exc("APIConnectionError", "Connection error.")
        with mock.patch.object(llm, "_openai_client_for", return_value=SimpleNamespace(models=SimpleNamespace(list=boom))):
            with self.assertRaises(LLMTestError) as cm:
                llm.list_models(CFG)
        self.assertIn("Couldn't connect", str(cm.exception))

    def test_result_is_capped(self):
        models = SimpleNamespace(list=lambda: [SimpleNamespace(id=f"m{i:04d}") for i in range(2000)])
        with mock.patch.object(llm, "_openai_client_for", return_value=SimpleNamespace(models=models)):
            self.assertEqual(len(llm.list_models(CFG)), 500)


class GeminiTests(unittest.TestCase):
    """Gemini goes through google-genai (google-generativeai is retired and blocks Python 3.14)."""
    GCFG = {"type": "gemini", "provider": "gemini", "api_key": "AIzaSy_supersecret_123",
            "base_url": None, "model": "gemini-3-flash-preview"}

    def setUp(self):
        llm.reset_clients()
        self.addCleanup(llm.reset_clients)
        self.calls = []

    def fake_client(self, text="OK", models=()):
        def generate_content(**kw):
            self.calls.append(kw)
            return SimpleNamespace(text=text)
        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content, list=lambda: list(models)))

    def test_a_conversation_keeps_its_roles_and_the_system_prompt_goes_in_the_config(self):
        made = []
        def client(key, timeout=None):
            made.append((key, timeout))
            return self.fake_client("hi")
        with mock.patch.object(llm, "_gemini_client", client):
            out = llm._call_gemini([{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],
                                   "be brief", 50, 0.2, self.GCFG)
            llm._call_gemini([{"role": "user", "content": "c"}], "", 50, 0.2, self.GCFG)
        self.assertEqual(out, "hi")
        self.assertEqual(len(made), 1, "the live client is built once and reused")
        call = self.calls[0]
        self.assertEqual(call["model"], "gemini-3-flash-preview")
        self.assertEqual([c["role"] for c in call["contents"]], ["user", "model"])
        self.assertEqual(call["config"].system_instruction, "be brief")
        self.assertEqual(call["config"].max_output_tokens, 50)
        self.assertIsNone(self.calls[1]["config"].system_instruction)

    def test_a_connection_test_uses_a_throwaway_client_with_a_timeout(self):
        made = []
        def client(key, timeout=None):
            made.append((key, timeout))
            return self.fake_client("OK")
        with mock.patch.object(llm, "_gemini_client", client):
            r = llm.test_connection(self.GCFG)
        self.assertEqual(r["response"], "OK")
        self.assertEqual(made, [("AIzaSy_supersecret_123", llm.TEST_TIMEOUT)])
        self.assertIsNone(llm._gemini_model, "testing never replaces the live client")

    def test_only_models_that_can_generate_text_are_listed(self):
        models = [SimpleNamespace(name="models/gemini-3-flash-preview", supported_actions=["generateContent", "countTokens"]),
                  SimpleNamespace(name="models/text-embedding-004", supported_actions=["embedContent"]),
                  SimpleNamespace(name="models/odd", supported_actions=None)]
        with mock.patch.object(llm, "_gemini_client", lambda key, timeout=None: self.fake_client(models=models)):
            self.assertEqual(llm.list_models(self.GCFG), ["gemini-3-flash-preview"])

    def test_google_errors_are_translated(self):
        try:
            from google.genai import errors
        except ImportError:
            self.skipTest("google-genai not installed")
        bad_key = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                                     "message": "API key not valid. Please pass a valid API key."}})
        self.assertIn("rejected the API key", friendly_llm_error(bad_key, self.GCFG))
        missing = errors.ClientError(404, {"error": {"code": 404, "status": "NOT_FOUND", "message": "models/x is not found"}})
        self.assertIn("404", friendly_llm_error(missing, self.GCFG))

    def test_the_real_client_carries_the_key_and_timeout_in_milliseconds(self):
        try:
            import google.genai  # noqa: F401
        except ImportError:
            self.skipTest("google-genai not installed")
        c = llm._gemini_client("AIzaSy_supersecret_123", 25)
        self.assertEqual(c._api_client.api_key, "AIzaSy_supersecret_123")
        self.assertEqual(c._api_client._http_options.timeout, 25000)

    def test_the_real_client_is_still_open_when_the_test_and_the_list_send(self):
        # genai.Client closes its connection when it is garbage-collected: a client used as
        # _gemini_client(k).models.x() is gone before x() sends ("Cannot send a request, as
        # the client has been closed" on Test and Fetch models).
        try:
            from google.genai import models as gm
        except ImportError:
            self.skipTest("google-genai not installed")
        seen = []

        def generate_content(models_self, **kw):
            seen.append(models_self._api_client._httpx_client.is_closed)
            return SimpleNamespace(text="OK")

        def list_(models_self, **kw):
            seen.append(models_self._api_client._httpx_client.is_closed)
            return [SimpleNamespace(name="models/gemini-3-flash-preview", supported_actions=["generateContent"])]

        with mock.patch.object(gm.Models, "generate_content", generate_content), mock.patch.object(gm.Models, "list", list_):
            self.assertEqual(llm.test_connection(self.GCFG)["response"], "OK")
            self.assertEqual(llm.list_models(self.GCFG), ["gemini-3-flash-preview"])
        self.assertEqual(seen, [False, False])


if __name__ == "__main__":
    unittest.main(verbosity=2)
