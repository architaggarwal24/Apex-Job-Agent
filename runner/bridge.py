# runner/bridge.py
"""
runner/bridge.py — "Bring my logins": the runner's side of the browser extension
(runner/extension/). You are logged in to LinkedIn, Naukri, Workday... in your everyday
browser; the agent works in an Apex profile of its own (Chrome 136+ will not let any
program drive your everyday profile). The extension copies the JOB SITES' login cookies -
and nothing else - from your browser to the runner on this same computer, which puts
them into the Apex profile. They never leave this computer.

    LoginBridge(port).start()         a tiny HTTP server on 127.0.0.1 only
      GET  /apex/ping                 {"ok", "paired"} - is a runner here?
      POST /apex/pair   {code}        the 6-digit code the runner printed -> {"key"} (once per code)
      POST /apex/logins {cookies, from}   (header X-Apex-Key) -> {"accepted", "sites", "dropped"}
    bridge.apply(ctx)                 on the runner's thread: hand what arrived to the open browser;
                                      with no browser open it waits in a file (0600) until one opens

WHO MAY TALK TO IT. Only this computer (127.0.0.1), only a browser extension (a POST must
carry an Origin of chrome-extension:// or moz-extension:// - a web page cannot pretend to
be one, and gets no CORS answer; the harmless ping is refused to anything a browser marks
as coming from a web site), and only after pairing: the code the runner shows is traded once for a
key the extension keeps; the runner keeps only the key's hash (~/.apex_runner/bridge.json).

WHAT IS TAKEN. Cookies for the job boards and application systems in LOGIN_DOMAINS -
anything else in a request is dropped and counted, never stored. Sizes and counts are
capped. The values are never logged.
"""

import hashlib
import json
import logging
import os
import queue
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

logger = logging.getLogger("runner.bridge")

PORT = 47821
LOGIN_DOMAINS = ("linkedin.com", "naukri.com", "indeed.com", "indeed.co.in", "instahyre.com", "wellfound.com", "cutshort.io",
                 "greenhouse.io", "lever.co", "myworkdayjobs.com", "myworkday.com", "workday.com", "ashbyhq.com",
                 "smartrecruiters.com", "icims.com", "jobvite.com", "workable.com", "successfactors.com", "taleo.net",
                 "oraclecloud.com", "darwinbox.in", "keka.com", "zohorecruit.com", "zohorecruit.in")
MAX_COOKIES = 3000
MAX_BODY = 4 * 1024 * 1024
MAX_VALUE = 8192
CODE_TTL = 15 * 60
SAME_SITE = {"no_restriction": "None", "none": "None", "lax": "Lax", "strict": "Strict"}
_NAME = re.compile(r"^[\x21-\x7e]{1,256}$")


def login_domain(domain: str) -> str | None:
    """The LOGIN_DOMAINS entry a cookie's domain belongs to, or None."""
    d = str(domain or "").lower().lstrip(".")
    for site in LOGIN_DOMAINS:
        if d == site or d.endswith("." + site):
            return site
    return None


def clean_cookie(c) -> dict | None:
    """A cookie from the extension (chrome.cookies shape) as Playwright's add_cookies
    wants it, or None when it is not for a job site or not a sane cookie."""
    if not isinstance(c, dict):
        return None
    name, value, domain = c.get("name"), c.get("value"), c.get("domain")
    if not (isinstance(name, str) and _NAME.match(name) and isinstance(value, str) and len(value) <= MAX_VALUE
            and isinstance(domain, str) and login_domain(domain)):
        return None
    path = c.get("path") if isinstance(c.get("path"), str) and c["path"].startswith("/") else "/"
    out = {"name": name, "value": value, "domain": domain.lower(), "path": path[:1024],
           "httpOnly": bool(c.get("httpOnly")), "secure": bool(c.get("secure"))}
    exp = c.get("expirationDate", c.get("expires"))
    if isinstance(exp, (int, float)) and exp > time.time():
        out["expires"] = float(exp)
    ss = SAME_SITE.get(str(c.get("sameSite") or "").lower())
    if ss:
        out["sameSite"] = ss
        if ss == "None":
            out["secure"] = True                      # browsers refuse SameSite=None without Secure
    if c.get("hostOnly") is False and not out["domain"].startswith("."):
        out["domain"] = "." + out["domain"]
    return out


class LoginBridge:
    def __init__(self, home: Path | None = None, *, port: int = PORT, clock=time.time):
        self.home = home or (Path.home() / ".apex_runner")
        self.port, self.clock = port, clock
        self._queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._code, self._code_at = None, 0.0
        self.httpd = None
        self.received = 0                          # cookies accepted since start (for the console)

    # ── pairing ───────────────────────────────────────────────

    @property
    def _state_file(self) -> Path:
        return self.home / "bridge.json"

    @property
    def pending_file(self) -> Path:
        return self.home / "pending_logins.json"

    def _read_state(self) -> dict:
        try:
            v = json.loads(self._state_file.read_text(encoding="utf-8"))
            return v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_private(self, path: Path, text: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)

    def paired(self) -> bool:
        return bool(self._read_state().get("key_sha256"))

    def new_code(self) -> str:
        """A fresh 6-digit pairing code, valid CODE_TTL seconds and for one pairing."""
        with self._lock:
            self._code, self._code_at = f"{secrets.randbelow(10**6):06d}", self.clock()
            return self._code

    def pair(self, code) -> str | None:
        """The key for a right, fresh code (and the code is then used up); else None."""
        with self._lock:
            ok = (self._code is not None and isinstance(code, str) and self.clock() - self._code_at <= CODE_TTL
                  and secrets.compare_digest(code.strip(), self._code))
            if not ok:
                return None
            self._code = None
            key = secrets.token_urlsafe(32)
            self._write_private(self._state_file, json.dumps({"key_sha256": hashlib.sha256(key.encode()).hexdigest(),
                                                              "paired_at": self.clock()}))
            return key

    def check_key(self, key) -> bool:
        want = self._read_state().get("key_sha256")
        return bool(want and isinstance(key, str) and key
                    and secrets.compare_digest(hashlib.sha256(key.encode()).hexdigest(), want))

    # ── cookies ───────────────────────────────────────────────

    def accept(self, body) -> dict:
        """Take what the extension sent. ValueError for a malformed request."""
        if not isinstance(body, dict) or not isinstance(body.get("cookies"), list):
            raise ValueError("send {cookies: [...]}")
        raw = body["cookies"][:MAX_COOKIES]
        good = [c for c in (clean_cookie(x) for x in raw) if c]
        sites = sorted({login_domain(c["domain"]) for c in good})
        if good:
            self._queue.put(good)
            self.received += len(good)
        source = re.sub(r"[^A-Za-z0-9 ._-]", "", str(body.get("from") or "your browser"))[:40]
        logger.info("Logins for %s arrived from %s (%d cookies%s); they go into the Apex profile",
                    ", ".join(sites) or "no job site", source, len(good),
                    f", {len(raw) - len(good)} not for a job site and dropped" if len(raw) > len(good) else "")
        return {"accepted": len(good), "dropped": len(body["cookies"]) - len(good), "sites": sites}

    def _take(self) -> list:
        out = []
        while True:
            try:
                out.extend(self._queue.get_nowait())
            except queue.Empty:
                return out

    def apply(self, ctx) -> int:
        """On the runner's thread: add what arrived (and anything waiting in the file) to the
        open browser `ctx`; with ctx None keep it in the file until a browser opens. The count added."""
        new = self._take()
        waiting = self._read_pending()
        cookies = waiting + new
        if not cookies:
            return 0
        if ctx is None:
            if new:
                self._write_private(self.pending_file, json.dumps(cookies[-MAX_COOKIES:]))
            return 0
        added = 0
        for i in range(0, len(cookies), 200):
            batch = cookies[i:i + 200]
            try:
                ctx.add_cookies(batch)
                added += len(batch)
            except Exception:
                for c in batch:                        # one bad cookie must not lose the rest
                    try:
                        ctx.add_cookies([c])
                        added += 1
                    except Exception:
                        pass
        try:
            self.pending_file.unlink()
        except OSError:
            pass
        if added:
            logger.info("%d job-site login cookies are now in the Apex browser profile", added)
        return added

    def _read_pending(self) -> list:
        try:
            v = json.loads(self.pending_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [c for c in (clean_cookie(x) for x in v) if c] if isinstance(v, list) else []

    # ── the server ────────────────────────────────────────────

    def start(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _origin_ok(self) -> bool:
                o = self.headers.get("Origin") or ""
                return o.startswith(("chrome-extension://", "moz-extension://", "safari-web-extension://"))

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                if self._origin_ok():
                    self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
                    self.send_header("Vary", "Origin")
                self.end_headers()
                self.wfile.write(data)

            def do_OPTIONS(self):
                if not self._origin_ok():
                    return self._send(403, {"error": "only the Apex browser extension may call this"})
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Apex-Key")
                self.send_header("Access-Control-Max-Age", "600")
                self.end_headers()

            def _from_a_web_page(self) -> bool:
                """A web page's request: an Origin that is not an extension's, or (a no-cors GET has
                none) the browser saying it comes from another site."""
                o = self.headers.get("Origin")
                if o is not None:
                    return not self._origin_ok()
                return (self.headers.get("Sec-Fetch-Site") or "none").lower() != "none"

            def do_GET(self):
                if self.path != "/apex/ping":
                    return self._send(404, {"error": "not found"})
                if self._from_a_web_page():           # an extension's GET carries no Origin (Sec-Fetch-Site: none)
                    return self._send(403, {"error": "only the Apex browser extension may call this"})
                self._send(200, {"ok": True, "app": "apex-runner", "paired": bridge.paired()})

            def do_POST(self):
                if not self._origin_ok():
                    return self._send(403, {"error": "only the Apex browser extension may call this"})
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    return self._send(413, {"error": "too large"})
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "not JSON"})
                if self.path == "/apex/pair":
                    key = bridge.pair(body.get("code") if isinstance(body, dict) else None)
                    return self._send(200, {"key": key}) if key else self._send(403, {"error": "wrong or old code - use the one your runner shows now"})
                if self.path == "/apex/logins":
                    if not bridge.check_key(self.headers.get("X-Apex-Key")):
                        return self._send(401, {"error": "not paired - enter the code your runner shows"})
                    try:
                        return self._send(200, bridge.accept(body))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                self._send(404, {"error": "not found"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="runner-bridge").start()
        return self

    def stop(self):
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
