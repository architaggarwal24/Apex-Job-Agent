"""
tests/ - the unit test suite. Run it with `python tests/run.py`, or with
`python -m unittest discover -s tests -t .` (the `-t .` matters: it loads this file first).

Importing this package keeps every run away from your own Apex, before any app code loads:
  * APEX_HOME points at a throwaway folder, so no test reads or writes your data/ folder
    (profile, settings, applications, logins) or your resume
  * your .env is not read (APEX_NO_DOTENV), and the variables it can set are cleared from
    this process, so no test sees your AI keys or calls a real AI provider
  * python-dotenv's load_dotenv() does nothing during the run: libraries call it on import
    (browser_use does, several times), and with .venv inside the project its search walks
    up from site-packages to your own .env
  * log lines are not shown (APEX_TEST_LOGS=1 shows them) and
  * everything printed or logged goes through core/redact.py, as in the app, so a failing
    test cannot show a key, a token or a personal detail either
tests/test_isolation.py fails, with these instructions, if a run skipped this file.
"""

import atexit
import os
import re
import shutil
import tempfile
from pathlib import Path

_home = tempfile.mkdtemp(prefix="apex-tests-")
atexit.register(shutil.rmtree, _home, True)
os.environ["APEX_HOME"] = _home
os.environ["APEX_NO_DOTENV"] = "1"
_example = Path(__file__).resolve().parent.parent / ".env.example"
try:
    import dotenv
    import dotenv.main

    def _no_dotenv(*_args, **_kwargs):
        return False

    dotenv.load_dotenv = dotenv.main.load_dotenv = _no_dotenv
except ImportError:
    pass
from core import redact as _redact                     # noqa: E402 - test output hides keys too

_redact.install()

# Quiet by default: only the dots, the failures and the totals. The tests that check a log
# line catch it themselves (assertLogs). APEX_TEST_LOGS=1 shows every log line again.
import logging  # noqa: E402

os.environ["BROWSER_USE_SETUP_LOGGING"] = "false"     # browser_use would put its own INFO handler on the root
if os.environ.get("APEX_TEST_LOGS") == "1":
    logging.basicConfig(level=logging.INFO, format="%(levelname)-8s [%(name)s] %(message)s")
else:
    logging.getLogger().addHandler(logging.NullHandler())
for _name in set(re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", _example.read_text(encoding="utf-8"), re.M)):
    if _name not in ("APEX_HOME", "APEX_NO_DOTENV"):
        os.environ.pop(_name, None)
