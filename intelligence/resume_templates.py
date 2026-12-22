# intelligence/resume_templates.py
"""
The four resume designs, as HTML: Classic, Modern, Minimal and Executive.
Ported from ResumeAI (src/lib/templates/render.ts, MIT, same author) and
extended so that every design shows every section - an application must never
lose a project or a certification because of the design that was picked.

render_html(template, data) -> a complete HTML document, the same one that the
app previews, that Chromium prints to PDF (intelligence/resume_export.py) and
that a person can save. Every value goes through html.escape(): the data comes
from an LLM's reply and from job pages, so it is never trusted as markup. The
document loads nothing (no fonts, scripts or images from anywhere), so printing
it never touches the network.

Classic, Minimal and Executive are single-column and safe for applicant
tracking systems; Modern has a sidebar, which some older ones read out of order.
"""

from html import escape

from intelligence.resume_schema import DEFAULT_TEMPLATE, TEMPLATE_IDS, clean

TEMPLATES = {
    "classic":   {"name": "Classic",   "accent": "#2563eb", "ats_safe": True,
                  "description": "Traditional single column - the safest for applicant tracking systems"},
    "modern":    {"name": "Modern",    "accent": "#7c3aed", "ats_safe": False,
                  "description": "Two columns with a sidebar - eye-catching, but some older ATS read it out of order"},
    "minimal":   {"name": "Minimal",   "accent": "#059669", "ats_safe": True,
                  "description": "Ultra-clean, typography first"},
    "executive": {"name": "Executive", "accent": "#b45309", "ats_safe": True,
                  "description": "Bold header and a strong section hierarchy"},
}
assert tuple(TEMPLATES) == TEMPLATE_IDS

PAGE_SIZES = ("A4", "Letter")


def templates() -> list[dict]:
    return [{"id": k, **v} for k, v in TEMPLATES.items()]


def e(s) -> str:
    return escape(str(s or ""), quote=True)


def _join(parts, sep) -> str:
    return sep.join(e(p) for p in parts if p)


def _bullets(items) -> str:
    if not items:
        return ""
    return ('<ul class="bl">' + "".join(f"<li>{e(b['text'])}</li>" for b in items) + "</ul>")


def _contact(d) -> list[str]:
    return [d[k] for k in ("email", "phone", "location", "linkedin", "github", "website") if d[k]]


def _extras(d, h) -> str:
    """Certifications, awards and languages, under headings made by h(title)."""
    out = ""
    if d["certifications"]:
        out += h("Certifications") + "".join(
            f'<div class="row"><span><strong>{e(c["name"])}</strong>{" - " + e(c["issuer"]) if c["issuer"] else ""}</span>'
            f'<span class="when">{e(c["date"])}</span></div>' for c in d["certifications"])
    if d["awards"]:
        out += h("Awards") + _bullets([{"text": a} for a in d["awards"]])
    if d["languages"]:
        out += h("Languages") + f'<p>{_join(d["languages"], ", ")}</p>'
    return out


def _experience(d, h, title="Experience", sub_class="sub") -> str:
    if not d["experience"]:
        return ""
    return h(title) + "".join(
        f'<div class="item"><div class="row"><strong>{e(x["title"])}</strong><span class="when">{e(x["dates"])}</span></div>'
        f'<div class="{sub_class}">{_join([x["company"], x["location"]], " · ")}</div>{_bullets(x["bullets"])}</div>'
        for x in d["experience"])


def _project(p) -> str:
    tech = f' <span class="tech">- {e(p["tech"])}</span>' if p["tech"] else ""
    desc = f"<p>{e(p['description'])}</p>" if p["description"] else ""
    return f'<div class="item"><div><strong>{e(p["name"])}</strong>{tech}</div>{desc}{_bullets(p["bullets"])}</div>'


def _projects(d, h, title="Projects") -> str:
    if not d["projects"]:
        return ""
    return h(title) + "".join(_project(p) for p in d["projects"])


def _education(d, h) -> str:
    if not d["education"]:
        return ""
    out = h("Education")
    for x in d["education"]:
        degree = ", ".join(v for v in (x["degree"], x["field"]) if v)
        gpa = f" · GPA {e(x['gpa'])}" if x["gpa"] else ""
        notes = f'<p class="sub">{e(x["notes"])}</p>' if x["notes"] else ""
        out += (f'<div class="item"><div class="row"><span><strong>{e(x["institution"])}</strong>'
                f'{" - " + e(degree) if degree else ""}{gpa}</span><span class="when">{e(x["dates"])}</span></div>{notes}</div>')
    return out


def _label(name: str, tag: str = "strong", cls: str = "") -> str:
    if not name:
        return ""
    c = f' class="{cls}"' if cls else ""
    return f"<{tag}{c}>{e(name)}</{tag}>"


def _skills_lines(d) -> str:
    return "".join(
        f'<div class="skill">{_label(c["name"] + ":") + " " if c["name"] else ""}{_join(c["items"], ", ")}</div>'
        for c in d["skills"]["categories"])


# ── the designs ───────────────────────────────────────────────────

def _classic(d) -> str:
    h = lambda t: f'<h2>{e(t)}</h2>'
    skills = (h("Skills") + _skills_lines(d)) if d["skills"]["categories"] else ""
    return f"""<div class="r classic">
<header><h1>{e(d["name"])}</h1><p>{_join(_contact(d), " · ")}</p></header>
{h("Summary") + f"<p>{e(d['summary'])}</p>" if d["summary"] else ""}
{_experience(d, h)}{_projects(d, h)}{_education(d, h)}{skills}{_extras(d, h)}
</div>"""


def _modern(d) -> str:
    h = lambda t: f'<h2>{e(t)}</h2>'
    side_h = lambda t: f'<h3>{e(t)}</h3>'
    contact = "".join(f"<div>{e(c)}</div>" for c in _contact(d))
    skills = "".join(
        f'<div class="cat">{_label(c["name"], "div", "cn")}<div>{_join(c["items"], ", ")}</div></div>'
        for c in d["skills"]["categories"])
    edu = "".join(
        f'<div class="cat"><strong>{e(x["institution"])}</strong><div>{_join([x["degree"], x["field"]], ", ")}</div>'
        f'<div class="when">{e(x["dates"])}{" · GPA " + e(x["gpa"]) if x["gpa"] else ""}</div></div>' for x in d["education"])
    return f"""<div class="r modern">
<aside><h1>{e(d["name"])}</h1><div class="contact">{contact}</div>
{side_h("Skills") + skills if skills else ""}{side_h("Education") + edu if edu else ""}
{_extras(d, side_h)}</aside>
<main>{f'<p class="lead">{e(d["summary"])}</p>' if d["summary"] else ""}
{_experience(d, h, sub_class="co")}{_projects(d, h)}</main>
</div>"""


def _minimal(d) -> str:
    h = lambda t: f'<h2>{e(t)}</h2>'
    skills = (h("Skills") + f'<p>{_join([i for c in d["skills"]["categories"] for i in c["items"]], " · ")}</p>'
              if d["skills"]["categories"] else "")
    return f"""<div class="r minimal">
<header><h1>{e(d["name"])}</h1><p>{_join(_contact(d), "  ·  ")}</p></header>
{f'<p class="lead">{e(d["summary"])}</p>' if d["summary"] else ""}
{_experience(d, h)}{_projects(d, h)}{_education(d, h)}{skills}{_extras(d, h)}
</div>"""


def _executive(d) -> str:
    h = lambda t: f'<h2>{e(t)}</h2>'
    skills = (h("Core competencies") + "".join(
        f'<span class="chip">{_join(c["items"], ", ")}</span>' for c in d["skills"]["categories"])
        if d["skills"]["categories"] else "")
    return f"""<div class="r executive">
<header><h1>{e(d["name"])}</h1><p>{_join(_contact(d), " | ")}</p></header>
<div class="body">{f'<p class="lead">{e(d["summary"])}</p>' if d["summary"] else ""}
{_experience(d, h, "Professional experience", sub_class="co")}{skills}{_projects(d, h, "Key projects")}
{_education(d, h)}{_extras(d, h)}</div>
</div>"""


_RENDER = {"classic": _classic, "modern": _modern, "minimal": _minimal, "executive": _executive}

_BASE_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html{background:#fff}
body{background:#fff;color:#111;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.r{max-width:720px;margin:0 auto;font-size:12.5px;line-height:1.5}
.r p{margin:2px 0}
.r .row{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.r .when{font-size:11px;color:#555;white-space:nowrap}
.r .sub,.r .co{font-size:12px;color:#444}
.r .item{margin-bottom:9px;break-inside:avoid}
.r .bl{margin:3px 0 0 0;padding-left:18px}
.r .bl li{margin-bottom:2px}
.r .tech{font-size:11px;color:#666;font-weight:400}
.r .skill{margin-bottom:3px}
.r h2{break-after:avoid}
@media screen{body{padding:32px}}
"""

_CSS = {
    "classic": """
.classic{font-family:Georgia,'Times New Roman',serif}
.classic header{text-align:center;border-bottom:2px solid #111;padding-bottom:10px;margin-bottom:12px}
.classic h1{font:700 24px Arial,Helvetica,sans-serif;letter-spacing:-.01em;margin-bottom:3px}
.classic header p{font-size:12px;color:#555}
.classic h2{font:700 11px Arial,Helvetica,sans-serif;text-transform:uppercase;letter-spacing:.1em;
  border-bottom:1px solid #bbb;padding-bottom:2px;margin:12px 0 6px}
""",
    "modern": """
.modern{font-family:Arial,Helvetica,sans-serif;display:grid;grid-template-columns:205px 1fr;max-width:740px}
.modern aside{background:#f3f0ff;padding:22px 16px;font-size:11.5px}
.modern aside h1{font-size:19px;font-weight:800;color:#1a1a2e;line-height:1.2;margin-bottom:8px}
.modern .contact div{color:#555;font-size:11px;margin-bottom:2px;word-break:break-word}
.modern h3{font-size:10px;text-transform:uppercase;letter-spacing:.1em;font-weight:700;color:#7c3aed;
  border-top:1px solid #ddd5ff;padding-top:12px;margin:12px 0 6px}
.modern .cat{margin-bottom:7px}
.modern .cn{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:#7c3aed;font-weight:600}
.modern main{padding:22px 20px}
.modern .lead{font-style:italic;color:#333;border-bottom:1px solid #eee;padding-bottom:12px;margin-bottom:6px}
.modern h2{font-size:10px;text-transform:uppercase;letter-spacing:.1em;font-weight:700;color:#7c3aed;margin:12px 0 8px}
.modern .co{color:#7c3aed}
.modern aside .row{display:block}
""",
    "minimal": """
.minimal{font-family:'Helvetica Neue',Arial,Helvetica,sans-serif;line-height:1.65;color:#1a1a1a}
.minimal header{border-bottom:2px solid #111;padding-bottom:10px;margin-bottom:14px}
.minimal h1{font-size:30px;font-weight:300;letter-spacing:-.02em;margin-bottom:3px}
.minimal header p{font-size:12px;color:#666}
.minimal .lead{font-style:italic;color:#333;padding-left:12px;border-left:2px solid #ddd;margin-bottom:8px}
.minimal h2{font-size:10.5px;text-transform:uppercase;letter-spacing:.12em;color:#999;font-weight:500;
  border-top:1px solid #e5e5e5;padding-top:10px;margin:12px 0 6px}
""",
    "executive": """
.executive{font-family:Georgia,'Times New Roman',serif;color:#1a1a1a}
.executive header{background:#1a1a2e;color:#fff;padding:22px 26px;margin-bottom:16px}
.executive h1{font:700 26px Arial,Helvetica,sans-serif;letter-spacing:-.01em;margin-bottom:5px}
.executive header p{font-size:12px;color:#c8c8d8}
.executive .body{padding:0 4px}
.executive .lead{border-left:3px solid #b45309;padding-left:12px;color:#333;margin-bottom:6px}
.executive h2{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#b45309;font-weight:700;margin:14px 0 8px}
.executive .co{color:#b45309}
.executive .chip{background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:4px;font-size:11px;
  margin:2px;display:inline-block}
""",
}


def render_body(template: str, data) -> str:
    t = template if template in _RENDER else DEFAULT_TEMPLATE
    return _RENDER[t](clean(data))


def render_html(template: str, data, page_size: str = "A4") -> str:
    """The complete, self-contained HTML document of this resume in this design."""
    t = template if template in _RENDER else DEFAULT_TEMPLATE
    d = clean(data)
    size = page_size if page_size in PAGE_SIZES else "A4"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(d["name"] or "Resume")} - Resume</title>
<style>{_BASE_CSS}{_CSS[t]}
@page{{size:{size};margin:{"0" if t in ("modern", "executive") else "14mm"}}}
@media print{{body{{padding:{"0" if t in ("modern", "executive") else "0"}}}{".r{max-width:none}" if t in ("modern", "executive") else ""}}}
</style></head>
<body>{_RENDER[t](d)}</body></html>"""
