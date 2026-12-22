# core/backup.py
"""
Backups: everything Apex keeps about your job search, in one .zip, made every
day while the app is open and whenever you press "Back up now" (Settings ›
You & alerts › Backups).

WHAT IS IN ONE
    data/*.db        every database (jobs and applications, profile, settings,
                     accounts, answers, resumes, kits, reviews...), copied with
                     SQLite's own backup API, so a copy made while Apex is
                     working is still consistent
    data/resumes/    your resume files (encrypted, as they are stored)
    data/cookies/    saved job-site logins (encrypted, as they are stored)
    resume.pdf       the resume file from your profile, when there is one
    manifest.json    what is in it, and when it was made

WHAT IS NOT
    .master.key      the encryption key. Your API keys, saved logins and resume
                     files inside a backup can only be read with it - which is
                     the point: a backup that carried its own key would protect
                     nothing. Keep a copy of the key somewhere else (a password
                     manager); Settings shows where it is.
    sessions, screenshots, logs, earlier backups.

They are written to data/backups/ (the newest KEEP are kept, older ones are
deleted). To restore: quit Apex, unzip a backup into the Apex data folder
(the folder that holds data/), put your .master.key back, start Apex.
"""

import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from core.config import cfg

logger = logging.getLogger(__name__)

KEEP = 7
SETTING = "auto_backup"
EVERY = timedelta(hours=24)
TICK_SECONDS = 3600
NAME_RX = re.compile(r"^apex-backup-\d{8}-\d{6}\.zip$")
FOLDERS = ("resumes", "cookies")             # copied as they are (their files are encrypted)


class BackupError(RuntimeError):
    """The backup could not be made; the message is safe to show."""


def folder() -> Path:
    return Path(cfg.DATA_DIR) / "backups"


def _databases() -> list[Path]:
    return sorted(p for p in Path(cfg.DATA_DIR).glob("*.db") if p.is_file())


def _snapshot(src: Path, dest: Path) -> None:
    """A consistent copy of a live SQLite database."""
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    try:
        d = sqlite3.connect(str(dest))
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()


def make(reason: str = "manual", now: datetime | None = None) -> dict:
    """Write a new backup and return its entry ({"name", "size", "created"}). BackupError on failure."""
    now = now or datetime.now()
    out_dir = folder()
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"apex-backup-{now:%Y%m%d-%H%M%S}.zip"
    target = out_dir / name
    files = []
    try:
        with tempfile.TemporaryDirectory(prefix="apex-backup-") as tmp:
            part = out_dir / (name + ".part")
            with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for db in _databases():
                    copy = Path(tmp) / db.name
                    _snapshot(db, copy)
                    z.write(copy, f"data/{db.name}")
                    files.append(f"data/{db.name}")
                for sub in FOLDERS:
                    root = Path(cfg.DATA_DIR) / sub
                    if not root.is_dir():
                        continue
                    for f in sorted(root.rglob("*")):
                        if f.is_file() and not f.is_symlink():
                            arc = f"data/{sub}/{f.relative_to(root).as_posix()}"
                            z.write(f, arc)
                            files.append(arc)
                resume = Path(cfg.RESUME_PATH)
                if resume.is_file():
                    z.write(resume, "resume.pdf")
                    files.append("resume.pdf")
                z.writestr("manifest.json", json.dumps({
                    "app": "apex", "created": now.isoformat(timespec="seconds"), "reason": reason, "files": files,
                    "note": "Restore: quit Apex, unzip into the Apex data folder (the folder that holds data/), "
                            "put your .master.key back, start Apex. The key is not in the backup.",
                }, indent=2))
            os.replace(part, target)
    except Exception as e:
        try:
            (out_dir / (name + ".part")).unlink(missing_ok=True)
        except OSError:
            pass
        logger.error("[Backup] could not be made (%s)", type(e).__name__)
        raise BackupError("The backup could not be made - is the disk full?") from None
    prune()
    logger.info("[Backup] %s (%d files, %s)", name, len(files), reason)
    return _entry(target)


def _entry(p: Path) -> dict:
    st = p.stat()
    m = re.match(r"apex-backup-(\d{8})-(\d{6})", p.name)
    created = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").isoformat() if m else ""
    return {"name": p.name, "size": st.st_size, "created": created}


def list_backups() -> list[dict]:
    """Newest first."""
    d = folder()
    if not d.is_dir():
        return []
    return sorted((_entry(p) for p in d.iterdir() if p.is_file() and NAME_RX.match(p.name)),
                  key=lambda e: e["name"], reverse=True)


def path_of(name: str) -> Path | None:
    """The backup file of that name, or None (a name that is not a backup's is refused outright)."""
    if not isinstance(name, str) or not NAME_RX.match(name):
        return None
    p = folder() / name
    return p if p.is_file() else None


def prune(keep: int = KEEP) -> int:
    gone = 0
    for e in list_backups()[keep:]:
        try:
            (folder() / e["name"]).unlink()
            gone += 1
        except OSError:
            pass
    return gone


# ── every day, while the app is open ──────────────────────────────

def due(settings, now: datetime | None = None) -> bool:
    """True when backups are on and the newest one is older than EVERY (or there is none)."""
    if (settings.read(SETTING, "true") or "").strip().lower() != "true":
        return False
    newest = list_backups()[:1]
    if not newest:
        return True
    try:
        made = datetime.fromisoformat(newest[0]["created"])
    except ValueError:
        return True
    return (now or datetime.now()) - made >= EVERY


def tick(settings, now: datetime | None = None) -> dict | None:
    if due(settings, now):
        return make("daily", now)
    return None


def start_background() -> threading.Thread:
    from core.shutdown import shutdown_event
    from db.settings_db import SettingsDB

    def loop():
        if shutdown_event.wait(120):               # not in the first minutes of a start
            return
        while not shutdown_event.is_set():
            try:
                tick(SettingsDB.get())
            except Exception:
                logger.exception("[Backup] the daily backup failed")
            shutdown_event.wait(TICK_SECONDS)

    t = threading.Thread(target=loop, daemon=True, name="daily-backup")
    t.start()
    return t
