# Resolution: `--reset` deletes the database before the port is bound

Spec: `2026-12-07-volunteer-scheduling` (Fix F4.2 and F5.1)

## Root Cause
- The destructive step ran before the step that can fail (the bind), and it deleted files instead of moving them. The target type was not checked.

## Fix Applied
- `vsched/server.py` `make_server` (around lines 655-720): binds the socket first, then runs the reset checks and backup, then initialises and seeds. Closes the socket if a later step fails.
- `vsched/server.py` `_check_reset_target` (line 577): refuses directories and other non-regular targets. Refuses a non-empty file that lacks the SQLite header.
- `vsched/server.py` `_backup_database` (line 605): renames the database and its `-wal` and `-shm` files to `<name>.bak-<timestamp>`, adding a counter on collision. Reverses partial renames on failure. Never deletes.
- `app.py` `main`: no longer deletes anything. It passes `reset=True` to `make_server` and returns exit code 1 for `ResetRefused` or `OSError`.

## Prevention
- `ResetServerTests` in `tests/test_app.py` (line 171): backup of a seeded DB (line 205), busy port leaves the DB untouched (line 228), non-SQLite file refused (line 245), no DB creates one (line 260), `-wal`/`-shm` moved together (line 270), failed rename restores moved files (line 289), directory target refused (line 313), two resets in the same second (line 331).
- `ResetTests` in `tests/test_app.py` (line 129): the flag is passed through, and `main` deletes nothing.

## Lessons Learned
- **Pattern**: A destructive option runs before a step that can fail.
- **Detection**: Hold the port, run the destructive option, and assert the database file is unchanged.
- **Best Practice**: Run destructive steps after every step that can fail, and move files rather than delete them.

## Status
RESOLVED
