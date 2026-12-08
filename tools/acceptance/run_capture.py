"""Launcher for the acceptance screenshots (task 1.1).

Steps, all in this process and in the foreground:
1. Create a temp directory and a fresh seeded database in it (the user's var/volunteer.db is never touched).
2. Start the real server in-process on that database with the main clock (2026-12-10 10:00:00),
   and a second server on the same database file with the late clock (2026-12-14 09:00:00),
   used only for the us1-ended shot. Both run in daemon threads.
3. Run tools/acceptance/capture.mjs as a foreground child (list args, timeout 600 s, no shell).
4. Shut both servers down in `finally`.
5. Count the tests per module by unittest discovery (facts_guard.count_repository_tests; nothing runs).
6. Run the suite once in the foreground (`python -X utf8 -m unittest discover -s tests -t .`) and
   parse its `Ran N tests` and OK / FAILED summary. The discovered count must equal N, else exit 1.
7. Write acceptance/facts.json only when the suite is OK. On any other result, delete the old file and exit 1.

Run from the project root:

    python -X utf8 tools/acceptance/run_capture.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vsched.server import make_server, reconfigure_stdio  # noqa: E402
from facts_guard import count_repository_tests  # noqa: E402

CAPTURE_SCRIPT = PROJECT_ROOT / "tools" / "acceptance" / "capture.mjs"
ACCEPTANCE_DIR = PROJECT_ROOT / "acceptance"
SHOTS_DIR = ACCEPTANCE_DIR / "shots"
FACTS_PATH = ACCEPTANCE_DIR / "facts.json"
IMPORT_RESPONSE_PATH = SHOTS_DIR / "import-response.json"

MAIN_NOW = "2026-12-10 10:00:00"
LATE_NOW = "2026-12-14 09:00:00"
NODE_TIMEOUT_SECONDS = 600
SUITE_TIMEOUT_SECONDS = 600

_RAN_LINE = re.compile(r"^Ran (\d+) tests?", re.MULTILINE)
# Final unittest line: "OK", "OK (skipped=2)", "FAILED (failures=1, errors=2)".
_SUMMARY_LINE = re.compile(r"^(OK|FAILED)(?: \((.*)\))?\s*$", re.MULTILINE)


def _start(server) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, name="vsched-acceptance", daemon=True)
    thread.start()
    return thread


def _stop(server, thread: threading.Thread) -> None:
    # shutdown() blocks until serve_forever returns, so call it only while the loop runs.
    if thread.is_alive():
        server.shutdown()
    server.server_close()
    thread.join(5)


def _run_capture(base_url: str, base_url_late: str) -> int:
    """Run capture.mjs in the foreground. Returns its exit code."""
    completed = subprocess.run(
        [
            "node",
            str(CAPTURE_SCRIPT),
            base_url,
            str(SHOTS_DIR),
            base_url_late,
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=NODE_TIMEOUT_SECONDS,
        check=False,
    )
    print(completed.stdout, end="", flush=True)
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr, flush=True)
    return completed.returncode


def _capture() -> int:
    """Start both servers, run the capture, stop the servers. Returns the node exit code."""
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vsched-acceptance-", ignore_cleanup_errors=True) as tmp:
        db_file = Path(tmp) / "acceptance.db"
        main = make_server("127.0.0.1", 0, db_file, clock=lambda: MAIN_NOW)
        late = None
        main_thread = late_thread = None
        try:
            main_thread = _start(main)
            late = make_server("127.0.0.1", 0, db_file, clock=lambda: LATE_NOW)
            late_thread = _start(late)
            base = f"http://127.0.0.1:{main.server_address[1]}/"
            base_late = f"http://127.0.0.1:{late.server_address[1]}/"
            print(f"main server {base} (clock {MAIN_NOW}); late server {base_late} (clock {LATE_NOW})", flush=True)
            return _run_capture(base, base_late)
        finally:
            if late is not None and late_thread is not None:
                _stop(late, late_thread)
            if main_thread is not None:
                _stop(main, main_thread)


def _run_suite() -> dict:
    """Run the full unit test suite once in the foreground and parse the unittest summary."""
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=SUITE_TIMEOUT_SECONDS,
        check=False,
    )
    # unittest writes its report to stderr.
    output = (completed.stderr or "") + (completed.stdout or "")
    ran_match = _RAN_LINE.search(output)
    summaries = list(_SUMMARY_LINE.finditer(output))
    if ran_match is None or not summaries:
        raise RuntimeError("could not parse unittest output: no 'Ran N tests' or OK/FAILED line")
    ran = int(ran_match.group(1))
    word, detail = summaries[-1].group(1), summaries[-1].group(2) or ""
    counts = {key: int(value) for key, value in re.findall(r"(\w+)=(\d+)", detail)}
    failures = counts.get("failures", 0)
    errors = counts.get("errors", 0)
    skipped = counts.get("skipped", 0)
    status = "OK" if word == "OK" and completed.returncode == 0 else "FAILED"
    if status == "FAILED":
        print(output[-3000:], file=sys.stderr, flush=True)
    return {
        "tests_ran": ran,
        "tests_ok": ran - failures - errors - skipped,
        "tests_failed": failures + errors,
        "tests_skipped": skipped,
        "suite_status": status,
    }


def _commit() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    value = (completed.stdout or "").strip()
    return value if completed.returncode == 0 and value else "unknown"


def _sample_import() -> dict:
    data = json.loads(IMPORT_RESPONSE_PATH.read_text(encoding="utf-8"))
    return {
        "total": data.get("total"),
        "accepted": data.get("accepted"),
        "confirmed": data.get("confirmed"),
        "waitlist": data.get("waitlist"),
        "rejected_rows": data.get("rejected", []),
    }


def main() -> int:
    reconfigure_stdio()
    capture_code = _capture()
    if capture_code != 0:
        print(f"ERROR: capture.mjs exited with {capture_code}; facts.json not written.", file=sys.stderr)
        return 1
    discovered_total, by_module = count_repository_tests(PROJECT_ROOT)
    suite = _run_suite()
    if suite["suite_status"] != "OK":
        # Remove the old file too, so the builder cannot print figures from an earlier run.
        FACTS_PATH.unlink(missing_ok=True)
        print(
            f"ERROR: unit suite {suite['suite_status']} ({suite['tests_failed']} failing, "
            f"{suite['tests_ok']} ok); facts.json removed and not written. Fix the failing tests and rerun.",
            file=sys.stderr,
        )
        return 1
    if discovered_total != suite["tests_ran"]:
        print(
            f"ERROR: discovery found {discovered_total} tests but unittest ran {suite['tests_ran']}; "
            "facts.json not written.",
            file=sys.stderr,
        )
        return 1
    facts = {
        "commit": _commit(),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "tests_total": discovered_total,
        "tests_ok": suite["tests_ok"],
        "tests_failed": suite["tests_failed"],
        "tests_skipped": suite["tests_skipped"],
        "suite_status": suite["suite_status"],
        "tests_by_module": dict(sorted(by_module.items())),
        "sample_import": _sample_import(),
    }
    ACCEPTANCE_DIR.mkdir(parents=True, exist_ok=True)
    FACTS_PATH.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"suite {suite['suite_status']}: {suite['tests_ok']} ok of {discovered_total} "
        f"(failed {suite['tests_failed']}, skipped {suite['tests_skipped']}); "
        f"wrote {FACTS_PATH.relative_to(PROJECT_ROOT)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
