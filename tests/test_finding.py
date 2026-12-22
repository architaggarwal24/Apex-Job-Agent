# tests/test_finding.py
"""
How jobs are found and judged before any browser opens:

  * dealbreakers (intelligence/dealbreakers.py): blacklist, salary floor, title
    words, work mode, sponsorship, experience gap; each one keeps the job when
    it can't tell; the settings are cleaned and refused when wrong
  * the scorer skips a dealbreaker hit at once, writes no fake AI score and
    never calls the model for it; pre-flight has the same rule for old jobs
  * the AI score's matches and gaps are saved and shown in the detail
  * the score cache: the same listing scored again (a re-post, another source)
    reuses the first score; a different profile or model scores again
  * the same job from two sources is saved once and the other source noted

No network, no model: core.llm.chat_json is a fake.
"""

import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.fernet import Fernet
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())

from intelligence import dealbreakers

PROFILE = {"search_positions": ["Backend Engineer"], "search_locations": ["Bangalore", "Remote"],
           "skills": ["Python", "SQL"],
           "_flat": {"experience_years": "3", "current_role": "Backend Engineer",
                     "search_locations": json.dumps(["Bangalore", "Remote"]), "require_sponsorship": "No"}}


def settings(**kv):
    return lambda key, default="": kv.get(key, default)


def job(title="Backend Engineer", company="Acme", location="Bengaluru, India", description="", salary="",
        url=None, source="linkedin"):
    return {"title": title, "company": company, "location": location, "description": description,
            "salary": salary, "url": url or f"https://example.com/{abs(hash((title, company, location, source)))}",
            "source": source}


class DealbreakerTests(unittest.TestCase):
    flat = PROFILE["_flat"]

    def check(self, j, **kv):
        return dealbreakers.check(j, self.flat, settings(**kv))

    def test_nothing_set_keeps_everything(self):
        self.assertIsNone(self.check(job()))

    def test_blacklist_and_salary_floor(self):
        self.assertIn("blacklist", self.check(job(company="Tata Consultancy Services"), company_blacklist="Tata"))
        self.assertIn("below your floor", self.check(job(salary="₹6-8 LPA"), min_salary_lpa="12"))
        self.assertIsNone(self.check(job(salary="₹10-15 LPA"), min_salary_lpa="12"))     # tops out above
        self.assertIsNone(self.check(job(salary="Not disclosed"), min_salary_lpa="12"))  # can't tell: keep

    def test_title_words_are_whole_words(self):
        self.assertEqual(self.check(job("Sales Engineer"), skip_title_words="sales"), 'title contains "sales"')
        self.assertIsNone(self.check(job("Salesforce Developer"), skip_title_words="sales"))
        self.assertIn("c++", self.check(job("C++ Developer"), skip_title_words="c++"))

    def test_work_mode(self):
        self.assertIn("not remote", self.check(job(location="Pune"), search_work_mode="remote"))
        self.assertIsNone(self.check(job(location="Remote, India"), search_work_mode="remote"))
        self.assertIsNone(self.check(job(location="Bengaluru, KA"), search_work_mode="remote_or_cities"))   # alias of Bangalore
        self.assertIn("not in your places", self.check(job(location="Pune"), search_work_mode="remote_or_cities"))
        self.assertIsNone(self.check(job(location=""), search_work_mode="remote"))           # no location: keep

    def test_sponsorship_only_when_you_need_it(self):
        j = job(description="Note: we are unable to provide visa sponsorship for this role.")
        self.assertIsNone(self.check(j))
        needs = {**self.flat, "require_sponsorship": "Yes"}
        self.assertIn("sponsor", dealbreakers.check(j, needs, settings()))
        self.assertIsNone(dealbreakers.check(job(description="We sponsor visas."), needs, settings()))

    def test_experience_gap(self):
        j = job(description="Requirements: 8+ years of experience building APIs.")
        self.assertIsNone(self.check(j))                                         # off by default
        self.assertIn("8+ years", self.check(j, skip_experience_gap="4"))
        self.assertIsNone(self.check(job(description="3-5 years of experience"), skip_experience_gap="4"))
        unknown = {**self.flat, "experience_years": "0"}                          # unfilled profile: off
        self.assertIsNone(dealbreakers.check(j, unknown, settings(skip_experience_gap="4")))

    def test_required_years(self):
        self.assertEqual(dealbreakers.required_years("Minimum of 6 years’ experience"), 6)
        self.assertEqual(dealbreakers.required_years("5+ yrs"), None)            # no "experience": not read
        self.assertEqual(dealbreakers.required_years("2-4 years of relevant experience; 7 years experience preferred"), 2)

    def test_cleaning_the_settings(self):
        self.assertEqual(dealbreakers.clean_title_words("Sales, intern\nSALES\n"), "sales\nintern")
        self.assertEqual(dealbreakers.clean_work_mode(""), "any")
        self.assertEqual(dealbreakers.clean_gap("4.0"), "4")
        for bad in (lambda: dealbreakers.clean_work_mode("office"), lambda: dealbreakers.clean_gap("-1"),
                    lambda: dealbreakers.clean_gap("lots"), lambda: dealbreakers.clean_title_words("x" * 61)):
            self.assertRaises(ValueError, bad)


class TempJobs(unittest.TestCase):
    def setUp(self):
        from db.jobs_db import JobsDB
        from db.settings_db import SettingsDB
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        saved = SettingsDB._instance
        SettingsDB._instance = SettingsDB(path=d / "settings.db")
        self.addCleanup(lambda: setattr(SettingsDB, "_instance", saved))
        self.settings = SettingsDB._instance
        self.path = d / "jobs.db"
        self.db = JobsDB(path=self.path, user_id=1)

    def add(self, j):
        j["job_id"] = self.db.add(j)
        return j["job_id"]

    def row(self, jid):
        with contextlib.closing(sqlite3.connect(self.path)) as c:
            c.row_factory = sqlite3.Row
            return dict(c.execute("SELECT * FROM jobs WHERE job_id=?", (jid,)).fetchone())


class ScorerDealbreakerTests(TempJobs):

    def test_a_hit_is_skipped_at_once_with_no_fake_score_and_no_model_call(self):
        from intelligence import scorer
        self.settings.write("skip_title_words", "sales")
        self.settings.write("enable_llm_scoring", "true")
        j = job("Sales Engineer")
        self.add(j)
        scorer.prefilter_and_fit([j], PROFILE, self.db)
        with mock.patch("core.llm.chat_json", side_effect=AssertionError("no model call for a dealbreaker")):
            scorer.score_jobs_batch([j], PROFILE, jobs_db=self.db)
        r = self.row(j["job_id"])
        self.assertEqual(r["stage"], "skipped")
        self.assertIsNone(r["ai_score"])
        events = self.db.get_application(j["job_id"])["events"]
        self.assertTrue(any("Dealbreaker: title contains" in json.dumps(e) for e in events))

    def test_preflight_catches_a_job_found_before_the_setting(self):
        from applier import preflight
        j = job("Sales Engineer")
        self.add(j)
        self.settings.write("skip_title_words", "sales")
        r = preflight.run(j, self.db, self.settings, fetch=lambda url: (None, ""))
        self.assertEqual((r.ok, r.rule), (False, "dealbreaker"))


class ScoreDetailAndCacheTests(TempJobs):

    def setUp(self):
        super().setUp()
        self.settings.write("enable_llm_scoring", "true")
        self.calls = 0

    def fake(self, *a, **kw):
        self.calls += 1
        return {"score": 82, "reason": "Good fit", "pros": ["Python", "APIs at scale"], "cons": ["No Kafka"]}

    def test_matches_and_gaps_are_saved_and_shown(self):
        from intelligence import scorer
        j = job()
        self.add(j)
        with mock.patch("core.llm.chat_json", side_effect=self.fake):
            scorer.score_jobs_batch([j], PROFILE, jobs_db=self.db)
        app = self.db.get_application(j["job_id"])
        self.assertEqual(app["score_detail"], {"pros": ["Python", "APIs at scale"], "cons": ["No Kafka"]})
        self.assertEqual(app["ai_score"] if "ai_score" in app else self.row(j["job_id"])["ai_score"], 82)

    def test_a_repost_reuses_the_score(self):
        from intelligence import scorer
        a = job(description="Build APIs in Python.", url="https://boards.example.com/1")
        b = job(description="Build  APIs in python.", url="https://boards.example.com/2-repost", source="naukri",
                location="")
        self.add(a)
        with mock.patch("core.llm.chat_json", side_effect=self.fake):
            scorer.score_jobs_batch([a], PROFILE, jobs_db=self.db)
            b["job_id"] = "fake-not-in-db"                      # merged away; score it as a stand-alone listing
            out = scorer.score_jobs_batch([b], PROFILE, jobs_db=self.db)
        self.assertEqual(self.calls, 1)
        self.assertEqual(out[0]["ai_score"], 82)

    def test_a_different_profile_scores_again(self):
        from intelligence import scorer
        a = job(description="Build APIs.")
        self.add(a)
        other = {**PROFILE, "skills": ["Go"]}
        with mock.patch("core.llm.chat_json", side_effect=self.fake):
            scorer.score_jobs_batch([a], PROFILE, jobs_db=self.db)
            a2 = dict(a, ai_score=None)
            scorer.score_jobs_batch([a2], other, jobs_db=self.db)
        self.assertEqual(self.calls, 2)

    def test_failed_scores_are_not_cached(self):
        from intelligence import scorer
        a = job(description="x")
        self.add(a)
        with mock.patch("core.llm.chat_json", side_effect=RuntimeError("down")):
            scorer.score_jobs_batch([a], PROFILE, jobs_db=self.db)
        self.assertIsNone(self.db.cached_score(scorer.cache_key(a, PROFILE)))


class CrossSourceTests(TempJobs):

    def test_the_same_job_from_two_sources_is_saved_once(self):
        first = self.add(job(source="linkedin", url="https://linkedin.com/jobs/view/1"))
        again = self.db.add(job(source="greenhouse", location="Bangalore", url="https://boards.greenhouse.io/acme/jobs/9"))
        self.assertIsNotNone(first)
        self.assertIsNone(again)
        seen = self.db.get_application(first)["also_seen"]
        self.assertEqual(seen, [{"source": "greenhouse", "url": "https://boards.greenhouse.io/acme/jobs/9"}])

    def test_another_city_is_another_job(self):
        self.add(job(source="linkedin", location="Bengaluru"))
        self.assertIsNotNone(self.db.add(job(source="naukri", location="Pune")))
        self.assertIsNotNone(self.db.add(job(source="lever", location="Remote")))

    def test_same_place(self):
        from db.jobs_db import same_place
        self.assertTrue(same_place("Gurgaon, Haryana", "Gurugram"))
        self.assertTrue(same_place("Remote - India", "Anywhere"))
        self.assertFalse(same_place("Remote", "Mumbai"))


if __name__ == "__main__":
    unittest.main()
