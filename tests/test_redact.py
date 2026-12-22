# tests/test_redact.py
"""
tests/test_redact.py - nothing sensitive reaches the terminal or the log files (core/redact.py):

  * keys and tokens are hidden by their shape: OpenAI / Anthropic / OpenRouter, Google (both
    shapes), NVIDIA, Telegram (in a bot URL too), Bearer, JWTs, Fernet keys and encrypted values;
  * secrets in URLs (?t= of the app window, ?key=), key=value text, dict and JSON dumps,
    cookie headers;
  * secrets saved in Settings and your contact details in the profile are hidden from the
    moment they are read or saved; a phone number however it is spaced; other e-mails as a***@x;
  * code stays readable: paths (a folder named like you too), line numbers, ids, counts, dates;
  * the wiring: log lines (terminal and file), print(), uncaught exceptions in threads, and a
    failing test's message.

No network, no LLM.
"""

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import redact  # noqa: E402

GOOGLE = "AQ.Fake0Key1For2Tests3Only4Fake-0Key1For2Tests3Only4F"
TG = "123456789:" + "AAFakeTelegramBotTokenForTests_1234"   # invented, and split so secret scanners do not flag it
FERNET = "Ftjz873_yMmzdCo4A3_aiexPGYqWv-S4yddPCWeL3a4="


class ShapesTests(unittest.TestCase):
    def test_keys_and_tokens_by_their_shape(self):
        for secret in [GOOGLE, "AIzaSyA1234567890abcdefghijklmnopqrstu", "sk-proj-abcdefghijklmnopqrstuvwx1234",
                       "sk-ant-api03-abcdefghijklmnopqrstuvwxyz", "sk-or-v1-0123456789abcdef0123",
                       "nvapi-abcdefghijklmnopqrstuvwxyz012345", "apify_api_abcdefghijklmnopqrstu", TG, FERNET,
                       "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
                       "enc:gAAAAABnabcdefghijklmnopqrstuvwxyz0123456789"]:
            out = redact.scrub(f"the value was {secret} here")
            self.assertNotIn(secret, out)
            self.assertTrue(out.startswith("the value was ") and out.endswith(" here"), out)

    def test_secrets_in_urls_text_and_dumps(self):
        cases = {
            f"POST https://api.telegram.org/bot{TG}/sendMessage": "POST https://api.telegram.org/bot[hidden]/sendMessage",
            "GET /desktop/enter?t=4f1c0e9a8b7d6c5e4f3a2b1c0d9e8f7a HTTP/1.1": "GET /desktop/enter?t=[hidden] HTTP/1.1",
            "https://x.io/v1/models?key=abcdef123456&alt=json": "https://x.io/v1/models?key=[hidden]&alt=json",
            "Authorization: Bearer abcdefghijklmnop12345": "Authorization: Bearer [hidden]",
            "smtp_password=hunter2xyz; mode=auto": "smtp_password=[hidden]; mode=auto",
            "{'APP_SECRET_KEY': 'FakeSecret0123456789', 'DRY_RUN': 'false'}": "{'APP_SECRET_KEY': '[hidden]', 'DRY_RUN': 'false'}",
            '{"telegram_bot_token": "abcd1234", "model": "x"}': '{"telegram_bot_token": "[hidden]", "model": "x"}',
            "Set-Cookie: apex_session=abc.def; HttpOnly": "Set-Cookie: [hidden]",
            "cookie apex_desktop=f00dbabe1234; path=/": "cookie apex_desktop=[hidden]; path=/",
        }
        for text, want in cases.items():
            self.assertEqual(redact.scrub(text), want)

    def test_code_stays_readable(self):
        for text in ['File "C:\\Users\\Sam\\apex_agent\\core\\llm.py", line 115, in chat',
                     "max_tokens=1024 tokens=33 token_id=12 user_id=3 [Session 98de3e66] → failed",
                     "2026-12-07 01:15:03,123 [INFO] tracking.pipeline: Total: 3 | New: 3 | job 1234567890",
                     "Wrong password: try again", "secret_keys_count=2"]:
            self.assertEqual(redact.scrub(text), text)

    def test_other_emails_keep_only_their_first_letter_and_domain(self):
        self.assertEqual(redact.scrub("from bob.smith@corp.io and a@b.co"), "from b***@corp.io and a***@b.co")


class RememberedTests(unittest.TestCase):
    def test_a_saved_secret_of_any_shape_is_hidden_once_read_or_saved(self):
        from db.settings_db import SettingsDB
        with tempfile.TemporaryDirectory() as d:
            s = SettingsDB(Path(d) / "settings.db")
            s.write("smtp_password", "plain words 4 pass")
            self.assertEqual(redact.scrub("login with plain words 4 pass failed"), "login with [hidden] failed")
            self.assertEqual(s.read("smtp_password"), "plain words 4 pass")     # the app still reads it

    def test_your_contact_details_from_the_profile(self):
        from db.profile_db import ProfileDB
        with tempfile.TemporaryDirectory() as d:
            p = ProfileDB(Path(d) / "profile.db")
            p.set_many({"full_name": "Zubin Quarshie", "phone": "+91 98765 43210", "email": "zq@mail.example",
                        "date_of_birth": "1999-04-01", "skills_summary": "Python"})
            p.get_all()
        out = redact.scrub("Filled Phone = 9876543210 and 98765-43210 for Zubin Quarshie <zq@mail.example>, "
                           "born 1999-04-01, knows Python; C:\\Users\\Zubin\\x.py")
        for gone in ("9876543210", "98765-43210", "Zubin Quarshie", "zq@mail.example", "1999-04-01"):
            self.assertNotIn(gone, out)
        self.assertIn("knows Python", out)
        self.assertIn("C:\\Users\\Zubin\\x.py", out, "a folder in a path is code, not a detail")

    def test_environment_secrets_by_name(self):
        with unittest.mock.patch.dict(os.environ, {"SOME_SERVICE_TOKEN": "plain-looking-value-9",
                                                   "OPENAI_API_KEY": "your_openai_key_here", "LOG_LEVEL": "debugging",
                                                   "SSH_AUTH_SOCK": "/tmp/ssh-agent.sock"}):
            redact.remember_env()
        self.assertEqual(redact.scrub("t=plain-looking-value-9!"), "t=[hidden]!")
        self.assertEqual(redact.scrub("/tmp/ssh-agent.sock your_openai_key_here debugging"),
                         "/tmp/ssh-agent.sock your_openai_key_here debugging",
                         "placeholders and ordinary settings are not secrets")


class WiringTests(unittest.TestCase):
    """In a fresh interpreter, as main.py starts: install() first, then everything else."""

    def run_py(self, body: str) -> str:
        code = "import sys; sys.path.insert(0, %r)\nfrom core import redact; redact.install()\n" % str(ROOT)
        r = subprocess.run([sys.executable, "-c", code + textwrap.dedent(body)], capture_output=True, text=True,
                           encoding="utf-8", timeout=120, cwd=str(ROOT),
                           env={**os.environ, "APEX_NO_DOTENV": "1"})
        return r.stdout + r.stderr

    def test_log_lines_prints_and_thread_crashes(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "apex.log"
            out = self.run_py(f"""
                import logging, threading
                logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(sys.stdout),
                                                                  logging.FileHandler({str(log)!r}, encoding="utf-8")])
                logging.getLogger("x").info("key %s", {GOOGLE!r})
                try:
                    raise RuntimeError("POST https://api.telegram.org/bot{TG}/sendMessage refused")
                except RuntimeError:
                    logging.getLogger("x").exception("telegram failed")
                print("printed", {FERNET!r})
                t = threading.Thread(target=lambda: (_ for _ in ()).throw(ValueError("Bearer abcdefghijklmnop12345")))
                t.start(); t.join()
                raise SystemExit("sk-proj-abcdefghijklmnopqrstuvwx1234")
            """)
            text = out + log.read_text(encoding="utf-8")
        for secret in (GOOGLE, TG, FERNET, "abcdefghijklmnop12345", "sk-proj-abcdefghijklmnopqrstuvwx1234"):
            self.assertNotIn(secret, text)
        for kept in ("telegram failed", "Traceback", "RuntimeError", "ValueError", "printed [hidden]"):
            self.assertIn(kept, text)

    def test_a_failing_test_cannot_print_your_keys(self):
        out = self.run_py(f"""
            import os, unittest
            os.environ["GEMINI_API_KEY"] = {GOOGLE!r}
            class T(unittest.TestCase):
                def test_x(self):
                    self.assertNotIn("GEMINI_API_KEY", os.environ)
            unittest.main(argv=["x"], exit=False)
        """)
        self.assertIn("FAILED", out)
        self.assertNotIn(GOOGLE, out)

    def test_the_test_suite_and_the_app_install_it(self):
        self.assertIsInstance(sys.stderr, redact._ScrubbedStream)        # tests/__init__.py did
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertLess(main.index("redact.install()"), main.index("logging.basicConfig("))


if __name__ == "__main__":
    unittest.main()
