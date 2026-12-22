# core/usage.py
"""
What the AI is costing you: every model call Apex makes is counted here (calls,
tokens and an estimated price), per day, per model and per job it did, so
Insights can say "this week: 412 AI calls, about $1.30".

  record(provider, model, prompt_tokens, completion_tokens, purpose)
      count one call. Never raises: a meter must not break the work it meters.
  summary(days=7)
      totals for the last `days` days, by purpose and by day.

Tokens come from the provider when it says (the browser agent), else they are
estimated from the text (4 characters a token). Prices come from the same
table as the browser agent's cost cap (core/agent_llm.PRICES); a model on your
own machine (Ollama) costs nothing, and a model not on the table is priced at
a mid-range rate and marked as an estimate.

The counts live in the jobs database file (one small table, llm_usage).
"""

import logging
import sqlite3
import sys
import threading
from contextlib import closing
from datetime import date, timedelta

logger = logging.getLogger(__name__)
_lock = threading.Lock()

# the module that asked for the call -> what the call was for
PURPOSES = {
    "intelligence.scorer": "Scoring jobs",
    "intelligence.briefer": "Job briefs",
    "intelligence.ghostwriter": "Assistant and cover letters",
    "intelligence.prep": "Interview and offer prep",
    "intelligence.followups": "Follow-up drafts",
    "applier.form_analyzer": "Reading application forms",
    "applier.kit": "Application kits",
    "intelligence.resume_tailor": "Tailoring your resume",
    "intelligence.resume_check": "Reviewing your resume",
    "intelligence.resume_parse": "Reading your resume",
    "core.resume_parser": "Reading your resume",
    "core.agent_llm": "Browser agent",
    "applier.runner_hub": "Browser agent",
}
OTHER = "Other"


def _path():
    from core.config import cfg
    return cfg.JOBS_DB_PATH


def _conn():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS llm_usage (
                    day               TEXT NOT NULL,
                    provider          TEXT NOT NULL,
                    model             TEXT NOT NULL,
                    purpose           TEXT NOT NULL,
                    calls             INTEGER NOT NULL DEFAULT 0,
                    prompt_tokens     INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    cost_usd          REAL NOT NULL DEFAULT 0,
                    priced            INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (day, provider, model, purpose))""")
    return c


def caller_purpose(skip: tuple[str, ...] = ("core.llm", "core.usage")) -> str:
    """What the code that made the call does, from the first module on the stack
    that isn't the LLM plumbing itself."""
    try:
        f = sys._getframe(1)
    except ValueError:
        return OTHER
    while f is not None:
        mod = f.f_globals.get("__name__", "")
        if mod and not mod.startswith(skip):
            for prefix, label in PURPOSES.items():
                if mod == prefix or mod.startswith(prefix + "."):
                    return label
            if not mod.startswith(("concurrent.", "threading", "asyncio")):
                return OTHER
        f = f.f_back
    return OTHER


def record(provider: str, model: str, prompt_tokens: int, completion_tokens: int,
           purpose: str = "", today: date | None = None) -> None:
    try:
        from core.agent_llm import price
        i, o, known = price({"provider": provider, "model": model})
        cost = (prompt_tokens * i + completion_tokens * o) / 1_000_000
        day = (today or date.today()).isoformat()
        with _lock, closing(_conn()) as c, c:
            c.execute("""INSERT INTO llm_usage (day, provider, model, purpose, calls, prompt_tokens, completion_tokens,
                                                cost_usd, priced)
                         VALUES (?,?,?,?,1,?,?,?,?)
                         ON CONFLICT(day, provider, model, purpose) DO UPDATE SET
                           calls = calls + 1, prompt_tokens = prompt_tokens + excluded.prompt_tokens,
                           completion_tokens = completion_tokens + excluded.completion_tokens,
                           cost_usd = cost_usd + excluded.cost_usd, priced = MIN(priced, excluded.priced)""",
                      (day, provider or "?", model or "?", purpose or OTHER, int(prompt_tokens), int(completion_tokens),
                       cost, 1 if known else 0))
    except Exception:
        logger.debug("[Usage] could not record a call", exc_info=True)


def record_text(provider: str, model: str, prompt_text_chars: int, completion_chars: int, purpose: str = "") -> None:
    """record() with tokens estimated from the length of the text."""
    record(provider, model, max(1, prompt_text_chars // 4), max(0, completion_chars // 4), purpose)


def summary(days: int = 7, today: date | None = None) -> dict:
    days = max(1, min(int(days), 366))
    today = today or date.today()
    first = (today - timedelta(days=days - 1)).isoformat()
    out = {"days": days, "since": first, "calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
           "cost_usd": 0.0, "estimated": False, "by_purpose": [], "by_day": [], "by_model": []}
    try:
        with closing(_conn()) as c:
            rows = c.execute("SELECT * FROM llm_usage WHERE day >= ?", (first,)).fetchall()
            cols = [d[0] for d in c.execute("SELECT * FROM llm_usage LIMIT 0").description]
    except Exception:
        logger.debug("[Usage] could not read the meter", exc_info=True)
        return out
    by_p, by_d, by_m = {}, {}, {}
    for r in (dict(zip(cols, r)) for r in rows):
        out["calls"] += r["calls"]
        out["prompt_tokens"] += r["prompt_tokens"]
        out["completion_tokens"] += r["completion_tokens"]
        out["cost_usd"] += r["cost_usd"]
        out["estimated"] |= not r["priced"]
        for bucket, key in ((by_p, r["purpose"]), (by_d, r["day"]), (by_m, f"{r['provider']} / {r['model']}")):
            b = bucket.setdefault(key, {"key": key, "calls": 0, "cost_usd": 0.0, "tokens": 0})
            b["calls"] += r["calls"]
            b["cost_usd"] += r["cost_usd"]
            b["tokens"] += r["prompt_tokens"] + r["completion_tokens"]
    out["cost_usd"] = round(out["cost_usd"], 4)
    out["by_purpose"] = sorted(({**b, "cost_usd": round(b["cost_usd"], 4)} for b in by_p.values()),
                               key=lambda b: (-b["cost_usd"], -b["calls"]))
    out["by_model"] = sorted(({**b, "cost_usd": round(b["cost_usd"], 4)} for b in by_m.values()),
                             key=lambda b: (-b["cost_usd"], -b["calls"]))
    day_list = [(today - timedelta(days=n)).isoformat() for n in range(days - 1, -1, -1)]
    out["by_day"] = [{"day": d, "calls": by_d.get(d, {}).get("calls", 0),
                      "cost_usd": round(by_d.get(d, {}).get("cost_usd", 0.0), 4)} for d in day_list]
    return out
