# applier/local_runner.py
"""
The app's own browser worker: the runner (runner/runner.py) running inside the
engine, on this computer, for each signed-in account that has browser work.

Every application pass (fill the form, fill it again, Submit) is left as a task
(applier/executors.py) and this runner picks it up in the same process, through
runner.runner.LocalBackend straight on the RunnerHub - no network, no token to
copy, no second program. It opens the browser you picked in Settings > Applying
> Where it runs, in an Apex profile of its own, in a window you can watch; the
browser agent drives it when that is on; a filled form can stay open in its tab
until you approve it.

"Bring my logins": one LoginBridge (runner/bridge.py) listens on 127.0.0.1 for
the browser extension that copies your job-site logins into the Apex profile.
Its pairing code is shown in Settings (status() / new_code()) instead of a
console. The extension itself ships with the app (extension_dir()).

Off until enable() is called (main.py does it when the engine starts), so the
tests and the command-line tools never open a browser by leaving a task.
"""

import logging
import sys
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

RESTART_DELAY = 10                     # a runner loop that ended on its own is started again after this

_lock = threading.Lock()
_enabled = False
_runners: dict[int, dict] = {}         # user_id -> {"runner", "thread"}
_bridge = None
_bridge_error = ""


def home() -> Path:
    """Where the runner keeps its browser profiles and the logins helper's pairing (in the app's data)."""
    from core.config import cfg
    return Path(cfg.DATA_DIR) / "browser"


def extension_dir() -> Path:
    """The "Bring my logins" extension folder, for Load unpacked in the browser."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "runner" / "extension"


def enable() -> None:
    """Turn the built-in runner on: the logins helper starts, and the owner's runner."""
    global _enabled, _bridge, _bridge_error
    with _lock:
        if _enabled:
            return
        _enabled = True
        try:
            from runner.bridge import LoginBridge
            _bridge = LoginBridge(home()).start()
        except OSError as e:
            _bridge, _bridge_error = None, f"the logins helper could not start ({e})"
            logger.warning("[Runner] %s", _bridge_error)
    from db.answer_bank_db import PROFILE_OWNER_ID
    ensure(PROFILE_OWNER_ID)
    from core.shutdown import shutdown_event
    threading.Thread(target=_stop_on_shutdown, args=(shutdown_event,), daemon=True, name="runner-shutdown").start()


def _stop_on_shutdown(event):
    event.wait()
    stop_all()


def ensure(user_id: int, path=None) -> bool:
    """Make sure `user_id` has a running runner. False when the built-in runner is off."""
    with _lock:
        if not _enabled:
            return False
        live = _runners.get(user_id)
        if live and live["thread"].is_alive():
            return True
        t = threading.Thread(target=_loop, args=(user_id, path), daemon=True, name=f"runner-{user_id}")
        _runners[user_id] = {"runner": None, "thread": t}
        t.start()
        return True


def _make(user_id: int, path=None):
    from applier.runner_hub import RunnerHub
    from db.runner_db import RunnerTokenStore
    from runner.agent import AgentEngine
    from runner.runner import BrowserChooser, LocalBackend, Runner
    hub = RunnerHub(user_id, path)
    backend = LocalBackend(hub, RunnerTokenStore(user_id, path).builtin_id())
    return Runner(backend, None, chooser=BrowserChooser(home() / "profile"), agent=AgentEngine(), bridge=_bridge)


def _loop(user_id: int, path=None):
    from core.shutdown import shutdown_event
    while _enabled and not shutdown_event.is_set():
        try:
            runner = _make(user_id, path)
            with _lock:
                if user_id in _runners:
                    _runners[user_id]["runner"] = runner
            runner.run()
        except Exception:
            logger.exception("[Runner] the browser worker for account %s stopped", user_id)
        if shutdown_event.wait(RESTART_DELAY):
            return


def stop_all() -> None:
    global _enabled
    with _lock:
        _enabled = False
        runners = [r["runner"] for r in _runners.values() if r["runner"] is not None]
        bridge = _bridge
    for r in runners:
        try:
            r.stop()
        except Exception:
            pass
    if bridge is not None:
        try:
            bridge.stop()
        except Exception:
            pass


def new_code() -> str | None:
    """A fresh pairing code for the logins extension (valid 15 minutes), or None when the helper is off."""
    return _bridge.new_code() if _bridge is not None else None


def status(user_id: int, path=None) -> dict:
    """For Settings: is the runner working, which browsers it found here, the logins helper."""
    from db.runner_db import RunnerTokenStore
    report = None
    try:
        store = RunnerTokenStore(user_id, path)
        row = store.get(store.builtin_id())
        report = (row or {}).get("browsers")
    except Exception:
        logger.debug("[Runner] no runner row yet", exc_info=True)
    live = _runners.get(user_id)
    return {
        "running": bool(live and live["thread"].is_alive()),
        "browsers": report,
        "logins": {"available": _bridge is not None, "paired": bool(_bridge and _bridge.paired()),
                   "error": _bridge_error, "extension_dir": str(extension_dir())},
        "checked_at": time.time(),
    }
