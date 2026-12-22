# applier/telegram_actions.py
"""
Approve or skip an application from Telegram.

When notify_telegram_actions_enabled is on (Settings > You & alerts), each
application that becomes ready for review is sent to your Telegram chat as
its own message with two buttons, Approve and Skip, instead of being only a
line in the digest. Pressing one is picked up by the notification worker
(core/notifier.py), which asks Telegram for button presses once a minute
(getUpdates: no webhook, nothing exposed to the internet).

Safety, in order:
  * only a press from YOUR chat counts (the chat id in the settings);
  * each button carries a signature made with this install's secret key, so a
    forged or edited button does nothing;
  * Approve only goes through when the review packet has NO flagged field and
    the job is still ready for review; otherwise the reply says to open Apex.
    It then does exactly what Approve in the app does: the same per-job lock,
    the daily limit and minimum gap between applications, dry run honoured;
  * Skip moves the job to skipped with "Skipped from Telegram" on its timeline.
"""

import hashlib
import hmac
import logging
import sqlite3
import threading
from contextlib import closing

logger = logging.getLogger(__name__)

ACTIONS = {"a": "approve", "s": "skip"}
OFFSET_KEY = "telegram_update_offset"
MAX_BUTTON_MESSAGES = 8
TIMEOUT = 10


def _secret() -> bytes:
    """This install's signing key (the one session cookies are signed with)."""
    from core.auth import _load_or_create_secret
    return ("telegram-buttons:" + _load_or_create_secret()).encode()


def sign(action: str, job_id: str) -> str:
    mac = hmac.new(_secret(), f"tg:{action}:{job_id}".encode(), hashlib.sha256).hexdigest()[:12]
    return f"apx:{action}:{job_id}:{mac}"


def verify(data: str) -> tuple[str, str] | None:
    """(action, job_id) from a button's callback data, when its signature is ours."""
    parts = str(data or "").split(":")
    if len(parts) != 4 or parts[0] != "apx" or parts[1] not in ACTIONS:
        return None
    _, action, job_id, mac = parts
    good = sign(action, job_id).rsplit(":", 1)[1]
    return (action, job_id) if hmac.compare_digest(mac, good) else None


def _api(conf: dict, method: str, payload: dict, http=None):
    http = http or __import__("requests")
    r = http.post(f"https://api.telegram.org/bot{conf['notify_telegram_bot_token']}/{method}", json=payload,
                  timeout=TIMEOUT)
    if r.status_code != 200:
        raise RuntimeError(f"Telegram answered HTTP {r.status_code} to {method}")
    return r.json()


def job_for_event(path, event_id: str) -> str | None:
    try:
        with closing(sqlite3.connect(str(path))) as c:
            r = c.execute("SELECT job_id FROM application_events WHERE id=?", (int(event_id),)).fetchone()
    except (sqlite3.Error, ValueError):
        return None
    return r[0] if r else None


def send_review_buttons(conf: dict, items: list[dict], path, user_id: int, http=None) -> bool:
    """One message with Approve / Skip per application in `items` (pending
    ready_for_review notifications, item_key "event:<id>"); the rest are named
    in a last line. True if at least one message went."""
    from db.jobs_db import JobsDB
    from db.review_db import ReviewStore
    jobs, store = JobsDB(path=path, user_id=user_id), ReviewStore(user_id, path)
    sent, extra = 0, 0
    for it in items:
        key = str(it.get("item_key") or "")
        job_id = job_for_event(path, key.split(":", 1)[1]) if key.startswith("event:") else None
        job = jobs.get_by_id(job_id) if job_id else None
        if not job or job["stage"] != "ready_for_review":
            continue
        if sent >= MAX_BUTTON_MESSAGES:
            extra += 1
            continue
        packet = store.get(job_id) or {"fields": []}
        flagged = sum(1 for f in packet.get("fields", []) if f.get("flagged"))
        lines = [f"Ready for review: {job['title']} at {job['company']}",
                 f"{len(packet.get('fields', []))} fields filled, "
                 + (f"{flagged} flagged: open Apex to check them." if flagged else "nothing flagged.")]
        buttons = [[{"text": "Skip", "callback_data": sign("s", job_id)}]]
        if not flagged:
            buttons[0].insert(0, {"text": "Approve", "callback_data": sign("a", job_id)})
        try:
            _api(conf, "sendMessage", {"chat_id": conf["notify_telegram_chat_id"], "text": "\n".join(lines),
                                       "reply_markup": {"inline_keyboard": buttons},
                                       "disable_web_page_preview": True}, http)
            sent += 1
        except Exception as e:
            logger.warning("[Telegram] could not send a review message: %s", type(e).__name__)
    if extra:
        try:
            _api(conf, "sendMessage", {"chat_id": conf["notify_telegram_chat_id"],
                                       "text": f"...and {extra} more ready for review in Apex."}, http)
        except Exception:
            pass
    return sent > 0


# ── the button presses ────────────────────────────────────────────

def act(action: str, job_id: str, user_id: int, path=None) -> str:
    """Do what the button says. Returns the short reply shown in Telegram."""
    from applier import review
    from db.jobs_db import JobsDB
    from db.review_db import ReviewStore
    from applier import job_lock
    jobs = JobsDB(path=path, user_id=user_id) if path else JobsDB(user_id=user_id)
    job = jobs.get_by_id(job_id)
    if not job:
        return "That application is gone."
    if job["stage"] != "ready_for_review":
        return f"Nothing done: it is {job['stage'].replace('_', ' ')} now."
    store = ReviewStore(user_id, path) if path else ReviewStore(user_id)
    packet = store.get(job_id)
    if packet is None:
        return "No review for this one: open Apex."
    if ACTIONS[action] == "skip":
        if not job_lock.acquire(job_id):
            return "Busy with this application right now; try again in a minute."
        try:
            review.reject_application(jobs, job_id, "Skipped from Telegram")
        except Exception as e:
            return f"Couldn't skip it ({type(e).__name__})."
        finally:
            job_lock.release(job_id)
        return "Skipped."
    flagged = sum(1 for f in packet.get("fields", []) if f.get("flagged"))
    if flagged:
        return f"{flagged} field(s) are flagged: open Apex to check them, then approve there."
    from applier.session import ApplicationSession, Orchestrator
    if not ApplicationSession.load(job_id):
        return "Its session is gone: open Apex."
    if not job_lock.acquire(job_id):
        return "Busy with this application right now; try again in a minute."
    dry_run = job_lock.dry_run()
    try:
        if not dry_run:
            job_lock.check_rate_limits(user_id)
    except job_lock.RateLimited as e:
        job_lock.release(job_id)
        return str(e) or "Not now: a limit was reached."
    except Exception:
        job_lock.release(job_id)
        logger.exception("[Telegram] could not check the limits for %s", job_id)
        return "Not now: open Apex."

    def run():
        try:
            Orchestrator(job).submit(None, None)
        except Exception:
            logger.exception("[Telegram] submit failed for %s", job_id)
        finally:
            job_lock.release(job_id)

    threading.Thread(target=run, name=f"telegram-approve-{job_id}", daemon=True).start()
    try:
        jobs.record_step(job_id, "review_approved", "Approved from Telegram", {"dry_run": dry_run, "via": "telegram"})
    except Exception:
        logger.exception("[Telegram] could not record the approval")
    return "Approved: practice run, nothing is sent." if dry_run else "Approved: submitting now."


def poll(conf: dict, settings, user_id: int, path=None, http=None, run=act) -> int:
    """Handle the button presses Telegram has for us. Returns how many were acted on."""
    try:
        offset = int(settings.read(OFFSET_KEY, "0") or 0)
    except (TypeError, ValueError):
        offset = 0
    try:
        data = _api(conf, "getUpdates", {"offset": offset + 1 if offset else 0, "timeout": 0,
                                         "allowed_updates": ["callback_query"]}, http)
    except Exception as e:
        logger.debug("[Telegram] getUpdates failed: %s", type(e).__name__)
        return 0
    chat = str(conf.get("notify_telegram_chat_id") or "").strip()
    done = 0
    for upd in (data.get("result") or []) if isinstance(data, dict) else []:
        offset = max(offset, int(upd.get("update_id") or 0))
        q = upd.get("callback_query") or {}
        msg = q.get("message") or {}
        from_chat = msg.get("chat") or {}
        ours = chat and (str(from_chat.get("id")) == chat or ("@" + str(from_chat.get("username") or "")) == chat)
        parsed = verify(q.get("data")) if ours else None
        if not q.get("id"):
            continue
        if parsed is None:
            reply = "Not from this Apex."
        else:
            try:
                reply = run(parsed[0], parsed[1], user_id, path)
            except Exception as e:
                logger.exception("[Telegram] action failed")
                reply = f"Something went wrong ({type(e).__name__})."
            done += 1
        try:
            _api(conf, "answerCallbackQuery", {"callback_query_id": q["id"], "text": reply[:190]}, http)
            if parsed is not None and msg.get("message_id"):
                _api(conf, "editMessageText", {"chat_id": from_chat.get("id"), "message_id": msg["message_id"],
                                               "text": f"{msg.get('text') or ''}\n\n{reply}"[:4000]}, http)
        except Exception:
            pass
    try:
        settings.write(OFFSET_KEY, str(offset))
    except Exception:
        pass
    return done
