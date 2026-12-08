"""Launcher for the browser smoke test (task 4.2).

Starts the app server in this process on a fresh temporary database, then runs
`tests/ui_smoke/run.mjs` as a foreground child process against it. The server is
shut down in `finally`. Run from the project root:

    python -X utf8 tests/ui_smoke/run_ui_smoke.py

The file is not named test_*.py and tests/ui_smoke has no __init__.py, so
`unittest discover` does not load it.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vsched.server import make_server, reconfigure_stdio  # noqa: E402

RUNNER = PROJECT_ROOT / "tests" / "ui_smoke" / "run.mjs"
OUT_DIR = PROJECT_ROOT / ".tmp-verify" / "ui-smoke"
NODE_TIMEOUT_SECONDS = 240
# Server clock for the run. Shifts starting at or before this time are ended (for example
# S001, 2026-12-14 上午). Fixed so the result does not depend on the wall clock.
SMOKE_NOW = "2026-12-14 09:00:00"


def _as_text(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _run_node(base_url: str, env: dict[str, str]) -> int:
    """Run run.mjs in the foreground and echo its output. Returns node's exit code."""
    try:
        completed = subprocess.run(
            ["node", str(RUNNER), base_url, str(OUT_DIR), SMOKE_NOW],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=NODE_TIMEOUT_SECONDS,
            check=False,
            env=env,
        )
    except FileNotFoundError:
        print("ERROR: `node` was not found on PATH.", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired as exc:
        print(_as_text(exc.stdout), end="")
        print(_as_text(exc.stderr), end="", file=sys.stderr)
        print(
            f"ERROR: run.mjs did not finish within {NODE_TIMEOUT_SECONDS} s and was stopped.",
            file=sys.stderr,
        )
        return 1
    print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)
    return completed.returncode


def main() -> int:
    reconfigure_stdio()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Use Playwright's default browser cache: drop any override from the caller's environment.
    env = {k: v for k, v in os.environ.items() if k != "PLAYWRIGHT_BROWSERS_PATH"}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = make_server("127.0.0.1", 0, Path(tmp) / "ui.db", clock=lambda: SMOKE_NOW)
        thread = threading.Thread(
            target=server.serve_forever, name="vsched-ui-smoke", daemon=True
        )
        try:
            thread.start()
            base_url = f"http://127.0.0.1:{server.server_address[1]}/"
            print(f"UI smoke server on {base_url} (fresh seed, temp database)", flush=True)
            return _run_node(base_url, env)
        finally:
            # shutdown() blocks until serve_forever exits, so call it only if the loop runs.
            if thread.is_alive():
                server.shutdown()
            server.server_close()
            thread.join(5)


if __name__ == "__main__":
    sys.exit(main())
