# tests/test_runner_browsers.py
"""
The browser picker for the runner: applier/browser_choice.py (what may be chosen and
reported), runner/browsers.py (finding the browsers on a Windows / Mac / Linux computer
through a fake Probe, the Chromium check, which one to open) and the hub's side
(hello stores the report per token and user; the config comes from the settings).
Nothing here launches a browser or touches the network.
"""

import os
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from applier import browser_choice as bc                  # noqa: E402
from applier.runner_hub import RunnerError, RunnerHub      # noqa: E402
from db.runner_db import RunnerTokenStore                 # noqa: E402
from runner import browsers as B                          # noqa: E402
from runner import runner as R                            # noqa: E402


class FakeProbe(B.Probe):
    """A computer made of dicts: files, folders, registry values, plists, commands."""

    def __init__(self, os_name, files=(), dirs=None, reg=None, plists=None, which=None, run=None, env=None, real=None):
        self.os = os_name
        self.files = set(files)
        self.dirs = dirs or {}
        self.reg = reg or {}
        self.plists = plists or {}
        self._which = which or {}
        self._run = run or {}
        self.env = env or {"PROGRAMFILES": r"C:\Program Files", "PROGRAMFILES(X86)": r"C:\Program Files (x86)",
                           "LOCALAPPDATA": r"C:\Users\p\AppData\Local"}
        self.home = Path("/Users/p") if os_name == "macos" else Path("/home/p")
        self.real = real or {}

    def exists(self, p):
        p = str(p)
        return p in self.files or p in self.dirs

    def is_file(self, p):
        return str(p) in self.files

    def listdir(self, p):
        return sorted(self.dirs.get(str(p), []))

    def realpath(self, p):
        return self.real.get(p, p)

    def which(self, name):
        return self._which.get(name)

    def read_plist(self, p):
        return self.plists.get(str(p))

    def run(self, cmd):
        return self._run.get(" ".join(cmd), "")

    def reg_subkeys(self, hive, key):
        prefix = f"{hive}\\{key}\\"
        return sorted({k[len(prefix):].split("\\")[0] for k in self.reg if k.startswith(prefix)})

    def reg_value(self, hive, key, name=""):
        return self.reg.get(f"{hive}\\{key}", {}).get(name)


CLIENTS = r"SOFTWARE\Clients\StartMenuInternet"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OPERA_L = r"C:\Users\p\AppData\Local\Programs\Opera\launcher.exe"
OPERA = r"C:\Users\p\AppData\Local\Programs\Opera\opera.exe"
FIREFOX = r"C:\Program Files\Mozilla Firefox\firefox.exe"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def windows(default_progid="ChromeHTML", extra_files=(), extra_reg=None):
    reg = {
        f"HKLM\\{CLIENTS}\\Google Chrome\\shell\\open\\command": {"": f'"{CHROME}"'},
        f"HKCU\\{CLIENTS}\\OperaStable\\shell\\open\\command": {"": f'"{OPERA_L}" --single-argument %1'},
        f"HKLM\\{CLIENTS}\\FIREFOX.EXE\\shell\\open\\command": {"": f'"{FIREFOX}"'},
        r"HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice": {"ProgId": default_progid},
        r"HKCR\ChromeHTML\shell\open\command": {"": f'"{CHROME}" --single-argument %1'},
        r"HKCR\FirefoxURL-308046B0AF4A39CB\shell\open\command": {"": f'"{FIREFOX}" -osint -url "%1"'},
        **(extra_reg or {}),
    }
    return FakeProbe("windows", files={CHROME, OPERA_L, OPERA, FIREFOX, EDGE, *extra_files}, reg=reg)


class ChoiceTests(unittest.TestCase):
    def test_choices(self):
        self.assertEqual(bc.CHOICES, ("default", "chrome", "edge", "opera", "brave", "dia", "comet", "custom"))
        self.assertEqual(bc.clean_choice(" Edge "), "edge")
        for bad in ("firefox", "safari", "", "chrome; rm"):
            with self.assertRaises(ValueError):
                bc.clean_choice(bad)

    def test_paths(self):
        self.assertEqual(bc.clean_path('  "C:\\Apps\\Thorium\\thorium.exe"  '), "C:\\Apps\\Thorium\\thorium.exe")
        self.assertEqual(bc.clean_path(""), "")
        for bad in ("a\nb", "x" * 401, "a\x00b"):
            with self.assertRaises(ValueError):
                bc.clean_path(bad)

    def test_not_chromium_by_name_whole_words_only(self):
        self.assertEqual(bc.not_chromium(FIREFOX), "Firefox")
        self.assertEqual(bc.not_chromium("/Applications/Zen Browser.app"), "Zen")
        self.assertEqual(bc.not_chromium("com.apple.Safari"), "Safari")
        self.assertIsNone(bc.not_chromium(r"C:\Users\citizen\Apps\thorium.exe"))
        self.assertIsNone(bc.not_chromium(CHROME))
        self.assertIn("cannot drive it", bc.explain_not_chromium("Firefox"))

    def test_a_report_keeps_only_the_shape_the_picker_reads(self):
        r = bc.clean_report({"os": "windows", "found": ["edge", "firefox", "chrome", "chrome"],
                             "default": {"id": None, "name": "Firefox\n" + "x" * 100, "drivable": 0, "extra": 1},
                             "custom": {"path": r"C:\a.exe", "verdict": "unknown", "reason": "r" * 500}, "paths": ["C:\\secret"]})
        self.assertEqual(r["found"], ["chrome", "edge"])
        self.assertEqual(set(r), {"os", "found", "default", "custom"})
        self.assertEqual((r["default"]["drivable"], len(r["default"]["name"]), "\n" in r["default"]["name"]), (False, 60, False))
        self.assertEqual(len(r["custom"]["reason"]), 200)
        for bad in (None, [], {"os": "amiga"}, {"os": "linux", "found": "chrome"}, {"os": "linux", "default": {"id": "firefox"}},
                    {"os": "linux", "custom": {"path": "x", "verdict": "maybe"}}, {"os": "linux", "custom": {"path": "a\nb", "verdict": "yes"}}):
            with self.assertRaises(ValueError, msg=bad):
                bc.clean_report(bad)


class WindowsTests(unittest.TestCase):
    def test_found_through_the_registry_and_the_usual_folders(self):
        p = windows()
        self.assertEqual(B.find_installed(p), {"chrome": CHROME, "edge": EDGE, "opera": OPERA})   # Opera: opera.exe, not the launcher

    def test_a_stable_build_wins_over_beta(self):
        beta = r"C:\Program Files\Google\Chrome Beta\Application\chrome.exe"
        p = windows(extra_files={beta}, extra_reg={f"HKCU\\{CLIENTS}\\Google Chrome Beta\\shell\\open\\command": {"": f'"{beta}"'}})
        self.assertEqual(B.find_installed(p)["chrome"], CHROME)

    def test_the_default_browser(self):
        p = windows()
        self.assertEqual(B.system_default(p, B.find_installed(p)), {"id": "chrome", "name": "Google Chrome", "path": CHROME, "drivable": True})
        p = windows("FirefoxURL-308046B0AF4A39CB")
        self.assertEqual(B.system_default(p, B.find_installed(p)), {"id": None, "name": "Firefox", "path": None, "drivable": False})
        p = windows(None)
        self.assertIsNone(B.system_default(p, {}))

    def test_the_chromium_check(self):
        thor = r"C:\Apps\Thorium\thorium.exe"
        p = FakeProbe("windows", files={thor, r"C:\Apps\Thorium\120.0.6099.0\icudtl.dat", FIREFOX,
                                        r"C:\Program Files\Mozilla Firefox\omni.ja", r"C:\Apps\odd.exe"},
                      dirs={r"C:\Apps\Thorium": ["120.0.6099.0", "thorium.exe"]})
        self.assertEqual(B.chromium_verdict(thor, p), ("yes", "Chromium-based", thor))
        self.assertEqual(B.chromium_verdict(FIREFOX, p)[0], "no")
        self.assertEqual(B.chromium_verdict(r"C:\Apps\Floorp\floorp.exe", p)[0], "no")
        self.assertEqual(B.chromium_verdict(r"C:\Apps\missing.exe", p)[:2], ("no", "That program was not found on this computer"))
        self.assertEqual(B.chromium_verdict(r"C:\Apps\odd.exe", p)[0], "unknown")


MAC_APPS = {"/Applications": ["Dia.app", "Firefox.app", "Google Chrome.app", "Notes.app"]}


def mac(handler=None):
    plists = {
        "/Applications/Google Chrome.app/Contents/Info.plist": {"CFBundleIdentifier": "com.google.Chrome", "CFBundleExecutable": "Google Chrome", "CFBundleName": "Chrome"},
        "/Applications/Dia.app/Contents/Info.plist": {"CFBundleIdentifier": "company.thebrowser.dia", "CFBundleExecutable": "Dia", "CFBundleName": "Dia"},
        "/Applications/Firefox.app/Contents/Info.plist": {"CFBundleIdentifier": "org.mozilla.firefox", "CFBundleExecutable": "firefox", "CFBundleName": "Firefox"},
    }
    if handler:
        plists[f"/Users/p/{B.MAC_LS}"] = {"LSHandlers": [{"LSHandlerURLScheme": "mailto", "LSHandlerRoleAll": "com.apple.mail"},
                                                          {"LSHandlerURLScheme": "https", "LSHandlerRoleAll": handler}]}
    files = {"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Dia.app/Contents/MacOS/Dia",
             "/Applications/Firefox.app/Contents/MacOS/firefox"}
    return FakeProbe("macos", files=files, dirs=MAC_APPS, plists=plists)


class MacTests(unittest.TestCase):
    def test_found_by_bundle(self):
        self.assertEqual(B.find_installed(mac()), {"chrome": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                                                   "dia": "/Applications/Dia.app/Contents/MacOS/Dia"})

    def test_the_default_browser(self):
        p = mac("company.thebrowser.dia")
        self.assertEqual(B.system_default(p, B.find_installed(p))["id"], "dia")
        p = mac("org.mozilla.firefox")
        self.assertEqual(B.system_default(p, B.find_installed(p)), {"id": None, "name": "Firefox", "path": None, "drivable": False})
        p = mac()                                             # never chosen: Safari
        self.assertEqual(B.system_default(p, B.find_installed(p))["name"], "Safari")

    def test_an_app_bundle_you_name(self):
        p = mac()
        p.plists["/Applications/Thorium.app/Contents/Info.plist"] = {"CFBundleExecutable": "Thorium"}
        p.files.add("/Applications/Thorium.app/Contents/MacOS/Thorium")
        p.dirs["/Applications/Thorium.app/Contents/Frameworks"] = ["Thorium Framework.framework"]
        self.assertEqual(B.chromium_verdict("/Applications/Thorium.app", p),
                         ("yes", "Chromium-based", "/Applications/Thorium.app/Contents/MacOS/Thorium"))
        self.assertEqual(B.chromium_verdict("/Applications/Firefox.app", p)[0], "no")


class LinuxTests(unittest.TestCase):
    def test_commands_and_the_default(self):
        p = FakeProbe("linux", which={"google-chrome": "/usr/bin/google-chrome", "brave-browser": "/usr/bin/brave-browser"},
                      run={"xdg-settings get default-web-browser": "firefox_firefox.desktop"})
        found = B.find_installed(p)
        self.assertEqual(found, {"chrome": "/usr/bin/google-chrome", "brave": "/usr/bin/brave-browser"})
        self.assertEqual(B.system_default(p, found)["name"], "Firefox")
        p._run["xdg-settings get default-web-browser"] = "brave-browser.desktop"
        self.assertEqual(B.system_default(p, found)["path"], "/usr/bin/brave-browser")


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.p = windows()
        self.found = B.find_installed(self.p)
        self.default = B.system_default(self.p, self.found)

    def test_what_you_picked_when_it_is_there(self):
        r = B.resolve("edge", "", self.found, self.default, self.p)
        self.assertEqual((r["id"], r["exe"], r["note"]), ("edge", EDGE, ""))
        self.assertEqual(B.resolve("default", "", self.found, self.default, self.p)["exe"], CHROME)

    def test_a_browser_that_is_not_installed_falls_back_with_a_note(self):
        r = B.resolve("brave", "", self.found, self.default, self.p)
        self.assertEqual((r["id"], r["note"]), ("chrome", "Brave is not installed on this computer - using Google Chrome"))

    def test_a_default_that_cannot_be_driven(self):
        p = windows("FirefoxURL-308046B0AF4A39CB")
        found = B.find_installed(p)
        r = B.resolve("default", "", found, B.system_default(p, found), p)
        self.assertEqual((r["id"], r["note"]), ("chrome", "Your default browser (Firefox) cannot be driven by the agent - using Google Chrome"))

    def test_nothing_installed_means_the_built_in_chromium(self):
        p = FakeProbe("windows")
        r = B.resolve("chrome", "", {}, None, p)
        self.assertEqual((r["id"], r["exe"]), ("builtin", None))
        self.assertIn("using the built-in Chromium", r["note"])

    def test_your_own_browser(self):
        r = B.resolve("custom", FIREFOX, self.found, self.default, self.p)
        self.assertEqual(r["id"], "chrome")
        self.assertIn("Firefox is not Chromium-based", r["note"])
        odd = r"C:\Apps\odd.exe"
        self.p.files.add(odd)
        r = B.resolve("custom", odd, self.found, self.default, self.p)
        self.assertEqual((r["id"], r["exe"], r["note"]), ("custom", odd, ""))     # "unknown": it is tried

    def test_a_profile_per_browser(self):
        base = Path("/home/p/.apex_runner/profile")
        self.assertEqual(B.profile_dir(base, {"id": "edge", "exe": EDGE}), Path("/home/p/.apex_runner/profiles/edge"))
        self.assertEqual(B.profile_dir(base, B.BUILTIN), base)
        a = B.profile_dir(base, {"id": "custom", "exe": "/a"})
        self.assertNotEqual(a, B.profile_dir(base, {"id": "custom", "exe": "/b"}))
        self.assertTrue(a.name.startswith("custom-"))

    def test_the_report_names_no_path_but_the_one_you_typed(self):
        rep = B.report(self.p, "custom", r"C:\Apps\mine.exe")
        self.assertEqual(rep["found"], ["chrome", "edge", "opera"])
        self.assertEqual(rep["default"], {"id": "chrome", "name": "Google Chrome", "drivable": True})
        flat = str(rep)
        for p in (CHROME, EDGE, OPERA):
            self.assertNotIn(p.replace("\\", "\\\\"), flat)
            self.assertNotIn(p, flat)
        self.assertEqual(rep["custom"]["path"], r"C:\Apps\mine.exe")
        self.assertEqual(bc.clean_report(rep)["found"], ["chrome", "edge", "opera"])
        self.assertIsNone(B.report(self.p)["custom"])


class HubTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "jobs.db"
        self.values = {}
        read = lambda k, d="": self.values.get(k, d)
        self.hub = RunnerHub(1, self.path, settings_reader=read)
        self.tok = RunnerTokenStore(1, self.path).create("laptop")
        self.other = RunnerTokenStore(2, self.path).create("bob's")

    def test_the_config_comes_from_the_settings(self):
        self.assertEqual(self.hub.browser_config(), {"choice": "default", "path": ""})
        self.values.update(runner_browser="edge", runner_browser_path="C:\\x.exe")
        self.assertEqual(self.hub.browser_config(), {"choice": "edge", "path": ""}, "the path only goes with custom")
        self.values["runner_browser"] = "custom"
        self.assertEqual(self.hub.browser_config(), {"choice": "custom", "path": "C:\\x.exe"})
        self.values["runner_browser"] = "netscape"
        self.assertEqual(self.hub.browser_config()["choice"], "default")

    def test_hello_stores_the_report_on_this_users_token_only(self):
        rep = {"os": "windows", "found": ["chrome"], "default": {"id": "chrome", "name": "Google Chrome", "drivable": True}, "custom": None}
        self.assertEqual(self.hub.hello(self.tok["id"], rep), {"browser": {"choice": "default", "path": ""}})
        mine = RunnerTokenStore(1, self.path).list()
        self.assertEqual(mine[0]["browsers"], rep)
        self.hub.hello(self.other["id"], {**rep, "found": ["edge"]})             # not this user's token: nothing changes
        self.assertIsNone(RunnerTokenStore(2, self.path).list()[0]["browsers"])
        with self.assertRaises(RunnerError):
            self.hub.hello(self.tok["id"], {"os": "beos"})

    def test_an_old_database_gets_the_column(self):
        import sqlite3
        old = self.path.with_name("old.db")
        with closing(sqlite3.connect(str(old))) as c:
            c.execute("CREATE TABLE runner_tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, label TEXT NOT NULL,"
                      " token_hash TEXT NOT NULL UNIQUE, created_at REAL NOT NULL, last_seen_at REAL NOT NULL DEFAULT 0,"
                      " revoked_at REAL NOT NULL DEFAULT 0)")
            c.execute("INSERT INTO runner_tokens (user_id, label, token_hash, created_at) VALUES (1, 'x', 'h', 1)")
            c.commit()
        self.assertIsNone(RunnerTokenStore(1, old).list()[0]["browsers"])


class FakeBackend(R.Backend):
    def __init__(self, configs):
        self.configs, self.hellos = list(configs), []

    def claim(self, wait):
        if not self.configs:
            raise KeyboardInterrupt
        self.config = self.configs.pop(0)
        return None

    def hello(self, report):
        self.hellos.append(report)

    def events(self, *a): pass
    def screenshot(self, *a): pass
    def result(self, *a): return {}
    def resume(self, *a): return b""


class FakeChooser:
    def report(self, config):
        return {"os": "linux", "for": dict(config)}


class RunnerHelloTests(unittest.TestCase):
    def test_hello_once_and_again_when_the_choice_changes(self):
        a, b = {"choice": "default", "path": ""}, {"choice": "custom", "path": "/opt/x"}
        backend = FakeBackend([a, a, a, b, b, a])
        R.Runner(backend, None, chooser=FakeChooser(), sleep=lambda s: None).run()
        self.assertEqual([h["for"] for h in backend.hellos], [a, b, a])

    def test_a_refused_token_on_hello_stops_the_runner(self):
        class Refusing(FakeBackend):
            def hello(self, report):
                raise R.Unauthorized("401", 401)
        self.assertEqual(R.Runner(Refusing([{}]), None, chooser=FakeChooser(), sleep=lambda s: None).run(), R.EXIT_AUTH)

    def test_a_server_that_cannot_take_it_is_asked_again(self):
        class Flaky(FakeBackend):
            calls = 0
            def hello(self, report):
                Flaky.calls += 1
                if Flaky.calls == 1:
                    raise R.Unavailable("down")
                super().hello(report)
        backend = Flaky([{}, {}, {}])
        R.Runner(backend, None, chooser=FakeChooser(), sleep=lambda s: None).run()
        self.assertEqual(len(backend.hellos), 1)


class ChooserTests(unittest.TestCase):
    def setUp(self):
        self.opened, self.steps = [], []
        self.fail_for = set()

        @contextmanager
        def launcher(profile, headless, executable=None, debug_port=None):
            if executable in self.fail_for:
                raise RuntimeError("Browser closed unexpectedly")
            self.opened.append((profile, executable))
            yield "ctx"
        self.launcher = launcher
        self.base = Path("/home/p/.apex_runner/profile")

    def chooser(self, probe, **kw):
        return R.BrowserChooser(self.base, probe=probe, launcher=self.launcher, **kw)

    def emit(self, event, data):
        self.steps.append(data)

    def test_opens_the_pick_in_its_own_profile(self):
        with self.chooser(windows()).open({"choice": "opera"}, self.emit) as ctx:
            self.assertEqual(ctx, "ctx")
        self.assertEqual(self.opened, [(self.base.parent / "profiles" / "opera", OPERA)])
        self.assertEqual([s["step"] for s in self.steps], ["runner_browser"])
        self.assertIn("Opened Opera", self.steps[0]["message"])

    def test_a_browser_that_will_not_open_falls_back_to_the_built_in_chromium(self):
        self.fail_for = {CHROME}
        with self.chooser(windows()).open({"choice": "chrome"}, self.emit):
            pass
        self.assertEqual(self.opened, [(self.base, None)])
        self.assertEqual([s["step"] for s in self.steps], ["runner_browser_fallback", "runner_browser"])
        self.assertIn("could not be opened", self.steps[0]["message"])

    def test_the_built_in_one_failing_is_the_runners_problem(self):
        self.fail_for = {None}
        with self.assertRaises(RuntimeError):
            with self.chooser(FakeProbe("linux")).open({"choice": "default"}, self.emit):
                pass

    def test_profile_dir_wins(self):
        mine = Path("/home/p/mine")
        with self.chooser(windows(), profile=mine).open({"choice": "edge"}, self.emit):
            pass
        self.assertEqual(self.opened, [(mine, EDGE)])

    def test_the_report_follows_the_config(self):
        c = self.chooser(windows())
        self.assertIsNone(c.report({"choice": "edge", "path": "/x"})["custom"])
        self.assertEqual(c.report({"choice": "custom", "path": FIREFOX})["custom"]["verdict"], "no")


if __name__ == "__main__":
    unittest.main()


import json          # noqa: E402
import shutil        # noqa: E402
import subprocess    # noqa: E402


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class PickerWordsTests(unittest.TestCase):
    """frontend/src/lib/browserPick.js: the picker's lines, from the runners' reports."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "browserPick.mjs").write_text((ROOT / "frontend" / "src" / "lib" / "browserPick.js").read_text(encoding="utf-8"), encoding="utf-8")
            (tmp / "check.mjs").write_text((ROOT / "tests" / "fixtures" / "browser_pick_check.mjs").read_text(encoding="utf-8"), encoding="utf-8")
            r = subprocess.run(["node", str(tmp / "check.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r.returncode != 0:
            raise AssertionError(r.stderr[-2000:])
        cls.o = json.loads(r.stdout)

    def test_the_options_are_the_servers(self):
        self.assertEqual(tuple(self.o["ids"]), bc.CHOICES)

    def test_only_live_tokens_that_reported_count(self):
        self.assertEqual(self.o["runners"], ["Desk", "Laptop"])
        self.assertEqual(self.o["none"], ["", "Any Chromium-based browser, by its program file", True])

    def test_where_each_is_installed(self):
        self.assertEqual(self.o["chrome"], "Installed on Laptop")
        self.assertEqual(self.o["brave"], "Not found on Desk and Laptop")
        self.assertEqual(self.o["dia"], "Installed on Desk")
        self.assertEqual(self.o["installed"], [True, False, True, True])

    def test_the_default_line_says_what_is_really_used(self):
        self.assertEqual(self.o["def"], "Desk: Dia · Laptop: Firefox — can't be driven, so Google Chrome is used")

    def test_the_same_names_as_the_server(self):
        self.assertEqual(self.o["not"], ["Firefox", None, "Pale Moon"])
        for name in bc.NOT_CHROMIUM:
            self.assertIn(f"{name}:", (ROOT / "frontend" / "src" / "lib" / "browserPick.js").read_text(encoding="utf-8"))

    def test_your_own_browser(self):
        v = self.o["v"]
        self.assertEqual(v["empty"], "empty")
        self.assertEqual(v["ff"]["kind"], "bad")
        self.assertIn("Firefox is not Chromium-based", v["ff"]["text"])
        self.assertEqual(v["unsaved"], "pending")
        self.assertEqual(v["unknown"], {"kind": "unknown", "text": "Laptop: Could not tell"})
        self.assertEqual(v["ok"], {"kind": "ok", "text": "Desk: Chromium-based — ready"})
        self.assertEqual(v["unseen"], "Your runner checks it within half a minute.")
        self.assertEqual(v["norunner"], "Start the runner to check it.")


class RealLaunchTests(unittest.TestCase):
    """The program you name really is what opens: Playwright's own Chromium, named by path."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                cls.exe = pw.chromium.executable_path
                pw.chromium.launch().close()
        except Exception as e:
            raise unittest.SkipTest(f"no usable Chromium for Playwright ({type(e).__name__})")

    def test_a_named_chromium_is_checked_and_opened_in_its_own_profile(self):
        probe = B.Probe()
        self.assertEqual(B.chromium_verdict(self.exe, probe)[0], "yes")
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "profile"
            steps = []
            chooser = R.BrowserChooser(base, probe=probe, headless=True)
            with chooser.open({"choice": "custom", "path": self.exe}, lambda e, data: steps.append(data)) as ctx:
                page = ctx.new_page()
                page.set_content("<p id=x>hello</p>")
                self.assertEqual(page.inner_text("#x"), "hello")
                self.assertIn("HeadlessChrome", page.evaluate("navigator.userAgent"))
            profiles = list((Path(d) / "profiles").iterdir())
            self.assertEqual(len(profiles), 1)
            self.assertTrue(profiles[0].name.startswith("custom-"))
            self.assertFalse(base.exists(), "the built-in profile was not used")
            self.assertEqual([s["step"] for s in steps], ["runner_browser"])


class FirstRunTests(unittest.TestCase):
    def test_a_new_apex_profile_skips_the_browsers_first_run_screens(self):
        # Without --no-first-run a new profile opens Chromium's first-run UI and the launch
        # never returns (seen with a headed Chromium); the real-profile keep-list must not drop it.
        self.assertNotIn("--no-first-run", R._KEEP_PROFILE_ARGS)
