# core/redact.py
"""
Nothing sensitive reaches the terminal or the log files.

Everything Apex prints or logs passes through scrub():

  * API keys and tokens by their shape (OpenAI/Anthropic/OpenRouter sk-..., Google
    AIza... and AQ...., NVIDIA nvapi-..., GitHub, Groq, Hugging Face, Apify, JWTs,
    Telegram bot tokens, Bearer/Basic credentials, Fernet keys and encrypted values);
  * secrets in URLs and key=value text (?key=, ?t=, token=, password=, "api_key": ...),
    cookie headers and Apex's own cookies;
  * the exact values of every secret Apex knows: the environment's *_KEY / *_TOKEN /
    *_SECRET / *_PASSWORD variables, the secrets saved in Settings (remembered as they
    are read or saved), and your contact details from the profile (name, email, phone,
    date of birth, PIN code, profile links);
  * any other e-mail address (shown as a***@example.com).

install() wires it in once, as early as possible (main.py, tests/__init__.py): every
logging formatter's output (terminal, log files, uvicorn's own handlers) and anything
written to stdout / stderr - print(), warnings, tracebacks of uncaught exceptions in any
thread. What is left is code: module names, file paths and line numbers, messages.
"""

import logging
import os
import re
import sys
import threading

HIDDEN = "[hidden]"

_PATTERNS = [
    (re.compile(r"\bsk-(?:ant-|or-|proj-|svcacct-)?[A-Za-z0-9_\-]{16,}"), "sk-" + HIDDEN),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), HIDDEN),
    (re.compile(r"\bAQ\.[A-Za-z0-9_\-]{20,}"), HIDDEN),
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}"), HIDDEN),
    (re.compile(r"\b(?:gsk|xai|hf|ghp|gho|ghu|ghs|github_pat|apify_api|glpat|r8)_[A-Za-z0-9_\-]{16,}"), HIDDEN),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"), HIDDEN),          # JWT
    (re.compile(r"\bbot\d{5,}:[A-Za-z0-9_\-]{20,}"), "bot" + HIDDEN),                                   # Telegram URL
    (re.compile(r"\b\d{6,}:AA[A-Za-z0-9_\-]{30,}"), HIDDEN),                                            # Telegram token
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/\-]{8,}=*"), r"\1 " + HIDDEN),
    (re.compile(r"\bgAAAAA[A-Za-z0-9_\-]{20,}=*"), "[encrypted]"),                                      # Fernet token
    (re.compile(r"\benc:[A-Za-z0-9_\-]{20,}=*"), "[encrypted]"),                                        # core/crypto value
    (re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{43}=(?![A-Za-z0-9_\-=])"), HIDDEN),                 # Fernet / 32-byte key
    (re.compile(r"(?i)\b((?:set-)?cookie:\s*)[^\r\n]+"), r"\1" + HIDDEN),
    (re.compile(r"(?i)\b(apex_(?:session|desktop)=)[^;\s\"']+"), r"\1" + HIDDEN),
    (re.compile(r"(?i)([?&](?:key|api_key|apikey|token|t|access_token|refresh_token|auth|password|pass|secret|"
                r"sig|signature|code|session)=)[^&\s\"'#]+"), r"\1" + HIDDEN),
    # key=value and "key": "value" (an unquoted "password: ..." in prose is left alone)
    (re.compile(r"(?i)((?<![A-Za-z0-9])[A-Za-z_]*(?:api[_-]?key|_token|token|password|passwd|secret|secret_key|"
                r"encryption_key|authorization|x-api-key|x-goog-api-key)\s*=\s*[\"']?)(?!\[hidden\]|\[encrypted\])([^\"'\s,;&}\]]{4,})"),
     r"\1" + HIDDEN),
    (re.compile(r"(?i)([\"'][A-Za-z_\-]*(?:api[_-]?key|_token|token|password|passwd|secret|secret_key|"
                r"encryption_key|authorization|cookie|x-api-key|x-goog-api-key)[\"']\s*:\s*[\"'])(?!\[hidden\]|\[encrypted\])([^\"']{4,})"),
     r"\1" + HIDDEN),
    (re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+\-]*@([A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,})\b"),
     r"\1***@\2"),                                                                                     # e-mail
]

_SECRET_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|COOKIE|CREDENTIAL)", re.I)
_PATHLIKE = re.compile(r"^(?:[A-Za-z]:[\\/]|[/~\\])")      # SSH_AUTH_SOCK, *_KEY_FILE...: a path is not a secret
_NOT_SECRET_ENV = {"APEX_NO_DOTENV", "PYTHONHASHSEED"}
_PLACEHOLDER = re.compile(r"(?i)^(your[_\-].*|.*_here|changeme|none|null|false|true|x+|\*+|<.*>)$")

# Profile fields that are you, not code. Values shorter than 3 characters are not matched.
PROFILE_KEYS = ("full_name", "first_name", "last_name", "email", "phone", "phone_alternate", "date_of_birth",
                "location_pincode", "linkedin_url", "github_url", "portfolio_url")

_lock = threading.Lock()
_values: set[str] = set()
_literal: re.Pattern | None = None
_installed = False


def _rebuild():
    global _literal
    parts = []
    for v in sorted(_values, key=len, reverse=True):
        digits = re.sub(r"\D", "", v)
        if len(digits) >= 8 and len(digits) >= len(v) * 0.6:      # a phone number, however it is spaced
            parts.append(r"[\s\-().]*".join(map(re.escape, digits[-10:])))
        if v.isalpha():          # a name: whole words, and not a folder in a path (C:\Users\<name>\...)
            parts.append(r"(?<![\\/])\b" + re.escape(v) + r"\b(?![\\/])")
        else:
            parts.append(re.escape(v))
    _literal = re.compile("|".join(parts), re.I) if parts else None


def remember(value, min_len: int = 6) -> None:
    """Hide this exact value (a key, a token, a password, a personal detail) from now on."""
    if not isinstance(value, str):
        return
    value = value.strip()
    if len(value) < min_len or _PLACEHOLDER.match(value):
        return
    with _lock:
        if value in _values:
            return
        _values.add(value)
        _rebuild()


def remember_env() -> None:
    """The values of secret-looking environment variables (API keys, tokens, passwords)."""
    for name, value in list(os.environ.items()):
        if _SECRET_ENV.search(name) and name not in _NOT_SECRET_ENV and not _PATHLIKE.match(value or ""):
            remember(value, 8)


def remember_profile(fields: dict) -> None:
    for key in PROFILE_KEYS:
        v = (fields or {}).get(key)
        if isinstance(v, str):
            remember(v, 3)
            for part in v.split() if key == "full_name" else ():
                remember(part, 3)


def scrub(text):
    if not isinstance(text, str) or not text:
        return text
    lit = _literal
    if lit is not None:
        text = lit.sub(HIDDEN, text)
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class _ScrubbedStream:
    """stdout / stderr with scrub() on every write; everything else is the real stream's."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, s):
        self._stream.write(scrub(s))
        return len(s)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        self._stream.flush()

    def __getattr__(self, name):          # encoding, fileno, isatty, buffer, reconfigure...
        return getattr(self._stream, name)


def install() -> None:
    """Scrub every log line and everything written to stdout / stderr. Safe to call twice."""
    global _installed
    if _installed:
        return
    _installed = True
    remember_env()

    original = logging.Formatter.format

    def format(self, record):
        return scrub(original(self, record))

    logging.Formatter.format = format
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is not None and not isinstance(stream, _ScrubbedStream):
            setattr(sys, name, _ScrubbedStream(stream))
    # libraries that log every request with its full address (a Telegram bot token is in it)
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(max(logging.getLogger(noisy).level, logging.WARNING))
