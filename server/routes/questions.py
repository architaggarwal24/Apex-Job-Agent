"""
server/routes/questions.py — "Questions for you" (applier/questions.py).

  GET  /api/questions             every open question across your jobs, grouped
  POST /api/questions/answer      {id, answer}: save it, resume what it unblocks
  POST /api/questions/prefetch    read the queued jobs' forms ahead (Greenhouse),
                                  in the background; GET /api/questions shows the
                                  result when it is done

Owner only for the writes, like the rest of the apply flow.
"""

import asyncio
import logging
import threading

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import JSONResponse

from core.auth import get_current_user_id, require_owner
from db.jobs_db import JobsDB

logger = logging.getLogger(__name__)
router = APIRouter()

_prefetching = threading.Lock()


def _context(uid: int):
    from applier.session import ApplicationSession
    from db.answer_bank_db import AnswerBank
    from db.profile_db import ProfileDB
    flat = (ProfileDB().summary() or {}).get("_flat", {})
    return JobsDB(user_id=uid), AnswerBank(uid), flat, ApplicationSession.load


@router.get("/api/questions")
async def list_questions(uid: int = Depends(get_current_user_id)):
    from applier import questions
    jobs, bank, flat, load = _context(uid)
    items = questions.collect(jobs, bank, flat, load)
    return JSONResponse({"items": items, "prefetching": _prefetching.locked(),
                         "unread": len(questions.to_fetch(jobs))})


@router.post("/api/questions/answer")
async def answer_question(data: dict, background_tasks: BackgroundTasks, uid: int = Depends(require_owner)):
    from applier import questions
    from server.routes import apply as apply_routes
    jobs, bank, flat, load = _context(uid)
    wanted = str((data or {}).get("id") or "")
    item = next((i for i in questions.collect(jobs, bank, flat, load) if i["id"] == wanted), None)
    if item is None:
        raise HTTPException(404, "That question is no longer open (answered already, or its job moved on)")
    try:
        resume = questions.answer(item, str((data or {}).get("answer") or ""), bank, flat, load)
    except ValueError as e:
        raise HTTPException(400, str(e))

    started = []
    loop = asyncio.get_event_loop()
    from applier.session import Orchestrator
    from server.websocket import push_event
    for job_id, answers in resume:
        job = jobs.get_by_id(job_id)
        if not job or job["stage"] != "needs_you" or not apply_routes._acquire(job_id):
            continue

        def run(job=job, job_id=job_id, answers=answers):
            def emit(event, d): push_event(loop, job_id, event, d)
            try:
                Orchestrator(job).run_iter2(answers, emit, remember="auto")
            except Exception as e:
                emit("error", str(e))
            finally:
                apply_routes._release(job_id)

        background_tasks.add_task(apply_routes._thread, run)
        started.append(job_id)
    return JSONResponse({"saved": True, "resumed": started, "jobs": len(item["jobs"])})


def start_prefetch(uid: int) -> str:
    """Read the queued jobs' forms ahead on a background thread: 'started',
    'busy' (a read is running) or 'nothing_to_read'. Never raises."""
    from applier import questions
    from scraper.sources.base import Fetcher
    if _prefetching.locked():
        return "busy"
    jobs = JobsDB(user_id=uid)
    try:
        if not questions.to_fetch(jobs):
            return "nothing_to_read"
    except Exception:
        logger.exception("[Questions] could not list the jobs to read ahead")
        return "nothing_to_read"

    def run():
        if not _prefetching.acquire(blocking=False):
            return
        try:
            counts = questions.prefetch(jobs, Fetcher())
            logger.info(f"[Questions] read ahead: {counts}")
        except Exception:
            logger.exception("[Questions] prefetch failed")
        finally:
            _prefetching.release()

    threading.Thread(target=run, name="questions-prefetch", daemon=True).start()
    return "started"


@router.post("/api/questions/prefetch")
async def prefetch(uid: int = Depends(require_owner)):
    return JSONResponse({"status": start_prefetch(uid)})
