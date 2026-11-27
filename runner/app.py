# runner/app.py
"""
runner/app.py — what ApexRunner.exe (or `python runner/app.py`) starts: the runner, set up
by a sign-in file instead of a command line, so it can be double-clicked.

    Settings → Applying → Where it runs → "Set up this computer" gives you
        ApexRunner.exe       (built by .github/workflows/runner-exe.yml)
        apex-runner.json     {"server": "https://...", "token": "apxr_...", "label": "..."}
    Put them in the same folder and double-click ApexRunner.exe.

THE SIGN-IN FILE is looked for next to the program, then in the folder it was started in,
then in ~/.apex_runner/config.json - where the runner also keeps a copy (readable by you
only), so the downloaded file can be deleted afterwards. Any command-line arguments are
passed straight to runner.py instead (python runner/app.py --server ... --token ...).

When it ends - a revoked token, the server gone for good, Ctrl+C - a double-clicked window
stays open until you press Enter, so what happened can be read.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONFIG_NAME = "apex-runner.json"


def home_dir() -> Path:
    return Path.home() / ".apex_runner"


def program_dir() -> Path:
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def find_config(program: Path, cwd: Path, home: Path) -> Path | None:
    for p in (program / CONFIG_NAME, cwd / CONFIG_NAME, home / "config.json"):
        if p.is_file():
            return p
    return None


def load_config(path: Path) -> dict:
    """{"server", "token", "label"} from a sign-in file; ValueError says what is wrong with it."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path.name} could not be read ({type(e).__name__}) - download it again from Apex's Settings")
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a sign-in file")
    server, token = str(data.get("server") or "").strip(), str(data.get("token") or "").strip()
    if not server.startswith(("https://", "http://")):
        raise ValueError(f"{path.name} has no server address")
    if not token.startswith("apxr_"):
        raise ValueError(f"{path.name} has no runner token")
    return {"server": server, "token": token, "label": str(data.get("label") or "")[:60]}


def remember(config: dict, home: Path) -> Path:
    """Keep a copy in the runner's own folder (0600), so the download can go."""
    home.mkdir(parents=True, exist_ok=True)
    path = home / "config.json"
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(config, f)
    os.replace(tmp, path)
    return path


HOW = ("Apex runner - no sign-in file found.\n\n"
       "In Apex, open Settings > Applying > Where it runs > Set up this computer, download the sign-in\n"
       f"file ({CONFIG_NAME}), put it in the same folder as this program and start it again.\n")


def _wait_for_enter():
    try:
        input("\nPress Enter to close this window.")
    except (EOFError, KeyboardInterrupt):
        pass


def main(argv=None, *, program: Path | None = None, cwd: Path | None = None, home: Path | None = None, pause=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from runner import runner
    if argv:
        return runner.main(argv)
    frozen = getattr(sys, "frozen", False)
    pause = pause if pause is not None else (_wait_for_enter if frozen else (lambda: None))
    home = home or home_dir()
    path = find_config(program or program_dir(), cwd or Path.cwd(), home)
    if path is None:
        print(HOW)
        pause()
        return runner.EXIT_AUTH
    try:
        config = load_config(path)
    except ValueError as e:
        print(f"Apex runner - {e}")
        pause()
        return runner.EXIT_AUTH
    if path != home / "config.json":
        remember(config, home)
        print(f"Signed in as {config['label'] or 'this computer'}. The sign-in is kept in {home}; you can delete {path.name} now.")
    code = runner.main(["--server", config["server"], "--token", config["token"]])
    pause()
    return code


if __name__ == "__main__":
    sys.exit(main())
