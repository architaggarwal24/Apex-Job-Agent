# runner/agent.py
"""
runner/agent.py — the BROWSER AGENT: browser-use fills the application form in the
browser the runner opened, on your computer. It is the runner's first choice for a
pass; the built-in site fillers (applier/adapters, applier/universal.py) are the backup
when the agent cannot be used or gives up (runner/runner.py decides).

    AgentEngine.run(kind, ctx, ...)   one pass ("apply", "refill" or "submit") -> the same
                                      result dict the built-in passes return

HOW IT SEES AND THINKS. browser-use attaches to the runner's browser over the Chrome
DevTools Protocol (the runner starts it with a debugging port on 127.0.0.1) and reads
each page from its elements and a screenshot. Its AI calls go to the SERVER
(/api/runner/llm, the runner token as the key - runner.Backend.agent_chat): the API key
never comes to this computer, and the server stops a task at its budget.

THE LIMITS (the guard rails you chose):
  * it never presses the final Submit on an apply or refill pass. It is told not to, and
    GUARD_JS - put into every page of the browser - holds any click on a final
    "Submit / Send / Apply" control and any form submission while an application form
    is filled in, marks the control (data-apex-final) and puts a banner on the page
    telling the agent to stop. Only a submit pass, which you approved, lifts it.
  * it stays on the job's own site, the known job-application systems and the job
    boards (allowed_domains); navigating anywhere else is refused by browser-use.
  * at most MAX_STEPS steps; then it stops and the pass reports what is missing.
  * it never types a password and never makes an account: a login or sign-up page ends
    the pass as "login required", and the runner waits for you in the window.
  * a question it has no answer for gets a DRAFT answer, and the review flags it:
    every value is checked against your profile and answers here, and anything that is
    neither is marked as the AI's (applier/review.py flags those in yellow).

browser-use is only needed on the runner's computer; without it the built-ins run.
"""

import asyncio
import logging
import os
import re
import threading
from urllib.parse import urlsplit

# browser-use reports usage to its makers and syncs to their cloud unless told not to:
# nothing about your applications leaves this computer except the AI calls to YOUR server.
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("BROWSER_USE_CLOUD_SYNC", "false")

logger = logging.getLogger("runner.agent")

MAX_STEPS = 40
MAX_FAILURES = 2                     # consecutive failed steps (a refused AI call counts) before it gives up
STEP_TIMEOUT = 150

# Never offered to the agent: web search, files on this computer, PDFs, arbitrary JavaScript,
# and the page-extraction call (a second AI model).
EXCLUDED_ACTIONS = ["search", "save_as_pdf", "write_file", "replace_file", "read_file", "evaluate", "extract",
                    "close"]               # and no closing the tabs other applications wait in (they are locked meanwhile)

# Job-application systems and job boards an application may pass through (their sign-in
# pages included - the agent stops there and you log in).
KNOWN_DOMAINS = ("greenhouse.io", "lever.co", "myworkdayjobs.com", "myworkday.com", "workday.com", "ashbyhq.com",
                 "smartrecruiters.com", "icims.com", "jobvite.com", "bamboohr.com", "workable.com", "recruitee.com",
                 "breezy.hr", "teamtailor.com", "personio.de", "personio.com", "successfactors.com", "taleo.net",
                 "oraclecloud.com", "darwinbox.in", "keka.com", "zohorecruit.com", "zohorecruit.in", "freshteam.com",
                 "linkedin.com", "indeed.com", "naukri.com", "instahyre.com", "wellfound.com", "cutshort.io")
_SECOND_LEVEL = {"co", "com", "net", "org", "ac", "gov", "edu"}


def available() -> str | None:
    """None when the agent can run here, else why not (in words)."""
    try:
        import browser_use  # noqa: F401
    except Exception as e:                                   # not installed, or broken
        return f"browser-use is not installed on this computer ({type(e).__name__})"
    version = _bu_version()
    if version and version.split(".")[0].isdigit() and int(version.split(".")[0]) >= 1:
        # 1.0 is a rewrite (no BrowserSession, no browser_use.llm.openai): the agent below speaks 0.x
        return f"browser-use {version} is installed, but Apex needs 0.13 or later 0.x (pip install \"browser-use>=0.13,<1.0\")"
    return None


def _bu_version() -> str:
    try:
        from importlib.metadata import version
        return version("browser-use")
    except Exception:
        return ""


def site_of(host: str) -> str:
    """boards.greenhouse.io -> greenhouse.io; jobs.tata.co.in -> tata.co.in."""
    parts = [p for p in (host or "").lower().split(".") if p]
    if len(parts) >= 3 and parts[-2] in _SECOND_LEVEL and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def allowed_domains(url: str) -> list[str]:
    host = urlsplit(url or "").hostname or ""
    sites = [site_of(host)] if host else []
    sites += [d for d in KNOWN_DOMAINS if d not in sites]
    out = [f"*.{s}" for s in sites]                  # "*.x" covers x itself too (browser-use)
    if host and host not in sites:
        out.append(host)
    return out


# ── the guard in every page ───────────────────────────────────────

GUARD_JS = r"""
(() => {
  if (window.__apexGuard) return; window.__apexGuard = true;
  const FINAL = /\b(submit|send)\b|^\s*(apply|apply now|finish|complete|confirm)(\s+(application|and submit|my application))?\s*$/i;
  const text = el => ((el.innerText || el.value || el.getAttribute('aria-label') || el.title || '') + '').trim().replace(/\s+/g, ' ').slice(0, 80);
  const filled = () => {
    let n = 0;
    for (const el of document.querySelectorAll('input, textarea, select')) {
      const t = (el.type || '').toLowerCase();
      if (['hidden', 'search', 'submit', 'button', 'image', 'reset'].includes(t)) continue;
      if (t === 'file' ? el.files && el.files.length : (t === 'checkbox' || t === 'radio') ? el.checked : (el.value || '').trim()) n++;
    }
    return n;
  };
  const banner = label => {
    if (document.getElementById('apex-held')) return;
    const b = document.createElement('div');
    b.id = 'apex-held';
    b.textContent = 'Apex: "' + label + '" is held for your review. The form is ready - stop here and report it as done.';
    b.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#b8360f;color:#fff;font:600 15px/1.4 sans-serif;padding:10px 16px;text-align:center';
    (document.body || document.documentElement).appendChild(b);
  };
  const hold = (el, label) => {
    if (el && el.setAttribute) el.setAttribute('data-apex-final', '1');
    window.__apexBlocked = { label: label || 'Submit', url: location.href, at: Date.now() };
    banner(label || 'Submit');
  };
  const userMode = () => { try { return sessionStorage.getItem('apexUserMode') === '1' || sessionStorage.getItem('apexAllow') === '1'; } catch (e) { return false; } };
  const allowed = () => window.__apexAllowSubmit === true || userMode();
  document.addEventListener('click', e => {
    if (allowed()) return;
    const el = e.target && e.target.closest && e.target.closest('button, input[type=submit], input[type=button], [role=button], a');
    if (!el) return;
    const label = text(el);
    const isSubmitType = el.matches('button[type=submit], input[type=submit]') || (el.tagName === 'BUTTON' && !el.getAttribute('type') && el.form);
    const inForm = !!(el.closest('form') || el.matches('[type=submit]'));
    const final = /\b(submit|send)\b/i.test(label) || (FINAL.test(label) && inForm && filled() >= 2) || (isSubmitType && el.form && filled() >= 2 && !/\b(next|continue|save|back|previous|add|upload|search)\b/i.test(label));
    if (final) { e.preventDefault(); e.stopImmediatePropagation(); hold(el, label); }
  }, true);
  document.addEventListener('submit', e => {
    if (allowed() || filled() < 2) return;
    const sub = e.submitter && /\b(next|continue|save)\b/i.test(text(e.submitter));
    if (sub) return;
    e.preventDefault(); e.stopImmediatePropagation(); hold(e.submitter || e.target, e.submitter ? text(e.submitter) : 'Submit');
  }, true);
  const raw = HTMLFormElement.prototype.submit, rawReq = HTMLFormElement.prototype.requestSubmit;
  HTMLFormElement.prototype.submit = function () { if (allowed() || filled() < 2) return raw.call(this); hold(this, 'Submit'); };
  if (rawReq) HTMLFormElement.prototype.requestSubmit = function (s) { if (allowed() || filled() < 2) return rawReq.call(this, s); hold(s || this, s ? text(s) : 'Submit'); };
})();
"""
ALLOW_JS = ("window.__apexAllowSubmit = true; try { sessionStorage.setItem('apexAllow', '1'); } catch (e) {} "
            "document.getElementById('apex-held')?.remove();")      # this tab only, across its page loads
# While an agent works, a tab kept open for you is guarded again (so the agent can never
# press Submit there); USER_MODE_JS hands it back afterwards.
LOCK_JS = ("window.__apexAllowSubmit = false; try { sessionStorage.removeItem('apexUserMode'); "
           "sessionStorage.removeItem('apexAllow'); } catch (e) {}")

# A form kept open for you: your own Submit goes through (and is noticed - USER_SENT_JS), the
# banner says what to do. Kept across reloads of the tab (sessionStorage).
USER_MODE_JS = r"""
(() => {
  try { sessionStorage.setItem('apexUserMode', '1'); } catch (e) {}
  window.__apexAllowSubmit = true;
  const old = document.getElementById('apex-held'); if (old) old.remove();
  if (!document.getElementById('apex-ready')) {
    const b = document.createElement('div');
    b.id = 'apex-ready';
    b.textContent = 'Apex: this application is filled in. Approve it in Apex - or check it here and press Submit yourself.';
    b.style.cssText = 'position:fixed;bottom:0;left:0;right:0;z-index:2147483647;background:#0d7553;color:#fff;font:600 14px/1.4 sans-serif;padding:8px 16px;text-align:center';
    (document.body || document.documentElement).appendChild(b);
  }
  if (!window.__apexWatch) {
    window.__apexWatch = true;
    const mark = () => { window.__apexUserSent = true; try { sessionStorage.setItem('apexUserSent', '1'); } catch (e) {} };
    document.addEventListener('click', e => { const el = e.target && e.target.closest && e.target.closest('[data-apex-final]'); if (el) mark(); }, true);
    document.addEventListener('submit', mark, true);
  }
})();
"""
USER_SENT_JS = "(() => { try { if (sessionStorage.getItem('apexUserSent') === '1') return true; } catch (e) {} return window.__apexUserSent === true; })()"


def install_guard(ctx, allow: bool = False):
    """Put the guard into every page of the browser, now and on every page load (once per browser)."""
    if allow or not getattr(ctx, "_apex_guarded", False):
        ctx.add_init_script(GUARD_JS + (ALLOW_JS if allow else ""))
        if not allow:
            try:
                ctx._apex_guarded = True
            except Exception:
                pass
    for p in list(ctx.pages):
        try:
            p.evaluate(GUARD_JS + (ALLOW_JS if allow else ""))
        except Exception:
            pass


def _closed(page) -> bool:
    try:
        return page.is_closed()
    except Exception:
        return True


def held_in(page) -> dict | None:
    try:
        got = page.evaluate("window.__apexBlocked || null")
    except Exception:
        return None
    if isinstance(got, dict):
        return {"label": str(got.get("label") or "Submit")[:80], "url": str(got.get("url") or "")[:2000]}
    return None


def held(ctx) -> dict | None:
    """The final control the guard held, if any: {"label", "url"}."""
    for p in reversed(list(ctx.pages)):
        try:
            got = p.evaluate("window.__apexBlocked || null")
        except Exception:
            continue
        if isinstance(got, dict):
            return {"label": str(got.get("label") or "Submit")[:80], "url": str(got.get("url") or "")[:2000]}
    return None


def tab_id(page) -> str | None:
    """browser-use's id for a tab: the last 4 characters of its DevTools target id."""
    try:
        cdp = page.context.new_cdp_session(page)
        try:
            return cdp.send("Target.getTargetInfo")["targetInfo"]["targetId"][-4:]
        finally:
            cdp.detach()
    except Exception:
        return None


def work_page(ctx):
    """The tab the agent left the form in: the newest one showing a real page."""
    pages = [p for p in ctx.pages if not (p.url or "").startswith(("about:", "chrome:"))]
    return pages[-1] if pages else (ctx.pages[-1] if ctx.pages else None)


# ── what the agent is told ────────────────────────────────────────

LABELS = {"full_name": "Full name", "first_name": "First name", "last_name": "Last name", "email": "Email", "phone": "Phone",
          "city": "City", "location": "Location", "linkedin": "LinkedIn", "github": "GitHub", "portfolio": "Portfolio"}


def _facts(profile: dict) -> str:
    return "\n".join(f"- {LABELS.get(k, k.replace('_', ' ').capitalize())}: {v}" for k, v in sorted(profile.items()) if str(v).strip())


def build_task(kind: str, job: dict, profile: dict, bank: list, application: dict, kit: dict | None,
               resume_name: str | None, dry_run: bool = False) -> str:
    lines = [f"Apply for the job \"{job.get('title') or 'this role'}\" at {job.get('company') or 'the company'}.",
             f"Start at: {job['url']}", ""]
    if kind == "submit":
        lines += ["The candidate has REVIEWED and APPROVED this application. Fill the form again with exactly the approved "
                  "answers below (the approved answers win over everything else), check every page, then "
                  + ("STOP before the final submit button - this is a practice run, nothing may be sent - and report done."
                     if dry_run else "press the final submit / send button once, wait for the confirmation, and report done."), ""]
    else:
        lines += ["Fill in the whole application form, page by page, with the candidate's facts below. Click buttons like "
                  "Apply, Next or Continue to move through it. NEVER press the final Submit / Send / Apply button that sends "
                  "the application: when every page is filled and you reach that button, stop and report done. If a banner "
                  "says a button is held for review, the form is ready: report done.", ""]
    lines += ["Rules:",
              "- Never create an account and never type a password. If the site wants you to log in or sign up, stop and report "
              "status login_required. If there is a CAPTCHA, stop and report status captcha.",
              "- If the job is closed or no longer accepts applications, report status closed.",
              "- Stay on this job's application. Do not open other sites.",
              "- Answer every question. Use the facts and saved answers first. When nothing below answers a question, write a "
              "short, truthful best answer based on the facts and mark it drafted=true - the candidate checks drafts before "
              "anything is sent. Never invent degrees, employers, numbers or legal statuses: leave those empty and say why.",
              ]
    if resume_name:
        lines.append(f"- Upload the resume file \"{resume_name}\" wherever the form asks for a resume or CV.")
    lines += ["", "Candidate facts:", _facts(profile) or "- (none given)"]
    if application:
        lines += ["", "Answers for THIS application (use exactly these):"] + [f"- {q}: {a}" for q, a in list(application.items())[:100]]
    if bank:
        lines += ["", "Saved answers to questions forms ask often:"] + [f"- {e['question']}: {e['answer']}" for e in bank[:150]]
    if kit and (kit.get("cover_letter") or "").strip():
        lines += ["", "Cover letter (paste it where the form asks for one):", kit["cover_letter"].strip()[:4000]]
    lines += ["", "When you report done, list EVERY field on the form you saw, with the value now in it (empty if you left "
              "it empty), whether the form marks it required, and drafted=true for answers you wrote yourself."]
    return "\n".join(lines)


# ── what the agent reports, checked here ──────────────────────────

def report_models():
    from typing import Literal

    from pydantic import BaseModel, Field

    class FieldReport(BaseModel):
        label: str = Field(description="The question or label as the form shows it")
        type: str = Field(default="text", description="text, textarea, select, radio, checkbox, file, date, number")
        value: str = Field(default="", description="What is in the field now; empty if left empty")
        required: bool = False
        options: list[str] = Field(default_factory=list, description="For select / radio: the choices")
        drafted: bool = Field(default=False, description="True when you wrote this answer yourself")

    class ApplyReport(BaseModel):
        status: Literal["ready", "submitted", "login_required", "captcha", "closed", "stuck"] = Field(
            description="ready: form filled, final submit not pressed; submitted: sent (approved submit only); "
                        "login_required / captcha / closed / stuck: stopped for that reason")
        message: str = Field(default="", description="One sentence: what happened")
        fields: list[FieldReport] = Field(default_factory=list)

    return FieldReport, ApplyReport


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9@.+]+", " ", str(s or "").lower()).strip()


_STOP = {"the", "a", "an", "of", "to", "for", "you", "your", "do", "are", "is", "what", "how", "in", "on", "with", "and", "or", "if", "any", "have"}


def _words(s) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", str(s or "").lower().replace("_", " ")) if w not in _STOP and len(w) > 1}


def _backs(value_norm: str, label: str, where: str) -> bool:
    """Is a matching value really this field's? A short one ("Yes", "30") matches many
    questions, so it also needs the label to share a word with the fact or question."""
    return len(value_norm) >= 6 or bool(_words(label) & _words(where))


def review_fields(fields: list, profile: dict, bank: list, application: dict) -> list[dict]:
    """The agent's field list as review snapshots (universal.py's shape). Where each
    value came from is decided HERE, not by the agent: your answer for this application,
    a profile fact, a saved answer - or else it is the AI's, and the review flags it.
    An answer the agent says it drafted is always the AI's (a short "Yes" that happens to
    equal some profile fact is still a guess)."""
    def index(pairs):
        out = {}
        for where, value, extra in pairs:
            if str(value or "").strip():
                out.setdefault(_norm(value), []).append((where, extra))
        return out
    app = index((k, v, None) for k, v in (application or {}).items())
    prof = index((k, v, None) for k, v in (profile or {}).items())
    saved = index((e.get("question"), e.get("answer"), e.get("id")) for e in bank or [])
    out = []
    for f in fields[:300]:
        d = f if isinstance(f, dict) else f.model_dump()
        label, value, ftype = str(d.get("label") or "").strip()[:300], str(d.get("value") or "").strip()[:4000], str(d.get("type") or "text")[:40]
        if not label or ftype.lower() in ("file", "upload"):
            continue
        hit, v = None, _norm(value)
        found = lambda table: next((x for x in table.get(v, []) if _backs(v, label, x[0])), None)
        if v and not d.get("drafted"):
            if found(app):
                hit = {"source": "application", "label": label, "confidence": 1.0}
            elif found(prof):
                hit = {"source": "profile", "label": label, "confidence": 1.0}
            elif found(saved):
                hit = {"source": "answer_bank", "label": label, "confidence": 1.0, "entry_id": found(saved)[1]}
        out.append({"label": label, "field_key": "_".join(_norm(label).split())[:60] or "field", "type": ftype, "value": value,
                    "options": [str(o)[:200] for o in list(d.get("options") or [])[:100]], "required": bool(d.get("required")),
                    "page": 1, "hit": hit})
    return out


STATUS_ERRORS = {
    "login_required": "Login wall - the site wants you to log in (the agent never types passwords)",
    "captcha": "CAPTCHA on the page - the agent stopped for you",
    "closed": "The job is closed - this posting is no longer accepting applications",
}


class AgentGaveUp(Exception):
    """The agent could not finish; the built-in fillers may still manage. The message says why."""


# ── running it ────────────────────────────────────────────────────

def _in_thread(coro_fn):
    """Run an async function to completion on its own thread and event loop: the runner's
    Playwright (sync API) owns this thread's loop."""
    box = {}

    def go():
        try:
            box["value"] = asyncio.run(coro_fn())
        except BaseException as e:                      # handed back below
            box["error"] = e
    t = threading.Thread(target=go, daemon=True, name="runner-agent")
    t.start()
    t.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


class AgentEngine:
    """One browser-use agent per pass. `agent_factory(**kwargs)` stands in for browser_use.Agent in tests."""

    def __init__(self, *, max_steps: int = MAX_STEPS, agent_factory=None, session_factory=None):
        self.max_steps = max_steps
        self.agent_factory, self.session_factory = agent_factory, session_factory

    def run(self, kind: str, ctx, cdp_url: str, job: dict, payload: dict, emit, resume_path, llm, dry_run: bool = False,
            page=None, refill_open: bool = False) -> dict:
        """The pass's result dict, or AgentGaveUp when the built-ins should try."""
        profile = payload.get("profile") if isinstance(payload.get("profile"), dict) else {}
        given = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
        bank = [e for e in (given.get("bank") or []) if isinstance(e, dict)]
        application = {str(k): str(v) for k, v in (given.get("application") or {}).items()}
        kit = payload.get("kit") if isinstance(payload.get("kit"), dict) else None
        submitting = kind == "submit" and not dry_run
        install_guard(ctx, allow=False)
        page = page or (ctx.pages[0] if ctx.pages else ctx.new_page())
        if submitting:
            page.evaluate(ALLOW_JS)
        if not refill_open:                               # else the form is already filled in this tab: check it, then submit
            try:
                page.goto(job["url"], wait_until="domcontentloaded", timeout=45000)
            except Exception as e:
                raise AgentGaveUp(f"the job page did not open ({type(e).__name__})") from None
            if submitting:
                page.evaluate(ALLOW_JS)
            emit("step", {"step": "opened_page", "message": "Opened the job page"})
        tab = tab_id(page)
        task = build_task(kind, job, profile, bank, application, kit, resume_path.name if resume_path else None, dry_run)
        if refill_open:
            task = task.replace(f"Start at: {job['url']}", "The form is ALREADY FILLED in the current tab - do not reload it or "
                                                         "start again; check every field against the approved answers, fix "
                                                         "what differs")
        _, ApplyReport = report_models()
        emit("step", {"step": "agent_started", "message": f"The browser agent is filling the form (at most {self.max_steps} steps)"})

        def on_step(state, output, n):
            goal = getattr(output, "next_goal", "") or ""
            if goal:
                emit("step", {"step": "agent_step", "n": int(n), "message": f"Agent step {n}: {str(goal)[:200]}"})

        async def go():
            from browser_use import Agent, BrowserSession, Tools
            session = (self.session_factory or BrowserSession)(
                cdp_url=cdp_url, keep_alive=True, allowed_domains=allowed_domains(job["url"]), highlight_elements=False)
            tools = Tools(exclude_actions=list(EXCLUDED_ACTIONS))
            agent = (self.agent_factory or Agent)(
                task=task, llm=llm, browser_session=session, tools=tools, output_model_schema=ApplyReport,
                available_file_paths=[str(resume_path)] if resume_path else None, use_judge=False, enable_signal_handler=False,
                max_failures=MAX_FAILURES, step_timeout=STEP_TIMEOUT, register_new_step_callback=on_step,
                enable_planning=False, calculate_cost=False, generate_gif=False, directly_open_url=False,
                initial_actions=[{"switch": {"tab_id": tab}}] if tab else None)
            try:
                return await agent.run(max_steps=self.max_steps)
            finally:
                try:
                    await session.stop()
                except Exception:
                    logger.debug("the agent's browser session did not stop cleanly", exc_info=True)

        history = _in_thread(go)
        return self._result(kind, ctx, history, ApplyReport, profile, bank, application, dry_run, page)

    def _result(self, kind, ctx, history, ApplyReport, profile, bank, application, dry_run, page=None) -> dict:
        report = None
        try:
            report = history.structured_output
        except Exception:
            report = None
        if report is None:
            raw = history.final_result() if history is not None else None
            try:
                report = ApplyReport.model_validate_json(raw) if raw else None
            except Exception:
                report = None
        page = page if page is not None and not _closed(page) else work_page(ctx)
        hold = held_in(page) if page is not None else None
        url = page.url if page is not None else ""
        fields = review_fields(report.fields if report else [], profile, bank, application)
        errors = [e for e in (history.errors() if history is not None else []) if e]
        status = report.status if report else ("ready" if hold else "stuck")
        if status in STATUS_ERRORS:
            return {"success": False, "error": STATUS_ERRORS[status], "screenshots": [], "missing_fields": [],
                    "review": {"fields": fields, "url": url}}
        if kind == "submit":
            if dry_run:
                return {"success": True, "dry_run": True, "error": "", "screenshots": [], "missing_fields": [],
                        "review": {"fields": fields, "url": url}}
            if status == "submitted" and hold is None:
                return {"success": True, "error": "", "screenshots": [], "missing_fields": [], "review": {"fields": fields, "url": url}}
            raise AgentGaveUp(f"the agent did not confirm the application was sent ({(report.message if report else '') or (errors[-1] if errors else 'no report')})"[:300])
        if status == "submitted" or (status == "ready" and hold is None and _looks_sent(page)):
            # The guard should make this impossible; if the site took it anyway, say so loudly.
            return {"success": False, "error": "The site may have received the application already - check it before approving",
                    "screenshots": [], "missing_fields": [], "review": {"fields": fields, "url": url}}
        if status == "ready" and (fields or hold):
            return {"success": True, "error": "", "screenshots": [], "missing_fields": [], "needs_review": True,
                    "held": hold, "review": {"fields": fields, "url": url}}
        why = (report.message if report and report.message else "") or (errors[-1] if errors else "") or \
            f"it did not finish the form in {self.max_steps} steps"
        raise AgentGaveUp(str(why)[:300])


def _looks_sent(page) -> bool:
    try:
        t = (page.inner_text("body") or "")[:4000].lower()
    except Exception:
        return False
    return bool(re.search(r"thank(s| you) for (applying|your application)|application (has been )?(submitted|received|sent)", t))
