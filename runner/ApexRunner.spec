# runner/ApexRunner.spec
# PyInstaller recipe for ApexRunner.exe (one file, a console window you can read):
#     pyinstaller runner/ApexRunner.spec
# run from the project folder. .github/workflows/runner-exe.yml builds it on Windows for each
# tagged release. browser-use and Playwright carry data files of their own; the site adapters
# are imported by name (applier/adapters/__init__.py), so they are listed here.
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hidden = [], [], []
for pkg in ("browser_use", "playwright", "cdp_use", "bubus"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h
hidden += collect_submodules("applier.adapters") + ["runner.runner", "runner.agent", "runner.browsers", "runner.bridge"]

import os
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
a = Analysis([os.path.join(SPECPATH, "app.py")], pathex=[ROOT], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "pandas", "jobspy", "camelot", "pdfplumber", "fastapi", "uvicorn"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="ApexRunner", console=True, upx=False)
