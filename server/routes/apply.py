"""
server/routes/apply.py — Application session API.

The per-job lock, practice mode and the daily limit / minimum gap between
real submissions live in applier/job_lock.py (shared with the queue worker and
the Telegram buttons); the _acquire / _release / _settings_dry_run names here
are kept for the other route modules.
"""

import asyncio
import logging
import re
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from core.auth import get_current_user_id, require_owner
from db import lifecycle
from db.jobs_db import JobsDB

logger = logging.getLogger(__name__)
router = APIRouter()

from applier.job_lock import acquire as _acquire, dry_run as _settings_dry_run, release as _release  # noqa: E402


def _get_job(job_id: str, uid: int) -> dict:
    """The caller's own job, else 404 (same answer for someone else's)."""
    job = JobsDB(user_id=uid).get_by_id(job_id)
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")
    return job


@router.post("/api/apply/start/{job_id}")
async def start(job_id: str, background_tasks: BackgroundTasks,
                uid: int = Depends(require_owner)):
    from applier.session import ApplicationSession, State, Orchestrator

    job     = _get_job(job_id, uid)
    session = ApplicationSession.load(job_id)

    # Already submitted (or past it): nothing left to prepare.
    if job["stage"] in lifecycle.SUBMITTED_OR_LATER:
        return JSONResponse({"status": "already_done"})

    if not _acquire(job_id):
        raise HTTPException(409, "An operation is already running for this job")

    # Reset failed/skipped sessions
    if session and (session.state in (State.FAILED.value, State.SKIPPED.value)
                    or job["stage"] in ("failed", "skipped")):
        session.state       = State.IDLE.value
        session.error       = ""
        session.screenshots = []
        session.missing_prompts = []
        session.log         = []
        session.save()

    loop = asyncio.get_event_loop()
    from server.websocket import push_event

    def run():
        def emit(event, data):
            push_event(loop, job_id, event, data)
        try:
            Orchestrator(job).run_iter1(emit)
        except Exception as e:
            emit("error", str(e))
        finally:
            _release(job_id)

    background_tasks.add_task(_thread, run)
    return JSONResponse({"status": "started", "job_id": job_id})


@router.get("/api/apply/status/{job_id}")
async def status(job_id: str, uid: int = Depends(get_current_user_id)):
    from applier.session import ApplicationSession
    _get_job(job_id, uid)                       # 404 unless the job is the caller's own
    s = ApplicationSession.load(job_id)
    if not s:
        raise HTTPException(404, "No session")
    return JSONResponse(s.to_dict())


@router.post("/api/apply/answer/{job_id}")
async def answer(job_id: str, data: dict, background_tasks: BackgroundTasks,
                 uid: int = Depends(require_owner)):
    """Submit missing field answers → trigger iteration 2."""
    from applier.session import ApplicationSession, Orchestrator

    job = _get_job(job_id, uid)
    s   = ApplicationSession.load(job_id)
    if not s or job["stage"] != "needs_you" or job["blocked_reason"] != "question":
        raise HTTPException(400, "Session not awaiting input")

    if not _acquire(job_id):
        raise HTTPException(409, "An operation is already running for this job")

    answers = data.get("answers", {})
    try:                                    # refuse a bad flag before anything is saved or run
        from applier.answers import remember_modes
        remember_modes(data.get("remember"), answers)
    except ValueError as e:
        _release(job_id)
        raise HTTPException(400, str(e))
    remember = data.get("remember")
    loop    = asyncio.get_event_loop()
    from server.websocket import push_event

    def run():
        def emit(event, d): push_event(loop, job_id, event, d)
        try:
            Orchestrator(job).run_iter2(answers, emit, remember=remember)
        except Exception as e:
            emit("error", str(e))
        finally:
            _release(job_id)

    background_tasks.add_task(_thread, run)
    return JSONResponse({"status": "iter2_started"})


@router.post("/api/apply/submit/{job_id}")
async def submit(job_id: str, data: dict, background_tasks: BackgroundTasks,
                 uid: int = Depends(require_owner)):
    """User approved screenshot → submit application.

    Enforces daily_apply_limit and min_delay_between_applies (from
    Settings → Agent Behaviour) before allowing a REAL submission.
    Dry-run submissions (which don't actually apply anywhere) bypass
    these checks since they don't count against either limit.
    """
    from applier.session import ApplicationSession, Orchestrator

    job = _get_job(job_id, uid)
    s   = ApplicationSession.load(job_id)
    if not s or job["stage"] != "ready_for_review":
        raise HTTPException(400, "Session not in review state")

    if not _acquire(job_id):
        raise HTTPException(409, "An operation is already running for this job")

    try:
        if not _settings_dry_run():
            _enforce_rate_limits(uid)
    except HTTPException:
        _release(job_id)
        raise

    corrections = data.get("corrections", [])
    loop = asyncio.get_event_loop()
    from server.websocket import push_event

    def run():
        def emit(event, d): push_event(loop, job_id, event, d)
        try:
            Orchestrator(job).submit(corrections or None, emit)
        except Exception as e:
            emit("error", str(e))
        finally:
            _release(job_id)

    background_tasks.add_task(_thread, run)
    return JSONResponse({"status": "submitting"})


def _enforce_rate_limits(uid: int):
    """HTTP 429 when a real submission is not allowed now (applier/job_lock.py)."""
    from applier.job_lock import RateLimited, check_rate_limits
    try:
        check_rate_limits(uid)
    except RateLimited as e:
        raise HTTPException(429, str(e)) from None


@router.post("/api/apply/skip/{job_id}")
async def skip(job_id: str, uid: int = Depends(get_current_user_id)):
    from applier.session import ApplicationSession, State
    _get_job(job_id, uid)
    try:
        JobsDB(user_id=uid).update_status(job_id, "skipped", actor="user")
    except lifecycle.IllegalTransition as e:
        raise HTTPException(409, str(e))
    s = ApplicationSession.load(job_id)
    if s:
        s.state = State.SKIPPED.value
        s.save()
    return JSONResponse({"status": "skipped"})


@router.get("/api/apply/limits")
async def get_limits(uid: int = Depends(require_owner)):
    """Expose current rate-limit status to the UI (e.g. to disable
    the Submit button or show a countdown)."""
    from applier.queue_worker import daily_limit as effective_daily_limit
    from db.settings_db import SettingsDB
    settings = SettingsDB.get()
    jobs_db  = JobsDB(user_id=uid)

    daily_limit = effective_daily_limit(settings)      # quality_first caps it at 10
    try:
        min_delay = int(settings.read("min_delay_between_applies", "45"))
    except ValueError:
        min_delay = 45

    applied_today = jobs_db.count_applied_today()
    last_applied  = jobs_db.get_last_applied_at()

    wait_seconds = 0
    if min_delay > 0 and last_applied:
        try:
            elapsed = (datetime.now() - datetime.fromisoformat(last_applied)).total_seconds()
            wait_seconds = max(0, int(min_delay - elapsed))
        except ValueError:
            pass

    return JSONResponse({
        "daily_limit":       daily_limit,
        "applied_today":     applied_today,
        "daily_limit_reached": daily_limit > 0 and applied_today >= daily_limit,
        "min_delay":         min_delay,
        "wait_seconds":      wait_seconds,
        "dry_run":           _settings_dry_run(),
    })


async def _thread(fn):
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, fn)


# ── Screenshots (filled-in forms: personal data) ───────────────────

_SHOT_NAME = re.compile(r"^([A-Za-z0-9]{1,40})_[A-Za-z0-9_]{1,120}\.png$")


@router.get("/screenshots/{name}", include_in_schema=False)
async def screenshot(name: str, uid: int = Depends(get_current_user_id)):
    """One screenshot, only if the job its name starts with is the caller's own.
    Both naming schemes (applier/screenshotter.py, the runner's) begin with the job id."""
    m = _SHOT_NAME.match(name)
    if not m:
        raise HTTPException(404, "Not found")
    _get_job(m.group(1), uid)
    from core.config import cfg
    path = (cfg.SCREENSHOTS_DIR / name).resolve()
    if path.parent != cfg.SCREENSHOTS_DIR.resolve() or not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
