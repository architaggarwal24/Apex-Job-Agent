"""
tests/test_origin.py - where an application may be filled in (applier/origin.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from applier import origin as O  # noqa: E402

JOB = {"url": "https://boards.greenhouse.io/acme/jobs/1", "listing_url": "https://www.linkedin.com/jobs/view/9",
       "company": "Acme Technologies Pvt Ltd"}


class SiteTests(unittest.TestCase):
    def test_site_of(self):
        self.assertEqual(O.site_of("boards.greenhouse.io"), "greenhouse.io")
        self.assertEqual(O.site_of("jobs.tata.co.in"), "tata.co.in")
        self.assertEqual(O.site_of("ACME.COM."), "acme.com")

    def test_only_web_addresses(self):
        for good in ("https://a.com/x", "http://a.com"):
            self.assertTrue(O.is_web_url(good), good)
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "data:text/html,x", "a.com/x", "", None, "https://"):
            self.assertFalse(O.is_web_url(bad), bad)


class LandingTests(unittest.TestCase):
    def ok(self, url, job=JOB):
        return O.landing_problem(url, job) is None

    def test_the_form_the_listing_and_known_application_sites(self):
        self.assertTrue(self.ok("https://boards.greenhouse.io/acme/jobs/1#app"))
        self.assertTrue(self.ok("https://job-boards.greenhouse.io/acme/jobs/1"))
        self.assertTrue(self.ok("https://www.linkedin.com/jobs/view/9/apply"))
        self.assertTrue(self.ok("https://acme.wd3.myworkdayjobs.com/External/job/1"))
        self.assertTrue(self.ok("https://jobs.lever.co/acme/1/apply"))

    def test_the_companys_own_site(self):
        for url in ("https://acme.com/careers", "https://careers.acme.in/apply", "https://acmecareers.com/1",
                    "https://acme-jobs.io/1", "https://acmetechnologies.com/jobs"):
            self.assertTrue(self.ok(url), url)

    def test_anything_else_is_refused_and_says_where_it_went(self):
        for url in ("https://acme-careers-portal-login.com/apply", "https://evil.example/acme",
                    "https://greenhouse.io.evil.example/x", "https://notgreenhouse.io/x", "https://apply-acme.net/1"):
            problem = O.landing_problem(url, JOB)
            self.assertIsNotNone(problem, url)
            self.assertIn(O.host_of(url), problem)
            self.assertIn("nothing was filled in", problem)

    def test_a_page_that_is_not_on_the_web(self):
        self.assertIn("not a web address", O.landing_problem("chrome-error://chromewebdata/", JOB))

    def test_a_company_name_made_only_of_noise_words_matches_nothing(self):
        job = {"url": "https://jobs.lever.co/x/1", "company": "The Technologies Group Ltd"}
        self.assertIsNotNone(O.landing_problem("https://technologies.com/apply", job))
        self.assertIsNotNone(O.landing_problem("https://group.com/apply", {**job, "company": ""}))


class SameListAsTheAgentTests(unittest.TestCase):
    def test_the_browser_agent_uses_these_sites(self):
        from runner import agent as A
        self.assertIs(A.KNOWN_DOMAINS, O.KNOWN_APPLY_SITES)
        self.assertEqual(A.site_of("jobs.tata.co.in"), "tata.co.in")


if __name__ == "__main__":
    unittest.main()
