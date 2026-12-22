# applier/job_lock.py
"""
What every way of acting on one application shares - the app's buttons
(server/routes/apply.py, review.py, questions.py), the queue worker and the
Telegram buttons (applier/telegram_actions.py):

  * a per-job lock, so the same application is never started, answered or
    submitted twice at once (a double click, a Telegram press during an
    approve in the app);
  * whether practice mode (dry run) is on;
  * the daily limit and the minimum gap between real submissions
    (check_rate_limits raises RateLimited with the reason to show).
"""

import threading
from datetime import datetime

_active: set[str] = set()
_lock = threading.Lock()


def acquire(job_id: str) -> bool:
    """True when the lock was taken (nothing else was acting on this job)."""
    with _lock:
        if job_id in _active:
            return False
        _active.add(job_id)
        return True


def release(job_id: str) -> None:
    with _lock:
        _active.discard(job_id)


def dry_run() -> bool:
    try:
        from db.settings_db import SettingsDB
        return SettingsDB.get().read("dry_run", "false").lower() == "true"
    except Exception:
        from core.config import cfg
        return cfg.DRY_RUN


class RateLimited(Exception):
    """A real submission is not allowed now; str() says why and what to do."""


def check_rate_limits(uid: int) -> None:
    """Raise RateLimited when the daily limit is reached or the minimum gap
    since the last application has not passed yet."""
    from applier.queue_worker import applied_or_in_flight, daily_limit as effective_daily_limit, quality_first
    from db.jobs_db import JobsDB
    from db.settings_db import SettingsDB
    settings = SettingsDB.get()
    daily_limit = effective_daily_limit(settings)      # careful mode caps it at 10
    try:
        min_delay = int(settings.read("min_delay_between_applies", "45"))
    except ValueError:
        min_delay = 45
    jobs_db = JobsDB(user_id=uid)

    if daily_limit > 0:
        applied_today = applied_or_in_flight(jobs_db)
        if applied_today >= daily_limit:
            hint = ("Turn off careful mode in Settings → Applying → How many a day to use your own limit, "
                    if quality_first(settings) else
                    "Increase the limit in Settings → Applying → How many a day, ")
            raise RateLimited(f"Daily apply limit reached ({applied_today}/{daily_limit}). {hint}or try again tomorrow.")

    if min_delay > 0:
        last_applied = jobs_db.get_last_applied_at()
        if last_applied:
            try:
                elapsed = (datetime.now() - datetime.fromisoformat(last_applied)).total_seconds()
            except ValueError:
                return                                  # a malformed timestamp never blocks
            if elapsed < min_delay:
                raise RateLimited(f"Please wait {int(min_delay - elapsed)}s before submitting another "
                                  f"application (min delay between applies: {min_delay}s).")
