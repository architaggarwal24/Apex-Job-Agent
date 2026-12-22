# server/routes/browser.py
"""
server/routes/browser.py — the app's browser worker, for Settings > Applying > Where it runs
(applier/local_runner.py).

    GET  /api/settings/browser          is it working, which browsers this computer has
                                        (what the browser picker shows), the logins helper
    POST /api/settings/browser/logins-code   a fresh 6-digit code to pair the "Bring my logins"
                                        extension (valid 15 minutes, used once)

Owner only: the browser profile and the logins live on this computer for the owner.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from core.auth import require_owner

router = APIRouter()


@router.get("/api/settings/browser")
async def browser_status(uid: int = Depends(require_owner)):
    from applier import local_runner
    return JSONResponse(local_runner.status(uid))


@router.post("/api/settings/browser/logins-code")
async def logins_code(uid: int = Depends(require_owner)):
    from applier import local_runner
    code = local_runner.new_code()
    if code is None:
        raise HTTPException(503, "The logins helper isn't running in this copy of Apex")
    return JSONResponse({"code": code, "valid_minutes": 15}, headers={"Cache-Control": "no-store"})
