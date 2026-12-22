"""
tests/test_isolation.py - the suite never touches your own Apex (see tests/__init__.py).
"""

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HOW = ("Run the tests with `python tests/run.py` or `python -m unittest discover -s tests -t .` "
       "(without `-t .`, tests/__init__.py is skipped and the tests would use your own data/ and .env).")


class IsolationTests(unittest.TestCase):
    def test_your_data_folder_is_never_used(self):
        from core.config import cfg
        self.assertNotEqual(cfg.HOME_DIR.resolve(), ROOT.resolve(), HOW)
        self.assertFalse(cfg.HOME_DIR.resolve().is_relative_to(ROOT.resolve()), HOW)

    def test_your_env_file_and_keys_are_never_read(self):
        self.assertEqual(os.environ.get("APEX_NO_DOTENV"), "1", HOW)
        names = ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "NVIDIA_NIM_API_KEY",
                 "OPENROUTER_API_KEY", "LLM_PROVIDER")
        # only the NAMES on failure: printing os.environ would print the keys themselves
        self.assertEqual([n for n in names if n in os.environ], [], HOW)

    def test_a_library_that_loads_dotenv_on_import_reads_nothing(self):
        # browser_use calls load_dotenv() when imported; with .venv inside the project
        # its search finds your .env (the run on Windows caught GEMINI_API_KEY this way).
        import tempfile
        from dotenv import load_dotenv
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text("APEX_DOTENV_PROBE=leaked\n", encoding="utf-8")
            load_dotenv(env)
            load_dotenv(env, override=True)
        self.assertFalse("APEX_DOTENV_PROBE" in os.environ, HOW)


if __name__ == "__main__":
    unittest.main()
