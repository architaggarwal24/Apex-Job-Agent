# runner/browsers.py
"""
runner/browsers.py — the browsers on THIS computer, for the runner: which of the
ones the picker offers are installed, which one is the system default, whether a
program you named is Chromium-based, and which one to open for a task.

    find_installed(probe)            {"chrome": "C:/.../chrome.exe", ...}
    system_default(probe, found)     {"id", "name", "path", "drivable"}
    chromium_verdict(path, probe)    ("yes" | "no" | "unknown", reason, program)
    resolve(choice, custom, ...)     what to open: {"id", "label", "exe", "note"}
    report(probe, choice, custom)    what the runner tells the server (no paths but the one you typed)

HOW THEY ARE FOUND - no guessing where possible:
  Windows  every browser registers itself under ...\\Clients\\StartMenuInternet
           (HKCU and HKLM); the default is the https UserChoice ProgId. A few
           well-known install folders are checked too.
  macOS    the .app bundles in /Applications and ~/Applications, by bundle id or
           name; the default is LaunchServices' https handler (Safari when unset).
  Linux    the usual commands on PATH; the default from `xdg-settings`.

"Chromium-based" is read from the program's own files (Chromium ships icudtl.dat
beside it or in its version folder; a macOS bundle has a "... Framework.framework");
Firefox-family files (omni.ja, xul) or a known name mean no. When neither shows,
the verdict is "unknown" and the runner simply tries it - a launch that fails falls
back to the built-in Chromium with a note on the application's timeline.

Every look at the computer goes through a Probe, so the tests can be a Windows or
a Mac without being one.
"""

import hashlib
import ntpath
import os
import plistlib
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path

from applier.browser_choice import BROWSERS, explain_not_chromium, not_chromium

# Windows: the program file of each browser.
WIN_EXE = {"chrome.exe": "chrome", "msedge.exe": "edge", "opera.exe": "opera", "brave.exe": "brave",
           "dia.exe": "dia", "comet.exe": "comet"}
WIN_PATHS = {
    "chrome": [r"{PF}\Google\Chrome\Application\chrome.exe", r"{PF86}\Google\Chrome\Application\chrome.exe",
               r"{LAD}\Google\Chrome\Application\chrome.exe"],
    "edge":   [r"{PF86}\Microsoft\Edge\Application\msedge.exe", r"{PF}\Microsoft\Edge\Application\msedge.exe"],
    "opera":  [r"{LAD}\Programs\Opera\opera.exe", r"{LAD}\Programs\Opera GX\opera.exe"],
    "brave":  [r"{PF}\BraveSoftware\Brave-Browser\Application\brave.exe",
               r"{PF86}\BraveSoftware\Brave-Browser\Application\brave.exe",
               r"{LAD}\BraveSoftware\Brave-Browser\Application\brave.exe"],
    "comet":  [r"{LAD}\Perplexity\Comet\Application\comet.exe"],
}
WIN_CLIENTS = (("HKCU", r"SOFTWARE\Clients\StartMenuInternet"), ("HKLM", r"SOFTWARE\Clients\StartMenuInternet"),
               ("HKLM", r"SOFTWARE\WOW6432Node\Clients\StartMenuInternet"))
WIN_USERCHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"

# macOS: bundle ids and bundle names.
MAC_IDS = {"com.google.chrome": "chrome", "com.microsoft.edgemac": "edge", "com.operasoftware.opera": "opera",
           "com.operasoftware.operagx": "opera", "com.brave.browser": "brave", "company.thebrowser.dia": "dia",
           "ai.perplexity.comet": "comet"}
MAC_NAMES = {"Google Chrome.app": "chrome", "Microsoft Edge.app": "edge", "Opera.app": "opera", "Opera GX.app": "opera",
             "Brave Browser.app": "brave", "Dia.app": "dia", "Comet.app": "comet"}
MAC_LS = "Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist"

# Linux: commands, best first.
LINUX_CMDS = {"chrome": ["google-chrome-stable", "google-chrome"], "edge": ["microsoft-edge-stable", "microsoft-edge"],
              "opera": ["opera"], "brave": ["brave-browser", "brave"]}
LINUX_DESKTOP = {"google-chrome": "chrome", "microsoft-edge": "edge", "opera": "opera", "brave": "brave"}
_PRERELEASE = re.compile(r"beta|dev|canary|sxs|nightly|unstable", re.I)


def os_name(platform: str | None = None) -> str:
    p = platform or sys.platform
    return "windows" if p.startswith("win") else "macos" if p == "darwin" else "linux"


class Probe:
    """This computer, read-only. Tests replace it with a fake."""

    def __init__(self, platform: str | None = None):
        self.os = os_name(platform)
        self.env = os.environ
        self.home = Path.home()

    def exists(self, p) -> bool:
        return Path(p).exists()

    def is_file(self, p) -> bool:
        return Path(p).is_file()

    def listdir(self, p) -> list[str]:
        try:
            return sorted(os.listdir(p))
        except OSError:
            return []

    def realpath(self, p) -> str:
        return os.path.realpath(p)

    def which(self, name) -> str | None:
        return shutil.which(name)

    def read_plist(self, p) -> dict | None:
        try:
            with open(p, "rb") as f:
                v = plistlib.load(f)
            return v if isinstance(v, dict) else None
        except Exception:
            return None

    def read_text(self, p) -> str:
        try:
            return Path(p).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def run(self, cmd: list[str]) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            return ""

    def reg_subkeys(self, hive: str, key: str) -> list[str]:
        try:
            import winreg
            out = []
            with winreg.OpenKey(getattr(winreg, f"HKEY_{_HIVES[hive]}"), key) as k:
                i = 0
                while True:
                    try:
                        out.append(winreg.EnumKey(k, i))
                    except OSError:
                        return out
                    i += 1
        except Exception:
            return []

    def reg_value(self, hive: str, key: str, name: str = "") -> str | None:
        try:
            import winreg
            with winreg.OpenKey(getattr(winreg, f"HKEY_{_HIVES[hive]}"), key) as k:
                v, _ = winreg.QueryValueEx(k, name)
                return str(v)
        except Exception:
            return None


_HIVES = {"HKCU": "CURRENT_USER", "HKLM": "LOCAL_MACHINE", "HKCR": "CLASSES_ROOT"}


def _command_exe(command: str | None) -> str | None:
    """The program in a Windows open command: "C:\\...\\chrome.exe" -- "%1" -> C:\\...\\chrome.exe."""
    if not command:
        return None
    command = command.strip()
    m = re.match(r'^"([^"]+)"', command) or re.match(r"^(\S+\.exe)\b", command, re.I)
    return m.group(1) if m else None


def _win_name(path: str) -> str:
    return re.split(r"[\\/]", path)[-1].lower()


def _win_id(path: str) -> str | None:
    name = _win_name(path)
    if name == "launcher.exe" and "opera" in path.lower():
        return "opera"
    return WIN_EXE.get(name)


def _opera_program(path: str, probe: Probe) -> str:
    """Opera registers launcher.exe; the browser itself is opera.exe next to it."""
    if _win_name(path) == "launcher.exe":
        sibling = re.sub(r"launcher\.exe$", "opera.exe", path, flags=re.I)
        if probe.is_file(sibling):
            return sibling
    return path


def _mac_apps(probe: Probe):
    """(bundle path, bundle id lowercased, name, program) for each .app we can read."""
    for folder in ("/Applications", posixpath.join(Path(probe.home).as_posix(), "Applications")):
        for entry in probe.listdir(folder):
            if not entry.endswith(".app"):
                continue
            app = f"{folder}/{entry}"
            info = probe.read_plist(f"{app}/Contents/Info.plist") or {}
            exe = info.get("CFBundleExecutable") or entry[:-4]
            yield app, str(info.get("CFBundleIdentifier") or "").lower(), str(info.get("CFBundleName") or entry[:-4]), \
                f"{app}/Contents/MacOS/{exe}"


def _first_stable(paths: list[str]) -> str:
    return sorted(paths, key=lambda p: bool(_PRERELEASE.search(p)))[0]


def find_installed(probe: Probe) -> dict[str, str]:
    """{browser id: program path} for the picker's browsers installed here."""
    found: dict[str, list[str]] = {}
    if probe.os == "windows":
        for hive, key in WIN_CLIENTS:
            for sub in probe.reg_subkeys(hive, key):
                exe = _command_exe(probe.reg_value(hive, rf"{key}\{sub}\shell\open\command"))
                bid = _win_id(exe) if exe else None
                if bid and probe.is_file(exe):
                    found.setdefault(bid, []).append(_opera_program(exe, probe) if bid == "opera" else exe)
        env = {"PF": probe.env.get("PROGRAMFILES", r"C:\Program Files"),
               "PF86": probe.env.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
               "LAD": probe.env.get("LOCALAPPDATA", str(probe.home / "AppData" / "Local"))}
        for bid, paths in WIN_PATHS.items():
            for p in paths:
                p = p.format(**env)
                if probe.is_file(p):
                    found.setdefault(bid, []).append(p)
    elif probe.os == "macos":
        for app, bundle, _name, exe in _mac_apps(probe):
            bid = MAC_IDS.get(bundle) or MAC_NAMES.get(app.rsplit("/", 1)[-1])
            if bid and probe.is_file(exe):
                found.setdefault(bid, []).append(exe)
    else:
        for bid, cmds in LINUX_CMDS.items():
            for c in cmds:
                p = probe.which(c)
                if p:
                    found.setdefault(bid, []).append(p)
    return {b: _first_stable(found[b]) for b in BROWSERS if b in found}


def system_default(probe: Probe, found: dict[str, str]) -> dict | None:
    """The browser this computer opens links with: {"id": a picker id | "other" | None,
    "name", "path" (None when unknown), "drivable"}; None when it cannot be told."""
    if probe.os == "windows":
        prog = probe.reg_value("HKCU", WIN_USERCHOICE, "ProgId")
        if not prog:
            return None
        exe = None
        for hive, key in (("HKCU", rf"Software\Classes\{prog}\shell\open\command"),
                          ("HKLM", rf"Software\Classes\{prog}\shell\open\command"),
                          ("HKCR", rf"{prog}\shell\open\command")):
            exe = _command_exe(probe.reg_value(hive, key))
            if exe:
                break
        bid = _win_id(exe) if exe else None
        if bid:
            path = found.get(bid) or (_opera_program(exe, probe) if bid == "opera" else exe)
            return {"id": bid, "name": BROWSERS[bid], "path": path, "drivable": True}
        named = not_chromium(f"{prog} {exe or ''}")
        if named:
            return {"id": None, "name": named, "path": None, "drivable": False}
        if exe and chromium_verdict(exe, probe)[0] == "yes":
            return {"id": "other", "name": Path(exe.replace("\\", "/")).stem.title(), "path": exe, "drivable": True}
        return {"id": None, "name": prog[:60], "path": None, "drivable": False}
    if probe.os == "macos":
        ls = probe.read_plist(posixpath.join(Path(probe.home).as_posix(), MAC_LS)) or {}
        bundle = ""
        for h in ls.get("LSHandlers") or []:
            if isinstance(h, dict) and h.get("LSHandlerURLScheme") in ("https", "http"):
                bundle = str(h.get("LSHandlerRoleAll") or "").lower()
                if h.get("LSHandlerURLScheme") == "https":
                    break
        bundle = bundle or "com.apple.safari"
        if bundle in MAC_IDS:
            bid = MAC_IDS[bundle]
            return {"id": bid, "name": BROWSERS[bid], "path": found.get(bid), "drivable": bid in found}
        for _app, b, name, exe in _mac_apps(probe):
            if b == bundle:
                if not_chromium(f"{name} {bundle}"):
                    return {"id": None, "name": not_chromium(f"{name} {bundle}"), "path": None, "drivable": False}
                ok = chromium_verdict(exe, probe)[0] == "yes"
                return {"id": "other" if ok else None, "name": name[:60], "path": exe if ok else None, "drivable": ok}
        named = not_chromium(bundle.replace(".", " "))
        return {"id": None, "name": named or bundle[:60], "path": None, "drivable": False}
    desktop = probe.run(["xdg-settings", "get", "default-web-browser"])
    if not desktop:
        return None
    stem = desktop.removesuffix(".desktop").lower()
    for key, bid in LINUX_DESKTOP.items():
        if stem.startswith(key):
            return {"id": bid, "name": BROWSERS[bid], "path": found.get(bid), "drivable": bid in found}
    named = not_chromium(stem)
    if named:
        return {"id": None, "name": named, "path": None, "drivable": False}
    if "chromium" in stem:
        exe = probe.which("chromium") or probe.which("chromium-browser")
        return {"id": "other", "name": "Chromium", "path": exe, "drivable": bool(exe)}
    return {"id": None, "name": stem[:60], "path": None, "drivable": False}


def chromium_verdict(path: str, probe: Probe) -> tuple[str, str, str | None]:
    """(verdict, reason, the program to launch) for a program you named."""
    path = (path or "").strip().strip('"')
    if not path:
        return "unknown", "No program given", None
    named = not_chromium(path)
    if named:
        return "no", explain_not_chromium(named), None
    if probe.os == "macos" and path.rstrip("/").endswith(".app"):
        app = path.rstrip("/")
        info = probe.read_plist(f"{app}/Contents/Info.plist") or {}
        named = not_chromium(f"{info.get('CFBundleName', '')} {info.get('CFBundleIdentifier', '')}")
        if named:
            return "no", explain_not_chromium(named), None
        exe = f"{app}/Contents/MacOS/{info.get('CFBundleExecutable') or Path(app).stem}"
        if not probe.is_file(exe):
            return "no", "That app was not found on this computer", None
        if any(f.endswith(" Framework.framework") for f in probe.listdir(f"{app}/Contents/Frameworks")):
            return "yes", "Chromium-based", exe
        if probe.exists(f"{app}/Contents/MacOS/XUL") or probe.exists(f"{app}/Contents/Resources/omni.ja"):
            return "no", "This is a Firefox-family browser, so the agent cannot drive it", None
        return "unknown", "Could not tell whether it is Chromium-based; the runner will try it", exe
    if not probe.is_file(path):
        return "no", "That program was not found on this computer", None
    pm = ntpath if probe.os == "windows" else posixpath
    folder = pm.dirname(probe.realpath(path))
    if any(probe.exists(pm.join(folder, f)) for f in ("omni.ja", "xul.dll", "libxul.so")):
        return "no", "This is a Firefox-family browser, so the agent cannot drive it", None
    if probe.exists(pm.join(folder, "icudtl.dat")) or any(
            probe.exists(pm.join(folder, d, "icudtl.dat")) for d in probe.listdir(folder) if re.match(r"^\d+\.", d)):
        return "yes", "Chromium-based", path
    return "unknown", "Could not tell whether it is Chromium-based; the runner will try it", path


BUILTIN = {"id": "builtin", "label": "the built-in Chromium", "exe": None}


def resolve(choice: str, custom_path: str, found: dict[str, str], default: dict | None, probe: Probe) -> dict:
    """What to open for a task: {"id", "label", "exe" (None = the built-in Chromium), "note"}.
    The note says why it is not what you picked, or is empty."""
    def fallback(why: str) -> dict:
        if default and default.get("drivable") and default.get("path"):
            return {"id": default["id"], "label": default["name"], "exe": default["path"], "note": f"{why} - using {default['name']}"}
        for bid in BROWSERS:
            if bid in found:
                return {"id": bid, "label": BROWSERS[bid], "exe": found[bid], "note": f"{why} - using {BROWSERS[bid]}"}
        return {**BUILTIN, "note": f"{why} - using {BUILTIN['label']}"}

    if choice in BROWSERS:
        if choice in found:
            return {"id": choice, "label": BROWSERS[choice], "exe": found[choice], "note": ""}
        return fallback(f"{BROWSERS[choice]} is not installed on this computer")
    if choice == "custom":
        verdict, reason, exe = chromium_verdict(custom_path, probe)
        if verdict == "no" or not exe:
            return fallback(f"Your browser cannot be used ({reason})")
        return {"id": "custom", "label": Path(exe.replace("\\", "/")).stem or "your browser", "exe": exe, "note": ""}
    if default and default.get("drivable") and default.get("path"):
        return {"id": default["id"], "label": default["name"], "exe": default["path"], "note": ""}
    if default:
        return fallback(f"Your default browser ({default['name']}) cannot be driven by the agent")
    return fallback("Your default browser could not be found")


def profile_dir(base: Path, picked: dict) -> Path:
    """An Apex profile per browser (profiles of different browsers do not mix); the
    built-in Chromium keeps the runner's original profile folder."""
    if picked["id"] == "builtin":
        return base
    name = picked["id"] if picked["id"] != "custom" else "custom-" + hashlib.sha256(str(picked["exe"]).encode()).hexdigest()[:8]
    return base.parent / "profiles" / name


def report(probe: Probe, choice: str = "default", custom_path: str = "") -> dict:
    """What the runner tells the server (applier/browser_choice.clean_report's shape). Only
    the program path YOU typed is sent back; nothing else about the computer's files."""
    found = find_installed(probe)
    default = system_default(probe, found)
    out = {"os": probe.os, "found": list(found),
           "default": None if default is None else {k: default[k] for k in ("id", "name", "drivable")},
           "custom": None}
    if custom_path:
        verdict, reason, _ = chromium_verdict(custom_path, probe)
        out["custom"] = {"path": custom_path, "verdict": verdict, "reason": reason}
    return out
