# server/routes/runner_tokens.py
"""
server/routes/runner_tokens.py — the owner creates and revokes runner tokens.

    GET    /api/settings/runner-tokens        the tokens: label, created, last seen, active
                                              (never the token, never its hash)
    POST   /api/settings/runner-tokens        {"label"} -> the token, ONCE
    DELETE /api/settings/runner-tokens/{id}   revoke it (it stops working at once)
    POST   /api/settings/runner-tokens/setup-file  {"label", "server"} -> apex-runner.json, a
                                              sign-in file for ApexRunner.exe (runner/app.py)
                                              holding a NEW token - again the only time it is seen

Behind the normal session gate and owner-only. A token belongs to the user who
created it, runs applications only as them, and is stored only as a SHA-256
(db/runner_db.py): the response to POST is the one and only time it can be seen.
"""

import json
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response

from core.auth import require_owner
from db.runner_db import RunnerTokenStore

router = APIRouter()


@router.get("/api/settings/runner-tokens")
async def list_tokens(uid: int = Depends(require_owner)):
    return JSONResponse({"tokens": RunnerTokenStore(uid).list()})


@router.post("/api/settings/runner-tokens")
async def create_token(data: dict, uid: int = Depends(require_owner)):
    try:
        created = RunnerTokenStore(uid).create(data.get("label"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return JSONResponse({**created, "note": "Copy this token now: it is shown only once."},
                        headers={"Cache-Control": "no-store"})


@router.delete("/api/settings/runner-tokens/{token_id}")
async def revoke_token(token_id: int, uid: int = Depends(require_owner)):
    if not RunnerTokenStore(uid).revoke(token_id):
        raise HTTPException(404, "Token not found")
    return JSONResponse({"status": "revoked"})


@router.post("/api/settings/runner-tokens/setup-file")
async def setup_file(data: dict, uid: int = Depends(require_owner)):
    """A sign-in file for one computer: this server's address (as the browser that asked
    reaches it) and a new token. Downloaded once; the runner keeps its own copy."""
    server = str(data.get("server") or "").strip().rstrip("/")
    parts = urlsplit(server)
    if parts.scheme not in ("http", "https") or not parts.netloc or len(server) > 300 or parts.query or parts.fragment:
        raise HTTPException(400, "server must be this site's address, like https://apex.example.com")
    try:
        created = RunnerTokenStore(uid).create(data.get("label"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    body = json.dumps({"server": server, "token": created["token"], "label": created["label"]}, indent=2)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="apex-runner.json"', "Cache-Control": "no-store"})
