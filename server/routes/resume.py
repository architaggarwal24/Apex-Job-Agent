# server/routes/resume.py
"""
server/routes/resume.py — the structured resume (the Resume page) and the copy
tailored for each application. The PDF files you upload yourself are the
resume variants, in server/routes/kits.py (/api/resumes).

    GET    /api/resume                         your resume, the designs, the settings, the version list
    PUT    /api/resume                         save it {"data", "template"?, "label"?}: a new version
    POST   /api/resume/import                  read it from your resume file or profile    (owner, AI)
                                               {"source": "resume" | "profile" | "text", "text"?}
    POST   /api/resume/versions/{v}/restore    bring back an earlier version (a new version)
    POST   /api/resume/preview                 {"data"?, "template"?, "job_id"?} -> {"html"}
    POST   /api/resume/export                  {"format": pdf|docx|tex|html, "data"?, "template"?, "job_id"?}
                                               -> the file
    POST   /api/resume/check                   review it, in general or {"job_id"} against one (owner, AI)

    GET    /api/resume/jobs/{job_id}           the copy for this application: its data, the fact
                                               check's report, every changed line next to yours,
                                               and which resume the application will upload
    POST   /api/resume/jobs/{job_id}/tailor    make the copy again                         (owner, AI)
    PUT    /api/resume/jobs/{job_id}           save your own edits to the copy {"data"}    (owner)
    PUT    /api/resume/jobs/{job_id}/use       {"use": "tailored" | "standard"}            (owner)
    GET    /api/resume/jobs/{job_id}/pdf       the PDF that will be uploaded (inline)

Everything is per user (ResumeDocs is scoped to the session's user). What
reads the owner's profile or resume.pdf, spends AI calls or changes what an
application uploads is owner-only, as with the kits. Previews are returned as
a string for an <iframe srcdoc> with a sandbox, never served as a page.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response

from core.auth import OWNER_USER_ID, get_current_user_id, require_owner
from core.config import cfg
from core.llm import run_blocking
from db.jobs_db import JobsDB
from db.resume_docs_db import ResumeDocs
from intelligence import resume_export, resume_parse, resume_templates
from intelligence.resume_schema import DEFAULT_TEMPLATE, clean, file_stem, is_empty, is_template

logger = logging.getLogger(__name__)
router = APIRouter()


def _docs(uid: int) -> ResumeDocs:
    return ResumeDocs(uid, cfg.JOBS_DB_PATH)


def _job_or_404(uid: int, job_id: str) -> dict:
    job = JobsDB(user_id=uid).get_by_id(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _settings() -> dict:
    from applier import kit
    return {"tailor_resume": kit.tailoring_on(), "page_size": kit.page_size()}


def _template(value, fallback: str) -> str:
    if value is None:
        return fallback
    if not is_template(value):
        raise HTTPException(400, "Unknown design")
    return value


def _base_or_404(docs: ResumeDocs) -> dict:
    base = docs.base()
    if base is None:
        raise HTTPException(404, "You have no structured resume yet - build it on the Resume page first")
    return base


@router.get("/api/resume")
async def get_resume(uid: int = Depends(get_current_user_id)):
    docs = _docs(uid)
    return JSONResponse({"resume": docs.base(), "versions": docs.base_versions(),
                         "templates": resume_templates.templates(), "settings": _settings(),
                         "can_import": uid == OWNER_USER_ID})


@router.put("/api/resume")
async def save_resume(body: dict, uid: int = Depends(get_current_user_id)):
    if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
        raise HTTPException(400, "data must be the resume")
    docs = _docs(uid)
    current = docs.base()
    template = _template(body.get("template"), current["template"] if current else DEFAULT_TEMPLATE)
    return JSONResponse(docs.save_base(body["data"], template=template, label=str(body.get("label") or "Saved")))


@router.post("/api/resume/import")
async def import_resume(body: dict | None = None, uid: int = Depends(require_owner)):
    body = body or {}
    source = body.get("source") or "resume"
    from db.profile_db import ProfileDB
    profile = ProfileDB().get_all()
    if source == "profile":
        data, label = resume_parse.from_profile(profile), "Started from your profile"
    elif source in ("resume", "text"):
        text = body.get("text") if source == "text" else await run_blocking(resume_parse.source_text, uid)
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(400, "There is no resume text to read: upload your resume first, or paste it")
        try:
            data = await run_blocking(resume_parse.from_text, text[:resume_parse.TEXT_CHARS], timeout=240.0)
        except Exception as e:
            logger.warning("[Resume] reading the resume failed (%s)", type(e).__name__)
            raise HTTPException(502, "The AI could not read your resume - check Settings → AI model, or try again")
        data, label = resume_parse.merge_contact(data, profile), "Read from your resume"
    else:
        raise HTTPException(400, "source must be resume, profile or text")
    if is_empty(data):
        raise HTTPException(422, "Nothing could be read - try pasting the text of your resume")
    docs = _docs(uid)
    current = docs.base()
    return JSONResponse(docs.save_base(data, template=current["template"] if current else DEFAULT_TEMPLATE,
                                       label=label, created_by="agent"))


@router.post("/api/resume/versions/{version}/restore")
async def restore(version: int, uid: int = Depends(get_current_user_id)):
    row = _docs(uid).restore_base(version)
    if row is None:
        raise HTTPException(404, "No such version")
    return JSONResponse(row)


def _what_to_render(uid: int, body: dict) -> tuple[dict, str, str]:
    """(data, template, file stem) for a preview or an export: the body's own data (unsaved
    edits), else this job's copy, else your saved resume."""
    docs = _docs(uid)
    job_id = body.get("job_id")
    if isinstance(body.get("data"), dict):
        base = docs.base()
        data = clean(body["data"])
        return data, _template(body.get("template"), base["template"] if base else DEFAULT_TEMPLATE), file_stem(data)
    if isinstance(job_id, str) and job_id:
        _job_or_404(uid, job_id)
        row = docs.tailored(job_id)
        if row is None:
            raise HTTPException(404, "This application has no tailored resume")
        return row["data"], _template(body.get("template"), row["template"]), file_stem(row["data"])
    base = _base_or_404(docs)
    return base["data"], _template(body.get("template"), base["template"]), file_stem(base["data"])


@router.post("/api/resume/preview")
async def preview(body: dict | None = None, uid: int = Depends(get_current_user_id)):
    data, template, _ = _what_to_render(uid, body or {})
    from applier import kit
    return JSONResponse({"html": resume_templates.render_html(template, data, kit.page_size()), "template": template})


@router.post("/api/resume/export")
async def export(body: dict | None = None, uid: int = Depends(get_current_user_id)):
    body = body or {}
    fmt = body.get("format") or "pdf"
    if fmt not in resume_export.FORMATS:
        raise HTTPException(400, "format must be pdf, docx, tex or html")
    data, template, stem = _what_to_render(uid, body)
    from applier import kit
    try:
        blob = await run_blocking(resume_export.export, data, fmt, template, kit.page_size(), timeout=90.0)
    except resume_export.ExportError as e:
        raise HTTPException(500, str(e))
    mime, ext = resume_export.FORMATS[fmt]
    return Response(blob, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{stem}.{ext}"',
                                                    "Cache-Control": "no-store"})


@router.post("/api/resume/check")
async def check(body: dict | None = None, uid: int = Depends(require_owner)):
    body = body or {}
    job = None
    if isinstance(body.get("job_id"), str) and body["job_id"]:
        job = _job_or_404(uid, body["job_id"])
    data = clean(body["data"]) if isinstance(body.get("data"), dict) else _base_or_404(_docs(uid))["data"]
    if is_empty(data):
        raise HTTPException(400, "The resume is empty")
    from intelligence import resume_check
    try:
        return JSONResponse(await run_blocking(resume_check.check, data, job, timeout=240.0))
    except Exception as e:
        logger.warning("[Resume] the review failed (%s)", type(e).__name__)
        raise HTTPException(502, "The AI could not review your resume - check Settings → AI model, or try again")


# ── the copy for one application ──────────────────────────────────

def _uses(uid: int, job: dict) -> dict:
    """Which file the application will upload, in words."""
    from applier import kit
    from db.kits_db import KitStore
    current = KitStore(uid, cfg.JOBS_DB_PATH).current(job["job_id"])
    if current and current["selection"] == "override" and current["variant_id"] is not None:
        return {"kind": "override", "label": current["variant_label"]}
    if kit.tailored_source(job, cfg.JOBS_DB_PATH) is not None:
        return {"kind": "tailored", "label": "tailored for this job"}
    if current and current["variant_id"] is not None:
        return {"kind": "variant", "label": current["variant_label"]}
    return {"kind": "file", "label": "your resume file"}


@router.get("/api/resume/jobs/{job_id}")
async def job_resume(job_id: str, uid: int = Depends(get_current_user_id)):
    job = _job_or_404(uid, job_id)
    docs = _docs(uid)
    row, base = docs.tailored(job_id), docs.base()
    from intelligence.resume_tailor import changes
    return JSONResponse({"tailored": row, "has_base": base is not None,
                         "changes": changes(base["data"], row["data"]) if row and base else [],
                         "versions": docs.tailored_versions(job_id), "uses": _uses(uid, job),
                         "settings": _settings()})


@router.post("/api/resume/jobs/{job_id}/tailor")
async def retailor(job_id: str, uid: int = Depends(require_owner)):
    job = _job_or_404(uid, job_id)
    _base_or_404(_docs(uid))
    from applier import kit
    from db.profile_db import ProfileDB
    if not kit.tailoring_on():
        raise HTTPException(409, "Tailoring is off - turn on \"Tailor my resume for each application\" first")
    row = await run_blocking(kit.tailor_resume, job, path=cfg.JOBS_DB_PATH, profile=ProfileDB().summary(),
                             created_by="user", force=True, timeout=300.0)
    if row is None:
        raise HTTPException(422, "There is not enough of a job description to tailor to")
    return JSONResponse(row)


async def _store_copy(uid: int, job_id: str, data: dict, template: str, report, status: str, label: str) -> dict:
    from applier import kit
    pdf = None
    if status == "ready":
        try:
            pdf = await run_blocking(resume_export.to_pdf, data, template, kit.page_size(), timeout=90.0)
        except resume_export.ExportError as e:
            raise HTTPException(500, str(e))
    row = _docs(uid).save_tailored(job_id, data, template=template, report=report, pdf=pdf, status=status,
                                   created_by="user", label=label)
    JobsDB(user_id=uid).record_step(job_id, "resume_edited", label, {"version": row["version"], "status": status},
                                    actor="user")
    return row


@router.put("/api/resume/jobs/{job_id}")
async def edit_copy(job_id: str, body: dict, uid: int = Depends(require_owner)):
    _job_or_404(uid, job_id)
    if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
        raise HTTPException(400, "data must be the resume")
    current = _docs(uid).tailored(job_id)
    base = _docs(uid).base()
    template = _template(body.get("template"), (current or base or {}).get("template") or DEFAULT_TEMPLATE)
    report = {**((current or {}).get("report") or {}), "edited_by_you": True}
    return JSONResponse(await _store_copy(uid, job_id, clean(body["data"]), template, report, "ready",
                                          "You edited the tailored resume"))


@router.put("/api/resume/jobs/{job_id}/use")
async def use(job_id: str, body: dict, uid: int = Depends(require_owner)):
    _job_or_404(uid, job_id)
    choice = (body or {}).get("use")
    if choice not in ("tailored", "standard"):
        raise HTTPException(400, "use must be tailored or standard")
    current = _docs(uid).tailored(job_id)
    if current is None:
        raise HTTPException(404, "This application has no tailored resume")
    if choice == "standard":
        row = _docs(uid).save_tailored(job_id, current["data"], template=current["template"],
                                       report=current["report"], pdf=None, status="off", created_by="user",
                                       label="You chose your standard resume for this job")
        JobsDB(user_id=uid).record_step(job_id, "resume_edited", "You chose your standard resume for this job",
                                        {"version": row["version"], "status": "off"}, actor="user")
        return JSONResponse(row)
    return JSONResponse(await _store_copy(uid, job_id, current["data"], current["template"], current["report"],
                                          "ready", "You chose the tailored resume for this job"))


@router.get("/api/resume/jobs/{job_id}/pdf")
async def job_pdf(job_id: str, uid: int = Depends(get_current_user_id)):
    _job_or_404(uid, job_id)
    docs = _docs(uid)
    pdf = docs.tailored_pdf(job_id)
    if pdf is None:
        raise HTTPException(404, "No tailored PDF for this application")
    row = docs.tailored(job_id)
    stem = file_stem(row["data"] if row else {})
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{stem}.pdf"', "Cache-Control": "no-store"})
