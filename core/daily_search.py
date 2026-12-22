# core/daily_search.py
"""
The daily search, inside the app: Settings > Searching > "Search every day at"
(daily_search_time, "HH:MM" in this computer's time, empty = off).

The desktop app keeps running in the tray when its window is closed, so a
thread in the engine looks once a minute: on a day the search hasn't run
yet, once the time has passed, it runs the same search as the Run a search
button, for the owner. A day the computer was asleep or off at that time
gets its search as soon as Apex is running again (once, never twice).

Replaces `python main.py --schedule`.
"""

import logging
import re
import threading
from datetime import datetime

logger = logging.getLogger(__name__)

TIME_KEY = "daily_search_time"
LAST_KEY = "daily_search_last"          # the date (YYYY-MM-DD) of the last daily search
TICK_SECONDS = 60
_TIME_RX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def clean_time(value: str) -> str:
    v = (value or "").strip()
    if v and not _TIME_RX.match(v):
        raise ValueError("daily_search_time must be HH:MM (24-hour), or empty to turn it off")
    return v


def due(settings, now: datetime) -> bool:
    """Whether the daily search should run now."""
    at = (settings.read(TIME_KEY, "") or "").strip()
    if not _TIME_RX.match(at):
        return False
    if (settings.read(LAST_KEY, "") or "") == now.date().isoformat():
        return False
    return now.strftime("%H:%M") >= at


def tick(settings, start, now: datetime | None = None) -> bool:
    """One look: start the search (`start(uid)` -> True if it started) when it is due.
    The day is marked done only once the search really started (a search already
    running counts: it is the same search)."""
    now = now or datetime.now()
    if not due(settings, now):
        return False
    from db.answer_bank_db import PROFILE_OWNER_ID
    try:
        started = start(PROFILE_OWNER_ID)
    except Exception:
        logger.exception("[Daily search] could not start")
        return False
    if started:
        settings.write(LAST_KEY, now.date().isoformat())
        logger.info("[Daily search] started")
    return started


def start_search(uid: int) -> bool:
    """Start the search the Run a search button starts. True when it started or one is
    already running."""
    from core.shutdown import combined_cancel_event, register_thread, reset_pipeline_cancel
    from tracking.progress import TRACKER
    try:
        run_id = TRACKER.start(uid)
    except ValueError:
        return True                      # a search is running already
    reset_pipeline_cancel()

    def run():
        from tracking.pipeline import run as pipeline
        try:
            pipeline(cancel_event=combined_cancel_event, user_id=uid, progress=TRACKER, run_id=run_id)
        except Exception as e:
            logger.error(f"[Daily search] {type(e).__name__}: {e}")
            TRACKER.close(run_id, error=f"{type(e).__name__}: {e}")
            return
        TRACKER.close(run_id)
        from core import checklist
        from db.settings_db import SettingsDB
        checklist.mark_search_run(SettingsDB.get())

    t = threading.Thread(target=run, daemon=True, name="daily-search")
    t.start()
    register_thread(t)
    return True


def start_background() -> threading.Thread:
    from core.shutdown import shutdown_event
    from db.settings_db import SettingsDB

    def loop():
        while not shutdown_event.is_set():
            try:
                tick(SettingsDB.get(), start_search)
            except Exception:
                logger.exception("[Daily search] check failed")
            shutdown_event.wait(TICK_SECONDS)

    t = threading.Thread(target=loop, daemon=True, name="daily-search-clock")
    t.start()
    return t
