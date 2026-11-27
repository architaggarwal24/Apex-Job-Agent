# runner/runner.py
"""
runner/runner.py — the RUNNER: the program that does an application's browser work
on YOUR computer, in YOUR browser profile, for the server's runner endpoints
(server/routes/runner.py, served by applier/runner_hub.py).

    python runner.py --server https://apex.example.com --token apxr_... [--profile-dir PATH]

THE LOOP. claim a task (a long poll) -> download the resume -> open the browser
you picked in Settings (an Apex profile of its own) in a VISIBLE window -> run the same form code the server would have run
(applier/universal.py, applier/adapters/ - nothing is copied) -> stream the step
events -> upload the screenshots -> post the result -> claim the next. Ctrl+C stops it.

THE BROWSER AGENT. When Settings has it on (Settings → AI model → Browser agent; the task
says so) and browser-use is installed here, a pass is done by the agent (runner/agent.py):
it drives this same browser over a local debugging port, thinks with the AI model through
the server (Backend.agent_chat - the key stays on the server), never presses the final
Submit itself, and reports every field it filled. If it cannot be used or gives up, the
built-in form code below runs instead, as before, with a note on the timeline.

TABS KEPT OPEN FOR YOU. When the agent has filled a form and its final Submit is held,
the tab stays open (at most MAX_OPEN_TABS; with that many waiting the runner only takes
Submit tasks) with a green bar: approve it in Apex - the runner then presses that same
Submit in that same tab (or, if you changed answers in review, the agent checks the form
over first) - or press Submit there yourself: the runner notices and tells the server,
which marks it applied (POST /api/runner/tab). A tab older than TAB_MAX_AGE is closed;
approving then fills the form again. The browser stays open while any tab waits.

YOUR LOGINS. The Apex profile starts logged out. The "Bring my logins" browser extension
(runner/extension/) copies the job sites' login cookies from your everyday browser to this
runner (runner/bridge.py, 127.0.0.1 only, paired once with the code printed at start); they
go into the Apex profile when it is open, and wait (in a 0600 file) until it is. They never
go to the server.

THE BACKEND SEAM. The loop talks to a Backend (claim / events / screenshot / result /
resume) and never to HTTP or a database directly:

    HttpBackend    the server over HTTP - what `python runner.py` uses
    LocalBackend   a RunnerHub on this computer's own database, no network

so the loop is the same whichever it is given. applier/session.py (the Orchestrator)
is untouched: the server still decides what to do with a result (finish_pass); this
file only does the browser part, as the server's own ServerExecutor does.

WHAT NEVER LEAVES THIS COMPUTER. Your site logins live in the browser profile and
are used only by that browser: the runner never reads, forwards or posts a cookie or
a password. Every request carries the bearer token and nothing else - no cookies are
accepted or sent, redirects are not followed (so the token cannot be handed to
another host), and the token is never logged. What is sent is what the server asked
for: step events, screenshots, and the result (what the form held, what it could not
answer).

WHEN THINGS GO WRONG
  * the server is down or erroring: the runner waits (2, 5, 10, 30, 60 s...) and
    tries again; progress events are kept and sent later; a result is retried for a
    few minutes. A token the server refuses (401) stops the runner.
  * a CAPTCHA or a login wall: the form code reports it; the runner brings the
    browser window forward, tells the server it is waiting for you (a timeline
    step), keeps the task alive, and when the page is clear runs the pass again - up
    to MAX_PAUSES times, HUMAN_WAIT_SECONDS each. Past that the original failure is
    reported and the application is parked for you, as ever.
  * the server re-queues or cancels the task while it runs (409/404): the runner
    drops it - the server already has it elsewhere.
  * Ctrl+C: the heartbeat stops, the browser window closes, the temporary resume file
    is deleted and NO result is posted. That is deliberate: a pass that was cut off
    may or may not have clicked Submit, so only the server's own rules (an apply or
    refill task is re-queued when its lease runs out; a Submit is never re-run, the
    application waits for you to check) may decide what happens next.

WHICH BROWSER. Settings → Applying → Where it runs picks it (default, Chrome, Edge,
Opera, Brave, Dia, Comet or a program you name); every claim answer says which. The
runner tells the server what it found here (POST /api/runner/hello: the picker's
browsers that are installed, the system default, whether the program you named is
Chromium-based - runner/browsers.py) whenever that choice changes. Each browser gets
an Apex profile of its own under ~/.apex_runner/profiles/ (Chrome 136+ will not be
automated on your everyday profile); one that is missing, cannot be driven or will
not open falls back - to your default, another installed one, or the built-in
Chromium - with a note on the application's timeline.

NEEDS ON THIS COMPUTER. The project's own modules (it is run from a checkout), a
Chromium-based browser (or Playwright's own), and - only for a form no site adapter handles - the
LLM the universal filler uses, which is whatever THIS computer's .env / settings
configure: the server never sends an API key. An OPERA_EXECUTABLE_PATH in this
computer's .env is honoured, as everywhere else in the project.

KNOWN LIMITS. The task carries no per-application "confirm this saved answer" state
and the protocol has no way to say a once-only saved answer was used, so those two
behave as the server's runner protocol defines them (a suggestion to confirm comes
back as an ordinary question; a once-only answer is still in the bank afterwards).
"""

import argparse
import hashlib
import logging
import os
import re
import sys
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from contextlib import ExitStack, contextmanager
from http.cookiejar import DefaultCookiePolicy
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:                  # run as `python runner.py` from anywhere in a checkout
    sys.path.insert(0, str(ROOT))

import requests                                                              # noqa: E402  (in requirements.txt)
from requests.auth import AuthBase                                           # noqa: E402

from applier import failures                                                 # noqa: E402
from applier.answers import AnswerContext, MemoryState                       # noqa: E402
from applier.executors import BrowserLaunchError                             # noqa: E402
from applier.runner_hub import (MAX_EVENTS_PER_REQUEST, MAX_MISSING, MAX_REVIEW_FIELDS,   # noqa: E402
                                RunnerError as WireError, validate_png)
from applier.site_type import SITE_TYPES                                     # noqa: E402
from core.browser import detect_captcha, is_login_wall                       # noqa: E402
from core.config import cfg                                                  # noqa: E402
from db.answer_bank_db import (FUZZY_THRESHOLD, compatible, normalize_company,   # noqa: E402
                               normalize_question, profile_entries, similarity)
from db.runner_db import LEASE_SECONDS, MAX_SCREENSHOTS_PER_TASK             # noqa: E402

logger = logging.getLogger("runner")

KINDS = ("apply", "refill", "submit")

CLAIM_WAIT         = 25                      # seconds the server may hold a claim (it never holds longer)
MIN_POLL_SECONDS   = 1.0                     # an empty claim that came back faster than this is not hammered
RETRY_DELAYS       = (2, 5, 10, 30, 60)      # after a failed call to the server; the last one repeats
SEND_RETRY_SECONDS = 300                     # how long a result / screenshot / resume is retried in all
HEARTBEAT_SECONDS  = LEASE_SECONDS // 4      # the lease is 120 s; renew well inside it
HUMAN_WAIT_SECONDS = 600                     # how long one CAPTCHA / login may take you
HUMAN_POLL_SECONDS = 2
MAX_PAUSES         = 3

EXIT_OK, EXIT_AUTH, EXIT_BROWSER = 0, 2, 3
DEFAULT_PROFILE = Path.home() / ".apex_runner" / "profile"

# What core/browser.py's launch_browser keeps alive for a real profile (sessions, extensions, sync).
# Playwright's --no-first-run stays: every Apex profile starts new, and a browser's first-run
# screens would hold the launch until it times out.
_KEEP_PROFILE_ARGS = (
    "--disable-extensions", "--disable-background-networking", "--disable-sync", "--disable-default-apps",
    "--disable-component-extensions-with-background-pages", "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
    "--metrics-recording-only",
)

HUMAN_NEEDS = {"captcha": "solve the CAPTCHA", "login_required": "log in to the site"}

MAX_OPEN_TABS = 3                            # filled forms waiting for you at once
TAB_MAX_AGE   = 2 * 3600                     # then the tab is closed; approving fills the form again
HELD_POLL     = 10                           # a shorter long poll while tabs wait, so your own Submit is noticed soon
SUBMIT_SETTLE = 30                           # seconds to wait for the site's answer after Submit is pressed


# ── errors the loop understands ───────────────────────────────────

class BackendError(Exception):
    """A call to the server failed. `status` is the HTTP status, None when it could not be reached."""
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Unavailable(BackendError):
    """Unreachable, timing out, or a 5xx: try again later."""


class Unauthorized(BackendError):
    """401: the token is wrong or revoked. Trying again will not help."""


class TaskGone(BackendError):
    """404 / 409: the task is not (or no longer) this runner's - re-queued, finished or cancelled."""


class Rejected(BackendError):
    """Any other refusal (400, 413...): the request itself was wrong; repeating it will not help."""


def error_for(status: int, message: str, *, throttled_is_transient: bool = False) -> BackendError:
    """The BackendError for an HTTP status. A 429 on a claim means another poll of this
    token is still open (a runner just restarted): transient. On any other call it is a limit."""
    if status == 401:
        return Unauthorized(message, status)
    if status in (404, 409):
        return TaskGone(message, status)
    if status >= 500 or (status == 429 and throttled_is_transient):
        return Unavailable(message, status)
    return Rejected(message, status)


# ── the backend seam ──────────────────────────────────────────────

class Backend(ABC):
    """What the loop needs from the server. Every method raises a BackendError subclass."""

    @abstractmethod
    def claim(self, wait: float, kinds=None) -> dict | None:
        """The next task payload, or None after `wait` seconds with nothing to do. `kinds`
        limits the kinds of task (["submit"] while every tab slot is taken)."""

    @abstractmethod
    def events(self, task_id: str, events: list) -> None:
        """Progress events; an empty list only renews the task's lease."""

    @abstractmethod
    def screenshot(self, task_id: str, png: bytes, label: str) -> None:
        """One PNG for the task."""

    @abstractmethod
    def result(self, task_id: str, body: dict) -> dict:
        """The pass is over."""

    @abstractmethod
    def resume(self, task_id: str) -> bytes:
        """The resume to upload."""

    config: dict | None = None             # which browser to open, as the last claim / hello said

    def hello(self, report: dict) -> None:
        """Tell the server which browsers this computer has (sets `config`). A backend without it ignores it."""

    def agent_chat(self, task_id: str):
        """The browser agent's AI model for this task (browser-use ChatOpenAI pointed at the server), or None."""
        return None

    def tab(self, job_id: str, event: str) -> None:
        """What became of a tab a filled form waits in: kept | submitted | closed | expired."""


class _Bearer(AuthBase):
    """The Authorization header, set here (not in `headers`) so a ~/.netrc entry can never replace it."""
    def __init__(self, token: str):
        self._token = token

    def __call__(self, request):
        request.headers["Authorization"] = f"Bearer {self._token}"
        return request

    def __repr__(self):
        return "<bearer token>"


class HttpBackend(Backend):
    """The server over HTTP (the routes in server/routes/runner.py)."""

    def __init__(self, server: str, token: str, *, session=None):
        parts = urlsplit((server or "").strip())
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("--server must be an address like https://apex.example.com")
        if not token or not token.strip():
            raise ValueError("--token is empty")
        self.base = f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"
        self.secure = parts.scheme == "https" or (parts.hostname or "") in ("localhost", "127.0.0.1", "::1")
        self._session = session or requests.Session()
        self._session.auth = _Bearer(token.strip())
        self._token = token.strip()                 # for the agent's AI calls only (agent_chat); never logged
        self._session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))     # no cookie, either way
        self._lock = threading.Lock()                # the heartbeat and the pass share one connection pool

    def _call(self, method: str, path: str, *, timeout, claim: bool = False, **kw):
        try:
            with self._lock:
                r = self._session.request(method, self.base + path, timeout=timeout, allow_redirects=False, **kw)
        except requests.RequestException as e:
            raise Unavailable(f"could not reach the server: {type(e).__name__}: {str(e)[:150]}") from None
        if r.status_code >= 300:
            raise error_for(r.status_code, self._detail(r), throttled_is_transient=claim)
        return r

    @staticmethod
    def _detail(r) -> str:
        try:
            detail = r.json().get("detail")
            if isinstance(detail, str) and detail:
                return f"{r.status_code}: {detail[:200]}"
        except Exception:
            pass
        return f"HTTP {r.status_code}"

    @staticmethod
    def _json(r) -> dict:
        try:
            body = r.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Unavailable("the server's answer was not what the runner protocol says (a proxy page?)", r.status_code)
        return body

    @staticmethod
    def _interruptible(fn):
        """fn() on a helper thread, waited for in short slices. A blocking socket read is not
        interrupted by Ctrl+C on Windows - the key press is only noticed when the read returns,
        up to 25 s later - so the long poll is waited for in quarter-second slices instead and
        Ctrl+C acts at once everywhere. If it does, the helper (a daemon) is left to finish alone."""
        box, done = {}, threading.Event()

        def work():
            try:
                box["value"] = fn()
            except BaseException as e:                      # handed back to the caller's thread below
                box["error"] = e
            finally:
                done.set()
        threading.Thread(target=work, daemon=True, name="runner-claim").start()
        while not done.wait(0.25):
            pass
        if "error" in box:
            raise box["error"]
        return box["value"]

    def claim(self, wait: float, kinds=None):
        body = {"wait": wait, **({"kinds": list(kinds)} if kinds else {})}
        r = self._interruptible(lambda: self._call("POST", "/api/runner/claim", json=body,
                                                   timeout=(10, wait + 20), claim=True))
        body = self._json(r)
        if isinstance(body.get("browser"), dict):
            self.config = body["browser"]
        task = body.get("task")
        if task is not None and not isinstance(task, dict):
            raise Unavailable("the server sent a task in a shape the runner does not understand", r.status_code)
        return task

    def events(self, task_id: str, events: list) -> None:
        self._call("POST", f"/api/runner/{task_id}/events", json={"events": events}, timeout=30)

    def screenshot(self, task_id: str, png: bytes, label: str) -> None:
        self._call("POST", f"/api/runner/{task_id}/screenshot", timeout=60,
                   files={"file": ("screenshot.png", png, "image/png")}, data={"label": label})

    def result(self, task_id: str, body: dict) -> dict:
        return self._json(self._call("POST", f"/api/runner/{task_id}/result", json=body, timeout=60))

    def resume(self, task_id: str) -> bytes:
        return self._call("GET", f"/api/runner/{task_id}/resume", timeout=120).content

    def agent_chat(self, task_id: str):
        from browser_use.llm.openai.chat import ChatOpenAI
        return ChatOpenAI(model="apex-agent", base_url=f"{self.base}/api/runner/llm", api_key=self._token,
                          default_headers={"X-Apex-Task": task_id}, max_retries=1, timeout=180, temperature=0.2,
                          frequency_penalty=None)

    def tab(self, job_id: str, event: str) -> None:
        self._call("POST", "/api/runner/tab", json={"job_id": job_id, "event": event}, timeout=30)

    def hello(self, report: dict) -> None:
        body = self._json(self._call("POST", "/api/runner/hello", json={"report": report}, timeout=30))
        if isinstance(body.get("browser"), dict):
            self.config = body["browser"]


class LocalBackend(Backend):
    """The same calls made straight on a RunnerHub (applier/runner_hub.py) over this
    computer's own database: for a runner on the machine that holds it, and so the loop
    can be run against the real server-side code without a network."""

    def __init__(self, hub, token_id: int):
        self.hub, self.token_id = hub, token_id

    def _call(self, fn, *args, claim: bool = False):
        from applier.runner_hub import RunnerError
        try:
            return fn(self.token_id, *args)
        except RunnerError as e:
            raise error_for(e.status, str(e), throttled_is_transient=claim) from None

    def claim(self, wait: float, kinds=None):
        task = self._call(self.hub.claim, wait, kinds, claim=True)
        self.config = self.hub.browser_config()
        return task

    def hello(self, report: dict) -> None:
        self.config = self._call(self.hub.hello, report)["browser"]

    def tab(self, job_id: str, event: str) -> None:
        self._call(lambda token_id, j, e: self.hub.tab(token_id, j, e, "your computer"), job_id, event)

    def agent_chat(self, task_id: str):
        """The same client as over HTTP, its requests answered by the hub in this process."""
        import json as _json

        import httpx
        from browser_use.llm.openai.chat import ChatOpenAI
        from applier.runner_hub import RunnerError

        def handle(request):
            try:
                out = self.hub.llm(self.token_id, request.headers.get("x-apex-task", ""), _json.loads(request.content))
            except RunnerError as e:
                return httpx.Response(e.status, json={"error": {"message": str(e)}})
            return httpx.Response(200, json=out)
        return ChatOpenAI(model="apex-agent", base_url="http://runner.local/api/runner/llm", api_key="local",
                          default_headers={"X-Apex-Task": task_id}, max_retries=0, frequency_penalty=None,
                          http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))

    def events(self, task_id, events):
        self._call(self.hub.events, task_id, events)

    def screenshot(self, task_id, png, label):
        self._call(self.hub.screenshot, task_id, png, label)

    def result(self, task_id, body):
        return self._call(self.hub.result, task_id, body)

    def resume(self, task_id):
        return self._call(self.hub.resume, task_id)[1]


# ── what goes over the wire (shaped so the server accepts it) ─────

_STEP_CODE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_DATA_KEY  = re.compile(r"^[a-z][a-z0-9_]{0,29}$")


def clip(value, limit: int) -> str:
    return ("" if value is None else str(value)).strip()[:limit]


def to_wire(event: str, data) -> dict | None:
    """An event from the form code as the server's protocol has it, or None to keep it
    here. The form code's "log" lines stay on this computer; a step or the site type goes."""
    if event == "site_type":
        return {"event": "site_type", "data": data} if data in SITE_TYPES else None
    if event != "step" or not isinstance(data, dict):
        return None
    code, message = data.get("step"), clip(data.get("message"), 300)
    if not isinstance(code, str) or not _STEP_CODE.match(code) or not message:
        return None
    extras = {k: v for k, v in data.items()
              if k not in ("step", "message") and isinstance(k, str) and _DATA_KEY.match(k)
              and (v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and len(v) <= 200))}
    return {"event": "step", "data": {"step": code, "message": message, **dict(list(extras.items())[:10])}}


def result_body(result: dict) -> dict:
    """A pass's result dict as the body of POST /result: success, error, the questions it
    could not answer, the review snapshot. Lengths and counts are kept inside what the
    server accepts (it refuses the WHOLE report for one over-long value)."""
    body = {"success": bool(result.get("success")), "error": clip(result.get("error"), 1000)}
    missing = []
    for f in list(result.get("missing_fields") or [])[:MAX_MISSING]:
        label = clip(getattr(f, "label", ""), 300)
        if not label:
            continue
        missing.append({
            "label": label,
            "field_key": clip(getattr(f, "field_key", ""), 100) or "_".join(normalize_question(label).split())[:60] or "field",
            "field_type": clip(getattr(f, "field_type", ""), 40) or "text",
            "options": [clip(o, 200) for o in list(getattr(f, "options", None) or [])[:100]],
            "placeholder": clip(getattr(f, "placeholder", ""), 300)})
    body["missing_fields"] = missing
    review = result.get("review") if isinstance(result.get("review"), dict) else {}
    body["review"] = {"fields": list(review.get("fields") or [])[:MAX_REVIEW_FIELDS], "url": clip(review.get("url"), 2000)}
    if "dry_run" in result:
        body["dry_run"] = bool(result["dry_run"])
    return body


# ── the answer bank, as the server sent it ────────────────────────

class PayloadBank:
    """The answer bank as the task carried it (answers.bank): read-only, in memory. It
    stands in for db.answer_bank_db.AnswerBank in applier/answers.py's AnswerContext, with
    the same matching - exact normalised match first, then fuzzy; this company over
    global; your own answer over a profile fact; the entries arrive most recent first.
    touch() and delete() only change what THIS pass sees."""

    def __init__(self, entries):
        self._entries = []
        for rank, e in enumerate(entries or []):
            qn = normalize_question(e.get("question")) if isinstance(e, dict) else ""
            if not qn or not isinstance(e.get("answer"), str) or not e["answer"].strip():
                continue
            self._entries.append({
                "id": e.get("id"), "question_raw": str(e.get("question")), "question_norm": qn,
                "answer": e["answer"], "scope": "company" if e.get("scope") == "company" else "global",
                "company": str(e.get("company") or ""),
                "policy": e.get("policy") if e.get("policy") in ("always", "ask", "once") else "always",
                "source": "user", "rank": rank})

    def resolve(self, question, company: str = "", profile: dict | None = None) -> dict | None:
        qn = normalize_question(question)
        if not qn:
            return None
        cn = normalize_company(company)
        cands = [(e, e["question_norm"]) for e in self._entries
                 if e["scope"] != "company" or (cn and normalize_company(e["company"]) == cn)]
        for e in profile_entries(profile):
            cands.extend((e, p) for p in e["phrasings"])
        scope_rank  = lambda e: 1 if e["scope"] == "company" else 0
        source_rank = lambda e: {"user": 2, "ai": 1, "profile": 0}[e["source"]]
        fresh       = lambda e: -e.get("rank", 0)
        exact = [(e, p) for e, p in cands if p == qn]
        if exact:
            e, _ = max(exact, key=lambda ep: (scope_rank(ep[0]), source_rank(ep[0]), fresh(ep[0])))
            return self._match(e, 1.0)
        scored = [(e, similarity(qn, p)) for e, p in cands if compatible(qn, p)]
        scored = [(e, r) for e, r in scored if r >= FUZZY_THRESHOLD]
        if not scored:
            return None
        e, r = max(scored, key=lambda er: (scope_rank(er[0]), er[1], source_rank(er[0]), fresh(er[0])))
        return self._match(e, round(r, 2))

    @staticmethod
    def _match(e: dict, confidence: float) -> dict:
        return {"answer": e["answer"], "confidence": confidence, "entry_id": e["id"], "source": e["source"],
                "policy": e["policy"], "scope": e["scope"], "question": e["question_raw"]}

    def touch(self, entry_id) -> None:
        pass

    def delete(self, entry_id) -> bool:
        before = len(self._entries)
        self._entries = [e for e in self._entries if e["id"] != entry_id]
        return len(self._entries) < before


# ── the browser and the passes ────────────────────────────────────

@contextmanager
def launch(profile_dir: Path, headless: bool = False, executable: str | None = None, debug_port: int | None = None):
    """A browser profile, in a window you can see (headless only for tests). The browser
    is `executable` when given, else Playwright's Chromium - or the one
    OPERA_EXECUTABLE_PATH names in this computer's .env when it exists. `debug_port` opens
    the DevTools protocol on 127.0.0.1 for the browser agent (its own profile, never yours)."""
    from playwright.sync_api import sync_playwright
    profile_dir.mkdir(parents=True, exist_ok=True)
    exe = executable or cfg.opera_exe()
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir), headless=headless, no_viewport=True, accept_downloads=True,
            executable_path=exe if exe and os.path.exists(exe) else None,
            ignore_default_args=[] if headless else list(_KEEP_PROFILE_ARGS),
            args=["--disable-blink-features=AutomationControlled",
                  *([f"--remote-debugging-port={debug_port}", "--remote-debugging-address=127.0.0.1"] if debug_port else []),
                  # headless is for the tests: there the browser may reach this computer only
                  *(["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"] if headless else [])])
        try:
            yield ctx
        finally:
            try:
                ctx.close()
            except Exception:
                pass


class BrowserChooser:
    """Opens the browser Settings picked (see WHICH BROWSER above) and reports what this
    computer has. `profile` (--profile-dir) overrides the per-browser Apex profile."""

    def __init__(self, base_profile: Path = DEFAULT_PROFILE, *, profile: Path | None = None, probe=None,
                 launcher=None, headless: bool = False):
        from runner import browsers
        self.b = browsers
        self.base, self.override = base_profile, profile
        self.probe = probe or browsers.Probe()
        self.launcher = launcher or launch
        self.headless = headless
        self.cdp_url = None                   # the open browser's DevTools address, for the browser agent

    @staticmethod
    def _conf(config) -> tuple[str, str]:
        config = config if isinstance(config, dict) else {}
        return str(config.get("choice") or "default"), str(config.get("path") or "")

    def report(self, config) -> dict:
        choice, path = self._conf(config)
        return self.b.report(self.probe, choice, path if choice == "custom" else "")

    def pick(self, config) -> dict:
        choice, path = self._conf(config)
        found = self.b.find_installed(self.probe)
        return self.b.resolve(choice, path, found, self.b.system_default(self.probe, found), self.probe)

    @staticmethod
    def free_port() -> int:
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    @contextmanager
    def open(self, config, emit):
        picked = self.pick(config)
        port = self.free_port()
        self.cdp_url = None
        if picked["note"]:
            emit("step", {"step": "runner_browser_fallback", "message": picked["note"], "browser": picked["id"]})
        with ExitStack() as stack:
            try:
                ctx = stack.enter_context(self.launcher(self.override or self.b.profile_dir(self.base, picked),
                                                        self.headless, executable=picked["exe"], debug_port=port))
            except Exception as e:
                if picked["exe"] is None:
                    raise
                logger.warning("%s could not be opened (%s); using the built-in Chromium", picked["label"], e)
                emit("step", {"step": "runner_browser_fallback", "browser": "builtin",
                              "message": f"{picked['label']} could not be opened ({clip(e, 120)}) - using the built-in Chromium"})
                picked = self.b.BUILTIN
                ctx = stack.enter_context(self.launcher(self.override or self.base, self.headless, executable=None, debug_port=port))
            emit("step", {"step": "runner_browser", "browser": picked["id"],
                          "message": f"Opened {picked['label']} on your computer (its Apex profile)"})
            self.cdp_url = f"http://127.0.0.1:{port}"
            try:
                yield ctx
            finally:
                self.cdp_url = None


def run_pass(kind: str, page, job: dict, profile: dict, params: dict, emit, answers, resume_path,
             site_type: str) -> dict:
    """One pass through the project's own form code, chosen exactly as the Orchestrator
    chooses (applier/session.py _dispatch): the site adapter for this site type if there
    is one - and if it raises UnsupportedForm, the universal filler once - else the
    universal filler. Returns the pass's result dict."""
    from applier import adapters, universal
    from applier.adapters import runner as adapter_passes
    if kind == "apply":
        name, args, kw = "run_application", (), {}
    elif kind == "refill":
        name, args, kw = "run_iteration2", (list(params.get("missing_keys") or []),), {}
    elif kind == "submit":
        approved = params.get("approved")
        name, args, kw = "run_submit", (), {"corrections": params.get("corrections"),
                                            "dry_run": bool(params.get("dry_run", False)),
                                            "approved": approved if isinstance(approved, dict) else None}
    else:
        raise ValueError(f"unknown pass kind {kind!r}")
    kw.update(emit=emit, answers=answers)
    if resume_path is not None:
        kw["resume_path"] = resume_path
    adapter = adapters.adapter_for(site_type, job["url"])
    if adapter is None:
        return getattr(universal, name)(page, job, profile, *args, **kw)
    try:
        return getattr(adapter_passes, name)(adapter, page, job, profile, *args, **kw)
    except adapters.UnsupportedForm as e:
        emit("step", {"step": "adapter_fallback", "adapter": adapter.name, "reason": e.detail,
                      "message": f"The {adapter.name} adapter could not handle this form ({e.detail}) - using the general filler"})
        result = getattr(universal, name)(page, job, profile, *args, **kw)
        if not result.get("success") and result.get("error"):
            result = {**result, "error": f"{result['error']} - after the {adapter.name} adapter reported: {e}"}
        return result


def challenge_open(ctx) -> bool:
    """Is a CAPTCHA or a login wall showing in any window of this browser right now?"""
    for page in list(ctx.pages):
        try:
            if detect_captcha(page) or is_login_wall(page):
                return True
        except Exception:
            continue
    return False


def live_page(ctx):
    return ctx.pages[0] if ctx.pages else ctx.new_page()


# ── reporting while a task runs ───────────────────────────────────

class Reporter:
    """Streams a task's step events to the server. `emit` is what the form code calls. An
    event the server cannot take right now (it is down) is kept and goes out with the next
    one; a task the server no longer lets us have (404/409) sets `gone` and the rest is dropped."""

    MAX_PENDING = 200

    def __init__(self, backend: Backend, task_id: str, gone: threading.Event):
        self.backend, self.task_id, self.gone = backend, task_id, gone
        self._pending: list[dict] = []
        self._lock = threading.Lock()

    def emit(self, event: str, data=None):
        wire = to_wire(event, data)
        if wire is None:
            if event == "log" and isinstance(data, str):
                logger.info("  %s", data)
            return
        if self.gone.is_set():
            return
        with self._lock:
            self._pending = (self._pending + [wire])[-self.MAX_PENDING:]
        self.flush()

    def flush(self):
        with self._lock:
            while self._pending and not self.gone.is_set():
                batch = self._pending[:MAX_EVENTS_PER_REQUEST]
                try:
                    self.backend.events(self.task_id, batch)
                except TaskGone:
                    self.gone.set()
                    self._pending.clear()
                    return
                except Unavailable as e:
                    logger.warning("Could not send progress to the server (%s); it will be sent later", e)
                    return
                except Unauthorized:
                    raise
                except BackendError as e:
                    logger.warning("The server refused some progress events (%s); dropped", e)
                del self._pending[:len(batch)]


class Heartbeat(threading.Thread):
    """Keeps a task's lease alive while a pass is busy (an LLM call, a slow page, you
    solving a CAPTCHA): the server re-queues a task whose runner has been silent for
    LEASE_SECONDS, and an empty batch of events is the quiet way to say "still here"."""

    def __init__(self, backend: Backend, task_id: str, interval: float, gone: threading.Event):
        super().__init__(daemon=True, name="runner-heartbeat")
        self._backend, self._task_id, self._interval, self._gone = backend, task_id, interval, gone
        self._done = threading.Event()

    def run(self):
        while not self._done.wait(self._interval):
            try:
                self._backend.events(self._task_id, [])
            except TaskGone:
                self._gone.set()
                return
            except BackendError:
                continue                  # a server that is down is the main thread's business; try again next beat

    def stop(self):
        self._done.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=5)


class _TaskFailed(Exception):
    """Something stopped the task before or around the pass; the message is the result's error."""


# ── the runner ────────────────────────────────────────────────────

class Runner:
    def __init__(self, backend: Backend, browser, *, chooser: BrowserChooser | None = None, agent=None, bridge=None,
                 run_pass_fn=None, sleep=time.sleep,
                 heartbeat: float = HEARTBEAT_SECONDS, human_wait: float = HUMAN_WAIT_SECONDS,
                 human_poll: float = HUMAN_POLL_SECONDS, retry_delays=RETRY_DELAYS,
                 send_retry: float = SEND_RETRY_SECONDS):
        """backend: a Backend. browser: a zero-argument callable returning a context
        manager that yields an open browser context (see launch) - or None with a
        `chooser`, which opens the browser Settings picked and reports what this
        computer has. The rest is for tests."""
        self.backend, self.browser, self.chooser, self.agent, self.bridge = backend, browser, chooser, agent, bridge
        self._reported = None                  # the browser config the server last heard this computer's report for
        self._open = None                      # {"stack", "ctx"}: the browser, kept open while a tab waits for you
        self._held: dict = {}                  # job_id -> {"page", "since", "files" (ExitStack: the resume it uploaded), "label"}
        self.run_pass = run_pass_fn or run_pass
        self.sleep, self.heartbeat = sleep, heartbeat
        self.human_wait, self.human_poll = human_wait, human_poll
        self.retry_delays, self.send_retry = tuple(retry_delays), send_retry
        self._stop = threading.Event()
        self.exit_code = EXIT_OK

    def stop(self, code: int | None = None):
        if code is not None:
            self.exit_code = code
        self._stop.set()

    # ── the loop ──────────────────────────────────────────────

    def run(self) -> int:
        """Claim and run tasks until stopped. Returns the exit code."""
        down = 0
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                self._apply_logins()
                try:
                    self._watch_tabs()
                except Unauthorized as e:
                    logger.error("The server refused this runner's token (%s); stopping.", e)
                    return EXIT_AUTH
                full = len(self._held) >= MAX_OPEN_TABS
                try:
                    wait = HELD_POLL if self._held else CLAIM_WAIT
                    payload = self.backend.claim(wait, ["submit"]) if full else self.backend.claim(wait)
                except Unauthorized as e:
                    logger.error("The server refused this runner's token (%s). It was revoked or is wrong: "
                                 "make a new one and start the runner again.", e)
                    return EXIT_AUTH
                except BackendError as e:
                    delay = self.retry_delays[min(down, len(self.retry_delays) - 1)]
                    down += 1
                    logger.warning("Cannot get work from the server (%s); trying again in %s s", e, delay)
                    self.sleep(delay)
                    continue
                if down:
                    logger.info("The server answers again")
                down = 0
                try:
                    self._report_browsers()
                except Unauthorized as e:
                    logger.error("The server refused this runner's token (%s); stopping.", e)
                    return EXIT_AUTH
                if payload is None:
                    if time.monotonic() - started < MIN_POLL_SECONDS:
                        self.sleep(MIN_POLL_SECONDS)
                    continue
                try:
                    self._handle(payload)
                except Unauthorized as e:
                    logger.error("The server refused this runner's token (%s); stopping.", e)
                    return EXIT_AUTH
                except Exception:
                    logger.exception("The runner hit a problem with a task and went on")
            return self.exit_code
        except KeyboardInterrupt:
            logger.info("Stopped (Ctrl+C).")
            return EXIT_OK
        finally:
            self._close_all()

    def _report_browsers(self):
        """Tell the server which browsers are here - once, and again when the choice in
        Settings changes (a program you name is checked then). A failure is tried next time."""
        if self.chooser is None:
            return
        config = self.backend.config if isinstance(self.backend.config, dict) else {}
        if config == self._reported:
            return
        try:
            self.backend.hello(self.chooser.report(config))
        except Unauthorized:
            raise
        except BackendError as e:
            logger.warning("Could not tell the server which browsers this computer has (%s); trying again later", e)
            return
        self._reported = config
        if isinstance(self.backend.config, dict) and self.backend.config != config:
            self._reported = None                  # it changed again meanwhile: report for the new one next time

    # ── one task ──────────────────────────────────────────────

    def _handle(self, payload):
        task_id, kind, app = payload.get("task_id"), payload.get("kind"), payload.get("application")
        if not (isinstance(task_id, str) and task_id and kind in KINDS and isinstance(app, dict)):
            logger.error("The server sent a task in a shape this runner does not understand; ignoring it")
            return
        logger.info("Task %s: %s %s at %s", task_id[:8], kind, app.get("title") or "a job", app.get("company") or "?")
        gone = threading.Event()
        reporter = Reporter(self.backend, task_id, gone)
        beat = Heartbeat(self.backend, task_id, self.heartbeat, gone)
        beat.start()
        try:
            try:
                reporter.emit("step", {"step": "runner_started", "message": f"Your runner started the {kind} pass",
                                       "kind": kind})
                result = self._run_task(payload, kind, app, reporter, gone)
            except _TaskFailed as e:
                result = {"success": False, "error": str(e)}
            except BrowserLaunchError as e:
                logger.error("The browser could not be opened: %s. Close any other window that uses this "
                             "profile, then start the runner again.", e.original)
                result = {"success": False, "error": f"Browser launch failed: {e.original}"}
                self.stop(EXIT_BROWSER)
            if gone.is_set():
                logger.warning("Task %s is no longer this runner's (the server re-queued or cancelled it); dropped",
                               task_id[:8])
                return
            self._upload_screenshots(task_id, app, result, reporter, gone)
            if gone.is_set():
                logger.warning("Task %s is no longer this runner's; its result was not sent", task_id[:8])
                return
            self._deliver(task_id, result)
            job_id = str(app.get("job_id") or "")
            if job_id in self._held:
                self._announce_kept(job_id)
        except TaskGone:
            logger.warning("Task %s is no longer this runner's; dropped", task_id[:8])
        except Unavailable as e:
            logger.error("Giving up on task %s: the server stayed unreachable (%s). It will re-queue the task "
                         "when its lease runs out.", task_id[:8], e)
        finally:
            beat.stop()

    def _run_task(self, payload, kind, app, reporter: Reporter, gone: threading.Event) -> dict:
        """The pass itself. The browser window and the temporary resume file are closed and deleted
        when this returns - before anything is uploaded - and on Ctrl+C."""
        site_type = app.get("site_type") if isinstance(app.get("site_type"), str) else ""
        job = {"job_id": str(app.get("job_id") or ""), "url": str(app.get("url") or ""),
               "title": str(app.get("title") or ""), "company": str(app.get("company") or ""),
               # the form code stops short of "Apply" on Naukri (a click there IS the submission) by the job's source
               "source": "naukri" if site_type.startswith("naukri") else ""}
        if not job["job_id"] or not job["url"]:
            raise _TaskFailed("The application has no usable link (it must be a plain http or https address)")
        params = app.get("params") if isinstance(app.get("params"), dict) else {}
        profile = payload.get("profile") if isinstance(payload.get("profile"), dict) else {}
        given = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
        state = MemoryState()
        state.application_answers = {str(k): str(v) for k, v in (given.get("application") or {}).items()}
        answers = AnswerContext(PayloadBank(given.get("bank")), job["company"], profile=profile or None, state=state)
        waiting = self._held.pop(job["job_id"], None)       # this application's own kept tab, if any
        try:
            with ExitStack() as stack:
                if waiting is not None:
                    stack.callback(waiting["files"].close)
                if kind == "submit" and waiting is not None:
                    done = self._submit_in_tab(waiting, job, payload, params, reporter, stack)
                    if done is not None:
                        return done
                elif waiting is not None:
                    self._close_page(waiting["page"])
                resume_path = self._download_resume(payload.get("resume"), payload["task_id"], stack)
                ctx = self._browser(reporter)
                page = ctx.new_page() if self._held else live_page(ctx)
                result = self._passes(kind, ctx, page, job, payload, params, profile, answers, resume_path,
                                      site_type, reporter, gone)
                if (result.get("success") and result.get("held") and kind in ("apply", "refill")
                        and not gone.is_set() and len(self._held) < MAX_OPEN_TABS):
                    self._keep(job["job_id"], page, stack.pop_all(), result["held"])
                elif self._held and page is not None:
                    self._close_page(page)
                return result
        finally:
            self._close_browser_if_idle()

    def _passes(self, kind, ctx, page, job, payload, params, profile, answers, resume_path, site_type, reporter, gone):
        """The pass, and again after you cleared a CAPTCHA or a login in the window."""
        pauses = 0
        while True:
            result = self._agent_pass(kind, ctx, job, payload, params, reporter, resume_path, site_type, page=page)
            if result is None:
                try:
                    result = self.run_pass(kind, page, job, profile, params, reporter.emit, answers,
                                           resume_path, site_type)
                except Exception as e:                      # not KeyboardInterrupt: that is Ctrl+C
                    logger.exception("The pass failed")
                    return {"success": False, "error": f"{type(e).__name__}: {e}"}
            if result.get("success") or gone.is_set() or pauses >= MAX_PAUSES:
                return result
            category = failures.classify(result.get("error") or "")
            if category not in HUMAN_NEEDS or not challenge_open(ctx):
                return result                               # not something a person can clear in the window
            pauses += 1
            if not self._wait_for_human(ctx, category, reporter, gone):
                return result

    # ── the browser, and the tabs kept open for you ───────────

    def _browser(self, reporter):
        """The open browser, opening it if needed (it stays open while a tab waits for you)."""
        if self._open is not None:
            return self._open["ctx"]
        stack = ExitStack()
        try:
            if self.chooser is not None:
                ctx = stack.enter_context(self.chooser.open(self.backend.config, reporter.emit))
            else:
                ctx = stack.enter_context(self.browser())
        except Exception as e:
            stack.close()
            raise BrowserLaunchError(e) from e
        self._open = {"stack": stack, "ctx": ctx}
        self._apply_logins()
        return ctx

    def _apply_logins(self):
        """Logins the extension brought go into the open browser (or wait for one)."""
        if self.bridge is None:
            return
        try:
            self.bridge.apply(self._open["ctx"] if self._open else None)
        except Exception:
            logger.exception("Could not add the logins your browser sent")

    def _close_browser_if_idle(self):
        if self._open is not None and not self._held:
            opened, self._open = self._open, None
            opened["stack"].close()

    def _close_all(self):
        for job_id in list(self._held):
            self._held.pop(job_id)["files"].close()
        if self._open is not None:
            opened, self._open = self._open, None
            try:
                opened["stack"].close()
            except Exception:
                logger.debug("the browser did not close cleanly", exc_info=True)

    @staticmethod
    def _close_page(page):
        try:
            page.close()
        except Exception:
            pass

    def _keep(self, job_id: str, page, files: ExitStack, label: dict):
        from runner import agent as agent_mod
        try:
            page.evaluate(agent_mod.USER_MODE_JS)
        except Exception:
            logger.debug("could not mark the kept tab", exc_info=True)
        self._held[job_id] = {"page": page, "since": time.monotonic(), "files": files, "label": label}
        logger.info("Application %s is filled and waits in its tab: approve it in Apex, or press Submit there yourself",
                    job_id[:8])

    def _announce_kept(self, job_id: str):
        try:
            self.backend.tab(job_id, "kept")
        except Unauthorized:
            raise
        except BackendError as e:
            logger.warning("Could not tell the server the tab is kept (%s)", e)

    def _watch_tabs(self):
        """Between polls: a tab you closed, one that waited too long, or one you pressed Submit in."""
        from runner import agent as agent_mod
        for job_id, h in list(self._held.items()):
            page, event = h["page"], None
            try:
                if page.is_closed():
                    event = "closed"
                elif time.monotonic() - h["since"] > TAB_MAX_AGE:
                    event = "expired"
                elif page.evaluate(agent_mod.USER_SENT_JS) or agent_mod._looks_sent(page):
                    event = "submitted"
            except Exception:
                event = "closed"                       # the page went away under us
            if event is None:
                continue
            self._held.pop(job_id)
            if event != "closed":
                self._close_page(page)
            h["files"].close()
            logger.info("Application %s: tab %s", job_id[:8], {"submitted": "- you pressed Submit; telling the server",
                                                              "expired": "closed after waiting too long",
                                                              "closed": "closed"}[event])
            try:
                self.backend.tab(job_id, event)
            except Unauthorized:
                raise
            except BackendError as e:
                logger.warning("Could not tell the server about the tab of %s (%s)", job_id[:8], e)
        self._close_browser_if_idle()

    def _submit_in_tab(self, waiting, job, payload, params, reporter, stack):
        """You approved an application whose filled form is still open: press its held Submit in
        that tab. With answers changed in review the agent checks the form over first. None when
        the tab cannot be used (then the form is filled again, as without a kept tab)."""
        from runner import agent as agent_mod
        page = waiting["page"]
        try:
            if page.is_closed():
                return None
        except Exception:
            return None
        dry_run = bool(params.get("dry_run", False))
        reporter.emit("step", {"step": "runner_tab_submit", "message": "Using the tab the form was filled in on your computer"})
        if payload.get("review_edited"):
            ctx = self._open["ctx"] if self._open else None
            if ctx is None or self.agent is None or self.chooser is None or not self.chooser.cdp_url:
                self._close_page(page)
                return None
            result = self._agent_pass("submit", ctx, job, payload, params, reporter, None, "", page=page, refill_open=True)
            self._close_page(page)
            return result
        shot = None
        try:
            if dry_run:
                shot = self._shot(page, job["job_id"], "dry_run")
                reporter.emit("step", {"step": "runner_tab_dry_run", "message": "Practice mode: Submit was NOT pressed"})
                return {"success": True, "dry_run": True, "error": "", "screenshots": [shot] if shot else [], "missing_fields": []}
            page.evaluate(agent_mod.ALLOW_JS)
            button = page.locator("[data-apex-final]")
            if button.count() != 1:
                self._close_page(page)
                return None                                # the page moved on: fill it again
            before = page.url
            button.click(timeout=15000)
            deadline = time.monotonic() + SUBMIT_SETTLE
            while time.monotonic() < deadline:
                if page.url != before or agent_mod._looks_sent(page) or page.locator("[data-apex-final]").count() == 0:
                    break
                self.sleep(1)
            shot = self._shot(page, job["job_id"], "submitted")
            if page.url != before or agent_mod._looks_sent(page):
                reporter.emit("step", {"step": "runner_tab_sent", "message": "Pressed Submit in the kept tab; the site took it"})
                return {"success": True, "error": "", "screenshots": [shot] if shot else [], "missing_fields": []}
            return {"success": False, "screenshots": [shot] if shot else [], "missing_fields": [],
                    "error": "Submit was pressed in the kept tab but the site did not confirm it - check on the site "
                             "whether it was sent (validation error?)"}
        finally:
            self._close_page(page)

    @staticmethod
    def _shot(page, job_id: str, label: str):
        try:
            folder = Path(cfg.SCREENSHOTS_DIR)
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{job_id}_{label}_{int(time.time())}.png"
            page.screenshot(path=str(path), full_page=True)
            return str(path)
        except Exception:
            return None

    def _agent_pass(self, kind, ctx, job, payload, params, reporter, resume_path, site_type, page=None, refill_open=False):
        """The pass done by the browser agent, or None for the built-in form code: the agent is
        off, not installed, has no browser to attach to, or gave up (said on the timeline)."""
        conf = payload.get("agent") if isinstance(payload.get("agent"), dict) else {}
        if self.agent is None or not conf.get("enabled") or self.chooser is None or not self.chooser.cdp_url:
            return None
        if site_type.startswith("naukri"):
            return None                         # a click on Naukri's Apply IS the application: the built-in code handles it
        if kind == "submit" and not params.get("dry_run") and isinstance(params.get("approved"), dict):
            # A real submit of a reviewed application goes through the built-in form code, which
            # checks every value against what you approved before it presses Submit. The agent
            # cannot be held to the packet field by field, so it never sends a reviewed form.
            reporter.emit("step", {"step": "runner_submit_checked",
                                   "message": "Submitting with the built-in filler so only reviewed values are sent"})
            return None
        from runner import agent as agent_mod
        why = agent_mod.available()
        if why is None:
            try:
                llm = self.backend.agent_chat(payload["task_id"])
            except Exception as e:
                llm, why = None, f"its AI model could not be reached ({type(e).__name__})"
            if llm is None and why is None:
                why = "this runner cannot reach the server's AI model"
        if why is None:
            locked = [h["page"] for h in self._held.values()]
            self._run_js(locked, agent_mod.LOCK_JS)           # the agent can never press Submit in a tab kept for you
            try:
                return self.agent.run(kind, ctx, self.chooser.cdp_url, job, payload, reporter.emit, resume_path, llm,
                                      dry_run=bool(params.get("dry_run", False)), page=page, refill_open=refill_open)
            except agent_mod.AgentGaveUp as e:
                why = f"it gave up: {e}"
            except Exception as e:                              # not KeyboardInterrupt: that is Ctrl+C
                logger.exception("The browser agent failed")
                why = f"it failed ({type(e).__name__}: {clip(e, 150)})"
            finally:
                self._run_js(locked, agent_mod.USER_MODE_JS)
        logger.info("Browser agent not used (%s); using the built-in form filler", why)
        reporter.emit("step", {"step": "agent_fallback",
                               "message": f"The browser agent was not used - {clip(why, 220)}. Using the built-in form filler."})
        return None

    @staticmethod
    def _run_js(pages, js):
        for p in pages:
            try:
                p.evaluate(js)
            except Exception:
                pass

    def _download_resume(self, info, task_id: str, stack: ExitStack):
        """The task's resume as a file named as the server named it, in a private
        temporary folder that goes when the task does (like Orchestrator._resume_file)."""
        if not isinstance(info, dict):
            return None
        try:
            data = self._retrying("download the resume", lambda: self.backend.resume(task_id))
        except Rejected as e:
            raise _TaskFailed(f"The resume could not be downloaded from the server ({e})") from None
        if len(data) != info.get("size") or hashlib.sha256(data).hexdigest() != info.get("sha256"):
            raise _TaskFailed("The resume did not download intact (its size or checksum is not the server's)")
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="apex-runner-")))
        name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(str(info.get("filename") or "")).name)[:100].strip(" .") or "resume.pdf"
        path = folder / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return path

    # ── waiting for you ───────────────────────────────────────

    def _wait_for_human(self, ctx, category: str, reporter: Reporter, gone: threading.Event) -> bool:
        """The page shows a CAPTCHA or a login wall: say so (here and on the application's
        timeline), bring the window forward and wait until it is clear. True when it is."""
        need = HUMAN_NEEDS[category]
        logger.warning("PAUSED: please %s in the browser window. The runner continues by itself once the page is clear.", need)
        reporter.emit("step", {"step": "runner_waiting_for_you", "reason": category,
                               "message": f"Waiting for you: {need} in the browser window on your computer"})
        for page in list(ctx.pages):
            try:
                page.bring_to_front()
            except Exception:
                pass
        waited = 0.0
        while waited < self.human_wait and not gone.is_set():
            if not challenge_open(ctx):
                logger.info("The page is clear; continuing")
                reporter.emit("step", {"step": "runner_resumed", "message": "Thanks - your runner is continuing"})
                return True
            self.sleep(self.human_poll)
            waited += self.human_poll
        if not gone.is_set():
            logger.warning("Gave up waiting for you after %d s", int(waited))
            reporter.emit("step", {"step": "runner_gave_up_waiting",
                                   "message": f"Your runner stopped waiting for you to {need}"})
        return False

    # ── delivering ────────────────────────────────────────────

    def _retrying(self, what: str, call):
        """call() until it works, waiting between tries while the server is unavailable
        (for at most send_retry seconds in all). Other errors are the caller's."""
        waited, tries = 0.0, 0
        while True:
            try:
                return call()
            except Unavailable as e:
                if waited >= self.send_retry:
                    raise
                delay = self.retry_delays[min(tries, len(self.retry_delays) - 1)]
                tries += 1
                waited += delay
                logger.warning("Could not %s (%s); trying again in %s s", what, e, delay)
                self.sleep(delay)

    def _upload_screenshots(self, task_id: str, app: dict, result: dict, reporter: Reporter, gone: threading.Event):
        job_id = str(app.get("job_id") or "")
        for i, raw in enumerate(result.get("screenshots") or []):
            if gone.is_set():
                return
            if i >= MAX_SCREENSHOTS_PER_TASK:
                reporter.emit("step", {"step": "runner_screenshot_skipped",
                                       "message": f"Only the first {MAX_SCREENSHOTS_PER_TASK} screenshots were uploaded"})
                return
            path = Path(str(raw))
            try:
                png = path.read_bytes()
                validate_png(png)
                label = path.stem[len(job_id) + 1:] if path.stem.startswith(job_id + "_") else path.stem
                self._retrying("upload a screenshot", lambda: self.backend.screenshot(task_id, png, label or "shot"))
            except TaskGone:
                gone.set()
                return
            except (OSError, WireError, Rejected) as e:
                logger.warning("A screenshot was not uploaded: %s", e)
                reporter.emit("step", {"step": "runner_screenshot_skipped",
                                       "message": f"A screenshot was not uploaded: {clip(e, 150)}"})

    def _deliver(self, task_id: str, result: dict):
        body = result_body(result)
        try:
            self._retrying("send the result", lambda: self.backend.result(task_id, body))
        except TaskGone:
            logger.warning("The server no longer wanted the result of task %s", task_id[:8])
            return
        except Rejected as e:
            logger.error("The server refused the result of task %s: %s", task_id[:8], e)
            return
        logger.info("Task %s done: %s", task_id[:8], "success" if body["success"] else f"failed ({body['error'][:120]})")


# ── the command line ──────────────────────────────────────────────

def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="runner.py", description="Do your Apex applications' browser work on this computer, "
                                                              "in your own browser profile.")
    p.add_argument("--server", required=True, help="the server's address, e.g. https://apex.example.com")
    p.add_argument("--token", required=True, help="a runner token (apxr_...) made by the account's owner")
    p.add_argument("--no-logins-bridge", action="store_true",
                   help="do not listen (on 127.0.0.1) for the Bring-my-logins browser extension")
    p.add_argument("--profile-dir", default=None, metavar="PATH",
                   help="the browser profile to open (default: an Apex profile per browser under "
                        f"{DEFAULT_PROFILE.parent}); log in to your job sites in it once")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        backend = HttpBackend(args.server, args.token)
    except ValueError as e:
        print(f"runner.py: {e}", file=sys.stderr)
        return EXIT_AUTH
    if not backend.secure:
        logger.warning("%s is not https: the token travels unencrypted. Use https unless this is a private network.",
                       backend.base)
    profile = Path(args.profile_dir).expanduser() if args.profile_dir else None
    logger.info("Runner started for %s - %s. Ctrl+C stops it.", backend.base,
                f"browser profile {profile}" if profile else "the browser you picked in Settings")
    from runner.agent import AgentEngine, available             # (it turns browser-use's telemetry off)
    if available():
        logger.info("The browser agent is not available (%s); the built-in form filler is used", available())
    bridge = None
    if not args.no_logins_bridge:
        from runner.bridge import LoginBridge
        try:
            bridge = LoginBridge().start()
            code = bridge.new_code()
            logger.info("Bring my logins: in the Apex browser extension, enter the code %s %s (valid 15 minutes; "
                        "only needed once per browser%s)", code[:3], code[3:], " - already paired" if bridge.paired() else "")
        except OSError as e:
            logger.warning("The Bring-my-logins helper could not start (%s) - is another runner open?", e)
            bridge = None
    try:
        return Runner(backend, None, chooser=BrowserChooser(profile=profile), agent=AgentEngine(), bridge=bridge).run()
    finally:
        if bridge is not None:
            bridge.stop()


if __name__ == "__main__":
    sys.exit(main())
