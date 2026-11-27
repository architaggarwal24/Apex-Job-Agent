# applier/browser_choice.py
"""
applier/browser_choice.py — which browser the RUNNER opens on your computer
(Settings → Applying → Where it runs), and what a runner may report about the
browsers it found there. Shared by the server (validating the settings and the
runner's report) and by runner/browsers.py (finding them).

    runner_browser        default | chrome | edge | opera | brave | dia | comet | custom
    runner_browser_path   the program to open when runner_browser is "custom"

Only Chromium-based browsers can be driven (Playwright and the browser agent
speak the Chrome DevTools Protocol). Firefox, Safari and their relatives are not
offered; one typed into "Add your browser" is explained, never launched.

The runner opens the chosen browser with an Apex profile of its own (Chrome 136+
refuses to be automated on your everyday profile), so your normal windows are
never touched.
"""

import re

CHOICE_KEY = "runner_browser"
PATH_KEY = "runner_browser_path"

# id -> label, in the order the picker shows them.
BROWSERS = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "opera": "Opera", "brave": "Brave",
            "dia": "Dia", "comet": "Comet"}
CHOICES = ("default", *BROWSERS, "custom")
OS_NAMES = ("windows", "macos", "linux")

# Browsers that cannot be driven, by a word in their name or program file.
NOT_CHROMIUM = {"firefox": "Firefox", "safari": "Safari", "librewolf": "LibreWolf", "waterfox": "Waterfox",
                "floorp": "Floorp", "zen": "Zen", "tor": "Tor Browser", "mullvad": "Mullvad Browser",
                "palemoon": "Pale Moon", "seamonkey": "SeaMonkey", "orion": "Orion"}

MAX_PATH = 400
MAX_NAME = 60
MAX_REASON = 200
VERDICTS = ("yes", "no", "unknown")


def clean_choice(value) -> str:
    v = str(value or "").strip().lower()
    if v not in CHOICES:
        raise ValueError(f"runner_browser must be one of: {', '.join(CHOICES)}")
    return v


def clean_path(value) -> str:
    """A program path as typed: one line, no control characters, at most MAX_PATH. Empty is fine."""
    v = str(value or "").strip().strip('"').strip()
    if len(v) > MAX_PATH:
        raise ValueError(f"runner_browser_path is longer than {MAX_PATH} characters")
    if re.search(r"[\x00-\x1f\x7f]", v):
        raise ValueError("runner_browser_path must be a single line")
    return v


def not_chromium(name_or_path: str) -> str | None:
    """The name of a browser known NOT to be Chromium-based, if the text names one."""
    words = re.findall(r"[a-z]+", str(name_or_path or "").lower().replace("pale moon", "palemoon"))
    for w in words:
        if w in NOT_CHROMIUM:
            return NOT_CHROMIUM[w]
    return None


def explain_not_chromium(name: str) -> str:
    return (f"{name} is not Chromium-based, so the agent cannot drive it. Pick Chrome, Edge, Opera, Brave, "
            f"Dia or Comet (the job-site logins from {name} can still be copied in later).")


def _text(v, limit: int) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(v or "")).strip()[:limit]


def clean_report(report) -> dict:
    """What a runner says about the browsers on its computer, kept only in the shape the
    picker reads. ValueError for anything else.

        {"os": "windows", "found": ["chrome", "edge"],
         "default": {"id": "chrome" | "other" | None, "name": "Google Chrome", "drivable": true},
         "custom":  {"path": "...", "verdict": "yes" | "no" | "unknown", "reason": "..."} | None}
    """
    if not isinstance(report, dict):
        raise ValueError("the report must be an object")
    os_name = report.get("os")
    if os_name not in OS_NAMES:
        raise ValueError(f"os must be one of: {', '.join(OS_NAMES)}")
    found = report.get("found") or []
    if not isinstance(found, list) or not all(isinstance(x, str) for x in found):
        raise ValueError("found must be a list of browser ids")
    found = [b for b in BROWSERS if b in found]
    default = report.get("default")
    out_default = None
    if default is not None:
        if not isinstance(default, dict):
            raise ValueError("default must be an object or null")
        did = default.get("id")
        if did is not None and did not in (*BROWSERS, "other"):
            raise ValueError("default.id must be a browser id, 'other' or null")
        out_default = {"id": did, "name": _text(default.get("name"), MAX_NAME),
                       "drivable": bool(default.get("drivable"))}
    custom = report.get("custom")
    out_custom = None
    if custom is not None:
        if not isinstance(custom, dict) or custom.get("verdict") not in VERDICTS:
            raise ValueError("custom must be {path, verdict: yes|no|unknown, reason} or null")
        out_custom = {"path": clean_path(custom.get("path")), "verdict": custom["verdict"],
                      "reason": _text(custom.get("reason"), MAX_REASON)}
    return {"os": os_name, "found": found, "default": out_default, "custom": out_custom}
