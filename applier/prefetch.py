# applier/prefetch.py
"""
Reading an application form's questions BEFORE any browser opens, where the
career site publishes them. Today that is Greenhouse: its public job board API
lists every question of a job's form (label, mandatory or not, type, choices)
at boards-api.greenhouse.io/v1/boards/{board}/jobs/{id}?questions=true. Lever,
Ashby and the rest don't publish their forms, so their questions are still
found when the form is filled.

What it is for: the "Questions for you" screen (applier/questions.py) shows
the questions of jobs you queued that neither your profile nor your saved
answers can answer yet, so you answer them once, in one place, before the
agent gets there - instead of each application stopping to ask.

  greenhouse_ref(url)          (board, job id) from a Greenhouse job or embed link
  fetch_questions(job, fetch)  [{label, required, type, options, name}] or None
                               when the job's form isn't one we can read ahead
"""

import re
from urllib.parse import parse_qs, urlparse

GREENHOUSE_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "boards.eu.greenhouse.io",
                    "job-boards.eu.greenhouse.io")
_SLUG_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
_TYPES = {"input_text": "text", "textarea": "textarea", "input_file": "file", "input_hidden": "hidden",
          "multi_value_single_select": "select", "multi_value_multi_select": "multiselect"}
MAX_QUESTIONS = 80


def greenhouse_ref(url: str) -> tuple[str, str] | None:
    """('acme', '4012345') from boards.greenhouse.io/acme/jobs/4012345 (any of the
    Greenhouse board hosts) or .../embed/job_app?for=acme&token=4012345."""
    try:
        p = urlparse((url or "").strip())
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if host not in GREENHOUSE_HOSTS:
        return None
    parts = [s for s in p.path.split("/") if s]
    if len(parts) >= 3 and parts[1] == "jobs" and parts[2].isdigit() and _SLUG_RX.match(parts[0]):
        return parts[0], parts[2]
    if parts[:2] == ["embed", "job_app"]:
        q = parse_qs(p.query)
        board, token = (q.get("for") or [""])[0], (q.get("token") or [""])[0]
        if _SLUG_RX.match(board or "") and token.isdigit():
            return board, token
    return None


def _question(q: dict) -> dict | None:
    if not isinstance(q, dict):
        return None
    label = re.sub(r"\s+", " ", str(q.get("label") or "")).strip()
    fields = [f for f in (q.get("fields") or []) if isinstance(f, dict)]
    if not label or not fields:
        return None
    f = fields[0]
    ftype = _TYPES.get(str(f.get("type") or ""), "text")
    if ftype == "hidden":
        return None
    options = [str(v.get("label")).strip() for v in (f.get("values") or [])
               if isinstance(v, dict) and str(v.get("label") or "").strip()]
    return {"label": label[:300], "required": bool(q.get("required")), "type": ftype,
            "options": options[:100], "name": str(f.get("name") or "")[:100]}


def fetch_questions(job: dict, fetch) -> list[dict] | None:
    """The questions of the job's application form, or None when its form can't
    be read ahead (not Greenhouse). `fetch` is a scraper.sources.base.Fetcher
    (tests pass a fake); its SourceError propagates so the caller can record it."""
    from applier.target import apply_url
    ref = greenhouse_ref(apply_url(job)) or greenhouse_ref(job.get("url") or "")
    if ref is None:
        return None
    board, jid = ref
    data = fetch.get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{jid}",
                          params={"questions": "true"})
    out = []
    for q in (data.get("questions") or []) if isinstance(data, dict) else []:
        item = _question(q)
        if item:
            out.append(item)
        if len(out) >= MAX_QUESTIONS:
            break
    return out
