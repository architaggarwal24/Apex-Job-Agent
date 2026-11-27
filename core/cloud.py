"""
core/cloud.py - optional cloud sync with your Apex account (the hosted website).

Apex runs on your computer. Signing in to your Apex account here lets this computer
copy a SUMMARY of your job search to the account, so the website's dashboard can show
it. Nothing comes back down except the account itself, and nothing is sent until you
sign in.

    status()                    {"configured", "connected", "email", "last_sync", "device"}
    connect(email, password)    sign in (Supabase password grant); keeps only the refresh token
    disconnect()                forget the account on this computer (cloud data stays until you delete it)
    sync()                      push the profile summary and the applications list now

WHAT IS SENT (and nothing else):
  * a profile summary: name, email, phone, profile links, city / state / country, current
    role, years of experience, and highest degree, field, university and graduation year
    (SYNCED_PROFILE_FIELDS - an allowlist, so a new profile field stays on the computer
    unless it is added here and to the privacy policy)
  * each application: title, company, location, source, stage, AI score, when it was
    found / applied / last moved
  * this computer's name and Apex version, so the dashboard can say where it came from

NEVER SENT: API keys, job-site cookies or sessions, resumes, screenshots, form
answers, cover letters, notes, the answer bank, passwords, and these profile fields:
date of birth, gender, nationality, salary and notice period, marks and scores, and the
identity answers (work authorization, sponsorship, veteran, disability, ethnicity).

The website is a Supabase project. Its URL and public (anon) key come from
APEX_CLOUD_URL / APEX_CLOUD_ANON_KEY; row-level security on every table means a
token can only read or write its own rows (see site/supabase/migrations/).
The refresh token is stored encrypted (settings keys ending in _token are).
"""

from __future__ import annotations

import hashlib
import logging
import os
import platform
import time
from datetime import datetime, timezone

import httpx

from core.config import VERSION as APP_VERSION

logger = logging.getLogger(__name__)

TIMEOUT = 20.0

# Settings keys (db/settings_db.py encrypts *_token).
K_EMAIL, K_REFRESH, K_LAST, K_DEVICE = "cloud_email", "cloud_refresh_token", "cloud_last_sync", "cloud_device_id"

# The only profile fields that leave the computer (the privacy policy lists the same ones).
SYNCED_PROFILE_FIELDS = (
    "full_name", "first_name", "last_name", "email", "phone",
    "linkedin_url", "github_url", "portfolio_url",
    "location_city", "location_state", "location_country",
    "current_role", "experience_years",
    "highest_degree", "degree_field", "university_name", "graduation_year",
)
APPLICATION_FIELDS = ("title", "company", "location", "source", "stage", "ai_score",
                      "found_at", "applied_at", "stage_entered_at")
# The website's column limits (site/supabase/migrations): one value over them would fail the whole batch.
TEXT_LIMITS = {"title": 300, "company": 200, "location": 200, "source": 40, "stage": 40}


class CloudError(Exception):
    """Something the person can act on; the message says what."""


def config() -> tuple[str, str]:
    url = (os.getenv("APEX_CLOUD_URL") or "").strip().rstrip("/")
    key = (os.getenv("APEX_CLOUD_ANON_KEY") or "").strip()
    return url, key


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CloudClient:
    """Thin client for the Supabase auth + REST endpoints Apex needs. `transport`
    lets tests answer requests without a network."""

    def __init__(self, url: str, anon_key: str, transport: httpx.BaseTransport | None = None):
        if not url or not anon_key:
            raise CloudError("Cloud sync is not set up: add APEX_CLOUD_URL and APEX_CLOUD_ANON_KEY to .env")
        if not url.startswith("https://") and not url.startswith("http://localhost") and not url.startswith("http://127.0.0.1"):
            raise CloudError("APEX_CLOUD_URL must be an https:// address")
        self.url, self.key = url, anon_key
        self.http = httpx.Client(timeout=TIMEOUT, transport=transport, follow_redirects=False)

    def _headers(self, access: str | None = None, **extra) -> dict:
        h = {"apikey": self.key, "Content-Type": "application/json"}
        h["Authorization"] = f"Bearer {access or self.key}"
        h.update(extra)
        return h

    def _token(self, grant: str, body: dict) -> dict:
        try:
            r = self.http.post(f"{self.url}/auth/v1/token", params={"grant_type": grant},
                               headers=self._headers(), json=body)
        except httpx.HTTPError as e:
            raise CloudError(f"Could not reach your Apex account ({type(e).__name__})") from None
        if r.status_code in (400, 401):
            raise CloudError("Email or password is wrong, or the email is not confirmed yet"
                             if grant == "password" else "Your sign-in expired. Sign in again.")
        if r.status_code >= 300:
            raise CloudError(f"The account service answered {r.status_code}")
        j = r.json()
        if not j.get("access_token") or not j.get("refresh_token"):
            raise CloudError("The account service gave no session")
        return j

    def sign_in(self, email: str, password: str) -> dict:
        return self._token("password", {"email": email, "password": password})

    def refresh(self, refresh_token: str) -> dict:
        return self._token("refresh_token", {"refresh_token": refresh_token})

    def upsert(self, access: str, table: str, rows: list[dict], on_conflict: str) -> None:
        if not rows:
            return
        try:
            r = self.http.post(f"{self.url}/rest/v1/{table}", params={"on_conflict": on_conflict},
                               headers=self._headers(access, Prefer="resolution=merge-duplicates,return=minimal"),
                               json=rows)
        except httpx.HTTPError as e:
            raise CloudError(f"Could not reach your Apex account ({type(e).__name__})") from None
        if r.status_code >= 300:
            raise CloudError(f"Saving {table} failed ({r.status_code})")

    def delete_stale(self, access: str, user_id: str, device_id: str, before: str) -> None:
        """Remove this computer's applications that this sync did not touch (deleted locally).
        Keyed on the sync's start time, so the request stays small however many there are."""
        params = {"user_id": f"eq.{user_id}", "device_id": f"eq.{device_id}", "synced_at": f"lt.{before}"}
        try:
            r = self.http.delete(f"{self.url}/rest/v1/synced_applications", params=params,
                                 headers=self._headers(access, Prefer="return=minimal"))
        except httpx.HTTPError:
            return
        if r.status_code >= 300:
            logger.warning(f"[Cloud] could not prune old applications ({r.status_code})")


# ── what is sent ─────────────────────────────────────────────────────

def profile_payload(profile_db) -> dict:
    """{field: value} for the allowlisted fields that have a value."""
    out = {}
    for fields in profile_db.get_by_category().values():
        for f in fields:
            if f.get("key") in SYNCED_PROFILE_FIELDS and f.get("value") not in (None, ""):
                out[f["key"]] = str(f["value"])[:2000]
    return out


def job_key(job_id: str) -> str:
    """A stable, opaque key per application (the local id is never sent as is)."""
    return hashlib.sha256(f"apex:{job_id}".encode()).hexdigest()[:24]


def application_rows(jobs: list[dict], user_id: str, device_id: str, synced_at: str | None = None) -> list[dict]:
    synced_at = synced_at or _now_iso()
    rows = []
    for j in jobs:
        row = {k: j.get(k) for k in APPLICATION_FIELDS}
        for k in ("found_at", "applied_at", "stage_entered_at"):
            row[k] = (row[k] or None)
        for k, limit in TEXT_LIMITS.items():
            row[k] = str(row[k])[:limit] if row[k] is not None else None
        score = row["ai_score"]
        row["ai_score"] = score if isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= 100 else None
        row.update(user_id=user_id, device_id=device_id, job_key=job_key(j["job_id"]), synced_at=synced_at)
        rows.append(row)
    return rows


# ── the service the routes call ──────────────────────────────────────

class CloudSync:
    def __init__(self, settings, *, client: CloudClient | None = None, profile_db=None, jobs_db=None, clock=time.time):
        self.settings = settings
        self._client = client
        self._profile_db, self._jobs_db = profile_db, jobs_db
        self.clock = clock

    def client(self) -> CloudClient:
        if self._client is None:
            self._client = CloudClient(*config())
        return self._client

    def device_id(self) -> str:
        dev = self.settings.read(K_DEVICE, "")
        if not dev:
            import uuid
            dev = str(uuid.uuid4())
            self.settings.write(K_DEVICE, dev)
        return dev

    def status(self) -> dict:
        url, key = config()
        return {"configured": bool(url and key), "connected": bool(self.settings.read(K_REFRESH, "")),
                "email": self.settings.read(K_EMAIL, ""), "last_sync": self.settings.read(K_LAST, ""),
                "device": platform.node() or "this computer"}

    def connect(self, email: str, password: str) -> dict:
        email = (email or "").strip().lower()
        if not email or not password:
            raise CloudError("Enter the email and password of your Apex account")
        session = self.client().sign_in(email, password)
        self.settings.write(K_REFRESH, session["refresh_token"])
        self.settings.write(K_EMAIL, (session.get("user") or {}).get("email") or email)
        return self.status()

    def disconnect(self) -> dict:
        self.settings.write(K_REFRESH, "")
        self.settings.write(K_EMAIL, "")
        self.settings.write(K_LAST, "")
        self.settings.write(K_DEVICE, "")      # a new id for the next account: device rows belong to one account
        return self.status()

    def _session(self) -> dict:
        token = self.settings.read(K_REFRESH, "")
        if not token:
            raise CloudError("Sign in to your Apex account first")
        session = self.client().refresh(token)
        self.settings.write(K_REFRESH, session["refresh_token"])       # refresh tokens rotate
        return session

    def sync(self) -> dict:
        session = self._session()
        access, user_id = session["access_token"], (session.get("user") or {}).get("id")
        if not user_id:
            raise CloudError("The account service did not say who you are")
        client, device = self.client(), self.device_id()
        client.upsert(access, "devices", [{"id": device, "user_id": user_id, "name": (platform.node() or "Computer")[:80],
                                           "app_version": APP_VERSION, "last_seen_at": _now_iso()}], "id")
        profile = profile_payload(self._profile())
        client.upsert(access, "synced_profiles", [{"user_id": user_id, "data": profile, "updated_at": _now_iso()}], "user_id")
        started = _now_iso()
        jobs = self._jobs().list_for_sync()
        rows = application_rows(jobs, user_id, device, started)
        for i in range(0, len(rows), 500):
            client.upsert(access, "synced_applications", rows[i:i + 500], "user_id,job_key")
        client.delete_stale(access, user_id, device, started)
        when = _now_iso()
        self.settings.write(K_LAST, when)
        return {**self.status(), "sent": {"applications": len(rows), "profile_fields": len(profile)}}

    def _profile(self):
        if self._profile_db is None:
            from db.profile_db import ProfileDB
            self._profile_db = ProfileDB()
        return self._profile_db

    def _jobs(self):
        if self._jobs_db is None:
            from db.jobs_db import JobsDB
            from core.auth import OWNER_USER_ID
            self._jobs_db = JobsDB(user_id=OWNER_USER_ID)
        return self._jobs_db
