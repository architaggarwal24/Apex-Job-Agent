# intelligence/resume_schema.py
"""
The structured resume: one plain dict that every part of the resume builder
shares - the editor in the app, the templates, the exports, the tailoring and
its fact check. Ported from ResumeAI (src/types/resume.ts and
src/lib/security/resume-schema.ts, MIT, same author).

    {"name", "email", "phone", "location", "linkedin", "github", "website",
     "summary",
     "experience":     [{"id", "company", "title", "location", "dates", "bullets": [{"id", "text"}]}],
     "education":      [{"id", "institution", "degree", "field", "dates", "gpa", "notes"}],
     "skills":         {"categories": [{"name", "items": [str]}]},
     "projects":       [{"id", "name", "description", "tech", "bullets": [{"id", "text"}]}],
     "certifications": [{"name", "issuer", "date"}],
     "awards":         [str],
     "languages":      [str]}

clean(x) is the only way in: whatever arrives (the browser, an LLM's reply, a
stored row from an older version) becomes a fresh dict of exactly this shape,
with wrong types dropped, sizes bounded and every entry and bullet given a
stable id. The ids are what lets the fact check line a tailored bullet up with
the one it came from, so clean() never renumbers an id that is already there.
"""

import re

TEMPLATE_IDS = ("classic", "modern", "minimal", "executive")
DEFAULT_TEMPLATE = "classic"

LIMITS = {
    "short": 200, "long": 5000, "bullet": 1000, "gpa": 20, "id": 64,
    "experience": 30, "education": 20, "projects": 30, "certifications": 30,
    "bullets": 30, "categories": 30, "items": 60, "strings": 50,
}

CONTACT = ("name", "email", "phone", "location", "linkedin", "github", "website")
_ID_RX = re.compile(r"[^A-Za-z0-9_\-]")


def is_template(x) -> bool:
    return isinstance(x, str) and x in TEMPLATE_IDS


def _s(v, n: int) -> str:
    return v.strip()[:n] if isinstance(v, str) else ""


def _list(v, n: int) -> list:
    return v[:n] if isinstance(v, list) else []


def _id(v, fallback: str) -> str:
    s = _ID_RX.sub("", v)[:LIMITS["id"]] if isinstance(v, str) else ""
    return s or fallback


def _bullets(v, prefix: str) -> list[dict]:
    out = []
    for i, b in enumerate(_list(v, LIMITS["bullets"])):
        if isinstance(b, str):
            text, bid = b, None
        elif isinstance(b, dict):
            text, bid = b.get("text"), b.get("id")
        else:
            continue
        text = _s(text, LIMITS["bullet"])
        if text:
            out.append({"id": _id(bid, f"{prefix}-b{i}"), "text": text})
    return out


def _strings(v) -> list[str]:
    return [x.strip()[:LIMITS["short"]] for x in _list(v, LIMITS["strings"]) if isinstance(x, str) and x.strip()]


def _unique_ids(items: list[dict]) -> list[dict]:
    """A duplicated id would let two bullets claim the same original: later copies get a new one."""
    seen = set()
    for i, it in enumerate(items):
        while it["id"] in seen:
            it["id"] = f"{it['id']}-{i}"
        seen.add(it["id"])
        if "bullets" in it:
            _unique_ids(it["bullets"])
    return items


def empty() -> dict:
    return clean({})


def clean(data) -> dict:
    """A fresh resume dict of exactly the documented shape (see the module docstring)."""
    d = data if isinstance(data, dict) else {}
    skills = d.get("skills") if isinstance(d.get("skills"), dict) else {}
    out = {k: _s(d.get(k), LIMITS["short"]) for k in CONTACT}
    out["summary"] = _s(d.get("summary"), LIMITS["long"])
    out["experience"] = _unique_ids([
        {"id": _id(e.get("id"), f"exp-{i}"), "company": _s(e.get("company"), LIMITS["short"]),
         "title": _s(e.get("title"), LIMITS["short"]), "location": _s(e.get("location"), LIMITS["short"]),
         "dates": _s(e.get("dates"), LIMITS["short"]), "bullets": _bullets(e.get("bullets"), f"exp-{i}")}
        for i, e in enumerate(_list(d.get("experience"), LIMITS["experience"])) if isinstance(e, dict)])
    out["education"] = _unique_ids([
        {"id": _id(e.get("id"), f"edu-{i}"), "institution": _s(e.get("institution"), LIMITS["short"]),
         "degree": _s(e.get("degree"), LIMITS["short"]), "field": _s(e.get("field"), LIMITS["short"]),
         "dates": _s(e.get("dates"), LIMITS["short"]), "gpa": _s(e.get("gpa"), LIMITS["gpa"]),
         "notes": _s(e.get("notes"), LIMITS["long"])}
        for i, e in enumerate(_list(d.get("education"), LIMITS["education"])) if isinstance(e, dict)])
    out["skills"] = {"categories": [
        {"name": _s(c.get("name"), LIMITS["short"]),
         "items": [x.strip()[:LIMITS["short"]] for x in _list(c.get("items"), LIMITS["items"])
                   if isinstance(x, str) and x.strip()]}
        for c in _list(skills.get("categories"), LIMITS["categories"]) if isinstance(c, dict)]}
    out["skills"]["categories"] = [c for c in out["skills"]["categories"] if c["items"]]
    out["projects"] = _unique_ids([
        {"id": _id(p.get("id"), f"proj-{i}"), "name": _s(p.get("name"), LIMITS["short"]),
         "description": _s(p.get("description"), LIMITS["long"]), "tech": _s(p.get("tech"), LIMITS["short"]),
         "bullets": _bullets(p.get("bullets"), f"proj-{i}")}
        for i, p in enumerate(_list(d.get("projects"), LIMITS["projects"])) if isinstance(p, dict)])
    out["certifications"] = [
        {"name": _s(c.get("name"), LIMITS["short"]), "issuer": _s(c.get("issuer"), LIMITS["short"]),
         "date": _s(c.get("date"), LIMITS["short"])}
        for c in _list(d.get("certifications"), LIMITS["certifications"]) if isinstance(c, dict) and c.get("name")]
    out["awards"] = _strings(d.get("awards"))
    out["languages"] = _strings(d.get("languages"))
    return out


def is_empty(d: dict) -> bool:
    d = clean(d)
    return not (d["name"] or d["summary"] or d["experience"] or d["education"] or d["projects"]
                or d["skills"]["categories"])


def to_text(d: dict) -> str:
    """The resume as plain text, for an LLM prompt or a keyword check."""
    d = clean(d)
    lines = [d["name"], " | ".join(x for x in (d[k] for k in CONTACT[1:]) if x)]
    if d["summary"]:
        lines += ["", "SUMMARY", d["summary"]]
    if d["experience"]:
        lines += ["", "EXPERIENCE"]
        for e in d["experience"]:
            lines.append(" - ".join(x for x in (e["title"], e["company"], e["location"], e["dates"]) if x))
            lines += [f"  • {b['text']}" for b in e["bullets"]]
    if d["projects"]:
        lines += ["", "PROJECTS"]
        for p in d["projects"]:
            lines.append(" - ".join(x for x in (p["name"], p["tech"]) if x))
            if p["description"]:
                lines.append(f"  {p['description']}")
            lines += [f"  • {b['text']}" for b in p["bullets"]]
    if d["education"]:
        lines += ["", "EDUCATION"]
        for e in d["education"]:
            lines.append(" - ".join(x for x in (e["institution"], e["degree"], e["field"], e["dates"],
                                                f"GPA {e['gpa']}" if e["gpa"] else "") if x))
    if d["skills"]["categories"]:
        lines += ["", "SKILLS"] + [f"{c['name']}: {', '.join(c['items'])}" if c["name"] else ", ".join(c["items"])
                                   for c in d["skills"]["categories"]]
    if d["certifications"]:
        lines += ["", "CERTIFICATIONS"] + [" - ".join(x for x in (c["name"], c["issuer"], c["date"]) if x)
                                           for c in d["certifications"]]
    if d["awards"]:
        lines += ["", "AWARDS"] + d["awards"]
    if d["languages"]:
        lines += ["", "LANGUAGES", ", ".join(d["languages"])]
    return "\n".join(lines).strip()


def file_stem(d: dict) -> str:
    """'Jane_Doe_Resume' - the name a downloaded or uploaded file gets."""
    name = re.sub(r"[^A-Za-z0-9]+", "_", (d or {}).get("name") or "").strip("_")[:60]
    return f"{name}_Resume" if name else "Resume"
