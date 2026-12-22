# tests/inline.py
"""
A test executor that does an application pass RIGHT HERE, on the test's thread, with a
fake browser - what the app's runner (runner/runner.py, started by applier/local_runner.py)
does on its own thread with a real one. It calls the same pass code the runner calls
(runner.runner.run_pass: the site adapter, falling back to the universal filler) with an
answer-bank context like the runner's, so the Orchestrator's handling of a pass's result
can be tested without the task queue in between.

    o.executor = InlineExecutor(lambda: FakeCtx())
"""

from applier.executors import Executor, Outcome


class _Ctx:
    pages = []
    def new_page(self): return object()
    def close(self): pass


class InlineExecutor(Executor):
    name = "inline"

    def __init__(self, open_browser=None):
        self.open_browser = open_browser or (lambda: _Ctx())
        self.opened = 0

    def execute(self, orch, kind, profile, emit, params):
        from applier import autonomy
        from applier.answers import AnswerContext
        from db.answer_bank_db import AnswerBank, PROFILE_OWNER_ID
        from runner.runner import run_pass
        from runner.runner import launch_error
        orch._before_pass(kind, emit)
        try:
            ctx = self.open_browser()
        except Exception as e:                      # as the runner reports a browser that will not open
            return Outcome(result={"success": False, "error": launch_error(e)})
        self.opened += 1
        page = ctx.pages[0] if getattr(ctx, "pages", None) else ctx.new_page()
        uid = orch.job.get("user_id") or PROFILE_OWNER_ID
        flat = (profile or {}).get("_answered") if uid == PROFILE_OWNER_ID else None
        answers = AnswerContext(AnswerBank(uid, orch.jobs_db.path), orch.job.get("company", ""), profile=flat,
                                state=orch.session)
        site_type = autonomy.site_type_for(orch.job, orch.session.site_type)

        def em(event, data):
            orch._emit(emit, event, data)
        # the resume, as the runner gets it: the hub's bytes (the kit's variant, else the
        # default, else resume.pdf) written to a private temp folder that goes with the pass
        import tempfile
        from pathlib import Path
        from applier.runner_hub import RunnerHub
        found = RunnerHub(uid, orch.jobs_db.path)._resume(orch.job)
        with tempfile.TemporaryDirectory(prefix="apex-test-pass-") as folder:
            resume = None
            if found is not None:
                resume = Path(folder) / found[0]
                resume.write_bytes(found[1])
            try:
                result = run_pass(kind, page, orch.job, profile, params, em, answers, resume, site_type)
            finally:
                try:
                    ctx.close()
                except Exception:
                    pass
        return Outcome(result=result)
