"""
server/routes/cloud.py - optional sync with your Apex account (core/cloud.py says
exactly what is and is not sent). Owner-only: it signs this computer in to an account
and sends the owner's job-search summary.

    GET  /api/cloud/status       configured? signed in? last sync
    POST /api/cloud/connect      {email, password} -> signed in (only a refresh token is kept)
    POST /api/cloud/disconnect   forget the account on this computer
    POST /api/cloud/sync         send the summary now
"""

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from core.auth import require_owner
from core.cloud import CloudError, CloudSync

router = APIRouter()


def _sync() -> CloudSync:
    from db.settings_db import SettingsDB
    return CloudSync(SettingsDB.get())


async def _run(fn, *args):
    try:
        return JSONResponse(await asyncio.to_thread(fn, *args))
    except CloudError as e:
        raise HTTPException(400, str(e))


@router.get("/api/cloud/status")
async def status(_owner: int = Depends(require_owner)):
    return JSONResponse(_sync().status())


@router.post("/api/cloud/connect")
async def connect(data: dict, _owner: int = Depends(require_owner)):
    return await _run(_sync().connect, str(data.get("email") or ""), str(data.get("password") or ""))


@router.post("/api/cloud/disconnect")
async def disconnect(_owner: int = Depends(require_owner)):
    return await _run(_sync().disconnect)


@router.post("/api/cloud/sync")
async def sync_now(_owner: int = Depends(require_owner)):
    return await _run(_sync().sync)
