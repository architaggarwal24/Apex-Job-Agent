# tests/test_filling.py
"""
How forms are filled, and the questions screen:

  * applier/convert.py: an answer fitted to a dropdown by meaning (yes / no,
    notice period, ranges) and a profile fact typed in the label's unit; never
    a guess between two options
  * the universal filler no longer picks the first option of a dropdown it
    can't match, and reads every field back (holds / verify), refilling one the
    page changed and failing it when it still doesn't hold
  * applier/sensitive.py: demographic and legal-record questions are never the
    model's guess; declarations are always flagged in review
  * applier/prefetch.py: Greenhouse links and their form's questions
  * applier/questions.py and /api/questions: one item per question across
    jobs, answered once, saved to the bank, waiting applications resumed

No browser, no network, no model.
"""

import contextlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

from applier import convert, sensitive
from applier.form_analyzer import FormField

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except Exception:
    HAVE_FASTAPI = False


def ff(label, key="", ftype="text", options=None, db_value="", placeholder="", required=False):
    return FormField(label=label, field_key=key, selector=f"#{key or 'x'}", field_type=ftype,
                     options=list(options or []), is_required=required, db_value=db_value,
                     needs_manual=False, placeholder=placeholder)


class ConvertTests(unittest.TestCase):
    NOTICE = ["Immediate", "15 days", "1 Month", "2 Months", "3 Months", "More than 3 months"]

    def test_notice_period(self):
        self.assertEqual(convert.match_option("30", self.NOTICE, "Notice period"), "1 Month")
        self.assertEqual(convert.match_option("Immediately", self.NOTICE, "How soon can you join?"), "Immediate")
        self.assertEqual(convert.match_option("120 days", self.NOTICE, "Notice period"), "More than 3 months")
        self.assertEqual(convert.match_option("75", ["0-30 days", "31-60 days", "61-90 days"], "Notice"), "61-90 days")

    def test_between_two_options_is_not_rounded(self):
        self.assertIsNone(convert.match_option("45", ["30 days", "60 days", "90 days"], "Notice period"))

    def test_ranges(self):
        years = ["0-2 years", "3-5 years", "5+ years"]
        self.assertEqual(convert.match_option("4", years, "Years of experience"), "3-5 years")
        self.assertEqual(convert.match_option("5", years, "Years of experience"), "5+ years")   # starts there
        self.assertEqual(convert.match_option("12", ["Below 10 LPA", "10-15 LPA", "Above 15 LPA"], "Expected CTC"),
                         "10-15 LPA")
        self.assertIsNone(convert.match_option("12", ["$50k-$80k", "$80k+"], "Expected salary (USD)"))

    def test_yes_and_no(self):
        self.assertEqual(convert.match_option("Yes", ["Yes, I am authorized to work in India", "No"]),
                         "Yes, I am authorized to work in India")
        self.assertEqual(convert.match_option("No", ["Yes", "No, I will need sponsorship"]), "No, I will need sponsorship")
        self.assertIsNone(convert.match_option("Yes", ["Yes, full time", "Yes, part time", "No"]))   # which yes?

    def test_nothing_in_common(self):
        self.assertIsNone(convert.match_option("Bangalore", ["Pune", "Delhi"], "City"))
        self.assertIsNone(convert.match_option("", ["a"]))

    def test_units_for_typed_answers(self):
        self.assertEqual(convert.convert_for_label("60", "notice_period_days", "Notice period (in months)"), "2")
        self.assertEqual(convert.convert_for_label("14", "notice_period_days", "Notice period in weeks"), "2")
        self.assertIsNone(convert.convert_for_label("30", "notice_period_days", "Notice period (days)"))
        self.assertEqual(convert.convert_for_label("12", "expected_ctc_lpa", "Expected salary per annum (INR)"), "1200000")
        self.assertEqual(convert.convert_for_label("12", "expected_ctc_lpa", "Expected monthly salary in INR"), "100000")
        self.assertIsNone(convert.convert_for_label("12", "expected_ctc_lpa", "Expected CTC (LPA)"))
        self.assertIsNone(convert.convert_for_label("12", "expected_ctc_lpa", "Expected salary (USD)"))

    def test_the_answer_bank_uses_it(self):
        from applier.answers import fit_to_options
        self.assertEqual(fit_to_options("30", self.NOTICE, "Notice period"), "1 Month")
        self.assertEqual(fit_to_options("1 month", self.NOTICE), "1 Month")


class FakeEl:
    """A page element: holds a value that a script may change after we fill it."""
    def __init__(self, value="", overwrite=None):
        self.value, self.overwrite = value, overwrite

    def input_value(self):
        return self.value


class HoldsAndVerifyTests(unittest.TestCase):

    def test_holds(self):
        from applier.form_filler import holds
        self.assertTrue(holds(FakeEl("Archit Aggarwal"), "text", "archit aggarwal"))
        self.assertTrue(holds(FakeEl("+91 98765-43210"), "tel", "9876543210"))         # a phone mask
        self.assertTrue(holds(FakeEl("Bangalore, Karnataka"), "text", "Bangalore"))    # tidied by the site
        self.assertFalse(holds(FakeEl(""), "text", "Archit"))                           # emptied
        self.assertFalse(holds(FakeEl("John Smith"), "text", "Archit Aggarwal"))        # typed over

    def test_verify_refills_once_then_fails(self):
        from applier import form_filler
        name = ff("Full name", "name", db_value="Archit Aggarwal")
        city = ff("City", "city", db_value="Pune")
        phone = ff("Phone", "phone", "tel", db_value="9876543210")
        els = {"#name": FakeEl("John Smith"), "#city": FakeEl("Pune"), "#phone": FakeEl("")}

        def refill(f):
            if f.field_key == "phone":                         # the refill sticks for the phone only
                els["#phone"].value = "9876543210"
                return True
            return False

        with mock.patch.object(form_filler, "_resolve", lambda page, f: (els[f.selector], f.selector)):
            ok, bad = form_filler.verify(None, [name, city, phone], [], refill=refill)
        self.assertEqual([f.field_key for f in ok], ["city", "phone"])
        self.assertEqual([f.field_key for f in bad], ["name"])
        self.assertTrue(name.needs_manual)

    def test_an_unmatched_dropdown_is_not_given_its_first_option(self):
        from applier import form_filler

        class Select:
            chosen = None
            def scroll_into_view_if_needed(self): pass
            def select_option(self, value=None, label=None):
                if label in ("Immediate", "1 Month") and value is None:
                    Select.chosen = label
                    return
                raise ValueError("no such option")
            def evaluate(self, js): return f"{Select.chosen}\u0000{Select.chosen}" if Select.chosen else ""

        f = ff("Notice period", "np", "select", ["Immediate", "1 Month"], db_value="45 days")
        with mock.patch.object(form_filler, "_resolve", lambda page, f: (Select(), "#np")), \
             mock.patch.object(form_filler, "_delay", lambda *a: None):
            self.assertFalse(form_filler._fill_one(None, f))
            self.assertIsNone(Select.chosen)
            f.db_value = "30"
            self.assertTrue(form_filler._fill_one(None, f))
            self.assertEqual(Select.chosen, "1 Month")


class SensitiveTests(unittest.TestCase):

    def test_kinds(self):
        self.assertEqual(sensitive.kind_of("What is your gender?"), "demographic")
        self.assertEqual(sensitive.kind_of("Have you ever been convicted of a felony?"), "legal")
        self.assertEqual(sensitive.kind_of("I certify that the information above is true and complete"), "declaration")
        self.assertIsNone(sensitive.kind_of("Why do you want to work here?"))

    def test_the_models_guess_is_never_used(self):
        optional = ff("Race / ethnicity", "race", "select", ["Asian", "White", "Decline to self-identify"],
                      placeholder="Asian")
        required_decline = ff("Gender", "gender", "select", ["Male", "Female", "Prefer not to say"],
                              db_value="Male", required=True)
        required_no_decline = ff("Do you have a disability?", "dis", "radio", ["Yes", "No"], db_value="No",
                                 required=True)
        already_declined = ff("Pronouns", "pro", "select", ["he/him", "Prefer not to say"],
                              placeholder="Prefer not to say")
        notes = sensitive.guard([optional, required_decline, required_no_decline, already_declined], {})
        self.assertEqual((optional.db_value, optional.placeholder), ("", ""))
        self.assertEqual(required_decline.db_value, "Prefer not to say")
        self.assertEqual((required_no_decline.db_value, required_no_decline.needs_manual), ("", True))
        self.assertEqual(already_declined.placeholder, "Prefer not to say")
        self.assertEqual([n["action"] for n in notes], ["blank", "declined", "asked"])

    def test_your_own_answer_stands(self):
        g = ff("Gender", "gender", "select", ["Male", "Female"], db_value="Male", required=True)
        sensitive.guard([g], {"gender": "Male"})
        self.assertEqual(g.db_value, "Male")
        bank = ff("Veteran status", "vet", "select", ["I am not a veteran", "Veteran"], db_value="I am not a veteran")
        sensitive.guard([bank], {}, [{"label": "Veteran status", "source": "answer_bank"}])
        self.assertEqual(bank.db_value, "I am not a veteran")

    def test_review_flags(self):
        from applier.review import sensitive_reason
        self.assertIn("declaration", sensitive_reason("I hereby declare the above is correct", "ai", "Yes"))
        self.assertIn("sensitive", sensitive_reason("Gender", "ai", "Male"))
        self.assertEqual(sensitive_reason("Gender", "profile", "Male"), "")
        self.assertEqual(sensitive_reason("Gender", "ai", "Prefer not to say"), "")


class FakeFetch:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.urls = data, error, []

    def get_json(self, url, params=None, headers=None):
        self.urls.append((url, params))
        if self.error:
            raise self.error
        return self.data


GH_FORM = {"questions": [
    {"label": "First Name", "required": True, "fields": [{"name": "first_name", "type": "input_text", "values": []}]},
    {"label": "Resume/CV", "required": True, "fields": [{"name": "resume", "type": "input_file", "values": []}]},
    {"label": "What is your notice period?", "required": True,
     "fields": [{"name": "question_1", "type": "multi_value_single_select",
                 "values": [{"label": "Immediate", "value": 1}, {"label": "1 Month", "value": 2}]}]},
    {"label": "Why do you want to join Acme?", "required": True,
     "fields": [{"name": "question_2", "type": "textarea", "values": []}]},
    {"label": "Which tools have you used?", "required": True,
     "fields": [{"name": "question_3", "type": "multi_value_multi_select", "values": [{"label": "Git", "value": 1}]}]},
    {"label": "Anything else?", "required": False, "fields": [{"name": "question_4", "type": "textarea", "values": []}]},
    {"label": "hidden", "required": False, "fields": [{"name": "h", "type": "input_hidden"}]},
]}


class PrefetchTests(unittest.TestCase):

    def test_links(self):
        from applier.prefetch import greenhouse_ref
        self.assertEqual(greenhouse_ref("https://boards.greenhouse.io/acme/jobs/4012345?gh_src=x"), ("acme", "4012345"))
        self.assertEqual(greenhouse_ref("https://job-boards.eu.greenhouse.io/acme/jobs/77"), ("acme", "77"))
        self.assertEqual(greenhouse_ref("https://boards.greenhouse.io/embed/job_app?for=acme&token=9"), ("acme", "9"))
        self.assertIsNone(greenhouse_ref("https://jobs.lever.co/acme/123"))
        self.assertIsNone(greenhouse_ref("https://evil.example/acme/jobs/1"))

    def test_questions(self):
        from applier.prefetch import fetch_questions
        fetch = FakeFetch(GH_FORM)
        qs = fetch_questions({"url": "https://linkedin.com/jobs/1",
                              "apply_url": "https://boards.greenhouse.io/acme/jobs/55"}, fetch)
        self.assertEqual(fetch.urls, [("https://boards-api.greenhouse.io/v1/boards/acme/jobs/55", {"questions": "true"})])
        self.assertEqual([q["type"] for q in qs], ["text", "file", "select", "textarea", "multiselect", "textarea"])
        self.assertEqual(qs[2]["options"], ["Immediate", "1 Month"])
        self.assertIsNone(fetch_questions({"url": "https://jobs.lever.co/acme/1"}, fetch))


class Session:
    def __init__(self, prompts):
        self.missing_prompts = prompts


class QuestionsTests(unittest.TestCase):

    def setUp(self):
        from db.answer_bank_db import AnswerBank
        from db.jobs_db import JobsDB
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / "jobs.db"
        self.db = JobsDB(path=path, user_id=1)
        self.bank = AnswerBank(1, path=path)
        self.flat = {"first_name": "Archit", "full_name": "Archit Aggarwal", "notice_period_label": "1 Month"}
        self.sessions = {}
        self.n = 0

    def job(self, company="Acme", stage="queued", url=None, prompts=None):
        self.n += 1
        jid = self.db.add({"title": f"Engineer {self.n}", "company": company, "location": f"City {self.n}",
                           "url": url or f"https://boards.greenhouse.io/{company.lower()}/jobs/{self.n}",
                           "source": "greenhouse"})
        self.db.transition(jid, "queued", actor="user")
        if stage == "needs_you":
            self._block(jid)
            self.sessions[jid] = Session(prompts or [])
        return jid

    def _block(self, jid):
        with self.db._conn() as c:
            c.execute("UPDATE jobs SET stage='needs_you', blocked_reason='question' WHERE job_id=?", (jid,))

    def collect(self):
        from applier import questions
        return questions.collect(self.db, self.bank, self.flat, self.sessions.get)

    def test_ahead_only_what_nothing_answers(self):
        from applier import questions
        a = self.job()
        questions.prefetch(self.db, FakeFetch(GH_FORM))
        items = self.collect()
        self.assertEqual([i["label"] for i in items], ["Why do you want to join Acme?"])   # notice: profile; name: profile
        self.assertEqual(items[0]["jobs"][0]["job_id"], a)
        self.assertEqual(items[0]["jobs"][0]["kind"], "ahead")

    def test_one_item_for_many_jobs_and_one_answer_for_all(self):
        from applier import questions
        form = {"questions": [{"label": "Do you have a valid passport?", "required": True,
                               "fields": [{"name": "q", "type": "input_text", "values": []}]}]}
        self.job("Acme"), self.job("Globex")
        questions.prefetch(self.db, FakeFetch(form))
        items = self.collect()
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0]["jobs"]), 2)
        questions.answer(items[0], "Yes", self.bank, self.flat, self.sessions.get)
        self.assertEqual(self.collect(), [])
        self.assertEqual(self.bank.resolve("Do you have a valid passport?", "Initech")["answer"], "Yes")

    def test_a_waiting_job_resumes_only_when_all_its_questions_are_answered(self):
        from applier import questions
        prompts = [{"id": 1, "field_key": "passport", "label": "Do you have a valid passport?", "field_type": "text",
                    "options": []},
                   {"id": 2, "field_key": "shifts", "label": "Can you work night shifts?", "field_type": "select",
                    "options": ["Yes", "No"]}]
        jid = self.job(stage="needs_you", prompts=prompts)
        items = {i["label"]: i for i in self.collect()}
        self.assertEqual(items["Do you have a valid passport?"]["waiting"], 1)
        self.assertEqual(questions.answer(items["Do you have a valid passport?"], "Yes", self.bank, self.flat,
                                          self.sessions.get), [])
        items = {i["label"]: i for i in self.collect()}
        resume = questions.answer(items["Can you work night shifts?"], "no", self.bank, self.flat, self.sessions.get)
        self.assertEqual(resume, [(jid, {"passport": "Yes", "shifts": "No"})])

    def test_a_choice_must_be_one_of_the_options(self):
        from applier import questions
        jid = self.job(stage="needs_you", prompts=[{"id": 1, "field_key": "k", "label": "Shift?", "field_type": "select",
                                                    "options": ["Day", "Night"]}])
        item = self.collect()[0]
        with self.assertRaises(ValueError):
            questions.answer(item, "Evening", self.bank, self.flat, self.sessions.get)

    def test_prefetch_reads_each_form_once_a_week(self):
        from applier import questions
        from scraper.sources.base import SourceError
        self.job(), self.job(url="https://jobs.lever.co/acme/1")
        fetch = FakeFetch(error=SourceError("HTTP 404"))
        self.assertEqual(questions.prefetch(self.db, fetch), {"read": 0, "not_readable": 0, "failed": 1})
        self.assertEqual(len(fetch.urls), 1)                     # the Lever job is never asked
        self.assertEqual(questions.prefetch(self.db, fetch)["failed"], 0)   # not again within the week


@unittest.skipUnless(HAVE_FASTAPI, "fastapi + httpx not installed")
class QuestionsHttpTests(unittest.TestCase):

    def setUp(self):
        from core.config import cfg
        import core.auth as auth
        from db.users_db import UsersDB
        from db.settings_db import SettingsDB
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self._saved_settings = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=tmp / "settings.db")
        self._saved = (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.APP_SECRET_KEY,
                       cfg.COOKIE_SECURE, cfg.ALLOW_SIGNUP, UsersDB._instance, auth._serializer)
        cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH = tmp / "jobs.db", tmp / "profile.db"
        cfg.SESSIONS_DIR = tmp / "sessions"
        cfg.SESSIONS_DIR.mkdir()
        cfg.APP_SECRET_KEY, cfg.COOKIE_SECURE, cfg.ALLOW_SIGNUP = "s" * 48, False, False
        UsersDB._instance, auth._serializer = UsersDB(path=tmp / "users.db"), None
        from server.app import create_app
        self.client = TestClient(create_app(ui_dir=tmp / "no-build"), follow_redirects=False)
        self.client.post("/api/auth/signup", json={"email": "alice@example.com", "password": "correct-horse-battery"})

    def tearDown(self):
        from core.config import cfg
        import core.auth as auth
        from db.users_db import UsersDB
        from db.settings_db import SettingsDB
        SettingsDB._instance = self._saved_settings
        (cfg.JOBS_DB_PATH, cfg.PROFILE_DB_PATH, cfg.SESSIONS_DIR, cfg.APP_SECRET_KEY, cfg.COOKIE_SECURE,
         cfg.ALLOW_SIGNUP, UsersDB._instance, auth._serializer) = self._saved
        self.tmp.cleanup()

    def test_list_answer_and_resume(self):
        from db.jobs_db import JobsDB
        db = JobsDB(user_id=1)
        jid = db.add({"title": "Engineer", "company": "Acme", "url": "https://example.com/1", "source": "linkedin"})
        with db._conn() as c:
            c.execute("UPDATE jobs SET stage='needs_you', blocked_reason='question' WHERE job_id=?", (jid,))
        prompts = [{"id": 1, "field_key": "passport", "label": "Do you have a valid passport?",
                    "field_type": "text", "options": []}]
        started = []
        with mock.patch("applier.session.ApplicationSession.load", lambda job_id: Session(prompts)), \
             mock.patch("applier.session.Orchestrator") as orch:
            orch.return_value.run_iter2.side_effect = lambda answers, emit, remember: started.append(answers)
            r = self.client.get("/api/questions")
            self.assertEqual(r.status_code, 200)
            items = r.json()["items"]
            self.assertEqual([i["label"] for i in items], ["Do you have a valid passport?"])
            r = self.client.post("/api/questions/answer", json={"id": items[0]["id"], "answer": "Yes"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["resumed"], [jid])
            self.assertEqual(started, [{"passport": "Yes"}])
            r = self.client.post("/api/questions/answer", json={"id": "nope", "answer": "x"})
            self.assertEqual(r.status_code, 404)

    def test_signed_out_is_refused(self):
        anon = TestClient(self.client.app)
        self.assertEqual(anon.get("/api/questions").status_code, 401)


if __name__ == "__main__":
    unittest.main()
