# intelligence/resume_export.py
"""
The structured resume as a file: PDF, Word (.docx), LaTeX (.tex) or HTML.

PDF is printed by Chromium from the very HTML the app previews
(intelligence/resume_templates.py), so what you approve is what is uploaded,
and its text is real, selectable text that applicant tracking systems read.
Chromium is Playwright's own when it is installed, else Microsoft Edge or Google
Chrome (PRINTERS); printing runs in a short-lived thread of its own, so it never meets the browser worker's
Playwright session, and it loads nothing from the network (the page is set
from a string, and every request is refused).

Word and LaTeX are one clean, single-column layout each, whatever design was
picked: a design is about looks, and these two formats are for editing.
Ported from ResumeAI's export route (MIT, same author).
"""

import io
import logging
import threading

from intelligence.resume_schema import clean
from intelligence.resume_templates import PAGE_SIZES, render_html

logger = logging.getLogger(__name__)

PDF_TIMEOUT = 60.0
FORMATS = {
    "pdf":  ("application/pdf", "pdf"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "tex":  ("application/x-tex; charset=utf-8", "tex"),
    "html": ("text/html; charset=utf-8", "html"),
}


class ExportError(RuntimeError):
    """The file could not be made; the message is safe to show."""


# ── PDF ───────────────────────────────────────────────────────────

# Which Chromium prints: Playwright's own (installed from source with `playwright install`),
# else the Edge every Windows PC has, else Chrome - the installed app does not bundle one.
PRINTERS = (None, "msedge", "chrome")


def _launch(pw):
    last = None
    for channel in PRINTERS:
        try:
            return pw.chromium.launch(channel=channel) if channel else pw.chromium.launch()
        except Exception as e:                              # noqa: BLE001 - try the next one
            last = e
    raise last or RuntimeError("no Chromium to print with")


def _print_pdf(html: str, page_size: str) -> bytes:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            page = browser.new_page()
            page.route("**/*", lambda route: route.abort())      # nothing from the network, ever
            page.set_content(html, wait_until="load")
            return page.pdf(format=page_size, print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()


def to_pdf(data, template: str = "classic", page_size: str = "A4", *, printer=None) -> bytes:
    """PDF bytes of the resume in this design. ExportError when Chromium could not print it."""
    html = render_html(template, data, page_size)
    size = page_size if page_size in PAGE_SIZES else "A4"
    if printer is not None:                                # tests
        return printer(html, size)
    out: dict = {}

    def run():
        try:
            out["pdf"] = _print_pdf(html, size)
        except Exception as e:                              # noqa: BLE001 - reported below
            out["error"] = e

    t = threading.Thread(target=run, name="resume-pdf", daemon=True)
    t.start()
    t.join(PDF_TIMEOUT)
    if t.is_alive():
        raise ExportError("Printing the PDF took too long")
    if "error" in out:
        logger.warning("[Resume] the PDF could not be printed (%s)", type(out["error"]).__name__)
        raise ExportError("The PDF could not be printed: no Chromium, Edge or Chrome could be started "
                          "(from source: python -m playwright install chromium)")
    pdf = out.get("pdf") or b""
    if not pdf.startswith(b"%PDF-"):
        raise ExportError("Chromium did not return a PDF")
    return pdf


# ── LaTeX ─────────────────────────────────────────────────────────

_TEX = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
        "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def tex_escape(s) -> str:
    """One pass, so a replacement is never escaped again."""
    return "".join(_TEX.get(ch, ch) for ch in str(s or "").replace("\x00", ""))


def to_tex(data) -> str:
    """A self-contained .tex file (geometry, enumitem, fontenc: in every TeX install and on Overleaf)."""
    d, t = clean(data), tex_escape
    out = [r"\documentclass[10pt,a4paper]{article}", r"\usepackage[margin=0.75in]{geometry}",
           r"\usepackage{enumitem}", r"\usepackage[T1]{fontenc}", r"\pagestyle{empty}",
           r"\setlength{\parindent}{0pt}",
           r"\newcommand{\sectionhead}[1]{\vspace{8pt}{\large\bfseries #1}\\[-4pt]\hrule\vspace{4pt}}",
           "", r"\begin{document}", "", rf"{{\LARGE \textbf{{{t(d['name'])}}}}}\\[2pt]"]
    contact = r" \quad|\quad ".join(t(x) for x in (d["email"], d["phone"], d["location"], d["linkedin"],
                                                     d["github"], d["website"]) if x)
    if contact:
        out.append(contact + r"\\")

    def items(bullets):
        if bullets:
            out.append(r"\begin{itemize}[leftmargin=1.2em, itemsep=1pt, topsep=2pt]")
            out.extend(rf"  \item {t(b['text'])}" for b in bullets)
            out.append(r"\end{itemize}")

    if d["summary"]:
        out += [r"\sectionhead{Summary}", t(d["summary"])]
    if d["experience"]:
        out.append(r"\sectionhead{Experience}")
        for x in d["experience"]:
            out.append(rf"\textbf{{{t(x['title'])}}}{' --- ' + t(x['company']) if x['company'] else ''} \hfill {t(x['dates'])}\\")
            if x["location"]:
                out.append(rf"\textit{{{t(x['location'])}}}\\")
            items(x["bullets"])
            out.append(r"\vspace{4pt}")
    if d["projects"]:
        out.append(r"\sectionhead{Projects}")
        for p in d["projects"]:
            out.append(rf"\textbf{{{t(p['name'])}}}{' --- ' + t(p['tech']) if p['tech'] else ''}\\")
            if p["description"]:
                out.append(t(p["description"]) + r"\\")
            items(p["bullets"])
            out.append(r"\vspace{4pt}")
    if d["education"]:
        out.append(r"\sectionhead{Education}")
        for x in d["education"]:
            degree = ", ".join(v for v in (x["degree"], x["field"]) if v)
            out.append(rf"\textbf{{{t(x['institution'])}}}{' --- ' + t(degree) if degree else ''}"
                       rf"{' (GPA ' + t(x['gpa']) + ')' if x['gpa'] else ''} \hfill {t(x['dates'])}\\")
    if d["skills"]["categories"]:
        out.append(r"\sectionhead{Skills}")
        for c in d["skills"]["categories"]:
            label = rf"\textbf{{{t(c['name'])}:}} " if c["name"] else ""
            out.append(label + t(", ".join(c["items"])) + r"\\")
    if d["certifications"]:
        out.append(r"\sectionhead{Certifications}")
        for c in d["certifications"]:
            out.append(rf"\textbf{{{t(c['name'])}}}{' --- ' + t(c['issuer']) if c['issuer'] else ''} \hfill {t(c['date'])}\\")
    if d["awards"]:
        out.append(r"\sectionhead{Awards}")
        items([{"text": a} for a in d["awards"]])
    if d["languages"]:
        out += [r"\sectionhead{Languages}", t(", ".join(d["languages"]))]
    out += ["", r"\end{document}", ""]
    return "\n".join(out)


# ── Word ──────────────────────────────────────────────────────────

def to_docx(data) -> bytes:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt, RGBColor
    except ImportError:
        raise ExportError("Word export needs python-docx (pip install python-docx)") from None
    d = clean(data)
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(10.5)
    grey = RGBColor(0x55, 0x55, 0x55)

    def para(text="", *, bold=False, size=None, color=None, align=None, after=2):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(after)
        if align is not None:
            p.alignment = align
        if text:
            r = p.add_run(text)
            r.bold = bold
            if size:
                r.font.size = Pt(size)
            if color is not None:
                r.font.color.rgb = color
        return p

    def heading(text):
        para(text.upper(), bold=True, size=11, color=RGBColor(0x25, 0x63, 0xEB), after=3).paragraph_format.space_before = Pt(8)

    def bullets(items):
        for b in items:
            doc.add_paragraph(b["text"], style="List Bullet").paragraph_format.space_after = Pt(1)

    para(d["name"], bold=True, size=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    contact = " · ".join(x for x in (d["email"], d["phone"], d["location"], d["linkedin"], d["github"], d["website"]) if x)
    if contact:
        para(contact, size=9.5, color=grey, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)
    if d["summary"]:
        heading("Summary")
        para(d["summary"])
    if d["experience"]:
        heading("Experience")
        for x in d["experience"]:
            p = para(x["title"], bold=True, after=0)
            if x["company"] or x["location"]:
                r = p.add_run("  " + " · ".join(v for v in (x["company"], x["location"]) if v))
                r.font.color.rgb = grey
            if x["dates"]:
                para(x["dates"], size=9.5, color=grey, after=1)
            bullets(x["bullets"])
    if d["projects"]:
        heading("Projects")
        for pj in d["projects"]:
            p = para(pj["name"], bold=True, after=0)
            if pj["tech"]:
                p.add_run("  " + pj["tech"]).font.color.rgb = grey
            if pj["description"]:
                para(pj["description"], after=1)
            bullets(pj["bullets"])
    if d["education"]:
        heading("Education")
        for x in d["education"]:
            p = para(x["institution"], bold=True, after=0)
            degree = ", ".join(v for v in (x["degree"], x["field"]) if v)
            if degree:
                p.add_run("  " + degree).font.color.rgb = grey
            line = " · ".join(v for v in (x["dates"], f"GPA {x['gpa']}" if x["gpa"] else "") if v)
            if line:
                para(line, size=9.5, color=grey)
    if d["skills"]["categories"]:
        heading("Skills")
        for c in d["skills"]["categories"]:
            p = para(after=1)
            if c["name"]:
                p.add_run(c["name"] + ": ").bold = True
            p.add_run(", ".join(c["items"]))
    if d["certifications"]:
        heading("Certifications")
        for c in d["certifications"]:
            para(" - ".join(v for v in (c["name"], c["issuer"], c["date"]) if v), after=1)
    if d["awards"]:
        heading("Awards")
        bullets([{"text": a} for a in d["awards"]])
    if d["languages"]:
        heading("Languages")
        para(", ".join(d["languages"]))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export(data, fmt: str, template: str = "classic", page_size: str = "A4") -> bytes:
    """The file's bytes in format `fmt` (one of FORMATS). ExportError when it cannot be made."""
    if fmt == "pdf":
        return to_pdf(data, template, page_size)
    if fmt == "docx":
        return to_docx(data)
    if fmt == "tex":
        return to_tex(data).encode("utf-8")
    if fmt == "html":
        return render_html(template, data, page_size).encode("utf-8")
    raise ExportError("Unknown format")
