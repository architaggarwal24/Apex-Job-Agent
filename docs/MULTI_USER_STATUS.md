# Accounts on one computer

Apex is a desktop app. Its engine listens only on 127.0.0.1 and answers only the
app's own window (`server/desktop_gate.py`), so nobody else on the network, and
no web page in your browser, can reach it. Sign-in stays so that more than one
person can share a computer (or so a second account can try Apex) without seeing
each other's applications.

**Short version: one account per person on the same computer is fine. A second
account does not yet get its own profile, resume or AI keys** — it gets a 403
where it should get its own copy. `ALLOW_SIGNUP` defaults to `false` for that
reason.

## What's done and tested

| Area | State |
|---|---|
| Reaching the engine | loopback only; a per-launch random cookie (`apex_desktop`, HttpOnly, SameSite=Strict) set by the window, checked on every request and the WebSocket; no API docs page |
| Accounts | scrypt-hashed passwords, email normalisation, deactivation |
| Sessions | signed + expiring cookie, `HttpOnly`, `SameSite=Lax` |
| Global auth gate | every route requires a session unless allow-listed (`/login`, `/api/auth/*`); deactivated accounts lose access immediately |
| WebSocket | own session **and ownership** check |
| Login brute-force | 5 failures / 15 min per account, 20 / 15 min overall; `429` + `Retry-After` |
| Sign-up policy | first account always allowed; then closed unless `ALLOW_SIGNUP=true` |
| Jobs data | fully per-user (`JobsDB(user_id=…)`); pre-existing rows are adopted by account #1 |
| Secrets at rest | LLM API keys and saved job-site sessions encrypted (Fernet); key from `APP_ENCRYPTION_KEY` or an auto-generated `data/.master.key` |
| Job-site passwords | none stored anywhere, ever; logins come from your own browser ("Bring my logins") |
| Browser work | done by the app's browser worker on this computer, one per account, each in its own Apex browser profile |

Run the tests: `python tests/run.py`

## Before setting `ALLOW_SIGNUP=true`

A second account can not *read or change* the owner's data: the profile, resume,
search preferences, ghostwriter, apply status/limits, screenshots and owner-only
settings are behind `require_owner` or a per-job ownership check. What is missing
is giving a second account its *own* copy:

1. **Profile / resume** — `ProfileDB` is one global profile. Needs `user_id`, like `JobsDB`.
   Files: `db/profile_db.py`, `server/routes/onboarding.py`.
2. **Tracking + ghostwriter routes** — `server/routes/tracking.py`,
   `server/routes/ghostwriter.py`, `tracking/pipeline.py` still call `JobsDB()` unscoped.
3. **Settings** — AI keys are shared by the computer. Decide: owner-level (the owner
   pays for everyone's AI calls) or each account brings its own key.
4. **Daily cap** — `/api/apply/limits` counts applications across all accounts.

## Threat model, stated plainly

- Encryption at rest stops someone reading a copied database, backup or cookie file.
  It does **not** stop someone who can run programs as you on this computer, because
  the app must be able to decrypt. `core/crypto._load_or_create_key()` is the one
  place to change for an OS keychain.
- The window cookie keeps out web pages and other users' programs that only know the
  port; it is not a defence against malware running as you.
- Automated applying can break job sites' terms of service (LinkedIn, Indeed). Apex
  fills forms and waits for your approval by default; auto-submit is off until you
  turn it on.
