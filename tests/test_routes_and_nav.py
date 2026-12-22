# tests/test_routes_and_nav.py
"""
tests/test_routes_and_nav.py — what the app's screens rely on is there:

  * every endpoint the Next app calls (and the apply tab's live WebSocket) is a route;
  * the sidebar is Today, Applications, Questions, Insights, Profile, Resume, Settings, and each
    entry is a real page of the Next app (no link that 404s).

The redirects of the old page URLs are exercised over HTTP in tests/test_http_auth.py.
No network, no LLM.
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "src"

USED = {      # what frontend/src calls
    ("GET", "/api/jobs/{job_id}"), ("DELETE", "/api/jobs"), ("DELETE", "/api/jobs/duplicates"),
    ("GET", "/api/stats"), ("POST", "/api/pipeline/run"), ("POST", "/api/pipeline/cancel"),
    ("POST", "/api/apply/start/{job_id}"), ("GET", "/api/apply/status/{job_id}"),
    ("POST", "/api/apply/answer/{job_id}"), ("POST", "/api/apply/submit/{job_id}"),
    ("POST", "/api/apply/skip/{job_id}"), ("GET", "/api/apply/limits"),
    ("POST", "/api/tracking/note/{job_id}"), ("GET", "/api/tracking/analytics"),
    ("POST", "/api/setup/upload-resume"), ("GET", "/api/setup/checklist"),
    ("GET", "/api/settings/browser"), ("POST", "/api/settings/browser/logins-code"),
    ("GET", "/api/resume"), ("PUT", "/api/resume"), ("POST", "/api/resume/import"), ("POST", "/api/resume/preview"),
    ("POST", "/api/resume/export"), ("POST", "/api/resume/check"), ("POST", "/api/resume/versions/{version}/restore"),
    ("GET", "/api/resume/jobs/{job_id}"), ("POST", "/api/resume/jobs/{job_id}/tailor"),
    ("PUT", "/api/resume/jobs/{job_id}/use"), ("PUT", "/api/resume/jobs/{job_id}"),
}
SIDEBAR = [("/", "Today"), ("/applications", "Applications"), ("/questions", "Questions"), ("/insights", "Insights"),
           ("/profile", "Profile"), ("/resume", "Resume"), ("/settings", "Settings")]


def _app_routes():
    from server.app import create_app
    app = create_app(ui_dir=None, desktop_token="")
    http, ws = set(), set()

    def flat(routes):          # newer FastAPI wraps each include_router() instead of copying its routes
        for r in routes:
            inner = getattr(r, "original_router", None)
            yield from (flat(inner.routes) if inner is not None else [r])

    for r in flat(app.routes):
        methods = getattr(r, "methods", None)
        if methods:
            http |= {(m, r.path) for m in methods}
        elif type(r).__name__ in ("APIWebSocketRoute", "WebSocketRoute"):
            ws.add(r.path)
    return http, ws


class RoutesTests(unittest.TestCase):
    def test_everything_the_app_calls_is_a_route(self):
        http, ws = _app_routes()
        self.assertEqual(USED - http, set())
        self.assertIn("/ws/{job_id}", ws)          # the apply tab's live log


class SidebarTests(unittest.TestCase):
    def test_sidebar_entries_in_order_and_each_is_a_page(self):
        shell = (SRC / "components" / "layout" / "AppShell.jsx").read_text(encoding="utf-8")
        nav = shell[shell.index("const NAV"):shell.index("]", shell.index("const NAV"))]
        self.assertEqual(re.findall(r"\{ href: '([^']*)', label: '([^']*)' \}", nav), SIDEBAR)
        for href, _ in SIDEBAR:
            page = SRC / "app" / href.strip("/") / "page.jsx"
            self.assertTrue(page.is_file(), f"{href} would 404: no {page.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
