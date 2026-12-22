# applier/formgym.py
"""
The form test set: how well Apex fills real-shaped application forms, as a
number. Each case is a saved (or hand-made) form page in tests/forms (and the
adapter fixtures in tests/fixtures), the answers a correct run puts in each
field, and the lowest score that case may drop to.

What a case measures is everything AFTER the page is understood: answering
from the profile and the saved answers, fitting values to dropdowns and units
(applier/convert.py), the sensitive-question guard, filling in a real Chromium,
Workday's list buttons, and the final read-back. For an adapter case
(Greenhouse, Lever) the adapter reads the page itself; for a general case the
page's fields are given as the analyser would map them (`plan` in the case),
so no AI is called and the score never depends on a model's mood.

  python -m applier.formgym            score every case, one line each
  python -m applier.formgym --json     the same as JSON

Adding a case: save the form's HTML under tests/forms, add an entry to
tests/forms/cases.json (fixture, kind, profile/answers overrides, plan for a
general case, expected values), and run the above. tests/test_formgym.py runs
every case and fails if one scores under its `min_score`.
"""

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path
from unittest import mock

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "tests" / "forms" / "cases.json"

# the example candidate every case fills for (cases may override single keys)
PROFILE = {
    "full_name": "Archit Aggarwal", "first_name": "Archit", "last_name": "Aggarwal",
    "email": "archit@example.com", "phone": "9876543210", "location_city": "Bengaluru",
    "location_country": "India", "linkedin_url": "https://www.linkedin.com/in/example",
    "github_url": "https://github.com/example", "current_role": "Backend Engineer",
    "experience_years": "4", "notice_period_days": "30", "notice_period_label": "30 days",
    "current_ctc_lpa": "12", "expected_ctc_lpa": "18", "willing_to_relocate": "Yes",
    "authorized_to_work": "Yes", "require_sponsorship": "No",
}

_READ_JS = r"""(sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  if (el.tagName === 'SELECT') return el.selectedIndex > 0 || (el.selectedIndex === 0 && el.value) ? el.options[el.selectedIndex].text.trim() : '';
  if (el.tagName === 'BUTTON') { const t = (el.innerText || '').trim(); return /^select one$/i.test(t) ? '' : t; }
  if (el.type === 'checkbox') return el.checked ? 'checked' : '';
  if (el.type === 'radio') {
    const on = document.querySelector('input[type=radio][name="' + el.name + '"]:checked');
    if (!on) return '';
    const l = (on.id && document.querySelector('label[for="' + on.id + '"]')) || on.closest('label');
    return ((l && l.textContent) || on.value || '').trim();
  }
  if (el.type === 'file') return el.files && el.files.length ? 'uploaded' : '';
  return (el.value || '').trim();
}"""


def load_cases(path: Path = CASES) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cases"]


class _Bank:
    """The saved answers a case gives, behind AnswerBank's resolve() (no database)."""

    def __init__(self, answers: dict[str, str]):
        from db.answer_bank_db import normalize_question
        self.rows = {normalize_question(q): a for q, a in (answers or {}).items()}

    def resolve(self, question, company="", profile=None):
        from db.answer_bank_db import FUZZY_THRESHOLD, compatible, normalize_question, profile_entries, similarity
        qn = normalize_question(question)
        if qn in self.rows:
            return {"answer": self.rows[qn], "confidence": 1.0, "entry_id": 1, "source": "user", "policy": "always",
                    "scope": "global", "question": question}
        for e in profile_entries(profile):
            if qn in e["phrasings"]:
                return {"answer": e["answer"], "confidence": 1.0, "entry_id": e["id"], "source": "profile",
                        "policy": "always", "scope": "global", "question": e["question_raw"]}
        best = max(((similarity(qn, n), a) for n, a in self.rows.items() if compatible(qn, n)), default=None)
        if best and best[0] >= FUZZY_THRESHOLD:
            return {"answer": best[1], "confidence": round(best[0], 2), "entry_id": 1, "source": "user",
                    "policy": "always", "scope": "global", "question": question}
        return None

    def touch(self, entry_id):
        pass

    def delete(self, entry_id):
        pass


def _fields_from_plan(plan: list[dict], flat: dict):
    """The FormFields an analyser that got everything right would return: each mapped
    profile key's value as db_value (the analyser's rule), the rest left to the bank."""
    from applier.form_analyzer import FormField
    out = []
    for p in plan:
        key = p.get("field_key", "")
        value = p.get("db_value", str(flat.get(key, "") or "") if key else "")
        required = bool(p.get("required"))
        out.append(FormField(label=p["label"], field_key=key, selector=p["selector"], field_type=p.get("type", "text"),
                             options=list(p.get("options") or []), is_required=required, db_value=value,
                             needs_manual=required and not value and p.get("type") != "file",
                             placeholder=p.get("placeholder", "")))
    return out


def run_case(browser, case: dict, resume: Path) -> dict:
    """Fill one case's form in a fresh page and score it. Returns {name, score,
    correct, total, wrong: [{selector, want, got}], missing: [labels]}."""
    from applier import sensitive
    from applier.answers import AnswerContext
    from applier.convert import fit_fields
    from applier.form_analyzer import FormAnalysis

    flat = {**PROFILE, **(case.get("profile") or {})}
    profile = {"_flat": flat, **flat}
    bank = _Bank(case.get("answers") or {})
    page = browser.new_page()
    try:
        page.goto((ROOT / case["fixture"]).resolve().as_uri())
        if case["kind"] == "adapter":
            from applier import adapters
            from applier.adapters import form as form_mod, standard
            adapter = adapters.get(case["adapter"])
            with mock.patch.object(form_mod, "PAUSE", (0, 0)):
                fields = adapter.extract_fields(page)
                standard.resolve(fields, profile)
                analysis = FormAnalysis(page_url=page.url, job_id="gym", fields=fields)
                AnswerContext(bank, case.get("company", ""), profile=flat).apply(analysis)
                fit_fields(fields, flat)
                adapter.fill(page, fields, resume)
        else:
            from applier import form_filler
            fields = _fields_from_plan(case["plan"], flat)
            analysis = FormAnalysis(page_url=page.url, job_id="gym", fields=fields)
            hits = AnswerContext(bank, case.get("company", ""), profile=flat).apply(analysis)
            sensitive.guard(fields, flat, hits)
            fit_fields(fields, flat)
            with mock.patch.object(form_filler, "_delay", lambda *a: None), \
                 mock.patch.object(form_filler.random, "randint", lambda a, b: 0):
                form_filler.execute(page, analysis, resume_path=resume)
        wrong, correct = [], 0
        for exp in case["expected"]:
            got = page.evaluate(_READ_JS, exp["selector"])
            want = exp.get("value", "")
            ok = got is not None and (got.casefold() == want.casefold() if not exp.get("contains")
                                      else want.casefold() in (got or "").casefold())
            if ok:
                correct += 1
            else:
                wrong.append({"selector": exp["selector"], "want": want, "got": got})
        missing = sorted(f.label for f in fields if f.needs_manual)
        total = len(case["expected"])
        return {"name": case["name"], "score": round(correct / total, 3) if total else 1.0, "correct": correct,
                "total": total, "wrong": wrong, "missing": missing,
                "missing_ok": sorted(case.get("missing", [])) == missing}
    finally:
        page.close()


def run_all(cases: list[dict] | None = None, browser=None) -> list[dict]:
    from playwright.sync_api import sync_playwright
    cases = cases if cases is not None else load_cases()
    with tempfile.TemporaryDirectory() as d:
        resume = Path(d) / "resume.pdf"
        resume.write_bytes(b"%PDF-1.4\n% form gym resume\n")
        if browser is not None:
            return [run_case(browser, c, resume) for c in cases]
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            try:
                return [run_case(b, c, resume) for c in cases]
            finally:
                b.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score Apex's form filling on the saved test forms")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    results = run_all()
    if args.json:
        print(json.dumps(results, indent=2))
        return 0
    total = sum(r["total"] for r in results)
    correct = sum(r["correct"] for r in results)
    for r in results:
        print(f"{r['score'] * 100:5.1f}%  {r['correct']:>2}/{r['total']:<2}  {r['name']}")
        for w in r["wrong"]:
            print(f"         {w['selector']}: wanted {w['want']!r}, got {w['got']!r}")
        if not r["missing_ok"]:
            print(f"         asked you about: {', '.join(r['missing']) or 'nothing'}")
    print(f"{correct / total * 100 if total else 100:5.1f}%  {correct}/{total}  overall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
