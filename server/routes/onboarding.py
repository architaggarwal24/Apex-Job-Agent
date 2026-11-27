"""
server/routes/onboarding.py — Setup + profile routes.
"""

import json
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import JSONResponse, RedirectResponse

from core.auth     import get_current_user_id, require_owner
from core.config   import cfg
from db.profile_db import ProfileDB
from server.static_shell import LEGACY_REDIRECTS

logger = logging.getLogger(__name__)
router = APIRouter()

# ── Old page URLs ─────────────────────────────────────────────────

# Today (/), Applications, Insights, Profile and Settings are the Next.js app in
# frontend/ — it owns those URLs. The old server-rendered Setup, Apply and
# Pipeline pages are gone; their URLs (and the old Next /jobs page) redirect to
# the pages that replaced them, keeping any query string. The redirects are
# public (server/static_shell.py) so a logged-out bookmark still lands on the
# right page after signing in.
def _redirect(to: str):
    async def go(request: Request):
        q = request.url.query
        return RedirectResponse(to + ("?" + q if q else ""), status_code=307)
    return go


for _old, _new in LEGACY_REDIRECTS.items():
    for _path in (_old, _old + "/"):
        router.add_api_route(_path, _redirect(_new), methods=["GET"], include_in_schema=False)


# ── Resume upload ─────────────────────────────────────────────────

@router.post("/api/setup/upload-resume")
async def upload_resume(file: UploadFile = File(...), _owner: int = Depends(require_owner)):
    from core.llm import run_blocking
    from db.resumes_db import MAX_BYTES, ResumeError, ResumeTooLarge, check_pdf
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are accepted")

    # Bounded read + the same size/signature check the resume library uses, written
    # to a temp file and swapped in so a failed upload never leaves half a resume.
    data = await file.read(MAX_BYTES + 1)
    try:
        check_pdf(data)
    except ResumeTooLarge as e:
        raise HTTPException(413, str(e))
    except ResumeError as e:
        raise HTTPException(400, str(e))
    tmp = cfg.RESUME_PATH.with_suffix(".upload.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cfg.RESUME_PATH)
    logger.info(f"[Onboarding] Resume saved ({len(data)} bytes)")

    try:
        from core.resume_parser import parse
        # PDF extraction and the LLM call are blocking: keep them off the event loop.
        parsed = await run_blocking(parse, cfg.RESUME_PATH, timeout=180.0)
        db = ProfileDB()
        db.import_from_parsed(parsed)
        return JSONResponse({
            "status":   "ok",
            "name":     parsed.get("full_name", ""),
            "email":    parsed.get("email", ""),
            "skills":   parsed.get("skills", [])[:10],
            "target_roles": parsed.get("target_roles", []),
        })
    except Exception as e:
        logger.error(f"[Onboarding] Parse failed: {e}")
        return JSONResponse({"status": "parse_failed", "error": str(e)}, status_code=500)


# ── Profile API ───────────────────────────────────────────────────

@router.get("/api/profile")
async def get_profile(_owner: int = Depends(require_owner)):
    """The profile as the page shows it: first/last name are derived from the
    full name and stay out of the form (they're still in /api/profile/flat). Fields come
    in the order STANDARD_FIELDS lists them (name, contact, location, links…), others last."""
    from db.profile_db import DERIVED_NAME_FIELDS, STANDARD_FIELDS
    order = {k[0]: i for i, k in enumerate(STANDARD_FIELDS)}
    by_cat = ProfileDB().get_by_category()
    return JSONResponse({cat: sorted((f for f in fields if f["key"] not in DERIVED_NAME_FIELDS),
                                     key=lambda f: (order.get(f["key"], len(order)), f["key"]))
                         for cat, fields in by_cat.items()})


@router.get("/api/profile/flat")
async def get_profile_flat(_owner: int = Depends(require_owner)):
    return JSONResponse(ProfileDB().get_all())


@router.post("/api/profile")
async def update_profile(data: dict, _owner: int = Depends(require_owner)):
    """
    Update profile fields.

    Validation:
      - Only accepts keys that are either a STANDARD_FIELDS key, or
        already exist in the DB (i.e. a previously-created custom
        field). This prevents a client from injecting arbitrary new
        field_keys with no schema/category, which previously went
        straight into SQLite via an ON CONFLICT upsert.
      - Values must be strings, capped at 10,000 chars (generous for
        a cover letter / resume summary, but bounds worst case).
    """
    from db.profile_db import (DERIVED_NAME_FIELDS, PROFILE_URL_PREFIX, STANDARD_FIELDS,
                               canonical_profile_url, split_full_name)

    db = ProfileDB()
    known_keys = ({k for k, *_ in STANDARD_FIELDS} | set(db.get_all().keys())) - set(DERIVED_NAME_FIELDS)

    MAX_LEN  = 10_000
    accepted = {}
    rejected = []

    for key, value in data.items():
        if key not in known_keys:
            rejected.append(key)
            continue
        if not isinstance(value, (str, int, float, bool)):
            rejected.append(key)
            continue
        value = str(value)
        if len(value) > MAX_LEN:
            value = value[:MAX_LEN]
        if key in PROFILE_URL_PREFIX:
            value = canonical_profile_url(key, value)
        accepted[key] = value

    updated = len(accepted)
    if "full_name" in accepted:          # the halves follow the full name, never edited on their own
        accepted["first_name"], accepted["last_name"] = split_full_name(accepted["full_name"])

    if rejected:
        logger.warning(f"[Onboarding] /api/profile rejected unknown/invalid keys: {rejected}")

    db.set_many(accepted, source="web_ui")
    return JSONResponse({"status": "ok", "updated": updated, "rejected": rejected})


# ── Search preferences ────────────────────────────────────────────

@router.get("/api/search-prefs")
async def get_prefs(_owner: int = Depends(require_owner)):
    db  = ProfileDB()
    def jl(k):
        try: return json.loads(db.get(k, "[]"))
        except Exception: return []
    return JSONResponse({"positions": jl("search_positions"),
                         "locations": jl("search_locations")})


@router.post("/api/search-prefs")
async def save_prefs(data: dict, _owner: int = Depends(require_owner)):
    db = ProfileDB()
    if "positions" in data:
        db.set("search_positions",
               json.dumps([p.strip() for p in data["positions"] if p.strip()]),
               source="setup")
    if "locations" in data:
        db.set("search_locations",
               json.dumps([l.strip() for l in data["locations"] if l.strip()]),
               source="setup")
    return JSONResponse({"status": "ok"})


# ── Get-started checklist (the Today page; replaces the /setup redirect) ──

@router.get("/api/setup/checklist")
async def setup_checklist(uid: int = Depends(get_current_user_id)):
    """What is left to set up (core/checklist.py). Per user where the data is per user (resume
    variants, jobs); the profile, the provider test and the job-site logins belong to the one
    machine-wide setup the owner runs, as everywhere else in the app."""
    from core import checklist
    from db.jobs_db import JobsDB
    from db.resumes_db import ResumeStore
    from db.settings_db import SettingsDB
    from scraper import engines
    from server.routes.settings import login_states
    db = ProfileDB()
    _ok, missing = db.is_complete()
    logins = login_states(cfg.COOKIES_DIR)
    return JSONResponse(checklist.build(
        settings=SettingsDB.get(), profile_flat=db.get_all(), profile_missing=missing,
        resume_file=cfg.RESUME_PATH.exists(), resume_variants=len(ResumeStore(uid).list()),
        logged_in={k: v.get("status") == "logged_in" for k, v in logins.items()},
        job_count=len(JobsDB(user_id=uid).job_ids()),
        search_needs_login=any(engines.engine_for(b, SettingsDB.get().read) == "browser" for b in engines.BOARDS)))


# ── Status ────────────────────────────────────────────────────────

@router.get("/api/status")
async def get_status(_owner: int = Depends(require_owner)):
    from core.llm import provider_info
    db = ProfileDB()
    ok, missing = db.is_complete()

    # dry_run is read from SettingsDB (the Settings page toggle), which
    # is what applier/session.Orchestrator._dry_run_enabled() actually
    # checks before submitting. cfg.DRY_RUN (.env) is only the initial
    # seed value — reading it here would show a stale badge if the user
    # toggled Dry Run in Settings without restarting the server.
    try:
        from db.settings_db import SettingsDB
        dry_run = SettingsDB.get().read("dry_run", "false").lower() == "true"
    except Exception:
        dry_run = cfg.DRY_RUN

    return JSONResponse({
        "profile_complete": ok,
        "missing_required": missing,
        "llm":              provider_info(),
        "resume_exists":    cfg.RESUME_PATH.exists(),
        "dry_run":          dry_run,
    })
