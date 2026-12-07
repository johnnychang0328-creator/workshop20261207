# Tech Notes: 志工排班系統

Verified: 2026-12-07 on Windows, Python 3.14.6, SQLite 3.50.4. Zero third-party packages.

## Stack
- Python standard library only: `http.server`, `sqlite3`, `csv`, `json`, `re`, `unittest`, `urllib`.
- Minimum supported: Python 3.11. No `pip install` step. No venv needed because there are no dependencies.
- Frontend: static HTML/CSS/vanilla JS served by the same process. No CDN, no external fonts.

## Verified patterns

### HTTP server
- `from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler`
- `ThreadingHTTPServer.daemon_threads` is `True`. One thread per request, so SQLite access must be thread-safe (see below).
- Bind `127.0.0.1` by default. `--host` flag may override.

### SQLite
- `sqlite3.connect(path, isolation_level=None)` gives autocommit mode. Issue `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK` explicitly. `BEGIN IMMEDIATE` takes the write lock up front, so two simultaneous sign-ups cannot both see a free seat.
- Use one connection per request (`check_same_thread` stays default `True`). Set `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000` on every connection.
- Partial unique index works on SQLite 3.50.4: `CREATE UNIQUE INDEX ux ON signups(volunteer_id, shift_id) WHERE status != 'cancelled'`. A second active row for the same pair raises `sqlite3.IntegrityError`. After cancelling, a new row for the same pair is allowed.
- Always use `?` placeholders. Never format SQL with user input.

### Data files
- All four files in `data/` are UTF-8. Read CSV with `encoding="utf-8-sig"` (header `列號,志工編號,班別編號,登記時間`). Read JSON with `encoding="utf-8"`.
- Slot strings look like `上午 08:30–12:00` (en dash U+2013). Parse with `^\S+\s+(\d{2}):(\d{2})[–-](\d{2}):(\d{2})$`. Both slots are 3.5 hours.
- CSV export: write with `encoding="utf-8-sig"` so Excel opens Chinese text correctly. Prefix any cell starting with `= + - @` with `'` to block formula injection.

### Windows console
- Run with `python -X utf8` or call `sys.stdout.reconfigure(encoding="utf-8")` at startup, otherwise Chinese log lines can raise or garble.

## Data findings (data/ folder)
- shifts.json: 26 shifts, 2026-12-14 to 2026-12-27, capacity 3 or 4, `min_people` 2.
- volunteers.json: 30 volunteers V001-V030.
- attendance_nov.json: 108 records. Result values are `出席` and `缺席`. Records carry date + slot + volunteer, no shift id.
  - Exact duplicates (same date, slot, volunteer): A005/A105, A041/A106, A078/A107.
  - A108 references V031, who is not in the roster.
  - Absence count after de-duplication: V011 = 2, V010 = 1, V004/V007/V009/V028 = 1 each. V031 excluded.
- paper_signups.csv: 32 rows, already sorted by 登記時間.
  - Row 19: V031 not in roster. Row 20: S027 not in shifts. Row 18: duplicate of row 1 (V001, S001).
  - S001 has 8 distinct volunteers for capacity 4. S003 has 5 rows for capacity 4. V011 (suspended) is one of the S003 rows.
  - Expected import result with the rules in spec.md: 28 accepted (24 confirmed, 4 waitlist), 4 rejected.
