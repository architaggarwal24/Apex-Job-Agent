# db/resume_docs_db.py
"""
The structured resume (intelligence/resume_schema.py) and the tailored copies
made from it, one row per version, in the jobs database.

    kind "base"      your resume, as you edit it on the Resume page. Every save
                     is a new version, so an earlier one can be restored.
    kind "tailored"  the copy made for one job (job_id), after the fact check
                     (intelligence/resume_tailor.py), with the check's report,
                     the PDF that was printed from it, and its status:
                       ready     uploaded with that application
                       off       you chose your standard resume for this job
                       failed    tailoring did not work; the standard one is used

NOTHING IS STORED IN PLAIN TEXT: a resume is personal (name, phone, email, all
of your history), so the JSON, the report and the PDF are encrypted with the
app's own key (core.crypto), like the resume files and saved logins. Every
query is scoped by user_id, with no unscoped view.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from core import crypto
from core.config import cfg
from intelligence.resume_schema import DEFAULT_TEMPLATE, clean, is_template

KINDS = ("base", "tailored")
STATUSES = ("ready", "off", "failed")
MAX_BASE_VERSIONS = 50              # older base versions are pruned
MAX_LABEL = 120

DDL = (
    """CREATE TABLE IF NOT EXISTS resume_docs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL,
        kind        TEXT NOT NULL,
        job_id      TEXT NOT NULL DEFAULT '',
        version     INTEGER NOT NULL,
        label       TEXT NOT NULL DEFAULT '',
        template    TEXT NOT NULL DEFAULT 'classic',
        status      TEXT NOT NULL DEFAULT 'ready',
        data_enc    TEXT NOT NULL DEFAULT '',
        report_enc  TEXT NOT NULL DEFAULT '',
        pdf_enc     BLOB,
        created_by  TEXT NOT NULL DEFAULT 'user',
        created_at  TEXT NOT NULL,
        UNIQUE (user_id, kind, job_id, version)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_resume_docs_user ON resume_docs (user_id, kind, job_id, version)",
)


def _enc_json(obj) -> str:
    return crypto.encrypt(json.dumps(obj, ensure_ascii=False)) if obj is not None else ""


def _dec_json(value: str, default):
    if not value:
        return default
    try:
        return json.loads(crypto.decrypt(value))
    except Exception:
        return default


class ResumeDocs:
    def __init__(self, user_id: int, path: Path | None = None):
        if not isinstance(user_id, int) or isinstance(user_id, bool):
            raise ValueError("ResumeDocs needs a user_id; there is no unscoped view")
        self.user_id = user_id
        self.path = Path(path or cfg.JOBS_DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            for ddl in DDL:
                c.execute(ddl)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _row(self, r, *, with_data: bool = True) -> dict:
        out = {"kind": r["kind"], "job_id": r["job_id"], "version": r["version"], "label": r["label"],
               "template": r["template"], "status": r["status"], "created_by": r["created_by"],
               "created_at": r["created_at"], "has_pdf": r["pdf_enc"] is not None}
        if with_data:
            out["data"] = clean(_dec_json(r["data_enc"], {}))
            out["report"] = _dec_json(r["report_enc"], None)
        return out

    def _add(self, kind: str, job_id: str, *, data, template: str, label: str = "", status: str = "ready",
             report=None, pdf: bytes | None = None, created_by: str = "user") -> dict:
        if kind not in KINDS or status not in STATUSES:
            raise ValueError("bad kind or status")
        template = template if is_template(template) else DEFAULT_TEMPLATE
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            n = c.execute("SELECT COALESCE(MAX(version), 0) + 1 AS n FROM resume_docs "
                          "WHERE user_id=? AND kind=? AND job_id=?", (self.user_id, kind, job_id)).fetchone()["n"]
            c.execute("INSERT INTO resume_docs (user_id, kind, job_id, version, label, template, status, data_enc, "
                      "report_enc, pdf_enc, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (self.user_id, kind, job_id, n, str(label or "")[:MAX_LABEL], template, status,
                       _enc_json(clean(data)), _enc_json(report),
                       crypto.encrypt_bytes(pdf) if pdf else None, created_by, datetime.now().isoformat()))
            if kind == "base":
                c.execute("DELETE FROM resume_docs WHERE user_id=? AND kind='base' AND version <= ?",
                          (self.user_id, n - MAX_BASE_VERSIONS))
        return self._get(kind, job_id, n)

    def _get(self, kind: str, job_id: str, version: int | None = None, *, with_data: bool = True) -> dict | None:
        with self._conn() as c:
            if version is None:
                r = c.execute("SELECT * FROM resume_docs WHERE user_id=? AND kind=? AND job_id=? "
                              "ORDER BY version DESC LIMIT 1", (self.user_id, kind, job_id)).fetchone()
            else:
                r = c.execute("SELECT * FROM resume_docs WHERE user_id=? AND kind=? AND job_id=? AND version=?",
                              (self.user_id, kind, job_id, version)).fetchone()
        return self._row(r, with_data=with_data) if r else None

    # ── your resume ───────────────────────────────────────────────

    def base(self, version: int | None = None) -> dict | None:
        """The current (or a given) version of your structured resume, or None before the first save."""
        return self._get("base", "", version)

    def save_base(self, data, *, template: str | None = None, label: str = "", created_by: str = "user") -> dict:
        current = self.base()
        tpl = template if is_template(template) else (current["template"] if current else DEFAULT_TEMPLATE)
        return self._add("base", "", data=data, template=tpl, label=label, created_by=created_by)

    def base_versions(self) -> list[dict]:
        """Every kept version, newest first, without the resume itself."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM resume_docs WHERE user_id=? AND kind='base' ORDER BY version DESC",
                             (self.user_id,)).fetchall()
        return [self._row(r, with_data=False) for r in rows]

    def restore_base(self, version: int) -> dict | None:
        old = self.base(version)
        if old is None:
            return None
        return self.save_base(old["data"], template=old["template"], label=f"Restored version {version}")

    # ── the copy for one job ──────────────────────────────────────

    def tailored(self, job_id: str) -> dict | None:
        return self._get("tailored", job_id)

    def save_tailored(self, job_id: str, data, *, template: str, report, pdf: bytes | None,
                      status: str = "ready", created_by: str = "agent", label: str = "") -> dict:
        return self._add("tailored", job_id, data=data, template=template, report=report, pdf=pdf,
                         status=status, created_by=created_by, label=label)

    def tailored_versions(self, job_id: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM resume_docs WHERE user_id=? AND kind='tailored' AND job_id=? "
                             "ORDER BY version DESC", (self.user_id, job_id)).fetchall()
        return [self._row(r, with_data=False) for r in rows]

    def tailored_pdf(self, job_id: str) -> bytes | None:
        """The PDF printed for this job's current copy, when it is ready to upload; else None."""
        with self._conn() as c:
            r = c.execute("SELECT status, pdf_enc FROM resume_docs WHERE user_id=? AND kind='tailored' AND job_id=? "
                          "ORDER BY version DESC LIMIT 1", (self.user_id, job_id)).fetchone()
        if r is None or r["status"] != "ready" or r["pdf_enc"] is None:
            return None
        stored = bytes(r["pdf_enc"])
        if stored.startswith(b"%PDF-"):              # never encrypted: not something this code wrote
            return None
        try:
            data = crypto.decrypt_bytes(stored)
        except Exception:
            return None
        return data if data.startswith(b"%PDF-") else None
