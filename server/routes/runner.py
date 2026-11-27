# server/routes/runner.py
"""
server/routes/runner.py — what a RUNNER on your own computer talks to.

    POST /api/runner/claim              long poll (up to 25 s) for ONE task: the
                                        application, a profile subset, answers, the kit
                                        and where to download the resume - or {"task": null};
                                        either way also {"browser": {choice, path}}, which
                                        browser to open (Settings → Where it runs)
    POST /api/runner/llm/chat/completions
                                        the browser agent's AI calls, OpenAI chat-completions
                                        shaped (browser-use's ChatOpenAI with base_url
                                        /api/runner/llm and the token as its API key). Header
                                        X-Apex-Task names the task this runner holds; the
                                        call is forwarded with the saved key (core/agent_llm.py),
                                        within the task's budget. Errors are OpenAI-shaped.
    POST /api/runner/tab                {job_id, event}: the tab a filled form waits in on
                                        your computer was kept / you pressed Submit in it
                                        (-> submitted) / closed / expired
    POST /api/runner/hello              which browsers the runner found on its computer
                                        (applier/browser_choice.clean_report); answered
                                        with {"browser": {choice, path}}
    POST /api/runner/{task}/events      progress: timeline steps, the site type
    POST /api/runner/{task}/screenshot  a PNG (multipart field "file", at most 3 MB,
                                        signature checked; the file name is never used)
    POST /api/runner/{task}/result      the pass is over: success / error, what could not
                                        be answered, the review snapshot
    GET  /api/runner/{task}/resume      the resume to upload (decrypted for this download)

EVERY route here is authenticated by a bearer token (require_runner) and by
nothing else - no cookie, no session - and these are the only routes that
accept one. They are let past the session gate by server/static_shell.py's
RUNNER_PATH, an exact match of precisely these paths; tests/test_runner.py
audits that every route in this file depends on require_runner and that no other
route module mentions it. The token's user is the only user it can act as
(applier/runner_hub.py scopes everything by it). Creating and revoking tokens is
the owner's job, in server/routes/runner_tokens.py behind the normal session.
"""

import asyncio
import json
import re

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from applier.runner_hub import MAX_PNG_BYTES, MAX_WAIT_SECONDS, RunnerError, RunnerHub
from core.runner_auth import RunnerAuth, authenticate_header

router = APIRouter()

_OVERHEAD = 64 * 1024            # multipart framing allowed on top of the PNG itself


def require_runner(authorization: str | None = Header(None)) -> RunnerAuth:
    """The runner behind the bearer token; 401 for anything else."""
    auth = authenticate_header(authorization)
    if auth is None:
        raise HTTPException(401, "Invalid or revoked runner token", headers={"WWW-Authenticate": "Bearer"})
    return auth


def _fail(e: RunnerError):
    raise HTTPException(e.status, str(e))


@router.post("/api/runner/claim")
async def claim(data: dict | None = None, runner: RunnerAuth = Depends(require_runner)):
    wait = (data or {}).get("wait", MAX_WAIT_SECONDS)
    kinds = (data or {}).get("kinds")
    try:
        task = await asyncio.to_thread(RunnerHub(runner.user_id).claim, runner.token_id, wait, kinds)
    except RunnerError as e:
        _fail(e)
    browser = await asyncio.to_thread(RunnerHub(runner.user_id).browser_config)
    return JSONResponse({"task": task, "browser": browser})


_MAX_LLM_BODY = 16 * 1024 * 1024


@router.post("/api/runner/llm/chat/completions")
async def llm(request: Request, x_apex_task: str | None = Header(None), runner: RunnerAuth = Depends(require_runner)):
    def oops(status: int, message: str):
        return JSONResponse({"error": {"message": message, "type": "apex_runner"}}, status_code=status)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > _MAX_LLM_BODY:
        return oops(413, "The request is larger than 16 MB")
    if not x_apex_task:
        return oops(400, "X-Apex-Task must name the task this runner is working on")
    raw = await request.body()
    if len(raw) > _MAX_LLM_BODY:
        return oops(413, "The request is larger than 16 MB")
    try:
        body = json.loads(raw)
    except ValueError:
        return oops(400, "The request is not JSON")
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).llm, runner.token_id, x_apex_task, body)
    except RunnerError as e:
        return oops(e.status, str(e))
    return JSONResponse(out)


@router.post("/api/runner/tab")
async def tab(data: dict, runner: RunnerAuth = Depends(require_runner)):
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).tab, runner.token_id, data.get("job_id"), data.get("event"),
                                      runner.label)
    except RunnerError as e:
        _fail(e)
    return JSONResponse(out)


@router.post("/api/runner/hello")
async def hello(data: dict, runner: RunnerAuth = Depends(require_runner)):
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).hello, runner.token_id, data.get("report"))
    except RunnerError as e:
        _fail(e)
    return JSONResponse(out)


@router.post("/api/runner/{task_id}/events")
async def events(task_id: str, data: dict, runner: RunnerAuth = Depends(require_runner)):
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).events, runner.token_id, task_id, data.get("events"))
    except RunnerError as e:
        _fail(e)
    return JSONResponse(out)


@router.post("/api/runner/{task_id}/screenshot")
async def screenshot(task_id: str, request: Request, file: UploadFile = File(...), label: str = Form(""),
                     runner: RunnerAuth = Depends(require_runner)):
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_PNG_BYTES + _OVERHEAD:
        raise HTTPException(413, "The screenshot is larger than 3 MB")
    data = await file.read(MAX_PNG_BYTES + 1)             # one byte over is enough to know; file.filename is never read
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).screenshot, runner.token_id, task_id, data, label)
    except RunnerError as e:
        _fail(e)
    return JSONResponse(out)


@router.post("/api/runner/{task_id}/result")
async def result(task_id: str, data: dict, runner: RunnerAuth = Depends(require_runner)):
    try:
        out = await asyncio.to_thread(RunnerHub(runner.user_id).result, runner.token_id, task_id, data)
    except RunnerError as e:
        _fail(e)
    return JSONResponse(out)


@router.get("/api/runner/{task_id}/resume")
async def resume(task_id: str, runner: RunnerAuth = Depends(require_runner)):
    try:
        filename, data = await asyncio.to_thread(RunnerHub(runner.user_id).resume, runner.token_id, task_id)
    except RunnerError as e:
        _fail(e)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


# ── upload guard (installed by server/app.py as the outermost middleware) ──

class RunnerUploadGuard:
    """Pure ASGI guard for the runner's screenshot upload. FastAPI reads a multipart
    body (spooling it to disk) BEFORE route dependencies run, so the bearer-token check
    and the 3 MB cap in server/routes/runner.py came too late. Here, before a single
    body byte is read: the token must be live and Content-Length must be declared and
    small; the body is then also counted as it arrives."""

    _PATH = re.compile(r"^/api/runner/[^/]+/screenshot$")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST" or not self._PATH.match(scope.get("path", "")):
            return await self.app(scope, receive, send)
        limit = MAX_PNG_BYTES + _OVERHEAD
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        declared = headers.get("content-length", "")
        if not declared.isdigit():
            return await _plain(send, 411, "Content-Length is required")
        if int(declared) > limit:
            return await _plain(send, 413, "The screenshot is larger than 3 MB")
        if await asyncio.to_thread(authenticate_header, headers.get("authorization")) is None:
            return await _plain(send, 401, "Invalid or revoked runner token")
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise ValueError("upload larger than declared")
            return message

        return await self.app(scope, counted, send)


async def _plain(send, status: int, detail: str):
    body = json.dumps({"detail": detail}).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})
