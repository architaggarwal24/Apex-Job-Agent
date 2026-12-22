# applier/questions.py
"""
"Questions for you": every question the agent needs from you, across all your
jobs, on one screen - answered once, used everywhere.

Two kinds of question end up here:

  waiting   an application stopped on it (needs_you / question): the job is
            parked until it is answered
  ahead     a queued job's form asks it (read ahead, applier/prefetch.py) and
            neither your profile nor your saved answers can answer it, so the
            application WOULD stop on it when the agent got there

The same question asked by several jobs (same wording, same choices) is ONE
item, listing the jobs. Answering it saves the answer to your answer bank
(global, or for one company when the question names it or is long free text -
applier/answers.choose_scope), which answers the "ahead" ones for good, and
resumes every waiting application whose questions are now all answered.

Plain Python, no browser and no network: collect() reads what was saved,
prefetch() takes an injectable fetcher.
"""

import logging
from datetime import datetime, timedelta
from types import SimpleNamespace

from applier.adapters import standard
from applier.answers import fit_to_options, remember_answer
from applier import sensitive
from db.answer_bank_db import normalize_question

logger = logging.getLogger(__name__)

REFETCH_DAYS = 7
PREFETCH_MAX = 40


def _known(q: dict, company: str, bank, flat: dict) -> bool:
    """Whether the profile or the answer bank already answers question `q`."""
    field = SimpleNamespace(label=q["label"], field_type=q.get("type", "text"), options=q.get("options") or [])
    key = standard.key_for(q["label"], field.field_type)
    if key in standard.STANDARD_KEYS and standard.profile_value(key, flat, field):
        return True
    m = bank.resolve(q["label"], company, flat)
    if not m:
        return False
    if field.options and field.field_type in ("select", "radio"):
        return fit_to_options(m["answer"], field.options, field.label) is not None
    return bool(str(m["answer"]).strip())


def open_questions(questions: list[dict], company: str, bank, flat: dict) -> list[dict]:
    """The MANDATORY questions of a form read ahead that nothing can answer yet.
    Uploads are the resume's job; a mandatory multi-select the agent can't fill
    anyway (the job will need you on the site)."""
    out = []
    for q in questions or []:
        if not q.get("required") or q.get("type") in ("file", "multiselect", "hidden"):
            continue
        if _known(q, company, bank, flat):
            continue
        out.append(q)
    return out


def _group_key(label: str, options) -> str:
    opts = "\x1f".join(sorted(str(o).strip().casefold() for o in options or []))
    return f"{normalize_question(label) or label.strip().casefold()}|{opts}"


def collect(jobs_db, bank, flat: dict, load_session) -> list[dict]:
    """The items for the screen, waiting ones first, then by how many jobs ask.
    `load_session(job_id)` returns the ApplicationSession (or None)."""
    jobs = jobs_db.question_jobs()
    ahead = jobs_db.questions_for([j["job_id"] for j in jobs if j["stage"] == "queued"])
    groups: dict[str, dict] = {}

    def add(q: dict, job: dict, kind: str, field_key: str = "", suggested: str = ""):
        key = _group_key(q["label"], q.get("options"))
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"id": key, "label": q["label"], "type": q.get("type") or "text",
                               "options": list(q.get("options") or []), "suggested": suggested,
                               "sensitive": sensitive.kind_of(q["label"]) or "", "jobs": [], "waiting": 0}
        if any(x["job_id"] == job["job_id"] for x in g["jobs"]):
            return
        g["jobs"].append({"job_id": job["job_id"], "title": job["title"], "company": job["company"],
                          "kind": kind, "field_key": field_key})
        if kind == "waiting":
            g["waiting"] += 1
        if suggested and not g["suggested"]:
            g["suggested"] = suggested

    for job in jobs:
        if job["stage"] == "needs_you":
            s = load_session(job["job_id"])
            for p in (getattr(s, "missing_prompts", None) or []):
                label = (p.get("label") or p.get("field_key") or "").strip()
                if label:
                    add({"label": label, "type": p.get("field_type") or "text", "options": p.get("options") or []},
                        job, "waiting", p.get("field_key") or "", p.get("suggested") or "")
            continue
        got = ahead.get(job["job_id"])
        if not got or got.get("error"):
            continue
        for q in open_questions(got["questions"], job["company"], bank, flat):
            add(q, job, "ahead")

    items = list(groups.values())
    items.sort(key=lambda g: (-g["waiting"], -len(g["jobs"]), g["label"].casefold()))
    return items


def to_fetch(jobs_db, now: datetime | None = None) -> list[dict]:
    """Queued jobs with a form that can be read ahead (applier/prefetch.py) whose
    questions were never read, or were read over REFETCH_DAYS ago."""
    from applier.prefetch import greenhouse_ref
    now = now or datetime.now()
    jobs = [j for j in jobs_db.question_jobs() if j["stage"] == "queued"
            and (greenhouse_ref(j.get("apply_url") or "") or greenhouse_ref(j.get("url") or ""))]
    seen = jobs_db.questions_for([j["job_id"] for j in jobs])
    oldest = (now - timedelta(days=REFETCH_DAYS)).isoformat()
    return [j for j in jobs if j["job_id"] not in seen or seen[j["job_id"]]["fetched_at"] < oldest]


def prefetch(jobs_db, fetch, *, limit: int = PREFETCH_MAX, now: datetime | None = None) -> dict:
    """Read ahead the forms of up to `limit` queued jobs. Returns counts:
    {read, not_readable, failed}. A failure is remembered too, so it isn't
    asked again for a week."""
    from scraper.sources.base import SourceError
    from applier.prefetch import fetch_questions
    counts = {"read": 0, "not_readable": 0, "failed": 0}
    for job in to_fetch(jobs_db, now)[:limit]:
        try:
            qs = fetch_questions(job, fetch)
        except SourceError as e:
            jobs_db.save_questions(job["job_id"], [], error=str(e))
            counts["failed"] += 1
            continue
        except Exception as e:
            logger.exception(f"[Questions] reading {job['job_id']} ahead crashed")
            jobs_db.save_questions(job["job_id"], [], error=f"{type(e).__name__}: {e}")
            counts["failed"] += 1
            continue
        if qs is None:
            jobs_db.save_questions(job["job_id"], [], error="not readable ahead")
            counts["not_readable"] += 1
        else:
            jobs_db.save_questions(job["job_id"], qs)
            counts["read"] += 1
    return counts


def answer(item: dict, value: str, bank, flat: dict, load_session) -> list[tuple[str, dict]]:
    """Save `value` for the question `item` (one of collect()'s) and work out
    which waiting applications can now go on. Returns [(job_id, answers)] for
    each waiting job whose questions are ALL answered now; `answers` is the
    {field_key: value} to resume it with. ValueError for an unusable answer."""
    value = (value or "").strip()
    if not value:
        raise ValueError("an answer can't be empty")
    if item["options"] and item["type"] in ("select", "radio"):
        fitted = fit_to_options(value, item["options"], item["label"])
        if fitted is None:
            raise ValueError("the answer must be one of: " + ", ".join(item["options"]))
        value = fitted
    for company in dict.fromkeys(j["company"] for j in item["jobs"]):
        remember_answer(bank, item["label"], value, company, mode="auto", field_type=item["type"])

    resume = []
    for j in item["jobs"]:
        if j["kind"] != "waiting":
            continue
        s = load_session(j["job_id"])
        prompts = getattr(s, "missing_prompts", None) or []
        answers, complete = {}, True
        for p in prompts:
            key = p.get("field_key") or ""
            if key == j["field_key"]:
                answers[key] = value
                continue
            m = bank.resolve(p.get("label") or key, j["company"], flat)
            got = str(m["answer"]).strip() if m else ""
            if got and p.get("options"):
                got = fit_to_options(got, p["options"], p.get("label") or "") or ""
            if not got:
                complete = False
                break
            answers[key] = got
        if complete and answers:
            resume.append((j["job_id"], answers))
    return resume
