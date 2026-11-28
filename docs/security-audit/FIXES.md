# Security audit: fixes

Every confirmed finding in [REPORT.md](REPORT.md) is fixed. Each fix has a regression test
in `tests/test_audit_fixes.py` (or the module test named below) that fails on the code as
it was audited and passes now.

| # | Finding | Fix | Test |
|---|---|---|---|
| 1 | `wait=NaN` runner claim never times out and survives token revocation | NaN is refused (400). The claim's `UPDATE` requires a live token, and the poll loop rechecks the token every second. Revoking a token immediately returns its claimed tasks to the sweep: apply/refill tasks are re-queued, and submits are parked as lost, never re-run. | `test_runner.ClaimTests.test_a_nan_wait_is_refused_not_an_endless_poll`, `TaskStoreTests.test_a_revoked_token_can_never_claim`, `test_revoking_returns_what_the_token_held_to_the_sweep` |
| 2 | Per-application answers overwrite master work-authorization / identity facts | An answer updates the profile only for a key that is one of this application's prompts **and** in `CORRECTABLE_FIELDS`. Work authorization, sponsorship and identity keys are never rewritten by a form answer. | `test_answer_fill...test_an_answer_never_rewrites_work_authorization_or_identity_in_the_profile` |
| 3 | Any signed-in user can read apply session JSON and screenshots | `/api/apply/status/{id}` checks the job belongs to the caller. The public `/screenshots` static mount is replaced by a route that parses the job id from the file name and serves the file only to that job's owner. | `OwnerBoundaryTests.test_apply_status_...`, `test_screenshots_are_served_only_to_the_jobs_owner` |
| 4 | Ghostwriter routes readable by non-owners | All four routes are owner-only and look the job up through the caller. | `test_ghostwriter_is_owner_only` |
| 5 | `--dev-ui` + forged `X-Forwarded-For` bypasses the login throttle | uvicorn proxy-header trust is off unless `TRUSTED_PROXY_IPS` names the proxy. | `ProxyHeaderTests` |
| 6 | Non-owners can read/overwrite the global profile, resume and search preferences | Profile, resume upload, search-prefs and status routes are owner-only. | `test_profile_resume_prefs_and_status_are_owner_only` |
| 7 | Unbounded resume upload parsed on the event loop | Reads at most 5 MB, checks the PDF signature (`413`/`400`), writes atomically, caps parsing at 6 pages, and runs the parse and LLM call in a worker thread with a timeout. | `test_resume_upload_is_bounded_and_checked` |
| 8 | Open SSE stream / WebSocket outlive session revocation | The SSE stream rechecks the session at most every 5 s and before each batch. The WebSocket rechecks it before every message and ping, and closes with code 1008. | `SseRevocationTests` |
| 9 | Approved submit re-reads the live form and sends unreviewed values | The submit pass gets the approved packet. Before any click that advances the form, every filled value must match it, or nothing is sent and the job goes back for review. On the runner, a reviewed real submit always uses the checked built-in filler, never the browser agent. | `SubmitHeldToReviewTests` |
| 10 | Autonomy exceeds the daily cap via the runner | The cap counts open real submit tasks as well as sent applications (`applied_or_in_flight`). The runner hub also refuses to hand out a real submit once the cap is reached. | `DailyCapCountsRunnerSubmitsTests` |
| 11 | Failed scoring stored as 50 | Scoring fails closed: an exception or an invalid reply leaves `ai_score` empty, so the quality gate and autonomy rules refuse the job. | `ScoreFailsClosedTests` |
| 12 | `/api/apply/limits` leaks the owner's activity | Owner-only, scoped to the caller. | `test_apply_status_and_limits_...` |
| 13 | Generic settings reads expose notification addresses and secret suffixes | Non-owners never receive `notify_*` keys or secrets from `GET /api/settings`, and get `403` for them from `/api/settings/raw/{key}`. | `test_settings_reads_hide_...` |

## Leads from NEEDS-VALIDATION.md

- **Runner screenshot upload spooled before auth.** Fixed. A pure ASGI guard (`RunnerUploadGuard` in
  `server/routes/runner.py`) requires a declared `Content-Length` of at most 3 MB and a live runner token
  **before** any body byte is read, then counts the bytes as they arrive (`RunnerUploadGuardTests`).
- **Unbounded PDF decompression on resume upload.** Mitigated: there is a 5 MB upload cap, a 6-page
  extraction cap, and the parse runs off the event loop with a timeout.
- **First apply pass is not bound to the queued job's origin.** Fixed (`applier/origin.py`). Before any
  field is typed, in the first pass, the refill and the submit, the page the Apply button led to must be on
  the site of the form being applied on or of its listing, on a known application or job-board site (the
  same list the browser agent is held to), or on the hiring company's own site judged strictly by its name.
  Anywhere else, the pass stops, fills nothing and says where the button led. Job links that are not
  http(s) are never opened. The refill and submit passes now also follow the tab the Apply button opens
  (they used to keep the listing page). Tests: `tests/test_origin.py`, `UniversalStepTests`.

## Also fixed while verifying

- `JobsDB` timestamps now go through the injected clock (`add`, scores, notes, steps), so
  time-based logic like stale stages and follow-ups is deterministic in tests and uses one
  time source.
