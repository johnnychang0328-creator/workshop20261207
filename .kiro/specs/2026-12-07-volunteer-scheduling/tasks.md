# Tasks: 志工排班系統

Spec: `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` (decisions in `decisions.md`, research in `docs/tech.md`)

Global rules for every task:
- Python standard library only. No new packages, no `requirements.txt`, no `package.json` in the product.
- Test command: `python -X utf8 -m unittest discover -s tests -t . -v` (needs `tests/__init__.py`).
- Do not weaken a test to make it pass. If a test contradicts `spec.md`, mark the task `[!]` and describe the conflict.
- Browser rule: never launch installed Chrome or Edge; Playwright bundled Chromium only, headless, no `channel`. Stop processes only by the PID you started.
- **Cortex XDR rule (added 2026-12-07 after alert `amsi_malicious_js_activity`, code c0400067, at 16:03:07)**: the alert fired right after task 3.2 started `python app.py` as a hidden background process from the shell and then called it over HTTP. Until the user says otherwise: (a) do not start any background, hidden, or detached process (`Start-Process -WindowStyle Hidden`, `cmd /c ... >`, `subprocess.Popen` of `app.py`, `&` jobs); (b) do not run `node`, `npm`, `npx`, `playwright`, `wscript`, `cscript`, `mshta`, or any JS runtime, and do not pipe or `Invoke-Expression` script text; (c) the only allowed way to run the server is in-process inside a Python test (`vsched.server.make_server("127.0.0.1", 0, tmp_db)` served from a `threading.Thread`, stopped with `shutdown()` + `server_close()`); (d) run every command in the foreground; (e) if a tool, terminal or AV prompt appears, stop and report to the architect.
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

- [x] 2.1 Suspension rules and sign-up/cancel logic | `vsched/rules.py`, `vsched/signups.py`
  - **Packages**: none.
  - **Accept**: Implements spec.md "Sign-up", "Cancel", "Suspension" exactly, with the signatures listed in "Module layout". All of `tests/test_rules.py` and `tests/test_signups.py` pass. `SUSPEND_THRESHOLD = 2` is a module constant in `rules.py` and the only place the number 2 is defined for suspension. Provides `rules.list_volunteers_with_status(conn)` for the captain list and `signups.list_for_volunteer(conn, vid)` / `signups.list_shifts_for_volunteer(conn, vid_or_none)` for the shift list (`my` field and waitlist position). Capacity check and insert happen inside `db.tx`.
  - **Verify**: `python -X utf8 -m unittest tests.test_rules tests.test_signups -v` passes with 0 failures and 0 errors.
  - **Constraints**: `?` placeholders only. Waitlist position = 1-based rank among `waitlist` rows of the shift by `(created_at, id)`. Raise `RuleError` with the codes and HTTP statuses in spec.md. Do not edit tests except to fix a typo that is not a behaviour change; otherwise mark `[!]`.

- [x] 2.2 Reports, hours, overview, CSV helper | `vsched/reports.py`
  - **Packages**: none.
  - **Accept**: Implements `parse_slot_hours`, `overview`, `roster`, `hours_report`, `signups_export_rows`, `to_csv(rows, columns) -> str` per spec.md. All of `tests/test_reports.py` passes. `overview` includes `suspended_signups` (it may import `rules.suspension_status`; `rules.py` is being written in parallel, so import it lazily inside the function and, if `rules.py` is not yet present when your tests run, wait for task 2.1 rather than stubbing it).
  - **Verify**: `python -X utf8 -m unittest tests.test_reports -v` passes.
  - **Constraints**: `hours_report` counts only `出席`, parses the duration from each record's slot string, never from a hard-coded 3.5 except as the documented expected value in tests. CSV header names are Chinese (`志工編號, 姓名, 隊別, 出席次數, 缺席次數, 服務時數`). `to_csv` neutralises formula cells (`=`, `+`, `-`, `@` at the start get a leading `'`), but must not alter negative-free plain numbers.

- [x] 2.3 Waitlist fill after a suspension lift, and relax one over-strict test | `vsched/signups.py`, `tests/test_signups.py`, `tests/test_reports.py`
  - **Packages**: none.
  - **Accept**:
    - `signups.fill_open_seats(conn, shift_id, now=None) -> list[dict]` promotes eligible (not suspended) waitlisters of that shift in `(created_at, id)` order until `confirmed == capacity` or none left; returns the promoted signups as `{"id","volunteer_id","name","shift_id","status":"confirmed","promoted_at"}`.
    - `signups.fill_open_seats_for_volunteer(conn, volunteer_id, now=None) -> list[dict]` runs `fill_open_seats` for every shift where that volunteer has a waitlist row, inside one `db.tx` (nested-safe), and returns all promoted signups.
    - `cancel` uses the same helper so promotion logic exists once (all existing cancel tests stay green).
    - New tests in `tests/test_signups.py`: (a) capacity 1, V001 confirmed, suspended V011 waitlisted (insert the waitlist row with SQL), V001 cancels → seat stays empty and V011 still waitlist; then `rules.lift_suspension(V011)` and `fill_open_seats_for_volunteer(V011)` → V011 confirmed with `promoted_at` set; (b) a second eligible waitlister ahead of V011 in order is promoted first and V011 only gets a seat if one remains; (c) calling the fill function when no seat is open or nobody is waitlisted returns `[]` and changes nothing.
    - `tests/test_reports.py::OverviewTests::test_suspended_volunteer_active_signup_is_flagged`: assert on the four keys `signup_id, volunteer_id, shift_id, status` individually and additionally assert `name` equals the volunteer's roster name. The `name` key stays in the output (the frontend uses it).
  - **Verify**: `python -X utf8 -m unittest tests.test_rules tests.test_signups tests.test_reports tests.test_seed -v` → 0 failures, 0 errors; `python -X utf8 -m unittest tests.test_signups -k Concurrency` passes 5 times in a row.
  - **Constraints**: do not change any other test expectation. Do not change the `sign_up`/`cancel` return shapes. Calls between modules go through module attributes. No git commands, no edits to `tasks.md`.

## Group 3: Import and server

- [x] 3.1 Paper import | `vsched/importer.py`
  - **Packages**: none.
  - **Accept**: `import_paper(conn, csv_text, *, imported_by, now=None)` per spec.md "Paper import". All of `tests/test_importer.py` passes, including the 32-row acceptance numbers and atomicity.
  - **Verify**: `python -X utf8 -m unittest tests.test_importer -v` passes; `python -X utf8 -m unittest discover -s tests -t . -v 2>&1 | tail -5` shows no failures except any `test_http_e2e` not yet written.
  - **Constraints**: no separate rule path: call `signups.sign_up` for every row. Strip the BOM. Parse with `csv.DictReader` on `io.StringIO`. A rejected row stores nothing. Store the report in `paper_imports`. Rows are sorted by `(登記時間, int(列號))`; a non-integer `列號` becomes `INVALID_ROW`.

- [x] 3.2 HTTP server and entry point | `vsched/server.py`, `app.py`
  - **Packages**: none.
  - **Accept**:
    - `python app.py` starts on `127.0.0.1:8000` (flags `--host --port --db --open --reset`), creates `var/` and the DB, seeds on first run, prints `http://127.0.0.1:8000/` using ASCII-safe output (call `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`).
    - All routes in spec.md "HTTP API" implemented, auth headers enforced, JSON error shape, status codes as in the spec. Body limit 1 MB (413 `PAYLOAD_TOO_LARGE`). Unknown route 404 `NOT_FOUND`. Malformed JSON 400 `BAD_REQUEST`.
    - CSV exports send `Content-Type: text/csv; charset=utf-8`, a UTF-8 BOM, and `Content-Disposition: attachment; filename="<ascii>.csv"`.
    - Static serving: `/` → `static/index.html`; `/static/<path>` resolved with `Path.resolve()` and rejected (404) if outside `static/`; correct `Content-Type` for `.html .js .css`.
    - The lift endpoint runs `rules.lift_suspension` and then `signups.fill_open_seats_for_volunteer(conn, vid)` inside ONE `db.tx` and returns `{lift: {...}, promoted: [...]}` (task 2.3 adds that function; call it through the module attribute, and do not exercise the lift route in your own verify step).
    - One new SQLite connection per request, closed in `finally`. `--reset` deletes the DB file after printing a notice, then re-seeds.
    - `.gitignore` already exists (architect wrote it); do not rewrite it. `git check-ignore var/volunteer.db` must report it ignored.
  - **Verify**:
    - `python -X utf8 -m py_compile app.py vsched/server.py` exits 0.
    - Start `python app.py --port 8765 --db var/test-3-2.db` in the background (record the PID you started), then `python -X utf8 -c "import urllib.request,json;print(json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/identities'))['roles'])"` prints `['volunteer', 'captain']`; stop only that PID and delete `var/test-3-2.db*`.
    - `curl`-style check (via Python urllib) that `GET /static/../app.py` and `GET /static/%2e%2e/app.py` return 404.
  - **Constraints**: no `webbrowser.open` unless `--open` is passed. Use `ThreadingHTTPServer`. Never echo exception tracebacks to clients (500 `INTERNAL` with a generic message; log the traceback to stderr). Map `RuleError` via its `status`. Do not log request bodies.

## Group 4: Integration verification

- [x] 4.1 HTTP end-to-end tests | `tests/test_http_e2e.py`
  - **Status note (resolved by F1.1, architect re-ran the full suite: 111 OK)**: `tests/test_http_e2e.py` is written and all 18 tests pass (4 runs). A defect in `vsched/signups.py` was found and is NOT fixed here. `sign_up` reads the timestamp at line 49 (`stored_at = ... db.now_str()`) before `db.tx` takes the write lock at line 50. If two sign-ups read the clock across a second boundary and commit in the reverse order, both get waitlist position 1. Reproduced in-process with a patched clock: V002 created `12:00:02` returns position 1, V003 created `12:00:01` returns position 1, and the roster shows V003=1, V002=2. Expected: distinct positions matching the roster. Fix: compute `created_at` inside the `db.tx` block when `created_at is None`. The e2e race test did not hit the window in 4 runs, so it may be intermittent.
  - **Packages**: none (use `http.client`, `urllib.request`, `threading`; no `subprocess`).
  - **Accept**: Tests start the real server on a free port with a temp DB and assert, through HTTP only:
    1. identities list has 30 volunteers; no auth header gives 401; a volunteer calling `/api/captain/overview` gives 403.
    2. Sign-up flow: V001 signs up S002 (cap 3) → confirmed; fill the shift with 3, the 4th gets `waitlist` position 1; the confirmed one cancels → the waitlister is promoted (response `promoted` not null, and `/api/my/signups` of that volunteer shows `confirmed`).
    3. V011 sign-up returns 403 `SUSPENDED` whose message contains both of V011's absence dates; captain lifts with empty reason → 400; with reason → 200; V011 can now sign up; lift history lists reason and `lifted_by`; a second lift → 409 `NOT_SUSPENDED`.
    4. Sample paper import via `/api/captain/import/paper/sample` gives the 28/24/4/4 numbers; overview afterwards shows S001 `full` with waitlist 4, and shifts with fewer than 2 confirmed as `short`.
    5. Exports: `overview.csv`, `signups.csv`, `hours.csv` start with the BOM bytes `EF BB BF`; `hours.csv` has 30 volunteer rows plus a totals row; V006 shows 24.5.
    6. Persistence: after sign-ups, call `shutdown()` and `server_close()` on the server, build a new server with `make_server` on the same DB file, and the sign-ups are still returned. Seed does not run twice (volunteer count stays 30, attendance rows stay 104).
    7. 1 MB+1 byte body gives 413; `GET /static/../app.py` gives 404.
    8. Race: 12 concurrent `POST /api/signups` from different volunteers for a capacity-3 shift produce exactly 3 `confirmed`.
  - **Verify**: `python -X utf8 -m unittest tests.test_http_e2e -v` passes; then full suite `python -X utf8 -m unittest discover -s tests -t . -v` passes with 0 failures; `grep -rnE "https?://" static/` prints nothing.
  - **Constraints**: start the server in-process: `make_server("127.0.0.1", 0, tmp_db)` (port 0 picks a free port; read `server.server_address[1]`), run `serve_forever` in a daemon `threading.Thread`, and in `tearDown`/`tearDownClass` call `shutdown()`, `server_close()`, `thread.join(5)`. Use `tempfile.TemporaryDirectory`. Do NOT use `subprocess`, `Popen`, `Start-Process`, or run `app.py` as a separate process (Cortex XDR rule in the global rules). Never use `--open`. Each test file must finish in under 60 seconds. Test 7's 1 MB request: send it over `http.client` and tolerate a connection reset after the 413 header.

- [x] 4.2 Browser smoke test of the UI | `tests/ui_smoke/run.mjs`, `tests/ui_smoke/run_ui_smoke.py`, results in `.tmp-verify/`
  - **Status**: APPROVED by the user on 2026-12-08 ("try Playwright"; `node --check static/app.js` also approved and already run: exit 0). Cortex XDR rules in Global rules are relaxed ONLY for: `node`, `npm install --prefix .tmp-verify`, Playwright's bundled headless Chromium. Still forbidden: hidden/detached/background processes, `Start-Process`, `cmd /c`, installed Chrome/Edge, `npx playwright install` (no browser downloads; chromium-1248 and chromium_headless_shell-1248 are already cached), wscript/cscript/mshta.
  - **Design (avoids the alert pattern)**: `tests/ui_smoke/run_ui_smoke.py` is a Python launcher (NOT named `test*.py`, no `__init__.py` in `tests/ui_smoke/`, so unittest discovery ignores it). It creates a temp DB, starts `vsched.server.make_server("127.0.0.1", 0, db)` in a daemon thread INSIDE the Python process, then runs `subprocess.run([node, "tests/ui_smoke/run.mjs", base_url, outdir], timeout=180, check=False)` in the FOREGROUND (no `Popen`, no `shell=True`, no redirect to files; capture stdout/stderr with `capture_output=True` and print them), then `shutdown()` + `server_close()`. No separate server process exists.
  - **Packages**: Playwright is verification-only, not a product dependency. Install exactly once: `npm install --prefix .tmp-verify --save-exact --no-audit --no-fund --ignore-scripts playwright@1.64.1` (1.64.1 released 2026-10-14, bundled Chromium revision 1248 matches the cache; 1.65.x needs 1255 and must NOT be used). `.tmp-verify/` is git-ignored. After installing, confirm `.tmp-verify/node_modules/playwright-core/browsers.json` says chromium revision 1248. Do not add `package.json` to the project root.
  - **Accept**: A Node script launches Playwright's bundled Chromium headless (no `channel`, no `executablePath`), starts the app server (PID recorded) on a temp DB, and checks, taking screenshots into `.tmp-verify/`:
    1. As 志工 V001: page shows shift list; click 報名 on S001 → chip shows 已報名; click 取消 → the status chip disappears and the 報名 button returns (the UI has no 可報名 chip).
    2. As V011: 報名 shows the suspension message listing both absence dates `2026-11-04` and `2026-11-06`.
    3. As 隊長: 總覽 highlights 缺 N 人 rows; 匯入示範資料 shows `28` accepted and a rejected table with 4 rows; 解除停權 with an empty reason shows a validation message, with a reason succeeds.
    4. No request to a non-localhost origin (listen to `page.on('request')`), no console errors, no horizontal scroll at 375 px and 1024 px widths.
    5. Screenshots at 1024 px and 375 px for the volunteer view and the captain overview, read and described in the task note.
  - **Verify**: `python -X utf8 tests/ui_smoke/run_ui_smoke.py` (launcher; it runs `node tests/ui_smoke/run.mjs` as a foreground child) exits 0 and prints PASS for each numbered check; `.tmp-verify/` contains at least 4 PNG files. After the run, delete `.tmp-verify/node_modules`.
  - **Constraints**: follow `.kiro/steering/browser-usage.md`: never start Chrome or Edge, one browser session, headless, stop only your own PIDs. If frontend defects appear, fix them in `static/` (this task may edit `static/*` only for defects it found) and note each fix in `.kiro/specs/2026-12-07-volunteer-scheduling/decisions.md`.

## Fix Group 1: Defects found by task 4.1

- [x] F1.1 Take the sign-up timestamp inside the write lock | `vsched/signups.py`, `tests/test_signups.py`
  - **Packages**: none.
  - **Accept**: In `sign_up`, when `created_at` is `None`, the timestamp is read with `db.now_str()` INSIDE the `with db.tx(conn):` block (after `BEGIN IMMEDIATE`), so that `(created_at, id)` order always matches commit order. A caller-supplied `created_at` (paper import) is stored unchanged. A new test in `tests/test_signups.py` is deterministic (no threads, no sleeps): patch `vsched.db.now_str` with a side-effect list so that the first call returns `2026-12-01 12:00:02` and the second `2026-12-01 12:00:01`; the test records the order in which clock values are consumed relative to the transaction, e.g. by wrapping `db.tx` or by asserting that the clock is not called until `BEGIN IMMEDIATE` has run, and checks that two sequential sign-ups on a full shift get waitlist positions 1 and 2 and that the later commit never ranks ahead of the earlier one. Also review `cancel`, `fill_open_seats` and `fill_open_seats_for_volunteer`: their timestamps are only `promoted_at`/`cancelled_at` display values, so leave them unless they feed an ordering; say so in the report.
  - **Verify**: `python -X utf8 -m unittest discover -s tests -t . -v 2>&1 | Select-Object -Last 8` shows OK with 0 failures; `python -X utf8 -m unittest tests.test_signups -k Concurrency` passes 5 times in a row.
  - **Constraints**: foreground Python only (Cortex XDR rule in Global rules). No other behaviour or return-shape change. Do not edit other tests. No git commands, no edits to `tasks.md`.


## Fix Group 2: Review cycle 1 warnings (parallel, disjoint files)

- [x] F2.1 Seed rejects unparseable slots | `vsched/seed.py`, `tests/test_seed.py`
  - **Packages**: none.
  - **Accept**: `seed_if_empty` calls `reports.parse_slot_hours(slot)` (through the module attribute, imported lazily inside the function if needed to avoid an import cycle) for every shift in `data/shifts.json`. On `ValueError` the shift is not inserted and a `data_issues` row is written (`source='shifts'`, `ref=<shift id>`, `kind='unparseable_slot'`, detail has the slot string). With the real data nothing changes: still 30 volunteers, 26 shifts, 104 attendance rows, 4 `data_issues`. New tests in `tests/test_seed.py`: seed from a temp data dir (copy the real JSON files with `shutil.copytree` into a `TemporaryDirectory`, then edit one shift's slot to `"晚上 7點"` in the copy) gives 25 shifts, 5 `data_issues` rows, one of kind `unparseable_slot` with that ref; the real-data counts test still passes.
  - **Verify**: `python -X utf8 -m unittest tests.test_seed -v` passes; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` shows OK.
  - **Constraints**: foreground Python only (Cortex XDR rule). Do not change the signature or return counts shape except to add nothing: the returned dict keeps its existing keys. Do not edit other tests. Do not edit `tasks.md`; no git commands.

- [x] F2.2 Cover and document `app.py` | `app.py`, `tests/test_app.py` (new)
  - **Packages**: none.
  - **Accept**: `main()` and every public function in `app.py` has a docstring (purpose, parameters, return value / exit codes). `tests/test_app.py` runs `app.main([...])` in-process with `vsched.server.run` replaced by `unittest.mock.patch("vsched.server.run")` and a temp `--db`, and asserts: default args call `run("127.0.0.1", 8000, <abs path>, open_browser=False)`; `--host`, `--port`, `--db` (relative path resolves under the project root, absolute stays), `--open` are passed through; `--port 70000` exits with argparse code 2 (`SystemExit`); `--reset` deletes an existing temp DB plus `-wal`/`-shm` files and prints a notice, and says so when no DB exists; `run` raising `OSError(errno.EADDRINUSE, ...)` makes `main` return 1 with a message mentioning the port on stderr; another `OSError` returns 1; `sqlite3.Error` returns 1; `_reconfigure_stdio` is tolerated when stdout is replaced by `io.StringIO`-like objects without `reconfigure` (patch it out in tests rather than changing production code). Use `contextlib.redirect_stdout/redirect_stderr`.
  - **Verify**: `python -X utf8 -m unittest tests.test_app -v` passes; full suite OK.
  - **Constraints**: foreground Python only (Cortex XDR rule). Never start a real server or bind a port; `run` is always patched. Do not change app behaviour. Do not edit other tests. Do not edit `tasks.md`; no git commands.

- [x] F2.3 Frontend labels and status chips | `static/app.js`, `static/style.css` (and `static/index.html` only if required)
  - **Packages**: none.
  - **Accept**: (a) `SOURCE_TEXT` maps `web` to 線上, `captain` to 隊長代報, `paper` to 紙本匯入 (remove the unused `online` key); the captain roster and any other place that shows a source use it, with a fallback to the raw value for unknown sources. (b) In `shiftCard`: a shift that is full (confirmed >= capacity) and not mine shows a 額滿 chip (text plus symbol, same style as the other chips) in addition to the existing waitlist hint; a shift where the logged-in volunteer already has an active signup for a DIFFERENT shift with the same date and same slot shows a 時段衝突不可報 chip and a disabled 報名 button with an accessible reason (`title` and visible text). The conflict is derived from data the page already has (the volunteer's own signups from `/api/my/signups` and the shift list); no new endpoints. Cancelled signups never cause a conflict. The captain's proxy sign-up flow is unaffected. (c) No `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval(`, no `http(s)://` in `static/`; each file under 700 lines.
  - **Verify** (Python and grep only, no Node): `Select-String -Path static\*.js,static\*.html,static\*.css -Pattern 'innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|https?://'` prints nothing; a Python script run in the foreground that counts `{ } ( ) [ ]` outside string/comment/template/regex literals in `static/app.js` is a weak check, so ALSO re-read the whole changed function and the call sites once and list in your report each changed line range and why it is syntactically sound; `python -X utf8 -m unittest discover -s tests -t .` still passes (the e2e test serves `static/index.html`).
  - **Constraints**: do NOT run `node`, `npm`, `npx`, a browser, or any script host (Cortex XDR rule); the architect will ask the user for permission to run `node --check` afterwards. Use `textContent`/`createElement` only (existing `h()` helper). Keep existing function names and the single `api()` helper. Traditional Chinese labels. Do not edit `tasks.md`; no git commands.

## Fix Group 3: Review cycle 2 warning

- [x] F3.1 Tolerate streams without `reconfigure` | `app.py`, `vsched/server.py`, `tests/test_app.py`
  - **Packages**: none.
  - **Accept**: `app._reconfigure_stdio()` and the two `sys.stdout.reconfigure` / `sys.stderr.reconfigure` calls in `vsched/server.py` `run()` do not raise when `sys.stdout` or `sys.stderr` is `None` (as under `pythonw.exe`) or an object without a `reconfigure` method (e.g. `io.StringIO`). Prefer one shared helper (for example `_reconfigure_stdio()` in `app.py` is the only implementation and `server.run` no longer reconfigures, because `app.main` already does; if `server.run` is also called from tests or elsewhere without `app`, keep a guarded call there). Behaviour with a real console stream is unchanged: `encoding="utf-8", errors="replace"`. New tests in `tests/test_app.py` call the REAL `_reconfigure_stdio` (not patched) with `sys.stdout` replaced by `io.StringIO()`, by `None`, and by a `io.TextIOWrapper(io.BytesIO())` (which has `reconfigure`; assert the encoding becomes `utf-8`), restoring the originals in `finally`/`addCleanup`. Add one test that calls `vsched.server.run` is not needed.
  - **Verify**: `python -X utf8 -m unittest tests.test_app -v` passes; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` shows OK.
  - **Constraints**: foreground Python only (Cortex XDR rule). Do not start a server. Do not change other behaviour. Do not edit other tests. Do not edit `tasks.md`; no git commands.

## Fix Group 4: Security review cycle 1 warnings (sequential: both touch `vsched/server.py`)

- [x] F4.1 Strict static path validation and Host header check | `vsched/server.py`, `tests/test_http_e2e.py`
  - **Packages**: none.
  - **Accept**:
    - W1 (UNC path): `_static_response` validates `rel` BEFORE any `Path` operation with a strict allow-list regex: one or more segments separated by single `/`, each segment `[A-Za-z0-9._-]+` and not `.` or `..`, no empty segments, no leading `/`, no `:` or `\` or NUL, total length at most 200. Anything else is 404 `NOT_FOUND`. Keep the existing `resolve()` containment, `is_file()` and extension allow-list as a second layer. `/static///host/share/x`, `/static//host/share/x`, `/static/%2f%2fhost/share/x`, `/static/index.html::$DATA`, `/static/a:b`, `/static/%5c%5chost%5cshare`, `/static/../app.py`, `/static/%2e%2e/app.py` all give 404 and none of them reaches `Path.resolve` (test by patching `pathlib.Path.resolve` to raise `AssertionError` in those requests). `/static/app.js`, `/static/style.css`, `/static/index.html` and `/` still give 200.
    - W2 (DNS rebinding): every request (API, static, `/`) is rejected with 403 `{"error": {"code": "BAD_HOST", "message": ...}}` unless the `Host` header's hostname is `localhost` or an IP literal (IPv4, or IPv6 in brackets), with an optional `:port`. A missing or empty `Host` is rejected. Domain names such as `evil.example` or `127.0.0.1.evil.example` are rejected (case-insensitive compare, strip a trailing dot). The check runs before authentication and before the DB is opened. Use `ipaddress.ip_address` for IP literals; no regex-only IP parsing. The error message is in Traditional Chinese and says to open the app via localhost or the IP address.
    - Tests in `tests/test_http_e2e.py` (HTTP via `http.client` with an explicit `Host` header): `Host: localhost:<port>` OK, `Host: 127.0.0.1:<port>` OK, `Host: [::1]:<port>` is accepted by the check (use `putheader`/`skip_host` to send it; the server itself need not listen on IPv6), `Host: evil.example` 403 `BAD_HOST` on `/api/identities`, on `/` and on `/static/app.js`; `Host: 127.0.0.1.evil.example:<port>` 403; a request without a Host header (use `skip_host=True`) 403. Static traversal tests from Cycle 1 keep passing. If any existing test sends a non-loopback Host, fix that test's Host, not the server.
    - Add a one-line docstring or comment where the Host rule lives explaining why (DNS rebinding with header-only identity).
  - **Verify**: `python -X utf8 -m unittest tests.test_http_e2e -v` passes; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` shows OK.
  - **Constraints**: foreground Python only (Cortex XDR rule): in-process server only, no outbound network, no UNC access in tests (the point is that the code must never touch such a path). Do not change CSP headers or routes. Do not edit `tasks.md`; no git commands.

- [x] F4.2 Safe `--reset`: bind the port first, back up instead of delete, refuse non-SQLite files | `app.py`, `vsched/server.py`, `tests/test_app.py`, `tests/test_http_e2e.py` (only if needed)
  - **Packages**: none.
  - **Accept**:
    - `server.make_server(host, port, db_path, data_dir=None, reset=False)` and `server.run(host, port, db_path, open_browser=False, reset=False)`. With `reset=True`, the order is: (1) bind the listening socket (create `VSchedServer`), so a port-in-use failure raises `OSError` BEFORE anything is touched; (2) validate the DB file: if it exists with size > 0 and its first 16 bytes are not `b"SQLite format 3\x00"`, raise `RuleError`-like `ValueError`/custom exception so `app.main` prints a Traditional Chinese message and returns 1, and close the bound socket; (3) move the DB and its `-wal`/`-shm` siblings to `<name>.bak-<YYYYmmdd-HHMMSS>[-wal|-shm]` in the same directory (`os.replace`, never delete; if the backup name exists add a numeric suffix), print a notice with the backup file name; (4) init schema and seed as usual. Without a database file `--reset` prints that nothing was found and carries on.
    - `app.main` passes `reset=args.reset` and no longer deletes anything itself (remove `_reset_database`, or keep it only as a thin wrapper if tests need it; no duplicate deletion logic). The `--reset` help text and the `app.py` module docstring say that the old database is renamed to a `.bak-` backup, and that `--reset` must not be used while another instance uses the same database file.
    - A failed start (port in use, non-SQLite file, move error) leaves the existing database untouched; `main` returns 1 with a clear message.
    - Tests: update the `ResetTests` in `tests/test_app.py` to the new contract (this is an intentional behaviour change, record it in the report, do not just delete tests): `main` passes `reset=True` to `run`; and add real in-process tests against `server.make_server` with a temp DB: (a) with an existing seeded DB, `reset=True` leaves a `.bak-` file that still opens as SQLite with 30 volunteers and a fresh DB with 30 volunteers and no sign-ups; (b) a port already bound by a test socket (`socket` bound to `("127.0.0.1", 0)` and listening) makes `make_server(..., port=<that port>, reset=True)` raise `OSError` and the DB file is byte-for-byte unchanged and no `.bak-` file exists; (c) a text file named `x.db` containing `hello` with `reset=True` raises the refusal, file untouched; (d) no DB file: `reset=True` works and creates a new one; (e) a `-wal` and `-shm` sibling are moved together (create them by writing small files next to a seeded DB). Close every server/socket in cleanup.
  - **Verify**: `python -X utf8 -m unittest tests.test_app tests.test_http_e2e -v` passes; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` shows OK; `Get-ChildItem var -ErrorAction SilentlyContinue` shows nothing new (tests use temp dirs).
  - **Constraints**: foreground Python only (Cortex XDR rule). No subprocess. Binding ports on 127.0.0.1 inside tests is allowed (in-process). Do not edit `tasks.md`; no git commands. Do not change the seed, routes or CSP.

## Fix Group 5: Delta review cycle 1 warnings (sequential: both touch `vsched/server.py`)

- [x] F5.1 Reject Windows device names, dot-prefixed names and directories | `vsched/server.py`, `tests/test_http_e2e.py`, `tests/test_app.py`
  - **Packages**: none.
  - **Accept**:
    - Static allow-list: each path segment must start with an ASCII letter or digit (so `.env`, `...`, `.git` and similar are 404 before any `Path` call), and the base name of every segment (the part before the first `.`, case-insensitive) must not be a Windows reserved device name: `CON PRN AUX NUL COM1-COM9 LPT1-LPT9` (also reject `COM0`, `LPT0`). `/static/NUL`, `/static/nul.js`, `/static/CON.css`, `/static/COM1`, `/static/LPT9.css`, `/static/aux.txt`, `/static/.env`, `/static/...`, `/static/.hidden.js`, `/static/dir/NUL` all give 404 with `Path.resolve` patched to raise (same technique as the existing `StaticPathTests`; extend that test list, keep every earlier case). `/static/app.js`, `/static/style.css`, `/static/index.html` and `/` still give 200. Check that no real file in `static/` is blocked by the new rule (`Get-ChildItem static`).
    - `--reset` target check: `_check_reset_target` raises `ResetRefused` (Traditional Chinese message) when the path exists and is not a regular file (directory, device, etc.: use `Path.is_file()`/`stat` mode, not size), before any rename, and the bound socket is closed. New test in `tests/test_app.py` `ResetServerTests`: `make_server(..., db_path=<a temp directory>, reset=True)` raises `ResetRefused`, the directory still exists under its original name, no `.bak-` entry exists, and the port is released. Also add the 'two resets in the same second get -1, -2 suffixes' case if it is simple to do without sleeping (patch the time function used for the suffix).
  - **Verify**: `python -X utf8 -m unittest tests.test_http_e2e tests.test_app -v` passes; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` shows OK.
  - **Constraints**: foreground Python only (Cortex XDR rule). Never call `resolve()`, `open()` or `stat()` on a device name or UNC path in tests: the point is that the code rejects them before the filesystem. No subprocess. Do not edit `tasks.md`; no git commands.

## Fix Group 6: Findings from the browser smoke test (4.2)

- [x] F6.1 Captain overview table is unreadable at 375 px | `static/style.css` (and `static/app.js` only if required), `tests/ui_smoke/run.mjs`
  - **Found by**: task 4.2 screenshot `.tmp-verify/ui-smoke/captain-375.png`: the table fits its wrapper by compressing columns: date wraps to three lines, times break mid-token ("08: / 30-12: / 00"), the 已確認/容量 header breaks one character per line. No page-level horizontal overflow.
  - **Accept**: At 375 px the overview table (and any other wide table inside `.table-wrap`) keeps readable cells (dates and times on one line; headers not broken per character) and scrolls horizontally INSIDE its `.table-wrap` region, which is keyboard-focusable (`tabindex="0"`, has an accessible name) so it can be scrolled by keyboard. The page itself must still not overflow (`documentElement.scrollWidth <= innerWidth` at 375 and 1024). At 1024 px nothing changes visually. Suggested approach: `.table-wrap { overflow-x: auto }` plus a `min-width` on the table (about 40rem) and/or `white-space: nowrap` on date/time cells. Choose the least invasive CSS.
  - **Verify**: `python -X utf8 tests/ui_smoke/run_ui_smoke.py` (foreground, at most 2 runs, reinstall Playwright first: `npm install --prefix .tmp-verify --save-exact --no-audit --no-fund --ignore-scripts playwright@1.64.1`) all PASS (6b SKIP allowed); read the new `captain-375.png` and `captain-1024.png` and describe them; add to `run.mjs` check 4 an assertion that at 375 px the overview table's cells for date do not wrap (for example the first date cell's height is less than 2.2x its line height) so the defect cannot return; `node --check` on both JS files; delete `.tmp-verify/node_modules` afterwards; `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` OK with 157 tests; `Select-String -Path static\*.js,static\*.html,static\*.css -Pattern 'innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|https?://'` prints nothing.
  - **Constraints**: Node + Playwright bundled headless Chromium only (user approved for task 4.2 only); no installed Chrome/Edge, no hidden/background processes, no `npx playwright install`, no git commands, do not edit `tasks.md`. Stop and report on any security prompt or Cortex XDR message.
## Fix Group 7: Review findings on the smoke test (4.2)

- [x] F7.1 Tighten the smoke-test assertions | `tests/ui_smoke/run.mjs`
  - **Found by**: review "Task 4.2 and F6.1 - Review cycle 1", Warnings 1 and 2.
  - **Accept**: (a) Check 4 no longer subtracts unexplained HTTP-error console lines. It records every HTTP response with status >= 400 (`page.on('response')`) as `METHOD path status` and asserts the list equals exactly `[POST /api/signups 403]` (the deliberate V011 sign-up in check 2); any other 4xx/5xx fails with the list in the detail. Console errors other than the single Chromium "Failed to load resource ... status of 403" line for that request fail the check; count it precisely (one line). (b) Check 2 asserts that the alert text contains BOTH `2026-11-04` and `2026-11-06`. (c) Check 3 asserts concrete numbers: before the import the overview lists 26 shift rows; after the sample import the summary chips read 人手不足 19, 正常 5, 額滿 2 (as seen in the earlier screenshot; confirm by reading the UI, and report instead of loosening if a number differs). (d) The overflow measurement includes the `.table-wrap` elements' own right edge (the wrapper must not exceed `innerWidth`); only descendants inside a `.table-wrap` stay excluded.
  - **Verify**: reinstall `npm install --prefix .tmp-verify --save-exact --no-audit --no-fund --ignore-scripts playwright@1.64.1`; `node --check tests/ui_smoke/run.mjs`; `python -X utf8 tests/ui_smoke/run_ui_smoke.py` in the foreground (at most 2 runs) ends with 6 PASS, 0 FAIL, 1 SKIP; write the final output as UTF-8 to `.tmp-verify/ui-smoke/report.txt`; `Remove-Item -Recurse .tmp-verify\node_modules` afterwards; full unittest suite 157 OK.
  - **Constraints**: Node + Playwright bundled headless Chromium only (user approved for task 4.2 and its fixes); no installed Chrome/Edge, no `npx playwright install`, no hidden/background processes, no `Start-Process`/`cmd /c`, no git commands, do not edit `tasks.md`, do not touch `static/`. Stop and report on any security prompt or Cortex XDR message.

## Group 5: Review gate

- [x] 5.1 Code review of all implementation groups | `.kiro/specs/2026-12-07-volunteer-scheduling/review.md`
  - **Accept**: Reviewer wrote findings to `review.md` with verdict PASS. Zero critical, zero warnings. The reviewer ran the full suite and checked each business rule in spec.md against the code, including the 28/24/4/4 import numbers, de-dup absence counting, and waitlist promotion.
  - **Verify**: `grep -i 'verdict.*pass' .kiro/specs/2026-12-07-volunteer-scheduling/review.md`
  - **Constraints**: do not proceed to Group 6 until PASS. Maximum 3 review cycles. On cycle 3 FAIL, append the escalation summary and stop.

## Group 6: Security review gate

- [x] 6.1 Security review | `.kiro/specs/2026-12-07-volunteer-scheduling/security-review.md`
  - **Accept**: Security reviewer wrote findings with verdict PASS. Must cover: path traversal in static serving, CSV/formula injection in exports, SQL injection (placeholders), XSS in the frontend (`textContent` only), request size limits, error leakage, role header trust (documented as accepted by the PM's simplified login requirement, with the server still enforcing the role on each route), bind address, and absence of third-party dependencies.
  - **Verify**: `grep -i 'verdict.*pass' .kiro/specs/2026-12-07-volunteer-scheduling/security-review.md`
  - **Constraints**: the header-based identity is an explicit product requirement. Report it as a suggestion, not as a blocking finding, provided the README states it plainly.

## Group 7: Documentation update

- [x] 7.1 README and operations notes | `README.md`, `docs/`
  - **Accept**: `README.md` (Traditional Chinese) covers: what the system does, one-command start (`python app.py`, Python 3.11+), flags, where the DB lives, how to reset (`--reset`), how to run tests, the six features mapped to screens, the suspension rule and its de-dup reading (V010 vs V011), how to switch to raw counting (`SUSPEND_THRESHOLD` and the absence function), the import result numbers, the note that identity selection is not real authentication, and the module map. `docs/tech.md` stays accurate.
  - **Verify**: `grep -rn "TODO\|FIXME\|PLACEHOLDER" README.md docs/ || true` prints nothing spec-related; every command shown in the README was executed once and works (`python app.py --help`, test command).
  - **Constraints**: document only what shipped; anything marked `[!]` earlier is described as not delivered.

- [x] 7.2 Issue records for review findings (if any) | `issues/`
  - **Accept**: If any review cycle produced critical or warning findings that needed fixes, each has `issues/<date>-<slug>/report.md` and `summary.md` with a Prevention section. If none, write nothing and say so.
  - **Verify**: `ls issues/` lists a folder for each fixed critical/warning finding, or the task note states "no findings".
  - **Constraints**: no Lessons Learned unless a pattern is worth system-wide prevention.
