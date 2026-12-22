"""
core/config.py — Single source of truth for all configuration.
Every value comes from .env. Nothing is hardcoded anywhere else.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Apex's version. The desktop app carries the same number (desktop/src-tauri/tauri.conf.json,
# Cargo.toml, desktop/package.json; tests/test_desktop.py keeps them in step) and so does the tag.
VERSION = "0.1.0"

ROOT = Path(__file__).resolve().parent.parent      # the code (and the built UI)
# Where YOUR files live: databases, logs, the resume, .env. The project folder when
# you run from source; the desktop app sets APEX_HOME to the per-user app-data folder
# (%APPDATA%\com.apex.desktop on Windows), so installing or updating Apex never
# touches your data.
HOME = Path(os.getenv("APEX_HOME") or ROOT).expanduser()
if not os.getenv("APEX_NO_DOTENV"):                    # the test suite sets it: tests never read your .env
    load_dotenv(HOME / ".env")
    if HOME != ROOT:
        load_dotenv(ROOT / ".env")                     # defaults shipped beside the code, if any
from core import redact as _redact                     # noqa: E402
_redact.remember_env()                                 # the keys .env just set are hidden from the logs


class Config:
    # ── Paths ─────────────────────────────────────────────────────
    ROOT_DIR        = ROOT
    HOME_DIR        = HOME
    DATA_DIR        = HOME / "data"
    LOGS_DIR        = HOME / "logs"
    SESSIONS_DIR    = HOME / "data" / "sessions"
    SCREENSHOTS_DIR = HOME / "data" / "screenshots"
    COOKIES_DIR     = HOME / "data" / "cookies"
    RESUME_PATH     = HOME / "resume.pdf"
    PROFILE_DB_PATH = HOME / "data" / "profile.db"
    JOBS_DB_PATH    = HOME / "data" / "jobs.db"

    # ── LLM ───────────────────────────────────────────────────────
    LLM_PROVIDER    = os.getenv("LLM_PROVIDER",    "nvidia").lower().strip()
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))

    NVIDIA_API_KEY    = os.getenv("NVIDIA_NIM_API_KEY", "")
    NVIDIA_MODEL      = os.getenv("NVIDIA_NIM_MODEL",   "deepseek-ai/deepseek-v3.2")
    NVIDIA_BASE_URL   = os.getenv("NVIDIA_BASE_URL",    "https://integrate.api.nvidia.com/v1")

    OPENROUTER_API_KEY  = os.getenv("OPENROUTER_API_KEY",  "")
    OPENROUTER_MODEL    = os.getenv("OPENROUTER_MODEL",    "deepseek/deepseek-v3.2")
    OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

    GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY",  "")
    GEMINI_MODEL      = os.getenv("GEMINI_MODEL",    "gemini-3-flash-preview")

    OLLAMA_MODEL      = os.getenv("OLLAMA_MODEL",    "qwen3:8b")
    OLLAMA_BASE_URL   = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")

    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL   = os.getenv("ANTHROPIC_MODEL",   "claude-sonnet-5")

    OPENAI_API_KEY    = os.getenv("OPENAI_API_KEY",  "")
    OPENAI_MODEL      = os.getenv("OPENAI_MODEL",    "gpt-5.6-terra")
    OPENAI_BASE_URL   = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

    # ── Browser ───────────────────────────────────────────────────
    OPERA_EXECUTABLE_PATH = os.getenv("OPERA_EXECUTABLE_PATH", "")
    OPERA_USER_DATA_DIR   = os.getenv("OPERA_USER_DATA_DIR",   "")
    BROWSER_HEADLESS      = os.getenv("BROWSER_HEADLESS", "false").lower() == "true"
    BROWSER_SLOW_MO       = int(os.getenv("BROWSER_SLOW_MO", "60"))

    # ── The engine (desktop app only) ─────────────────────────────
    # Apex is a desktop app: the engine listens on 127.0.0.1 only, on the port the
    # desktop app picks, and answers only the Apex window, which proves itself with
    # the token the app makes for each launch (server/desktop_gate.py).
    # APEX_DEV_BROWSER=1 turns that off while working on the code.
    APP_PORT       = int(os.getenv("APP_PORT",   "8000"))
    DESKTOP_TOKEN  = os.getenv("APEX_DESKTOP_TOKEN", "").strip()
    DEV_BROWSER    = os.getenv("APEX_DEV_BROWSER", "").strip() == "1"
    APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "change_me")
    # The engine is plain http on 127.0.0.1 inside the app, so session cookies
    # can't be Secure-only (they would never be sent).
    COOKIE_SECURE  = False
    # New accounts can only be created when this is "true" — OR when no
    # account exists yet (first-run bootstrap, so you can create the
    # owner account without editing config first). Leave FALSE on any
    # deployment until profile/settings/apply are migrated to per-user
    # isolation: until then a second account could see the owner's
    # resume and settings. See docs/MULTI_USER_STATUS.md.
    ALLOW_SIGNUP   = os.getenv("ALLOW_SIGNUP", "false").lower() == "true"

    # ── Agent behaviour ───────────────────────────────────────────
    DRY_RUN                   = os.getenv("DRY_RUN", "false").lower() == "true"
    DAILY_APPLY_LIMIT         = int(os.getenv("DAILY_APPLY_LIMIT",     "30"))
    AUTO_SKIP_SCORE_THRESHOLD = int(os.getenv("AUTO_SKIP_SCORE_THRESHOLD", "30"))
    MIN_DELAY_BETWEEN_APPLIES = int(os.getenv("MIN_DELAY_BETWEEN_APPLIES", "45"))
    MAX_DELAY_BETWEEN_APPLIES = int(os.getenv("MAX_DELAY_BETWEEN_APPLIES", "120"))

    @classmethod
    def ensure_dirs(cls):
        for d in [cls.DATA_DIR, cls.LOGS_DIR, cls.SESSIONS_DIR,
                  cls.SCREENSHOTS_DIR, cls.COOKIES_DIR]:
            d.mkdir(parents=True, exist_ok=True)

    @classmethod
    def opera_exe(cls) -> str:
        p = cls.OPERA_EXECUTABLE_PATH
        u = os.environ.get("USERNAME", os.environ.get("USER", "user"))
        return p.replace("<USERNAME>", u).replace("~", os.path.expanduser("~"))

    @classmethod
    def opera_data(cls) -> str:
        p = cls.OPERA_USER_DATA_DIR
        u = os.environ.get("USERNAME", os.environ.get("USER", "user"))
        return p.replace("<USERNAME>", u).replace("~", os.path.expanduser("~"))


cfg = Config()
cfg.ensure_dirs()
