# server/routes/backups.py
"""
server/routes/backups.py — Settings › You & alerts › Backups (core/backup.py).

    GET  /api/backups           the backups, whether daily backups are on, the folder, where the key is
    POST /api/backups           back up now
    GET  /api/backups/{name}    download one (only a name that is a backup's)

Owner-only: a backup holds every account's data on this computer.
"""

import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from core import backup
from core.auth import require_owner
from core.llm import run_blocking

router = APIRouter()


def _key_info() -> dict:
    from core import crypto
    if os.getenv("APP_ENCRYPTION_KEY", "").strip():
        return {"where": "env", "path": ""}
    return {"where": "file", "path": str(crypto._KEY_PATH)}


@router.get("/api/backups")
async def list_backups(uid: int = Depends(require_owner)):
    from db.settings_db import SettingsDB
    return JSONResponse({"backups": backup.list_backups(), "keep": backup.KEEP, "folder": str(backup.folder()),
                         "auto": SettingsDB.get().read(backup.SETTING, "true") == "true", "key": _key_info()})


@router.post("/api/backups")
async def back_up_now(uid: int = Depends(require_owner)):
    try:
        return JSONResponse(await run_blocking(backup.make, "manual", timeout=300.0))
    except backup.BackupError as e:
        raise HTTPException(500, str(e))


@router.get("/api/backups/{name}")
async def download(name: str, uid: int = Depends(require_owner)):
    p = backup.path_of(name)
    if p is None:
        raise HTTPException(404, "No such backup")
    return FileResponse(p, media_type="application/zip", filename=p.name, headers={"Cache-Control": "no-store"})
