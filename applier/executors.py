# applier/executors.py
"""
WHO DOES THE BROWSER WORK of an application pass: the app's built-in runner
(applier/local_runner.py), on this computer.

The Orchestrator (applier/session.py) decides WHAT to do - preflight, the kit,
what to do with the result - and hands the browser part of each pass to the
executor, which leaves it as a TASK (db/runner_db.py, applier/runner_hub.py).
Nothing is opened on the Orchestrator's thread: the application stays where it
is and is resumed when the runner reports back (Orchestrator.finish_pass).

A pass is one of three kinds - "apply" (first pass), "refill" (second pass,
params {"missing_keys"}) and "submit" (params {"corrections", "dry_run"}).
execute() returns an Outcome: deferred=True with the task's id.
Assist mode (applier/apply_mode.py) is decided earlier and needs no executor.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Outcome:
    result: dict | None = None      # what the form code returned (an executor that runs it in place)
    deferred: bool = False          # left for the runner: no result yet
    task_id: str = ""


class Executor(ABC):
    name: str = ""

    @abstractmethod
    def execute(self, orch, kind: str, profile, emit, params: dict) -> Outcome:
        """Run (or leave for the runner) one pass of `kind` for the Orchestrator
        `orch`. Exceptions propagate to the Orchestrator, which turns them into
        the application's failure."""


class RunnerExecutor(Executor):
    """Leave the pass for the app's runner, and make sure it is running."""
    name = "runner"

    def execute(self, orch, kind, profile, emit, params):
        from applier import local_runner
        from applier.runner_hub import RunnerHub
        from db.answer_bank_db import PROFILE_OWNER_ID
        orch._before_pass(kind, emit)
        uid = orch.job.get("user_id") or PROFILE_OWNER_ID
        task, created = RunnerHub(uid, orch.jobs_db.path).enqueue(orch.job, kind, params)
        local_runner.ensure(uid, orch.jobs_db.path)
        orch._step("runner_queued" if created else "runner_already_queued",
                   "Opening the form in your browser" if created else "Already waiting for the browser",
                   {"task": task["id"][:8], "kind": kind})
        orch.session.save()
        return Outcome(deferred=True, task_id=task["id"])
