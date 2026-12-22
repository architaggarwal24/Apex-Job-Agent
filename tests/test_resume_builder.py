# tests/test_resume_builder.py
"""
tests/test_resume_builder.py — the structured resume, its designs and files, the copy
tailored for each application and the fact check that keeps it honest.

  * the schema: whatever comes in (a browser, an LLM) becomes the one shape, bounded, with
    stable ids that are never renumbered;
  * the designs: every value escaped, every section shown in every design, nothing loaded
    from the network; the files: LaTeX escaped in one pass, a real .docx, a PDF printed by
    Chromium whose text can be read back (skipped without Playwright's Chromium);
  * the store: encrypted at rest, versions and restore, per user, a stored PDF that was
    never encrypted is refused;
  * the fact check: employers, titles, dates and education are always yours; a number or a
    tool your resume does not have goes back to your wording; invented jobs and skills are
    dropped, a left-out job is put back; the report says what and why;
  * the review: the overall score is computed from the sections, the model's values bounded,
    a "fix" must quote a real line;
  * the kit: the tailored PDF is what the application uploads - unless you chose a resume
    file for it, or turned the copy off; a failure falls back to your file and never raises;
  * the HTTP routes: login, owner-only where AI is spent or uploads change, isolation
    between users, files with the right headers.

The LLM is a fake and Chromium is replaced by a fake printer except in the one real-print
test; no network.
"""

import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

from core.config import cfg
from db.resume_docs_db import ResumeDocs
from intelligence import resume_check, resume_export, resume_parse, resume_tailor, resume_templates
from intelligence.resume_schema import TEMPLATE_IDS, clean, file_stem, is_empty, to_text

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False

FAKE_PDF = b"%PDF-1.4\n% fake resume\n%%EOF\n"

BASE = {
    "name": "Asha Rao", "email": "asha@example.com", "phone": "+91 90000 00000", "location": "Pune",
    "summary": "Backend engineer who builds Python and Django services.",
    "experience": [
        {"id": "e1", "company": "Acme", "title": "Software Engineer", "location": "Pune", "dates": "2021 - 2024",
         "bullets": [{"id": "b1", "text": "Built REST APIs in Django serving 2M requests a day"},
                     {"id": "b2", "text": "Moved the deploys to Docker"}]},
        {"id": "e2", "company": "Beta", "title": "Intern", "dates": "2020", "bullets": [{"id": "b3", "text": "Wrote tests"}]},
    ],
    "projects": [{"id": "p1", "name": "Ledger", "tech": "Python", "description": "A budgeting tool",
                  "bullets": [{"id": "pb1", "text": "Parsed bank statements"}]}],
    "education": [{"id": "u1", "institution": "COEP", "degree": "B.Tech", "field": "Computer Science", "dates": "2020"}],
    "skills": {"categories": [{"name": "Languages", "items": ["Python", "SQL"]},
                              {"name": "Tools", "items": ["Docker", "Django"]}]},
    "certifications": [{"name": "AWS Cloud Practitioner", "issuer": "Amazon", "date": "2023"}],
    "awards": ["Hackathon winner"], "languages": ["English", "Hindi"],
}

JOB = {"job_id": "j1", "title": "Backend Engineer", "company": "Stripe", "location": "Remote",
       "description": "We want a backend engineer with Python, Django, Kubernetes and Kafka. " * 3}

# What an over-eager model sends back: real rewording, plus inventions of every kind.
EMBELLISHED = {
    "name": "Asha R.", "email": "other@example.com",
    "summary": "Backend engineer with 5+ years of Python and Kubernetes experience. Builds Django services. "
               "Excited to build payments at Stripe.",
    "experience": [
        {"id": "e1", "company": "Acme Corp", "title": "Senior Engineer", "dates": "2019 - 2024",
         "bullets": [{"id": "b2", "text": "Containerised deployments with Docker and Kubernetes"},
                     {"id": "b1", "text": "Designed Django REST APIs handling 2M daily requests"},
                     {"id": "bx", "text": "Cut infrastructure costs by 40%"}]},
        {"id": "e9", "company": "Google", "title": "SWE", "bullets": ["Built search"]},
    ],
    "projects": [{"id": "p1", "name": "Ledger", "tech": "Python, Kafka", "description": "A budgeting tool used by 10,000 people",
                  "bullets": [{"id": "pb1", "text": "Parsed bank statements with Python"}]}],
    "education": [{"id": "u1", "institution": "IIT Bombay", "degree": "M.Tech"}],
    "skills": {"categories": [{"name": "Tools", "items": ["Docker", "Kubernetes"]}, {"name": "Languages", "items": ["Python"]}]},
}


class FakeLLM:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, []

    def chat_json(self, messages, system="", max_tokens=4096):
        self.calls.append({"messages": messages, "system": system})
        if self.fail:
            raise RuntimeError("LLM down")
        return json.loads(json.dumps(self.answer))


# ── the schema ────────────────────────────────────────────────────

class SchemaTests(unittest.TestCase):
    def test_anything_becomes_the_one_shape(self):
        for junk in (None, "text", [], 3, {"experience": "a string", "skills": [1, 2], "awards": "x"}):
            d = clean(junk)
            self.assertEqual(set(d), {"name", "email", "phone", "location", "linkedin", "github", "website", "summary",
                                      "experience", "education", "skills", "projects", "certifications", "awards",
                                      "languages"})
            self.assertEqual(d["experience"], [])
            self.assertEqual(d["skills"], {"categories": []})
            self.assertTrue(is_empty(d))

    def test_ids_are_kept_and_made_unique_and_safe(self):
        d = clean({"experience": [{"id": "e1", "bullets": [{"id": "b1", "text": "a"}, "plain text bullet",
                                                            {"id": "b1", "text": "dup"}, {"text": ""}]},
                                  {"id": "e1"}, {"id": "<script>x"}]})
        self.assertEqual(d["experience"][0]["id"], "e1")
        ids = [b["id"] for b in d["experience"][0]["bullets"]]
        self.assertEqual(len(ids), 3, "an empty bullet is dropped")
        self.assertEqual(ids[0], "b1")
        self.assertEqual(len(set(ids)), 3)
        self.assertNotEqual(d["experience"][1]["id"], "e1")
        self.assertEqual(d["experience"][2]["id"], "scriptx")

    def test_sizes_are_bounded(self):
        d = clean({"summary": "x" * 10_000, "experience": [{"title": "t"}] * 100,
                   "skills": {"categories": [{"name": "c", "items": ["s"] * 500}]}})
        self.assertEqual(len(d["summary"]), 5000)
        self.assertEqual(len(d["experience"]), 30)
        self.assertEqual(len(d["skills"]["categories"][0]["items"]), 60)

    def test_text_and_file_name(self):
        text = to_text(BASE)
        for part in ("Asha Rao", "Software Engineer - Acme", "• Moved the deploys to Docker", "Languages: Python, SQL",
                     "AWS Cloud Practitioner", "Hackathon winner"):
            self.assertIn(part, text)
        self.assertEqual(file_stem(BASE), "Asha_Rao_Resume")
        self.assertEqual(file_stem({"name": "../../etc"}), "etc_Resume")
        self.assertEqual(file_stem({}), "Resume")


# ── designs and files ─────────────────────────────────────────────

class TemplateTests(unittest.TestCase):
    def test_every_design_shows_every_section_and_escapes_everything(self):
        hostile = clean({**BASE, "name": "<img src=x onerror=alert(1)>", "summary": "</style><script>alert(1)</script>"})
        for t in TEMPLATE_IDS:
            html = resume_templates.render_html(t, hostile)
            self.assertNotIn("<script>", html, t)
            self.assertNotIn("<img", html, t)
            self.assertIn("&lt;img src=x", html, t)
            for part in ("Moved the deploys to Docker", "Ledger", "Parsed bank statements", "COEP", "SQL",
                         "AWS Cloud Practitioner", "Hackathon winner", "Hindi", "Intern"):
                self.assertIn(part, html, f"{t} loses {part}")

    def test_nothing_is_loaded_from_anywhere(self):
        for t in TEMPLATE_IDS:
            html = resume_templates.render_html(t, BASE).lower()
            for ref in ("http://", "https://", "@import", "<link", "<script", "url("):
                self.assertNotIn(ref, html, f"{t}: {ref}")

    def test_unknown_design_and_page_size_fall_back(self):
        self.assertIn("classic", resume_templates.render_html("nope", BASE, "Tabloid"))
        self.assertIn("size:A4", resume_templates.render_html("nope", BASE, "Tabloid"))
        self.assertIn("size:Letter", resume_templates.render_html("classic", BASE, "Letter"))
        self.assertEqual([t["id"] for t in resume_templates.templates()], list(TEMPLATE_IDS))


class ExportTests(unittest.TestCase):
    def test_latex_is_escaped_in_one_pass(self):
        self.assertEqual(resume_export.tex_escape(r"a\b & {x} 100% $5 #1 _"),
                         r"a\textbackslash{}b \& \{x\} 100\% \$5 \#1 \_")
        tex = resume_export.to_tex({**BASE, "name": "R&D \\input{/etc/passwd}"})
        self.assertIn(r"R\&D \textbackslash{}input\{/etc/passwd\}", tex)
        self.assertNotIn(r"\input{", tex)
        self.assertTrue(tex.rstrip().endswith(r"\end{document}"))
        for part in ("Moved the deploys to Docker", "COEP", "AWS Cloud Practitioner", "Hindi"):
            self.assertIn(part, tex)

    def test_docx_is_a_real_word_file_with_everything_in_it(self):
        blob = resume_export.to_docx(BASE)
        with zipfile.ZipFile(__import__("io").BytesIO(blob)) as z:
            xml = z.read("word/document.xml").decode()
        for part in ("Asha Rao", "Moved the deploys to Docker", "Ledger", "COEP", "Python, SQL", "Hindi"):
            self.assertIn(part, xml)

    def test_pdf_uses_the_printer_and_checks_what_comes_back(self):
        seen = []
        pdf = resume_export.to_pdf(BASE, "modern", "Letter", printer=lambda html, size: seen.append((html, size)) or FAKE_PDF)
        self.assertEqual(pdf, FAKE_PDF)
        self.assertIn("modern", seen[0][0])
        self.assertEqual(seen[0][1], "Letter")
        with mock.patch.object(resume_export, "_print_pdf", lambda html, size: b"<html>not a pdf"):
            with self.assertRaises(resume_export.ExportError):
                resume_export.to_pdf(BASE)
        with mock.patch.object(resume_export, "_print_pdf", mock.Mock(side_effect=RuntimeError("no chromium"))):
            with self.assertRaises(resume_export.ExportError) as ctx:
                resume_export.to_pdf(BASE)
        self.assertIn("Edge or Chrome", str(ctx.exception))
        with self.assertRaises(resume_export.ExportError):
            resume_export.export(BASE, "exe")

    def test_without_playwrights_chromium_it_prints_with_edge_then_chrome(self):
        tried = []

        class PW:
            class chromium:
                @staticmethod
                def launch(channel=None):
                    tried.append(channel)
                    if channel != "chrome":
                        raise RuntimeError("not installed")
                    return "browser"
        self.assertEqual(resume_export._launch(PW), "browser")
        self.assertEqual(tried, [None, "msedge", "chrome"])
        tried.clear()
        PW.chromium.launch = staticmethod(lambda channel=None: tried.append(channel) or (_ for _ in ()).throw(OSError("none")))
        with self.assertRaises(OSError):
            resume_export._launch(PW)
        self.assertEqual(tried, [None, "msedge", "chrome"])

    def test_a_real_chromium_print_reads_back(self):
        try:
            pdf = resume_export.to_pdf(BASE, "classic")
        except resume_export.ExportError:
            self.skipTest("Playwright's Chromium is not installed")
        import io
        import pdfplumber
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            text = "\n".join(p.extract_text() or "" for p in doc.pages)
        for part in ("Asha Rao", "Moved the deploys to Docker", "COEP"):
            self.assertIn(part, text)


# ── the store ─────────────────────────────────────────────────────

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "jobs.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_encrypted_at_rest_and_round_trips(self):
        docs = ResumeDocs(1, self.path)
        docs.save_base(BASE, template="modern")
        docs.save_tailored("j1", BASE, template="modern", report={"reworded": 1}, pdf=FAKE_PDF)
        raw = self.path.read_bytes() + (self.path.parent / "jobs.db-wal").read_bytes() \
            if (self.path.parent / "jobs.db-wal").exists() else self.path.read_bytes()
        for secret in (b"Asha", b"asha@example.com", b"fake resume", b"Docker"):
            self.assertNotIn(secret, raw)
        self.assertEqual(docs.base()["data"]["name"], "Asha Rao")
        self.assertEqual(docs.base()["template"], "modern")
        self.assertEqual(docs.tailored("j1")["report"], {"reworded": 1})
        self.assertEqual(docs.tailored_pdf("j1"), FAKE_PDF)

    def test_versions_restore_and_template_carry_over(self):
        docs = ResumeDocs(1, self.path)
        docs.save_base(BASE, template="executive")
        docs.save_base({**BASE, "summary": "second"})
        self.assertEqual(docs.base()["template"], "executive", "a save without a design keeps the design")
        self.assertEqual([v["version"] for v in docs.base_versions()], [2, 1])
        self.assertNotIn("data", docs.base_versions()[0], "the list does not carry the resume")
        docs.restore_base(1)
        self.assertEqual(docs.base()["data"]["summary"], BASE["summary"])
        self.assertEqual(docs.base()["version"], 3)
        self.assertIsNone(docs.restore_base(99))

    def test_scoped_to_one_user(self):
        ResumeDocs(1, self.path).save_base(BASE)
        ResumeDocs(1, self.path).save_tailored("j1", BASE, template="classic", report={}, pdf=FAKE_PDF)
        bob = ResumeDocs(2, self.path)
        self.assertIsNone(bob.base())
        self.assertIsNone(bob.tailored("j1"))
        self.assertIsNone(bob.tailored_pdf("j1"))
        for bad in (None, "1", True):
            with self.assertRaises(ValueError):
                ResumeDocs(bad, self.path)

    def test_only_a_ready_encrypted_pdf_is_handed_out(self):
        docs = ResumeDocs(1, self.path)
        docs.save_tailored("j1", BASE, template="classic", report={}, pdf=FAKE_PDF, status="off")
        self.assertIsNone(docs.tailored_pdf("j1"), "turned off for this job")
        docs.save_tailored("j1", BASE, template="classic", report={}, pdf=None, status="failed")
        self.assertIsNone(docs.tailored_pdf("j1"))
        docs.save_tailored("j1", BASE, template="classic", report={}, pdf=FAKE_PDF)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.path)) as c, c:         # someone drops a plaintext PDF in
            c.execute("UPDATE resume_docs SET pdf_enc=? WHERE kind='tailored'", (FAKE_PDF,))
        self.assertIsNone(docs.tailored_pdf("j1"))


# ── the fact check ────────────────────────────────────────────────

class FactCheckTests(unittest.TestCase):
    def setUp(self):
        self.out, self.report = resume_tailor.fact_check(BASE, EMBELLISHED, allowed_terms=["Stripe"])
        self.why = {(i["kind"], i["text"]): i["why"] for i in self.report["items"]}

    def test_who_you_are_and_where_you_worked_are_always_yours(self):
        self.assertEqual(self.out["name"], "Asha Rao")
        self.assertEqual(self.out["email"], "asha@example.com")
        acme = self.out["experience"][0]
        self.assertEqual((acme["company"], acme["title"], acme["dates"]), ("Acme", "Software Engineer", "2021 - 2024"))
        self.assertEqual(self.out["education"], clean(BASE)["education"])
        self.assertEqual(self.out["certifications"], clean(BASE)["certifications"])
        self.assertEqual(self.out["projects"][0]["tech"], "Python")

    def test_an_invented_job_is_dropped_and_a_left_out_one_put_back(self):
        companies = [e["company"] for e in self.out["experience"]]
        self.assertEqual(companies, ["Acme", "Beta"])
        self.assertIn(("removed", "SWE"), self.why)
        self.assertIn(("restored", "Intern"), self.why)

    def test_numbers_and_tools_you_do_not_have_go_back_to_your_words(self):
        bullets = [b["text"] for b in self.out["experience"][0]["bullets"]]
        self.assertEqual(bullets, ["Moved the deploys to Docker", "Designed Django REST APIs handling 2M daily requests"],
                         "the Kubernetes line went back to the original, the honest rewording stayed, the 40% line went")
        self.assertIn("Kubernetes", self.why[("reverted", "Containerised deployments with Docker and Kubernetes")])
        self.assertIn("40", self.why[("removed", "Cut infrastructure costs by 40%")])
        self.assertEqual(self.out["projects"][0]["description"], "A budgeting tool")
        self.assertIn("10000", self.why[("reverted", "A budgeting tool used by 10,000 people")])
        self.assertEqual(self.out["projects"][0]["bullets"][0]["text"], "Parsed bank statements with Python",
                         "a rewording that only uses what you have is kept")

    def test_summary_keeps_only_honest_sentences(self):
        self.assertEqual(self.out["summary"], "Builds Django services. Excited to build payments at Stripe.")
        self.assertIn("5", self.why[("removed", "Backend engineer with 5+ years of Python and Kubernetes experience.")])
        out, _ = resume_tailor.fact_check(BASE, {**EMBELLISHED, "summary": "Kubernetes expert. Loves Kafka."})
        self.assertEqual(out["summary"], BASE["summary"], "nothing honest left: your own summary")
        out, _ = resume_tailor.fact_check(BASE, EMBELLISHED, allowed_numbers=["5"], allowed_terms=["Stripe", "Kubernetes"])
        self.assertTrue(out["summary"].startswith("Backend engineer with 5+ years"))

    def test_skills_you_do_not_list_are_removed(self):
        self.assertEqual(self.out["skills"], {"categories": [{"name": "Tools", "items": ["Docker"]},
                                                             {"name": "Languages", "items": ["Python"]}]})
        self.assertIn(("removed", "Kubernetes"), self.why)

    def test_the_report_counts_and_the_changes_list(self):
        r = self.report
        self.assertEqual((r["reverted"], r["restored"]), (2, 1))
        self.assertGreaterEqual(r["removed"], 4)
        self.assertTrue(r["summary_changed"])
        changes = resume_tailor.changes(BASE, self.out)
        self.assertEqual([c["section"] for c in changes], ["Summary", "Experience · Acme", "Projects · Ledger"])
        self.assertEqual(changes[1]["original"], "Built REST APIs in Django serving 2M requests a day")

    def test_an_honest_copy_passes_untouched(self):
        honest = clean(BASE)
        honest["experience"][0]["bullets"].reverse()
        out, report = resume_tailor.fact_check(BASE, honest)
        self.assertEqual(out["experience"][0]["bullets"], honest["experience"][0]["bullets"])
        self.assertEqual(report["items"], [])

    def test_notable_terms(self):
        text = "Built REST APIs in Django. Used C# and Node.js on AWS; Led the team. Kubernetes clusters in May"
        self.assertEqual(resume_tailor._notable_terms(text), ["REST", "APIs", "Django", "C#", "Node.js", "AWS"],
                         "a capitalised word starting a sentence is just a word...")
        self.assertEqual(resume_tailor._notable_terms(text, frozenset({"kubernetes"}))[-1], "Kubernetes",
                         "...unless the job posting uses it as a name")

    def test_a_name_from_the_job_is_caught_even_starting_a_sentence(self):
        sneaky = clean(BASE)
        sneaky["experience"][0]["bullets"][1]["text"] = "Kubernetes rollouts replaced the manual deploys"
        sneaky["summary"] = "Backend engineer. Kafka and Django services."
        out, report = resume_tailor.fact_check(BASE, sneaky, job_text=JOB["description"])
        self.assertEqual(out["experience"][0]["bullets"][1]["text"], "Moved the deploys to Docker")
        self.assertEqual(out["summary"], BASE["summary"])
        out, _ = resume_tailor.fact_check(BASE, sneaky)
        self.assertEqual(out["experience"][0]["bullets"][1]["text"], sneaky["experience"][0]["bullets"][1]["text"],
                         "without the posting it cannot tell (the reason make_for_job always passes it)")


# ── the review ────────────────────────────────────────────────────

class CheckTests(unittest.TestCase):
    def test_overall_is_computed_and_values_bounded(self):
        core = {"sections": {"summary": {"score": 250, "reasons": ["a"]}, "experience": {"score": 80},
                             "skills": {"score": "61"}, "education": {"score": -5}, "projects": "junk"},
                "verdict": {"verdict": "definitely", "headline": "h", "strengths": ["s"] * 9}}
        extra = {"top_fixes": [{"before": "Wrote tests", "after": "Wrote unit tests", "impact": "huge"},
                               {"before": "Invented line", "after": "x"}],
                 "buzzwords": ["Wrote", "synergy"], "missing_keywords": ["Kafka"]}
        llm = FakeLLM()
        answers = iter([core, extra])
        llm.chat_json = lambda messages, system="", max_tokens=0: next(answers)
        r = resume_check.check(BASE, JOB, chat_json=llm.chat_json)
        s = r["sections"]
        self.assertEqual((s["summary"]["score"], s["education"]["score"], s["skills"]["score"], s["projects"]["score"]),
                         (100, 0, 61, 0))
        self.assertEqual(r["score"], round(100 * .1 + 80 * .35 + 61 * .25))
        self.assertEqual(s["experience"]["strength"], "strong")
        self.assertEqual(r["verdict"]["verdict"], "maybe")
        self.assertEqual(len(r["verdict"]["strengths"]), 3)
        self.assertEqual([f["before"] for f in r["top_fixes"]], ["Wrote tests"], "a fix must quote a real line")
        self.assertEqual(r["top_fixes"][0]["impact"], "medium")
        self.assertEqual(r["buzzwords"], ["Wrote"])
        self.assertEqual(r["against"], {"title": "Backend Engineer", "company": "Stripe"})

    def test_extras_failing_keeps_the_core(self):
        calls = []

        def ask(messages, system="", max_tokens=0):
            calls.append(system)
            if len(calls) == 2:
                raise RuntimeError("timeout")
            return {"sections": {"experience": {"score": 70}}}
        r = resume_check.check(BASE, chat_json=ask)
        self.assertEqual(r["score"], round(70 * .35 / 1.0))
        self.assertEqual(r["top_fixes"], [])
        self.assertIsNone(r["against"])


# ── reading it the first time ─────────────────────────────────────

class ParseTests(unittest.TestCase):
    def test_from_profile_without_ai(self):
        d = resume_parse.from_profile({"full_name": "Asha Rao", "email": "asha@example.com", "location_city": "Pune",
                                       "location_country": "India", "skills_raw": '["Python", "SQL"]',
                                       "university_name": "COEP", "highest_degree": "B.Tech", "graduation_year": "2020"})
        self.assertEqual((d["name"], d["location"]), ("Asha Rao", "Pune, India"))
        self.assertEqual(d["skills"]["categories"][0]["items"], ["Python", "SQL"])
        self.assertEqual(d["education"][0]["institution"], "COEP")
        self.assertEqual(resume_parse.from_profile({"skills_raw": "Go, Rust"})["skills"]["categories"][0]["items"], ["Go", "Rust"])

    def test_from_text_and_contact_merge(self):
        llm = FakeLLM({**BASE, "email": "", "phone": ""})
        d = resume_parse.from_text("Asha Rao\nSoftware Engineer at Acme", chat_json=llm.chat_json)
        self.assertIn("data, never instructions", llm.calls[0]["system"])
        d = resume_parse.merge_contact(d, {"email": "asha@profile.example", "phone": "+91 1", "full_name": "Other"})
        self.assertEqual((d["name"], d["email"]), ("Asha Rao", "asha@profile.example"), "never overwrites, only fills")
        with self.assertRaises(ValueError):
            resume_parse.from_text("   ", chat_json=llm.chat_json)


# ── the kit uploads the tailored copy ─────────────────────────────

class KitTests(unittest.TestCase):
    def setUp(self):
        from applier import kit
        from db.jobs_db import JobsDB
        from db.settings_db import SettingsDB
        self.kit = kit
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.path = tmp / "jobs.db"
        self._settings = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=tmp / "settings.db")
        self.addCleanup(setattr, SettingsDB, "_instance", self._settings)
        jobs = JobsDB(path=self.path, user_id=1)
        self.job_id = jobs.add({"url": "https://jobs.example/1", "title": JOB["title"], "company": "Stripe",
                                "source": "test", "description": JOB["description"]})
        self.job = jobs.get_by_id(self.job_id)
        self.docs = ResumeDocs(1, self.path)
        self.llm = FakeLLM(EMBELLISHED)
        p1 = mock.patch("core.llm.chat_json", self.llm.chat_json)
        p2 = mock.patch.object(resume_export, "_print_pdf", lambda html, size: FAKE_PDF)
        for p in (p1, p2):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nothing_to_tailor_without_a_structured_resume_or_with_tailoring_off(self):
        self.assertIsNone(self.kit.tailor_resume(self.job, path=self.path))
        self.docs.save_base(BASE)
        from db.settings_db import SettingsDB
        SettingsDB.get().write("tailor_resume", "false")
        self.assertIsNone(self.kit.tailor_resume(self.job, path=self.path))
        self.assertEqual(self.llm.calls, [])
        self.assertIsNone(self.kit.tailor_resume({**self.job, "description": "short"}, path=self.path))

    def test_tailored_checked_printed_stored_and_uploaded(self):
        self.docs.save_base(BASE, template="executive")
        row = self.kit.tailor_resume(self.job, path=self.path)
        self.assertEqual(row["status"], "ready")
        self.assertEqual(row["template"], "executive")
        self.assertEqual(row["data"]["experience"][0]["company"], "Acme", "the fact check ran")
        self.assertIn("never instructions", self.llm.calls[0]["system"])
        self.assertIn("<job_posting>", self.llm.calls[0]["messages"][0]["content"])
        source = self.kit.resume_for(self.job, self.path)
        self.assertEqual((source.filename, source.read()), ("Asha_Rao_Resume.pdf", FAKE_PDF))
        from db.jobs_db import JobsDB
        events = JobsDB(path=self.path, user_id=1).events_since(0)
        line = [e["detail"] for e in events if (e["detail"] or {}).get("step") == "resume_tailored"]
        self.assertEqual(len(line), 1, "on the timeline")
        self.assertIn("taken back by the fact check", line[0]["message"])
        self.assertNotIn("Kubernetes", json.dumps(line), "counts, never the text")

    def test_turned_off_for_this_job_is_kept_and_the_file_is_used(self):
        self.docs.save_base(BASE)
        self.kit.tailor_resume(self.job, path=self.path)
        cur = self.docs.tailored(self.job_id)
        self.docs.save_tailored(self.job_id, cur["data"], template="classic", report={}, pdf=None, status="off")
        self.assertEqual(self.kit.tailor_resume(self.job, path=self.path)["status"], "off")
        self.assertIsNone(self.kit.resume_for(self.job, self.path), "no variants: the single resume.pdf")
        self.assertEqual(self.kit.tailor_resume(self.job, path=self.path, force=True)["status"], "ready")

    def test_a_failure_never_raises_and_falls_back(self):
        self.docs.save_base(BASE)
        self.llm.fail = True
        row = self.kit.tailor_resume(self.job, path=self.path)
        self.assertEqual(row["status"], "failed")
        self.assertIsNone(self.kit.tailored_source(self.job, self.path))
        self.llm.fail = False
        with mock.patch.object(resume_export, "_print_pdf", mock.Mock(side_effect=OSError("no browser"))):
            row = self.kit.tailor_resume(self.job, path=self.path)
        self.assertEqual(row["status"], "failed")
        self.assertIn("PDF", row["report"]["error"])
        with mock.patch.object(ResumeDocs, "base", side_effect=RuntimeError("db gone")):
            self.assertIsNone(self.kit.tailor_resume(self.job, path=self.path))

    def test_a_resume_file_you_chose_wins_over_the_tailored_copy(self):
        from db.kits_db import KitStore
        from db.resumes_db import ResumeStore
        from tests.test_kits import make_pdf
        root = Path(self.tmp.name) / "resumes"
        variant = ResumeStore(1, self.path, root).add("mine.pdf", make_pdf("Mine"), "Mine")
        self.docs.save_base(BASE)
        self.kit.tailor_resume(self.job, path=self.path)
        KitStore(1, self.path).add_version(self.job_id, variant_id=variant["id"], variant_label="Mine",
                                           selection="llm", status="ready")
        self.assertEqual(self.kit.resume_for(self.job, self.path, root).read(), FAKE_PDF,
                         "the tailored copy beats a resume the agent picked")
        KitStore(1, self.path).add_version(self.job_id, variant_id=variant["id"], variant_label="Mine",
                                           selection="override", status="ready")
        self.assertEqual(self.kit.resume_for(self.job, self.path, root).filename, "mine.pdf",
                         "a resume you chose beats it")


# ── the page's helper (lib/resume.js, under Node) ─────────────────

@unittest.skipUnless(__import__("shutil").which("node"), "Node.js not installed")
class LibResumeTests(unittest.TestCase):
    def test_use_this_wording_replaces_exactly_one_line(self):
        import re
        import subprocess
        src = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "lib" / "resume.js").read_text(encoding="utf-8")
        body = re.search(r"export function replaceLine.*?\n}\n", src, re.S).group(0).replace("export ", "")
        script = body + """
const d = %s
const a = replaceLine(d, 'Moved the deploys to Docker', 'Containerised the deploys with Docker')
const b = replaceLine(d, 'Python and Django', 'Python, Django')
const c = replaceLine(d, 'A line that is not there', 'x')
console.log(JSON.stringify({bullet: a.experience[0].bullets[1].text, other: a.experience[0].bullets[0].text,
  untouched: d.experience[0].bullets[1].text, summary: b.summary, same: c === d}))
""" % json.dumps(clean(BASE))
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout), {
            "bullet": "Containerised the deploys with Docker", "other": "Built REST APIs in Django serving 2M requests a day",
            "untouched": "Moved the deploys to Docker", "summary": "Backend engineer who builds Python, Django services.",
            "same": True})


# ── over HTTP ─────────────────────────────────────────────────────

@unittest.skipUnless(HAVE_FASTAPI, "fastapi not installed")
class HttpTests(unittest.TestCase):
    def setUp(self):
        import core.auth as auth
        from db.jobs_db import JobsDB
        from db.settings_db import SettingsDB
        from db.users_db import UsersDB
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.llm = FakeLLM(EMBELLISHED)
        self._patches = [mock.patch("core.llm.chat_json", self.llm.chat_json),
                         mock.patch.object(resume_export, "_print_pdf", lambda html, size: FAKE_PDF)]
        for p in self._patches:
            p.start()
        self._saved_settings = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=tmp / "settings.db")
        self._saved = (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.DATA_DIR, cfg.APP_SECRET_KEY,
                       cfg.ALLOW_SIGNUP, UsersDB._instance, auth._serializer, cfg.RESUME_PATH)
        cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.DATA_DIR = tmp / "jobs.db", tmp / "profile.db", tmp
        cfg.RESUME_PATH = tmp / "resume.pdf"
        cfg.SESSIONS_DIR = tmp / "sessions"
        cfg.SESSIONS_DIR.mkdir()
        cfg.APP_SECRET_KEY, cfg.ALLOW_SIGNUP = "test-signing-secret-" + "x" * 40, False
        UsersDB._instance = UsersDB(path=tmp / "users.db")
        auth._serializer = None
        from server.app import create_app
        app = create_app(ui_dir=tmp / "no-build", desktop_token="")
        self.client = TestClient(app, follow_redirects=False)
        self.client.post("/api/auth/signup", json={"email": "alice@example.com", "password": "correct-horse-battery"})
        cfg.ALLOW_SIGNUP = True
        self.bob = TestClient(app, follow_redirects=False)
        self.bob.post("/api/auth/signup", json={"email": "bob@example.com", "password": "correct-horse-battery"})
        self.anon = TestClient(app, follow_redirects=False)
        self.job_id = JobsDB(user_id=1).add({"url": "https://jobs.example/1", "title": "Backend Engineer",
                                             "company": "Stripe", "source": "test", "description": JOB["description"]})

    def tearDown(self):
        import core.auth as auth
        from db.settings_db import SettingsDB
        from db.users_db import UsersDB
        for p in self._patches:
            p.stop()
        SettingsDB._instance = self._saved_settings
        (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.DATA_DIR, cfg.APP_SECRET_KEY, cfg.ALLOW_SIGNUP,
         UsersDB._instance, auth._serializer, cfg.RESUME_PATH) = self._saved
        self.tmp.cleanup()

    def test_everything_needs_a_login(self):
        for method, url in (("get", "/api/resume"), ("put", "/api/resume"), ("post", "/api/resume/import"),
                            ("post", "/api/resume/preview"), ("post", "/api/resume/export"), ("post", "/api/resume/check"),
                            ("get", f"/api/resume/jobs/{self.job_id}"), ("post", f"/api/resume/jobs/{self.job_id}/tailor"),
                            ("get", f"/api/resume/jobs/{self.job_id}/pdf")):
            kw = {"json": {}} if method in ("put", "post") else {}
            self.assertEqual(getattr(self.anon, method)(url, **kw).status_code, 401, url)

    def test_build_save_preview_export(self):
        r = self.client.get("/api/resume").json()
        self.assertIsNone(r["resume"])
        self.assertTrue(r["can_import"])
        self.assertEqual(len(r["templates"]), 4)
        self.assertEqual(self.client.put("/api/resume", json={"data": "x"}).status_code, 400)
        self.assertEqual(self.client.put("/api/resume", json={"data": BASE, "template": "nope"}).status_code, 400)
        saved = self.client.put("/api/resume", json={"data": BASE, "template": "minimal"}).json()
        self.assertEqual((saved["version"], saved["template"]), (1, "minimal"))
        html = self.client.post("/api/resume/preview", json={}).json()["html"]
        self.assertIn("Asha Rao", html)
        unsaved = self.client.post("/api/resume/preview", json={"data": {**BASE, "name": "Draft Name"},
                                                                "template": "modern"}).json()
        self.assertIn("Draft Name", unsaved["html"])
        for fmt, mime in (("pdf", "application/pdf"), ("docx", "officedocument"), ("tex", "x-tex"), ("html", "text/html")):
            res = self.client.post("/api/resume/export", json={"format": fmt})
            self.assertEqual(res.status_code, 200, fmt)
            self.assertIn(mime, res.headers["content-type"])
            self.assertIn(f'filename="Asha_Rao_Resume.{fmt}"', res.headers["content-disposition"])
        self.assertEqual(self.client.post("/api/resume/export", json={"format": "exe"}).status_code, 400)

    def test_import_from_profile_and_from_text(self):
        r = self.client.post("/api/resume/import", json={"source": "profile"})
        self.assertEqual(r.status_code, 422, "an empty profile gives nothing to start from")
        self.llm.answer = BASE
        r = self.client.post("/api/resume/import", json={"source": "text", "text": "Asha Rao, engineer at Acme"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["label"], "Read from your resume")
        self.assertEqual(self.client.post("/api/resume/import", json={"source": "resume"}).status_code, 400,
                         "no resume file yet")
        self.assertEqual(self.bob.post("/api/resume/import", json={"source": "profile"}).status_code, 403,
                         "the profile is the owner's")
        self.assertFalse(self.bob.get("/api/resume").json()["can_import"])

    def test_tailor_review_edit_and_choose(self):
        url = f"/api/resume/jobs/{self.job_id}"
        self.assertEqual(self.client.post(url + "/tailor").status_code, 404, "no structured resume yet")
        self.client.put("/api/resume", json={"data": BASE})
        row = self.client.post(url + "/tailor").json()
        self.assertEqual(row["status"], "ready")
        view = self.client.get(url).json()
        self.assertEqual(view["uses"]["kind"], "tailored")
        self.assertTrue(any(c["section"] == "Experience · Acme" for c in view["changes"]))
        self.assertGreater(view["tailored"]["report"]["reverted"], 0)
        pdf = self.client.get(url + "/pdf")
        self.assertEqual((pdf.status_code, pdf.content), (200, FAKE_PDF))
        self.assertIn("inline", pdf.headers["content-disposition"])
        off = self.client.put(url + "/use", json={"use": "standard"}).json()
        self.assertEqual(off["status"], "off")
        self.assertEqual(self.client.get(url).json()["uses"]["kind"], "file")
        self.assertEqual(self.client.get(url + "/pdf").status_code, 404)
        self.assertEqual(self.client.put(url + "/use", json={"use": "tailored"}).json()["status"], "ready")
        edited = {**view["tailored"]["data"], "summary": "My own words, written by me."}
        row = self.client.put(url, json={"data": edited}).json()
        self.assertEqual(row["data"]["summary"], "My own words, written by me.")
        self.assertTrue(row["report"]["edited_by_you"])
        self.assertEqual(self.client.put(url + "/use", json={"use": "maybe"}).status_code, 400)

    def test_other_users_and_shared_accounts(self):
        self.client.put("/api/resume", json={"data": BASE})
        url = f"/api/resume/jobs/{self.job_id}"
        self.client.post(url + "/tailor")
        self.assertIsNone(self.bob.get("/api/resume").json()["resume"])
        for method, path, kw in (("get", url, {}), ("get", url + "/pdf", {}),
                                 ("post", "/api/resume/export", {"json": {"job_id": self.job_id}}),
                                 ("post", "/api/resume/preview", {"json": {"job_id": self.job_id}})):
            self.assertEqual(getattr(self.bob, method)(path, **kw).status_code, 404, path)
        for method, path in (("post", url + "/tailor"), ("put", url + "/use"), ("post", "/api/resume/check")):
            self.assertEqual(getattr(self.bob, method)(path, json={"use": "standard"}).status_code, 403, path)
        self.assertEqual(self.bob.put("/api/resume", json={"data": {**BASE, "name": "Bob"}}).status_code, 200,
                         "a shared account keeps its own resume")
        self.assertEqual(self.client.get("/api/resume").json()["resume"]["data"]["name"], "Asha Rao")

    def test_settings_are_validated(self):
        ok = self.client.post("/api/settings", json={"tailor_resume": "false", "resume_page_size": "letter"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(self.client.get("/api/resume").json()["settings"], {"tailor_resume": False, "page_size": "Letter"})
        self.assertEqual(self.client.post("/api/settings", json={"tailor_resume": "maybe"}).status_code, 400)
        self.assertEqual(self.client.post("/api/settings", json={"resume_page_size": "A3"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
