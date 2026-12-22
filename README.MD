# Apex Job Agent

[![License: Proprietary](https://img.shields.io/badge/license-proprietary-lightgrey.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.14-blue)
![Node](https://img.shields.io/badge/node-%E2%89%A520.9-green)

A job-search agent for your desktop (Windows). Apex finds jobs, scores them against your profile, prepares
a tailored application for each one, and fills in the forms in a browser window on your computer, then
**stops and shows you exactly what it filled in before anything is submitted.** You stay in control:
submission is a deliberate action unless you have explicitly switched on auto-approval rules that the agent
has to earn.

Apex is a desktop app, not a website: everything runs on your computer, in the Apex window, with your data
in your own app-data folder.

## Contents

- [What it does](#what-it-does)
- [How an application flows](#how-an-application-flows)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Running it](#running-it)
- [Configuration](#configuration)
- [The desktop app](#the-desktop-app)
- [Project layout](#project-layout)
- [Tests](#tests)
- [Security and multi-user status](#security-and-multi-user-status)
- [Responsible use](#responsible-use)
- [Licence](#licence)

## What it does

**Find and rank jobs**

- Scrapes **LinkedIn**, **Indeed** and **Naukri** for your target titles and locations (LinkedIn and Indeed are
  limited to their Easy Apply listings), de-duplicates against what you already have, and keeps everything in
  a local SQLite database.
- The same job seen on two sources (a LinkedIn card and the company's own board) is saved once; its detail
  says where else it was listed.
- **Dealbreakers** are checked the moment a job is found, before any AI call: blocked companies, a salary
  floor, title words, remote only (or remote plus your places), visa sponsorship, and an experience gap
  (Settings > Applying > Skip these).
- An LLM scores each new job from 0 to 100 against your profile and gives a reason, plus what matches and
  what's missing. Jobs below `AUTO_SKIP_SCORE_THRESHOLD` are skipped automatically. A listing scored before
  (a re-post, a second source) reuses its score instead of paying for another call.
- For the best matches it writes a job brief and a tailored version of your resume.

**Prepare applications**

- **Your resume, built once (the Resume page):** read from your resume file (or your profile, or pasted text) into
  sections you can edit, in four designs (Classic, Modern, Minimal, Executive) with a live preview, downloadable as
  PDF, Word or LaTeX, with every save kept as a version. A **review** scores it the way an applicant tracking
  system, a recruiter and a hiring manager would, and suggests rewrites of your own lines that you can apply in
  one click. (Brought over from ResumeAI.)
- **A resume tailored for every application, checked by code:** each job gets a copy of that resume rewritten for
  its description (the most relevant lines first, in the job's terms), printed to PDF in your design and uploaded
  instead of your file. A **fact check** builds the copy from your own resume and only lets in what passes:
  employers, titles, dates and degrees are always yours word for word; a number or a tool your resume does not
  have goes back to your wording; an invented job or skill is dropped. Review shows every reworded line next to
  your original and what the check took back, and you can use your standard resume for any job instead.
- **Resume variants:** keep several PDFs ("Backend", "Data", "Management"), each tagged. The agent picks the best
  one per job.
- **Application kits:** for each job, a chosen resume, a short tailored summary and a cover letter, versioned so
  you can regenerate or edit them.
- **Answer bank:** every question an application form has asked you, and the answer you gave, so the same question
  is answered the same way next time. Standard questions (name, email, phone, links) are answered from your
  profile without calling an LLM.

**Apply, with you in the loop**

- A background **queue worker** works through the jobs you approve, highest score first, one at a time. It never
  submits on its own.
- **Site adapters** for Greenhouse and Lever, plus a **universal form filler** that uses the LLM to read and fill
  any other HTML application form. Site type detection also recognises Workday, Ashby and SmartRecruiters, so
  reliability is tracked per site. Workday's list-style dropdowns and its multi-step "Save and Continue" flow are
  handled by the universal filler (experimental: built against a replica, not live tenants).
- **Answers in the right shape:** a dropdown gets the option that means your answer ("30 days" picks "1 Month",
  4 years picks "3-5 years", "Yes" picks "Yes, I am authorised..."), never the first option as a guess; a salary
  asked in rupees per year or month, or a notice period in months, is converted from your profile.
- **Every field is read back** once the form is filled (uploads go first, because many sites read the resume and
  type over other fields); a field the page changed is filled again, or flagged.
- **Sensitive questions** (gender, ethnicity, disability, veteran status, criminal record) are never answered by
  the AI's guess: your own answer, else "Prefer not to say" when the form offers it, else a question for you.
  Declarations ("I certify the above is true") are always flagged in review. No password field is ever typed into.
- **Questions for you:** the questions of queued Greenhouse jobs are read before any browser opens, and every
  question nobody can answer yet, across all your jobs, is on one page. Answer once; waiting applications carry on.
- A **review packet** for every application lists each field the agent saw, what it put there, where that value
  came from (profile, answer bank, or an AI guess), how confident it is, and what to double-check. Only the flagged
  fields are shown at first. Correct anything, then approve or reject, in the app or from Telegram (optional
  Approve and Skip buttons; Approve only when nothing is flagged).
- **Apply modes:** `auto` (the agent drives the form) or `assist` (the agent prepares a copy-ready answer pack and
  you apply on the site yourself, then record it). Out of the box LinkedIn and Indeed are on `assist` and
  everything else is on `auto`; both are configurable per site type.
- **Pre-flight checks** run before any browser is opened, and every failure is sorted into one of nine classes
  (CAPTCHA, login required, unsupported form, unanswered question, closed job and so on) so the job lands in
  **Needs you** with a reason instead of failing silently.
- **Autonomy (off by default):** let the agent approve applications itself, but only for site types where a
  measured record shows it has earned it (minimum score, minimum number of human-reviewed attempts, success rate,
  every field sourced from your answer bank or profile, a per-day cap). Any failure on a site type switches its
  rules off until you turn them back on.

**Track the whole hunt**

- One lifecycle for every job:
  `found → queued → preparing ⇄ needs_you → ready_for_review → submitted → recruiter_screen → technical_round →
  hiring_manager → offer`, with `rejected`, `withdrawn`, `skipped` and `failed` as terminal states. Every move is
  recorded on a timeline and streamed live to the UI.
- **Ghostwriter:** a per-job chat assistant that knows the job description, your profile and your tailored resume.
  It drafts cover letters, likely interview questions with suggested answers, and screening-question responses.
- **Follow-ups:** reminders with a drafted message. Apex never sends one for you.
- **Interview and offer prep:** generated in the background when a card reaches a technical round, a hiring-manager
  round or an offer, plus a place to record the components of offers you receive (base, variable, bonus, equity).
- **Insights:** how your applications actually turned out, and what that says about your score threshold.
- **Backups:** one .zip of everything (every database, your resume files and saved logins as they are stored), made
  every day while the app is open and on demand in Settings > You & alerts > Backups; the newest 7 are kept. The
  encryption key is deliberately not in it, so keep a copy of the key somewhere else.
- **Notifications** by e-mail (SMTP) and/or Telegram when the agent needs you, a review is ready, a follow-up is
  due or an interview is coming up. Digests, rate limits and quiet hours are built in.

**LLM providers:** NVIDIA NIM, OpenRouter, Google Gemini, Ollama (local), Anthropic and OpenAI. Pick one with
`LLM_PROVIDER` or in Settings.

## How an application flows

```text
scrape ─▶ score ─▶ you approve ─▶ queue worker prepares it ─▶ review packet ─▶ you approve ─▶ submit
 LinkedIn   0-100   (or auto-skip)   kit + form filled, no submit   check every field    (or an autonomy rule
 Indeed                                                                                    that has earned it)
 Naukri
                          anything blocked ─▶ "Needs you", with the reason
```

## Requirements

**To use Apex:** Windows 10 or 11 (64-bit), a Chromium-based browser (Chrome, Edge, Opera, Brave, Dia or Comet;
Apex falls back to its own Chromium), and an API key for one LLM provider, or a local
[Ollama](https://ollama.com) install. Install it with the setup file from the releases page.

**To work on the code:**

- **Python 3.14** (CI, the release builds and the engine all use it; 3.11 to 3.13 also work)
- **Node.js 20.9+**, to build the UI
- **Rust** (rustup), to build the desktop app

## Quick start

For development, from a checkout:

```bash
# 1. Python environment
python -m venv .venv
.venv\Scripts\activate                # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# 2. Configure (optional: everything can be set in the app's Settings)
copy .env.example .env               # macOS / Linux: cp

# 3. Build the UI once
cd frontend && npm install && npm run build && cd ..

# 4. Run the desktop app (it starts the engine itself)
cd desktop && npm install && npm run dev
```

The Apex window opens. **Create your account; the first account becomes the owner.** Then follow the
get-started checklist on the Today page: upload a resume, answer the few questions most forms ask, set the
job titles and places to search, and run a search.

Worth doing before the first applications:

- Pick your AI provider in Settings > AI model and press Test.
- Pick the browser Apex should use in Settings > Applying > Where it runs.
- Turn on **Practice mode** (Settings > Applying) for your first few runs, so nothing is ever submitted.

The first time a job site needs a login, Apex brings its browser window forward and waits for you to sign in
there (or bring your logins from your everyday browser with the extension, under Settings > Job-site logins).

## Running it

You run the desktop app; it starts the engine (`main.py`, packaged inside it) on a free `127.0.0.1` port with
a token made for that launch, and the engine answers nothing but the Apex window. Closing the window keeps
Apex in the tray so queued applications and the daily search keep going; **Quit Apex** in the tray stops it.

The engine on its own is for development and maintenance:

| Command | What it does |
|---|---|
| `python main.py --pipeline` | Run the search and scoring once, then exit |
| `python main.py --pipeline --quick` | Same, in quick mode (2 titles x 2 locations) |
| `python main.py --parse` | Parse `resume.pdf` from the project root and seed the profile |
| `python main.py --dev-ui` | Developer mode: the engine plus the Next.js dev server with hot reload, in a normal browser at `http://localhost:3000` |

Plain `python main.py` refuses to start without the desktop app's token and says to open the app.

The UI has seven pages: **Today** (get-started checklist and what needs you), **Applications** (board, list and
review queue, with a side panel per application), **Questions** (every question only you can answer, across
all your jobs, answered once), **Insights** (outcomes, and what the AI cost this week), **Profile**, **Resume**
(your resume, its designs, downloads, review and versions) and **Settings**.

## Configuration

Almost everything is set in the app's Settings, where API keys are stored encrypted. A `.env` file (copy
`.env.example`) is read in development; the installed app keeps its own data folder. The daily search time is
in Settings > Job search > Job feeds ("Search every day at"); it runs while the app is open.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `nvidia` | `nvidia`, `openrouter`, `gemini`, `ollama`, `anthropic` or `openai` |
| `LLM_TEMPERATURE` | `0.1` | Sampling temperature |
| `NVIDIA_NIM_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | | Key for the provider you use |
| `*_MODEL` (for example `ANTHROPIC_MODEL`) | see `.env.example` | Model name per provider |
| `OLLAMA_MODEL`, `OLLAMA_BASE_URL` | `qwen3:8b`, `http://localhost:11434/v1` | Local Ollama. The base URL must end in `/v1` |
| `OPERA_EXECUTABLE_PATH`, `OPERA_USER_DATA_DIR` | | Only for searching with the Browser engine (LinkedIn / Indeed / Naukri pages) |
| `BROWSER_HEADLESS`, `BROWSER_SLOW_MO` | `false`, `60` | Browser behaviour for that search engine |
| `APP_SECRET_KEY` | auto-generated | Session signing key (32+ random characters if you set it) |
| `APP_ENCRYPTION_KEY` | auto-generated | Fernet key that encrypts API keys and saved site sessions |
| `ALLOW_SIGNUP` | `false` | Leave off. See multi-user status below |
| `DRY_RUN` | `false` | Go through the motions without submitting anything |
| `DAILY_APPLY_LIMIT` | `30` | Maximum applications per day |
| `AUTO_SKIP_SCORE_THRESHOLD` | `30` | Auto-skip jobs scoring below this (`0` keeps everything) |
| `MIN_DELAY_BETWEEN_APPLIES`, `MAX_DELAY_BETWEEN_APPLIES` | `45`, `120` | Random pause (seconds) between applications |
| `APEX_CLOUD_URL`, `APEX_CLOUD_ANON_KEY` | empty | Optional: your Apex account (Supabase) for syncing a job-search summary to the website. See `core/cloud.py` for exactly what is sent |

If you leave the two keys unset, Apex generates `.session_secret` and `.master.key` in its data folder
(`%APPDATA%\com.apex.desktop\data` in the installed app, `data/` in development).
**Back up `.master.key`:** if you lose it, encrypted data cannot be recovered.

## The desktop app

`desktop/` is the app (Tauri 2, Rust): a window and a tray icon, your data in your own app-data folder, an
installer and updates. It runs the engine, packaged with PyInstaller, as a sidecar on a free loopback port and
lets only its own window in (`server/desktop_gate.py`). Build it with `desktop\scripts\build-engine.ps1` and
then `npm run build` in `desktop/`; see [`desktop/README.md`](desktop/README.md).

**The browser work.** Each application pass is done by the app's built-in runner (`runner/`, started by
`applier/local_runner.py`): it opens the browser you picked, in an Apex profile of its own and a window you can
watch, fills the form (with the browser agent when that is on), keeps a filled form open in its tab until you
approve it, and waits for you on a CAPTCHA or a login. "Bring my logins" (`runner/extension/`) copies your
job-site logins from your everyday browser into that profile; it pairs once with a code shown in Settings. No
cookie or password ever leaves your computer.

## Project layout

```text
apex_agent/
├── main.py                 the engine's entry point (the desktop app starts it; pipeline and resume tools)
├── core/                   config, auth, crypto, LLM client, browser, notifier, throttle, shutdown
├── db/                     SQLite stores: jobs, lifecycle, profile, settings, users, resumes, kits,
│                           review, answer bank, autonomy, follow-ups, prep, outcomes, runner
├── scraper/                linkedin.py, indeed.py, naukri.py
├── intelligence/           scorer, briefer, ghostwriter, follow-ups, interview/offer prep; the resume
│                           builder: resume_schema, resume_templates, resume_export, resume_parse,
│                           resume_tailor (tailoring + the fact check), resume_check (the review)
├── applier/                queue worker, session orchestrator, universal form filler, review packets,
│   │                       autonomy, apply modes, preflight, failure classes, kits, answer pack
│   └── adapters/           Greenhouse and Lever, on a shared declarative form adapter
├── runner/                 the browser worker the app runs (runner.py), its browser picker, the logins extension
├── tracking/               pipeline.py: scrape → dedupe → score → brief
├── server/                 the engine's FastAPI app, routes/, WebSocket and SSE, the desktop-window gate
├── frontend/               Next.js 16 + React 19 UI (static export the engine serves to the window)
├── desktop/                the desktop app: Tauri shell, engine packaging, installer
├── tests/                  unittest suite and fixtures
├── docs/                   HOW_TO_TEST, MULTI_USER_STATUS, security-audit (report + fixes)
└── .env.example
```

## Tests

```bash
python tests/run.py            # the whole suite, one process per CPU core (what CI runs)
python tests/run.py --fast     # without the real-browser tests, about a minute
python -m unittest tests.test_lifecycle -v      # one file
```

To run the quick tests before every push, turn on the hook once per clone:
`git config core.hooksPath .githooks` (skip it for one push with `git push --no-verify`).

**The form test set.** `python -m applier.formgym` fills the saved forms in `tests/forms` (and the adapter
fixtures) in a headless Chromium and prints a score per form: how many fields ended up holding the right
answer. No AI is called. To add a form, save its HTML under `tests/forms` and describe it in
`tests/forms/cases.json`; `tests/test_formgym.py` fails if any form scores below its `min_score`.

The suite is plain `unittest` (about 1,900 tests) and uses real throwaway SQLite files rather than mocks.
It never touches your own Apex: every run gets a throwaway data folder, ignores your `.env` and makes no
AI calls. Running all files in one process: `python -m unittest discover -s tests -t .` (keep `-t .`). The
HTTP-layer tests (auth gate, routes, WebSocket) need FastAPI and skip themselves without it, so run
`pip install -r requirements.txt` first. If one of those fails, believe the test first.

## Security and multi-user status

- The engine listens on `127.0.0.1` only and answers only the Apex window: the app makes a random token for each
  launch and the engine refuses every request without it (`server/desktop_gate.py`). Other programs and web pages
  on your computer can't use it.
- Passwords are hashed with scrypt; sessions are signed, expiring, `HttpOnly` and `SameSite=Lax` cookies; every
  route sits behind a login gate; login attempts are throttled.
- API keys and saved job-site sessions are encrypted at rest. **No job-site password is stored anywhere.**
- Sign-up is closed after the first (owner) account. Do not set `ALLOW_SIGNUP=true`: the profile, settings and
  parts of the apply flow are still global, so a second account on the same computer would see the owner's data.
- Every finding of the security audit is fixed and has a regression test: see
  [`docs/security-audit/FIXES.md`](docs/security-audit/FIXES.md).

[`docs/MULTI_USER_STATUS.md`](docs/MULTI_USER_STATUS.md) has the full list of what is done for more than one
account and the threat model.

## Responsible use

Automating applications can break the terms of service of LinkedIn, Indeed and other job sites, and an account can
be restricted or suspended as a result. That is why LinkedIn and Indeed default to `assist` mode. Use Apex on your
own accounts, keep the daily limit modest, review what it fills in, and take responsibility for what you submit.

## Licence

Proprietary. Copyright (c) 2026 Archit Aggarwal. All rights reserved. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the open-source components Apex uses.
