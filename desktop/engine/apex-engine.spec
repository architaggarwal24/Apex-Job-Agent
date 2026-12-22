# desktop/engine/apex-engine.spec - PyInstaller recipe for the Apex engine (the Python app)
# that the desktop app runs as a sidecar. Build it with desktop/scripts/build-engine.ps1
# (Windows) or build-engine.sh; the result is copied into desktop/src-tauri/engine/.
#
# One folder, not one file: a one-file build unpacks itself to a temp folder on every
# launch, which is slow and trips antivirus scanners. The browser is NOT bundled: Apex
# drives the Chromium-based browser you already have (the built-in runner, runner/, with
# the browser agent, browser-use, is part of the engine).
# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent.parent          # the repository

datas = [
    (str(ROOT / "frontend" / "out"), "frontend/out"),   # the built UI the engine serves
    (str(ROOT / "runner" / "extension"), "runner/extension"),   # "Bring my logins" extension zip
]
binaries = []
hiddenimports = []

# Our own packages: several modules are imported inside functions only.
for pkg in ("applier", "core", "db", "intelligence", "scraper", "server", "tracking", "runner"):
    hiddenimports += collect_submodules(pkg)

# Third-party packages that load parts of themselves dynamically or ship data files.
for pkg in ("uvicorn", "jobspy", "pdfplumber", "pdfminer", "playwright", "certifi", "tzdata", "google.genai",
            "browser_use", "cdp_use", "bubus", "docx"):        # docx: Word export's default template
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tests", "tkinter", "matplotlib", "IPython", "notebook"],
    noarchive=False,
)
# If googleapiclient gets pulled in, leave out its ~100 MB of discovery JSON: Apex never reads it.
a.datas = [d for d in a.datas if not d[0].replace("\\", "/").startswith("googleapiclient/discovery_cache/documents")]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="apex-engine",
    console=True,            # the desktop app starts it with no console window; stdout goes to a log
    upx=False,
    icon=str(ROOT / "desktop" / "src-tauri" / "icons" / "icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="apex-engine")
