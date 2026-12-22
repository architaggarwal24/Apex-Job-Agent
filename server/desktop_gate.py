# server/desktop_gate.py
"""
Apex is a desktop app: its engine answers only the Apex window.

The desktop app (desktop/src-tauri) starts the engine on a free 127.0.0.1 port
with a random token made for that launch (APEX_DESKTOP_TOKEN), then opens

    http://127.0.0.1:<port>/desktop/enter?t=<token>

in its own window. That one request sets an HttpOnly, SameSite=Strict cookie
holding the token and goes on to the app. Every other request - pages, the
API, the live-updates socket - must carry that cookie, so:

  * typing the address into a normal browser gets a page saying Apex runs in
    its own window, not the app;
  * another web page you visit can't use the engine (it can't read the
    cookie, and SameSite=Strict keeps the browser from sending it);
  * another program on the computer would have to know a token that lives
    only in the app and the engine's memory, and changes every launch.

Sign-in (core/auth.py) still applies on top: the gate decides it is the Apex
window, the session decides who you are.

For working on the code there is a developer switch, APEX_DEV_BROWSER=1, that
turns the gate off (python main.py --dev-ui sets it). Without the token and
without the switch, python main.py refuses to start the server and says to
open the app instead.
"""

import hmac

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

COOKIE = "apex_desktop"
ENTER = "/desktop/enter"

NOT_HERE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Apex</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;display:grid;place-items:center;
min-height:100vh;margin:0;padding:24px;box-sizing:border-box}main{max-width:28rem}h1{font-size:1.25rem;margin:0 0 .5rem}
p{margin:0;opacity:.75}</style></head><body><main><h1>Apex runs in its own window</h1>
<p>Open the Apex app from the Start menu or the tray icon. This address only answers the Apex window.</p>
</main></body></html>"""


def matches(token: str, value: str | None) -> bool:
    return bool(token) and bool(value) and hmac.compare_digest(token.encode(), str(value).encode())


def install(app: FastAPI, token: str) -> None:
    """Put the gate in front of everything (call it after the other middleware,
    so it runs first)."""

    @app.middleware("http")
    async def desktop_gate(request: Request, call_next):
        path = request.url.path
        if path == ENTER:
            if not matches(token, request.query_params.get("t")):
                return HTMLResponse(NOT_HERE, status_code=403)
            r = RedirectResponse("/", status_code=303)
            r.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False, path="/")
            r.headers["Cache-Control"] = "no-store"
            r.headers["Referrer-Policy"] = "no-referrer"
            return r
        if matches(token, request.cookies.get(COOKIE)):
            return await call_next(request)
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Apex answers only its desktop window"}, status_code=403)
        return HTMLResponse(NOT_HERE, status_code=403)


def websocket_allowed(token: str, cookies) -> bool:
    """The live-updates socket bypasses HTTP middleware, so it asks here."""
    return not token or matches(token, (cookies or {}).get(COOKIE))
