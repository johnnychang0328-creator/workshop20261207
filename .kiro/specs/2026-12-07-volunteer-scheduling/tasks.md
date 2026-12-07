# Tasks: 志工排班系統

Spec: `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` (decisions in `decisions.md`, research in `docs/tech.md`)

Global rules for every task:
- Python standard library only. No new packages, no `requirements.txt`, no `package.json` in the product.
- Test command: `python -X utf8 -m unittest discover -s tests -t . -v` (needs `tests/__init__.py`).
- Do not weaken a test to make it pass. If a test contradicts `spec.md`, mark the task `[!]` and describe the conflict.
- Browser rule: never launch installed Chrome or Edge; Playwright bundled Chromium only, headless, no `channel`. Stop processes only by the PID you started.
- Each task should finish in under 10 minutes. Report progress after each major step.
- Max 3 review cycles per group.

## Group 1: Foundation (research done, schema, test skeletons, frontend)

- [x] 1.1 Database layer, schema, seed, errors, test helpers | `vsched/__init__.py`, `vsched/db.py`, `vsched/errors.py`, `vsched/seed.py`, `tests/__init__.py`, `tests/helpers.py`, `tests/test_seed.py`
  - **Packages**: none (stdlib).
  - **Accept**:
    - `db.connect(path)` opens SQLite with `isolation_level=None`, `PRAGMA foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`, `row_factory=sqlite3.Row`. `db.init_schema(conn)` creates exactly the tables and the partial unique index in spec.md "Data model". `db.tx(conn)` is a context manager: `BEGIN IMMEDIATE`, `COMMIT` on success, `ROLLBACK` on exception.
    - `errors.RuleError(code, message, status=409, detail=None)` with those attributes.
    - `seed.seed_if_empty(conn, data_dir)` follows spec.md "Seed": results in 30 volunteers, 26 shifts, 104 attendance rows, 4 `data_issues` rows (A105, A106, A107 as `duplicate_attendance`, A108 as `unknown_volunteer`); second call is a no-op and returns without changes. Returns a dict of counts.
    - `tests/helpers.py` exports `make_db(seed=True) -> sqlite3.Connection` (temp file DB in a fresh temp dir, schema initialised, seeded from the real `data/` when `seed=True`), `add_shift(conn, id, date, slot, post, capacity, min_people=2)`, and `add_volunteer(conn, id, name, team)`.
    - `tests/test_seed.py` asserts the counts above, idempotency, and that V011 has 2 and V010 has 1 absence rows.
  - **Verify**: `python -X utf8 -m unittest tests.test_seed -v` passes; `python -X utf8 -c "import vsched.db, vsched.errors, vsched.seed"` exits 0.
  - **Constraints**: read `data/*.json` with `encoding="utf-8"`. Attendance de-dup is "first record wins" in file order. Slot strings are stored verbatim. Do not auto-import `paper_signups.csv`. Do not put the DB under `data/`.

- [x] 1.2 Test skeletons for domain rules (red phase) | `tests/test_rules.py`, `tests/test_signups.py`, `tests/test_reports.py`, `tests/test_importer.py`
  - **Packages**: none.
  - **Accept**: `unittest` test files that encode spec.md behaviour, using `from tests.helpers import make_db, add_shift, add_volunteer` (signatures in task 1.1; assume they exist). They are expected to fail until Groups 2 and 3 land, but they must compile (`python -X utf8 -m py_compile tests/test_*.py`). Cover at minimum:
    - `test_rules.py`: V011 suspended with absences on two named dates; V010 not suspended (de-dup); V031 absent from roster results; lift requires non-blank reason (empty and whitespace both rejected); lift on non-suspended gives `NOT_SUSPENDED`; lift keeps a row, status becomes not suspended, second lift gives `NOT_SUSPENDED`.
    - `test_signups.py`: confirmed until capacity then waitlist with positions 1,2; duplicate rejected; same date+slot conflict rejected; suspended rejected with message containing both absence dates (`2026-11-04`... use the actual dates from the data) and code `SUSPENDED`; cancel confirmed promotes earliest waitlist; cancel waitlist promotes nobody; promotion skips a suspended waitlister; cancel twice gives `ALREADY_CANCELLED`; re-signup after cancel works; a volunteer cannot cancel another's signup; capacity is never exceeded under 20 threads each using its own connection racing for 3 seats (exactly 3 confirmed, 17 waitlist).
    - `test_reports.py`: `parse_slot_hours` for both slot strings = 3.5; hours report over seeded data (V006 attended 7 times = 24.5 h; V031 absent from rows; month filter `2026-11` equals unfiltered; month `2026-10` gives all zero); overview state `short`/`ok`/`full` with a custom shift; `only_short`; CSV helper prefixes `'` on cells starting with `=+-@` and output starts with the UTF-8 BOM when encoded by the server helper `to_csv(rows, columns) -> str` (the BOM is added at the HTTP layer, so assert on the `str` only).
    - `test_importer.py`: full `data/paper_signups.csv` on a fresh seed gives exactly `total=32, accepted=28, confirmed=24, waitlist=4`, rejected rows `[11, 18, 19, 20]` with codes `SUSPENDED, DUPLICATE_SIGNUP, UNKNOWN_VOLUNTEER, UNKNOWN_SHIFT`, S001 waitlist order V005, V006, V007, V008, S003 has 4 confirmed and 0 waitlist; re-import: 32 rejections (29 `DUPLICATE_SIGNUP` + rows 11, 19, 20 with their original codes) and no new signup rows; missing header column gives `BAD_CSV`; a BOM at file start is tolerated; the import is atomic (an exception mid-way leaves no rows).
  - **Verify**: `python -X utf8 -m py_compile tests/test_rules.py tests/test_signups.py tests/test_reports.py tests/test_importer.py` exits 0; `grep -c "def test_" tests/test_*.py` shows at least 35 tests in total.
  - **Constraints**: assertions use the exact numbers above (do not recompute them loosely). Each test builds its own DB with `make_db()`. No sleeps.

- [x] 1.3 Static frontend against the API contract | `static/index.html`, `static/app.js`, `static/style.css`
  - **Packages**: none. No CDN, no web fonts, no icon fonts (use Unicode characters).
  - **Accept**: Implements the "UI" section of spec.md against the "HTTP API" table: identity dropdown (loads `/api/identities`, persists in `localStorage` key `vsched.identity`, sends `X-Role` and `X-Volunteer-Id` on every request), volunteer view, captain view with the five tabs, 代為報名, 解除停權 with required reason, CSV file picker + sample-import button, rejected-rows table, export links (a `fetch` with headers then Blob download, since links cannot send headers). Traditional Chinese labels. Base font ≥ 18px, buttons ≥ 44px tall, status shown as text plus a symbol. All data inserted into the DOM with `textContent`/`createElement`. API errors shown in an `role="alert"` region using `error.message`.
  - **Verify**:
    - `node --check static/app.js` exits 0.
    - `grep -rnE "https?://" static/` prints nothing.
    - `grep -rnE "innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(" static/` prints nothing.
    - `grep -rnE "<script[^>]+src=|<link[^>]+href=" static/index.html` shows only relative `/static/...` paths.
  - **Constraints**: no frameworks, no build step, no module bundler. Do not call any URL not listed in the HTTP API table. A single `api(method, path, body)` helper handles headers and errors. Keep each file under 700 lines. Do not launch a browser in this task.

## Group 2: Domain logic (parallel, disjoint files)

- [ ] 2.1 Suspension rules and sign-up/cancel logic | `vsched/rules.py`, `vsched/signups.py`
  - **Packages**: none.
  - **Accept**: Implements spec.md "Sign-up", "Cancel", "Suspension" exactly, with the signatures listed in "Module layout". All of `tests/test_rules.py` and `tests/test_signups.py` pass. `SUSPEND_THRESHOLD = 2` is a module constant in `rules.py` and the only place the number 2 is defined for suspension. Provides `rules.list_volunteers_with_status(conn)` for the captain list and `signups.list_for_volunteer(conn, vid)` / `signups.list_shifts_for_volunteer(conn, vid_or_none)` for the shift list (`my` field and waitlist position). Capacity check and insert happen inside `db.tx`.
  - **Verify**: `python -X utf8 -m unittest tests.test_rules tests.test_signups -v` passes with 0 failures and 0 errors.
  - **Constraints**: `?` placeholders only. Waitlist position = 1-based rank among `waitlist` rows of the shift by `(created_at, id)`. Raise `RuleError` with the codes and HTTP statuses in spec.md. Do not edit tests except to fix a typo that is not a behaviour change; otherwise mark `[!]`.

- [ ] 2.2 Reports, hours, overview, CSV helper | `vsched/reports.py`
  - **Packages**: none.
  - **Accept**: Implements `parse_slot_hours`, `overview`, `roster`, `hours_report`, `signups_export_rows`, `to_csv(rows, columns) -> str` per spec.md. All of `tests/test_reports.py` passes. `overview` includes `suspended_signups` (it may import `rules.suspension_status`; `rules.py` is being written in parallel, so import it lazily inside the function and, if `rules.py` is not yet present when your tests run, wait for task 2.1 rather than stubbing it).
  - **Verify**: `python -X utf8 -m unittest tests.test_reports -v` passes.
  - **Constraints**: `hours_report` counts only `出席`, parses the duration from each record's slot string, never from a hard-coded 3.5 except as the documented expected value in tests. CSV header names are Chinese (`志工編號, 姓名, 隊別, 出席次數, 缺席次數, 服務時數`). `to_csv` neutralises formula cells (`=`, `+`, `-`, `@` at the start get a leading `'`), but must not alter negative-free plain numbers.

## Group 3: Import and server (parallel, disjoint files)

- [ ] 3.1 Paper import | `vsched/importer.py`
  - **Packages**: none.
  - **Accept**: `import_paper(conn, csv_text, *, imported_by, now=None)` per spec.md "Paper import". All of `tests/test_importer.py` passes, including the 32-row acceptance numbers and atomicity.
  - **Verify**: `python -X utf8 -m unittest tests.test_importer -v` passes; `python -X utf8 -m unittest discover -s tests -t . -v 2>&1 | tail -5` shows no failures except any `test_http_e2e` not yet written.
  - **Constraints**: no separate rule path: call `signups.sign_up` for every row. Strip the BOM. Parse with `csv.DictReader` on `io.StringIO`. A rejected row stores nothing. Store the report in `paper_imports`. Rows are sorted by `(登記時間, int(列號))`; a non-integer `列號` becomes `INVALID_ROW`.

- [ ] 3.2 HTTP server and entry point | `vsched/server.py`, `app.py`
  - **Packages**: none.
  - **Accept**:
    - `python app.py` starts on `127.0.0.1:8000` (flags `--host --port --db --open --reset`), creates `var/` and the DB, seeds on first run, prints `http://127.0.0.1:8000/` using ASCII-safe output (call `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`).
    - All routes in spec.md "HTTP API" implemented, auth headers enforced, JSON error shape, status codes as in the spec. Body limit 1 MB (413 `PAYLOAD_TOO_LARGE`). Unknown route 404 `NOT_FOUND`. Malformed JSON 400 `BAD_REQUEST`.
    - CSV exports send `Content-Type: text/csv; charset=utf-8`, a UTF-8 BOM, and `Content-Disposition: attachment; filename="<ascii>.csv"`.
    - Static serving: `/` → `static/index.html`; `/static/<path>` resolved with `Path.resolve()` and rejected (404) if outside `static/`; correct `Content-Type` for `.html .js .css`.
    - One new SQLite connection per request, closed in `finally`. `--reset` deletes the DB file after printing a notice, then re-seeds.
    - `.gitignore` already exists (architect wrote it); do not rewrite it. `git check-ignore var/volunteer.db` must report it ignored.
  - **Verify**:
    - `python -X utf8 -m py_compile app.py vsched/server.py` exits 0.
    - Start `python app.py --port 8765 --db var/test-3-2.db` in the background (record the PID you started), then `python -X utf8 -c "import urllib.request,json;print(json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/identities'))['roles'])"` prints `['volunteer', 'captain']`; stop only that PID and delete `var/test-3-2.db*`.
    - `curl`-style check (via Python urllib) that `GET /static/../app.py` and `GET /static/%2e%2e/app.py` return 404.
  - **Constraints**: no `webbrowser.open` unless `--open` is passed. Use `ThreadingHTTPServer`. Never echo exception tracebacks to clients (500 `INTERNAL` with a generic message; log the traceback to stderr). Map `RuleError` via its `status`. Do not log request bodies.

## Group 4: Integration verification

- [ ] 4.1 HTTP end-to-end tests | `tests/test_http_e2e.py`
  - **Packages**: none (use `urllib.request`, `http.server`, `threading`, `subprocess`).
  - **Accept**: Tests start the real server on a free port with a temp DB and assert, through HTTP only:
    1. identities list has 30 volunteers; no auth header gives 401; a volunteer calling `/api/captain/overview` gives 403.
    2. Sign-up flow: V001 signs up S002 (cap 3) → confirmed; fill the shift with 3, the 4th gets `waitlist` position 1; the confirmed one cancels → the waitlister is promoted (response `promoted` not null, and `/api/my/signups` of that volunteer shows `confirmed`).
    3. V011 sign-up returns 403 `SUSPENDED` whose message contains both of V011's absence dates; captain lifts with empty reason → 400; with reason → 200; V011 can now sign up; lift history lists reason and `lifted_by`; a second lift → 409 `NOT_SUSPENDED`.
    4. Sample paper import via `/api/captain/import/paper/sample` gives the 28/24/4/4 numbers; overview afterwards shows S001 `full` with waitlist 4, and shifts with fewer than 2 confirmed as `short`.
    5. Exports: `overview.csv`, `signups.csv`, `hours.csv` start with the BOM bytes `EF BB BF`; `hours.csv` has 30 volunteer rows plus a totals row; V006 shows 24.5.
    6. Persistence: after sign-ups, stop the server process, start a new one on the same DB, and the sign-ups are still returned. Seed does not run twice (volunteer count stays 30, attendance rows stay 104).
    7. 1 MB+1 byte body gives 413; `GET /static/../app.py` gives 404.
    8. Race: 12 concurrent `POST /api/signups` from different volunteers for a capacity-3 shift produce exactly 3 `confirmed`.
  - **Verify**: `python -X utf8 -m unittest tests.test_http_e2e -v` passes; then full suite `python -X utf8 -m unittest discover -s tests -t . -v` passes with 0 failures; `grep -rnE "https?://" static/` prints nothing.
  - **Constraints**: spawn the server with `subprocess.Popen([sys.executable, "-X", "utf8", "app.py", "--port", str(port), "--db", tmp_db])`, record the PID, terminate that process in `tearDown`. Never kill by process name. Never use `--open`. Each test file must finish in under 60 seconds.

- [ ] 4.2 Browser smoke test of the UI | `tests/ui_smoke/run.mjs` (outside the Python test discovery), results in `.tmp-verify/`
  - **Packages**: Playwright is a verification-only tool, not a product dependency. Install into `.tmp-verify/` only (`npm install --prefix .tmp-verify playwright@<exact version>`), never into the project root. Pick the newest stable release that is at least 7 days old AND whose bundled Chromium revision is `1248` (see `node_modules/playwright-core/browsers.json` after install; the cache at `%LOCALAPPDATA%\ms-playwright` contains `chromium-1248` and `chromium_headless_shell-1248`). If no release matches revision 1248, do not download browsers: mark the task `[!]` and report.
  - **Accept**: A Node script launches Playwright's bundled Chromium headless (no `channel`, no `executablePath`), starts the app server (PID recorded) on a temp DB, and checks, taking screenshots into `.tmp-verify/`:
    1. As 志工 V001: page shows shift list; click 報名 on S001 → chip shows 已報名; click 取消 → chip returns to 可報名.
    2. As V011: 報名 shows the suspension message containing `2026-11-`.
    3. As 隊長: 總覽 highlights 缺 N 人 rows; 匯入示範資料 shows `28` accepted and a rejected table with 4 rows; 解除停權 with an empty reason shows a validation message, with a reason succeeds.
    4. No request to a non-localhost origin (listen to `page.on('request')`), no console errors, no horizontal scroll at 375 px and 1024 px widths.
    5. Screenshots at 1024 px and 375 px for the volunteer view and the captain overview, read and described in the task note.
  - **Verify**: `node tests/ui_smoke/run.mjs` exits 0 and prints PASS for each numbered check; `.tmp-verify/` contains at least 4 PNG files. After the run, delete `.tmp-verify/node_modules`.
  - **Constraints**: follow `.kiro/steering/browser-usage.md`: never start Chrome or Edge, one browser session, headless, stop only your own PIDs. If frontend defects appear, fix them in `static/` (this task may edit `static/*` only for defects it found) and note each fix in `.kiro/specs/2026-12-07-volunteer-scheduling/decisions.md`.

## Group 5: Review gate

- [ ] 5.1 Code review of all implementation groups | `.kiro/specs/2026-12-07-volunteer-scheduling/review.md`
  - **Accept**: Reviewer wrote findings to `review.md` with verdict PASS. Zero critical, zero warnings. The reviewer ran the full suite and checked each business rule in spec.md against the code, including the 28/24/4/4 import numbers, de-dup absence counting, and waitlist promotion.
  - **Verify**: `grep -i 'verdict.*pass' .kiro/specs/2026-12-07-volunteer-scheduling/review.md`
  - **Constraints**: do not proceed to Group 6 until PASS. Maximum 3 review cycles. On cycle 3 FAIL, append the escalation summary and stop.

## Group 6: Security review gate

- [ ] 6.1 Security review | `.kiro/specs/2026-12-07-volunteer-scheduling/security-review.md`
  - **Accept**: Security reviewer wrote findings with verdict PASS. Must cover: path traversal in static serving, CSV/formula injection in exports, SQL injection (placeholders), XSS in the frontend (`textContent` only), request size limits, error leakage, role header trust (documented as accepted by the PM's simplified login requirement, with the server still enforcing the role on each route), bind address, and absence of third-party dependencies.
  - **Verify**: `grep -i 'verdict.*pass' .kiro/specs/2026-12-07-volunteer-scheduling/security-review.md`
  - **Constraints**: the header-based identity is an explicit product requirement. Report it as a suggestion, not as a blocking finding, provided the README states it plainly.

## Group 7: Documentation update

- [ ] 7.1 README and operations notes | `README.md`, `docs/`
  - **Accept**: `README.md` (Traditional Chinese) covers: what the system does, one-command start (`python app.py`, Python 3.11+), flags, where the DB lives, how to reset (`--reset`), how to run tests, the six features mapped to screens, the suspension rule and its de-dup reading (V010 vs V011), how to switch to raw counting (`SUSPEND_THRESHOLD` and the absence function), the import result numbers, the note that identity selection is not real authentication, and the module map. `docs/tech.md` stays accurate.
  - **Verify**: `grep -rn "TODO\|FIXME\|PLACEHOLDER" README.md docs/ || true` prints nothing spec-related; every command shown in the README was executed once and works (`python app.py --help`, test command).
  - **Constraints**: document only what shipped; anything marked `[!]` earlier is described as not delivered.

- [ ] 7.2 Issue records for review findings (if any) | `issues/`
  - **Accept**: If any review cycle produced critical or warning findings that needed fixes, each has `issues/<date>-<slug>/report.md` and `summary.md` with a Prevention section. If none, write nothing and say so.
  - **Verify**: `ls issues/` lists a folder for each fixed critical/warning finding, or the task note states "no findings".
  - **Constraints**: no Lessons Learned unless a pattern is worth system-wide prevention.
