# tests/test_runner_bridge.py
"""
"Bring my logins": runner/bridge.py (the runner's 127.0.0.1 helper: pairing, who may call
it, which cookies it takes, putting them into the Apex browser) and the extension itself
(runner/extension: its pure helpers under Node, and the real popup loaded in a real
headless Chromium copying a LinkedIn login into a running bridge). Nothing leaves this
computer: the browsers here may only reach 127.0.0.1.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runner import bridge as BR                         # noqa: E402
from tests.test_runner_agent import HAVE_CHROMIUM       # noqa: E402

EXT = ROOT / "runner" / "extension"
ORIGIN = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
LINKEDIN = {"name": "li_at", "value": "SESSION-VALUE-123", "domain": ".linkedin.com", "path": "/", "secure": True,
            "httpOnly": True, "sameSite": "no_restriction", "hostOnly": False, "expirationDate": time.time() + 86400}


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


class CookieTests(unittest.TestCase):
    def test_only_job_sites(self):
        self.assertEqual(BR.login_domain("www.linkedin.com"), "linkedin.com")
        self.assertEqual(BR.login_domain(".acme.wd5.myworkdayjobs.com"), "myworkdayjobs.com")
        for bad in ("google.com", "accounts.google.com", "evillinkedin.com", "linkedin.com.evil.io", ""):
            self.assertIsNone(BR.login_domain(bad), bad)

    def test_the_shape_playwright_wants(self):
        c = BR.clean_cookie(LINKEDIN)
        self.assertEqual((c["name"], c["domain"], c["sameSite"], c["secure"], c["httpOnly"]), ("li_at", ".linkedin.com", "None", True, True))
        self.assertGreater(c["expires"], time.time())
        lax = BR.clean_cookie({**LINKEDIN, "sameSite": "lax", "secure": False, "expirationDate": 5})
        self.assertEqual((lax["sameSite"], lax["secure"], "expires" in lax), ("Lax", False, False), "an expired date makes it a session cookie")
        host = BR.clean_cookie({**LINKEDIN, "domain": "www.naukri.com", "hostOnly": True})
        self.assertEqual(host["domain"], "www.naukri.com")
        for bad in ({**LINKEDIN, "domain": "google.com"}, {**LINKEDIN, "value": "x" * (BR.MAX_VALUE + 1)},
                    {**LINKEDIN, "name": "bad name"}, {**LINKEDIN, "name": ""}, "li_at=1", None):
            self.assertIsNone(BR.clean_cookie(bad))


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = Clock()
        self.b = BR.LoginBridge(Path(self.tmp.name), clock=self.clock)

    def test_a_code_is_traded_once_for_a_key(self):
        self.assertFalse(self.b.paired())
        self.assertIsNone(self.b.pair("123456"), "no code yet")
        code = self.b.new_code()
        self.assertRegex(code, r"^\d{6}$")
        self.assertIsNone(self.b.pair("000000" if code != "000000" else "111111"))
        key = self.b.pair(f" {code} ")
        self.assertTrue(key and self.b.paired() and self.b.check_key(key))
        self.assertIsNone(self.b.pair(code), "a code works once")
        self.assertFalse(self.b.check_key("guess"))
        self.assertNotIn(key, (Path(self.tmp.name) / "bridge.json").read_text(), "only the key's hash is kept")
        if os.name == "posix":
            self.assertEqual((Path(self.tmp.name) / "bridge.json").stat().st_mode & 0o777, 0o600)

    def test_an_old_code_does_not_work(self):
        code = self.b.new_code()
        self.clock.t += BR.CODE_TTL + 1
        self.assertIsNone(self.b.pair(code))

    def test_what_arrives_waits_for_a_browser_then_goes_in(self):
        self.b.accept({"cookies": [LINKEDIN, {**LINKEDIN, "domain": ".google.com", "name": "SID"}], "from": "Chrome"})
        self.assertEqual(self.b.apply(None), 0)
        pending = json.loads(self.b.pending_file.read_text())
        self.assertEqual([c["name"] for c in pending], ["li_at"], "google.com's cookie was never kept")
        if os.name == "posix":
            self.assertEqual(self.b.pending_file.stat().st_mode & 0o777, 0o600)

        class Ctx:
            added = []

            def add_cookies(self, cookies):
                self.added.extend(cookies)
        ctx = Ctx()
        self.assertEqual(self.b.apply(ctx), 1)
        self.assertEqual(ctx.added[0]["value"], "SESSION-VALUE-123")
        self.assertFalse(self.b.pending_file.exists())
        self.assertEqual(self.b.apply(ctx), 0)

    def test_one_bad_cookie_does_not_lose_the_rest(self):
        class Picky:
            added = []

            def add_cookies(self, cookies):
                if any(c["name"] == "bad" for c in cookies):
                    raise ValueError("Invalid cookie")
                self.added.extend(cookies)
        self.b.accept({"cookies": [LINKEDIN, {**LINKEDIN, "name": "bad"}, {**LINKEDIN, "name": "JSESSIONID"}]})
        ctx = Picky()
        self.assertEqual(self.b.apply(ctx), 2)
        self.assertEqual(sorted(c["name"] for c in ctx.added), ["JSESSIONID", "li_at"])


def req(url, method="GET", body=None, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    r = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b = BR.LoginBridge(Path(self.tmp.name), port=0).start()
        self.addCleanup(self.b.stop)
        self.url = f"http://127.0.0.1:{self.b.port}"
        self.ext = {"Origin": ORIGIN}

    def pair(self):
        code = self.b.new_code()
        s, body, _ = req(self.url + "/apex/pair", "POST", {"code": code}, self.ext)
        self.assertEqual(s, 200)
        return body["key"]

    def test_only_on_this_computer(self):
        self.assertEqual(self.b.httpd.server_address[0], "127.0.0.1")

    def test_a_web_page_gets_nothing(self):
        for origin in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://evil.example"}, {"Origin": "null"}):
            self.assertEqual(req(self.url + "/apex/ping", headers=origin)[0], 403)
        self.assertEqual(req(self.url + "/apex/ping", headers={"Sec-Fetch-Site": "none"})[0], 200, "an extension's GET has no Origin")
        for origin in ({}, {"Sec-Fetch-Site": "none"}):
            self.assertEqual(req(self.url + "/apex/pair", "POST", {"code": "1"}, origin)[0], 403, "a POST must say it is the extension")
            s, _, h = req(self.url + "/apex/logins", "POST", {"cookies": [LINKEDIN]}, origin)
            self.assertEqual(s, 403)
            self.assertNotIn("Access-Control-Allow-Origin", h)
        s, _, h = req(self.url + "/apex/logins", "OPTIONS", headers={"Origin": "https://evil.example"})
        self.assertEqual(s, 403)

    def test_the_extension_pairs_then_sends(self):
        s, body, h = req(self.url + "/apex/ping", headers=self.ext)
        self.assertEqual((s, body["paired"], h.get("Access-Control-Allow-Origin")), (200, False, ORIGIN))
        self.assertEqual(req(self.url + "/apex/pair", "POST", {"code": "nope"}, self.ext)[0], 403)
        self.assertEqual(req(self.url + "/apex/logins", "POST", {"cookies": [LINKEDIN]}, self.ext)[0], 401, "not before pairing")
        key = self.pair()
        self.assertEqual(req(self.url + "/apex/logins", "POST", {"cookies": [LINKEDIN]}, {**self.ext, "X-Apex-Key": "wrong"})[0], 401)
        s, body, _ = req(self.url + "/apex/logins", "POST", {"cookies": [LINKEDIN, {**LINKEDIN, "domain": "mail.google.com"}], "from": "Edge"},
                         {**self.ext, "X-Apex-Key": key})
        self.assertEqual((s, body), (200, {"accepted": 1, "dropped": 1, "sites": ["linkedin.com"]}))
        s, _, h = req(self.url + "/apex/logins", "OPTIONS", headers={**self.ext, "Access-Control-Request-Headers": "x-apex-key"})
        self.assertEqual((s, h.get("Access-Control-Allow-Origin")), (204, ORIGIN))

    def test_limits(self):
        key = self.pair()
        hdr = {**self.ext, "X-Apex-Key": key}
        try:                                                   # refused before it is read: 413, or the line is cut
            self.assertEqual(req(self.url + "/apex/logins", "POST", b"x" * (BR.MAX_BODY + 1), hdr)[0], 413)
        except (urllib.error.URLError, ConnectionError):         # Windows resets the line while the reply is read
            pass
        self.assertEqual(self.b.received, 0)
        self.assertEqual(req(self.url + "/apex/logins", "POST", b"not json", hdr)[0], 400)
        self.assertEqual(req(self.url + "/apex/logins", "POST", {"cookies": "li_at"}, hdr)[0], 400)

    def test_the_values_are_never_logged(self):
        key = self.pair()
        with self.assertLogs("runner.bridge", "INFO") as logs:
            req(self.url + "/apex/logins", "POST", {"cookies": [LINKEDIN]}, {**self.ext, "X-Apex-Key": key})
        self.assertNotIn("SESSION-VALUE-123", "\n".join(logs.output))
        self.assertNotIn(key, "\n".join(logs.output))


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class ExtensionHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "logins.mjs").write_text((EXT / "logins.js").read_text(encoding="utf-8"), encoding="utf-8")
            (tmp / "check.mjs").write_text((ROOT / "tests" / "fixtures" / "bring_logins_check.mjs").read_text(encoding="utf-8"), encoding="utf-8")
            r = subprocess.run(["node", str(tmp / "check.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r.returncode != 0:
            raise AssertionError(r.stderr[-2000:])
        cls.o = json.loads(r.stdout)

    def test_the_same_sites_as_the_runner(self):
        self.assertEqual(self.o["sites"], list(BR.LOGIN_DOMAINS))
        manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["host_permissions"], [f"*://*.{d}/*" for d in BR.LOGIN_DOMAINS] + ["http://127.0.0.1/*"])
        self.assertEqual(sorted(manifest["permissions"]), ["cookies", "storage"])
        self.assertEqual(manifest["manifest_version"], 3)

    def test_grouping(self):
        self.assertEqual(self.o["site"], ["linkedin.com", "myworkdayjobs.com", None, None])
        self.assertEqual(self.o["groups"], {"linkedin.com": 2, "naukri.com": 1})
        self.assertEqual(self.o["workday"], ["Workday", ["myworkdayjobs.com", "myworkday.com", "workday.com"], 0])
        self.assertEqual(self.o["collected"], 2, "the same cookie from two queries is sent once")
        self.assertEqual(self.o["names"], ["Edge", "Opera", "Firefox", "Chrome"])

    def test_the_popup_talks_to_this_computer_only(self):
        src = (EXT / "popup.js").read_text(encoding="utf-8") + (EXT / "logins.js").read_text(encoding="utf-8")
        import re
        self.assertEqual(sorted(set(re.findall(r"https?://[^\s'\"`]+", src))), ["http://127.0.0.1:47821"])
        self.assertIn(f"{BR.PORT}", src)


def pin_extension_id(manifest: dict) -> str:
    """Give an unpacked copy a "key", so its id is the same on every OS (Chromium derives an
    unpacked extension's id from its folder path otherwise, hashed differently on Windows)."""
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    der = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    manifest["key"] = base64.b64encode(der).decode()
    return "".join("abcdefghijklmnop"[int(c, 16)] for c in hashlib.sha256(der).hexdigest()[:32])


@unittest.skipUnless(HAVE_CHROMIUM, "no usable Chromium for Playwright")
class RealExtensionTests(unittest.TestCase):
    """Your everyday browser (a Chromium profile with a LinkedIn login and the extension) ->
    the bridge -> the runner's Apex browser."""

    def test_the_popup_pairs_and_copies_the_linkedin_login_into_the_apex_profile(self):
        from playwright.sync_api import sync_playwright
        from runner import runner as R
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ext = d / "apex-ext"
            shutil.copytree(EXT, ext)
            port_bridge = BR.LoginBridge(d / "runner-home", port=0).start()
            self.addCleanup(port_bridge.stop)
            for f in ("logins.js", "popup.js"):                   # point the copy at this test's bridge
                p = ext / f
                p.write_text(p.read_text(encoding="utf-8").replace(f"127.0.0.1:{BR.PORT}", f"127.0.0.1:{port_bridge.port}"),
                             encoding="utf-8")
            mf = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
            ext_id = pin_extension_id(mf)
            (ext / "manifest.json").write_text(json.dumps(mf), encoding="utf-8")
            code = port_bridge.new_code()
            with sync_playwright() as pw:
                everyday = pw.chromium.launch_persistent_context(
                    str(d / "everyday"), channel="chromium", headless=True,
                    args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}", "--disable-component-update",
                          "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"])
                try:
                    everyday.add_cookies([{"name": "li_at", "value": "SESSION-VALUE-123", "domain": ".linkedin.com", "path": "/",
                                           "secure": True, "httpOnly": True, "sameSite": "None", "expires": time.time() + 86400},
                                          {"name": "SID", "value": "GOOGLE", "domain": ".google.com", "path": "/"}])
                    popup = everyday.new_page()
                    popup.goto(f"chrome-extension://{ext_id}/popup.html")
                    try:
                        popup.wait_for_selector("#pair:not([hidden])", timeout=8000)
                    except Exception:
                        raise AssertionError([popup.locator(x).is_visible() for x in ("#no-runner", "#pair", "#copy")])
                    popup.fill("#code", f"{code[:3]} {code[3:]}")
                    popup.click("#pair-form button")
                    popup.wait_for_selector("#copy:not([hidden])")
                    li = popup.locator("#sites li", has_text="LinkedIn")
                    self.assertIn("logged in", li.inner_text())
                    self.assertIn("not logged in here", popup.locator("#sites li", has_text="Naukri").inner_text())
                    popup.click("#go")
                    popup.wait_for_selector("#done:not(:empty)")
                    self.assertIn("linkedin.com", popup.inner_text("#done"))
                finally:
                    everyday.close()
            with R.launch(d / "apex-profile", headless=True) as apex:          # the runner's own browser
                self.assertEqual(port_bridge.apply(apex), 1)
                got = {c["name"]: c for c in apex.cookies("https://www.linkedin.com/")}
                self.assertEqual(got["li_at"]["value"], "SESSION-VALUE-123")
                self.assertEqual(apex.cookies("https://www.google.com/"), [], "never anything but job sites")
            self.assertIn("gecko", mf["browser_specific_settings"], "Firefox can load it too")


if __name__ == "__main__":
    unittest.main()


from tests import test_runner_client as TRC               # noqa: E402


class RunnerUsesTheBridgeTests(TRC.Base):
    def test_logins_go_into_the_browser_when_it_opens_and_wait_while_it_is_closed(self):
        seen = []

        class Bridge:
            def apply(self, ctx):
                seen.append(ctx)
                return 0
        self.queue(TRC.make_task())
        self.run_until_result(self.runner(bridge=Bridge()))
        opened = self.browser.contexts[0]
        self.assertIn(None, seen, "between tasks, with no browser open: kept for later")
        self.assertIn(opened, seen, "as soon as the browser opens: put in")
        self.assertLess(seen.index(None), seen.index(opened))
