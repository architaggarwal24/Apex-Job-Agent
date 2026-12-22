# tests/test_formgym.py
"""
The form test set (applier/formgym.py, tests/forms/cases.json): every case is
filled in a real headless Chromium and must score at least its min_score and
leave exactly its expected questions for you. Also checks Workday's list
buttons are read as questions and that no password field is ever typed into.

Skips itself when Playwright has no usable Chromium (like tests/test_adapters).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from applier import formgym


def _browser():
    try:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        return pw, pw.chromium.launch()
    except Exception as e:                       # no browser installed: skip, as the adapter tests do
        return None, e


class FormGymTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._pw, cls._browser = _browser()
        if cls._pw is None:
            raise unittest.SkipTest(f"no usable Chromium for Playwright ({type(cls._browser).__name__})")

    @classmethod
    def tearDownClass(cls):
        cls._browser.close()
        cls._pw.stop()

    def test_every_case_scores_its_minimum(self):
        results = formgym.run_all(browser=self._browser)
        cases = {c["name"]: c for c in formgym.load_cases()}
        for r in results:
            with self.subTest(case=r["name"]):
                self.assertGreaterEqual(r["score"], cases[r["name"]]["min_score"], r["wrong"])
                self.assertTrue(r["missing_ok"], f"asked about {r['missing']}")

    def test_workday_list_buttons_are_questions(self):
        from applier import workday
        page = self._browser.new_page()
        try:
            page.goto((formgym.ROOT / "tests/forms/workday_my_information.html").resolve().as_uri())
            found = {c["label"]: c for c in workday.listbox_controls(page)}
            self.assertEqual(set(found), {"Phone Device Type", "How Did You Hear About Us?", "What is your notice period?",
                                          "Are you legally authorized to work in India?", "Please select your veteran status"})
            self.assertTrue(found["Phone Device Type"]["required"])
            self.assertFalse(found["Please select your veteran status"]["required"])
            self.assertFalse(workday.is_signin(page))
            self.assertIsNotNone(workday.next_button(page))
            self.assertIsNone(workday.next_button(page, want_submit=True))
        finally:
            page.close()

    def test_a_password_is_never_typed(self):
        from applier import form_filler, workday
        from applier.form_analyzer import FormField
        page = self._browser.new_page()
        try:
            page.set_content('<form><label for="e">Email</label><input id="e" type="email">'
                             '<label for="p">Password</label><input id="p" type="password"></form>')
            self.assertTrue(workday.is_signin(page))
            f = FormField(label="Password", field_key="password", selector="#p", field_type="text", options=[],
                          is_required=True, db_value="hunter2", needs_manual=False, placeholder="")
            self.assertFalse(form_filler._fill_one(page, f))
            self.assertEqual(page.input_value("#p"), "")
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
