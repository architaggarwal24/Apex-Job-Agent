"""
tests/ - the unit test suite. Run it with `python tests/run.py`, or with
`python -m unittest discover -s tests -t .` (the `-t .` matters: it loads this file first).

Importing this package keeps every run away from your own Apex, before any app code loads:
  * APEX_HOME points at a throwaway folder, so no test reads or writes your data/ folder
    (profile, settings, applications, logins) or your resume
  * your .env is not read (APEX_NO_DOTENV), and the variables it can set are cleared from
    this process, so no test sees your AI keys or calls a real AI provider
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
for _name in set(re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", _example.read_text(encoding="utf-8"), re.M)):
    if _name not in ("APEX_HOME", "APEX_NO_DOTENV"):
        os.environ.pop(_name, None)
