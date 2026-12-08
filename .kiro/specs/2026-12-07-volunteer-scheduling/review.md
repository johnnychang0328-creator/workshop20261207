# Review: 志工排班系統 (Volunteer Scheduling)

## Cycle 1 — 2026-12-07
Reviewing: Groups 1-4 and Fix Group 1 (full implementation). Task 4.2 (browser smoke test) is on hold and out of scope. The UI was checked by reading `static/*` and with grep only. No browser, Node, or other script host was run.

### Critical
None.

### Warning
- [vsched/seed.py:42-44] The spec ("Hours" section) says an unparseable slot must raise `ValueError` at seed time, be written to `data_issues`, and not be inserted. `seed_if_empty` inserts every shift without parsing its slot, and `decisions.md` does not record this deviation. The current data has 26 shifts, all with parseable slots, so nothing is wrong today. Fix: in the seed, call `reports.parse_slot_hours(s["slot"])` for each shift, record a `data_issues` row (kind `unparseable_slot`) on failure, and skip that shift. Or log a decision that the seed stores slots verbatim.

- [static/app.js:13 and :403] The captain roster table shows the raw source values `web` and `captain`. `SOURCE_TEXT` uses the keys `online` and `paper`, and the server never sends `online` (`vsched/signups.py:10`: `VALID_SOURCES = ("web", "captain", "paper")`). The spec requires Traditional Chinese labels. The CSV export already maps these values correctly (`vsched/reports.py`, `SOURCE_LABELS`), so the screen and the export disagree. Fix: `{ web: '線上', captain: '隊長代報', paper: '紙本匯入' }`.

- [static/app.js:299-313, `shiftCard`] The volunteer shift card does not show all the spec's status chips. The spec lists 已報名 / 候補第N位 / 額滿 / 時段衝突不可報. The code shows 已報名 and 候補第N位. A full shift shows plain text 「已額滿，可排候補」, not a 額滿 chip. The 時段衝突不可報 state is never shown; a conflicting 報名 only gets the server's 409 message after the click. Fix: derive the same-date, same-slot conflict from `/api/my/signups` and show the chip, with the 報名 button disabled.

- [app.py:65] `main()` is a public function with no docstring. The documentation rule requires docstrings on public functions, including parameters, return value, and exit codes.

- [app.py:8-104] No test runs `app.py`. In the trace run, every line of `app.py` was unexecuted (0 of 74 executable lines). That includes the argument parser, `--reset` (`_reset_database`, lines 45-56), the port range check, the port-in-use and other `OSError` messages, and the `sqlite3.Error` path. The spec's task 3.2 accept list names these behaviours, and none of them is verified. The Cortex XDR rule does not prevent an in-process test. A test can call `app.main([...])` with `vsched.server.run` replaced by a stub and a temp `--db`, then check the exit code and the reset behaviour.

### Suggestion
- [server.py:340-353, 416-424] HEAD and OPTIONS both return 405. A HEAD request to `/` or to any GET route gets 405 instead of the GET response without a body (RFC 9110 §9.3.2). The 405 response has no `Allow` header. Fix: treat HEAD as GET with no body in `_find_route`, and add `Allow` to 405 responses.

- [server.py:406-413] The 413 path sends the response and closes without reading the rest of the body. A client that is still sending will often see a connection reset instead of the 413. Fix: drain a bounded amount, or accept the current behaviour and say so in the README.

- [tests/test_http_e2e.py:333-358] The first 413 test passes when no response can be read (`readable = None`, lines 336 and 351). In that case it only checks that `/api/identities` still answers. The second test (`test_declared_body_over_1mb_is_413_before_body_is_read`, line 361) asserts 413 strictly, so spec test 7 is covered. Fix: remove the conditional branch from the first test.

- [server.py:217, 238, 244] These comments say the importer and promotion helper "may still be in flight". Both modules exist now. Remove the comments.

- [app.py:45-56] The spec for `--reset` (task 3.2) says to print the notice and then delete the file. The code deletes first, then prints. Swap the order, or update the spec to match.

- [vsched/reports.py:298-308, `_cell`] This matches the spec. Ints and floats are written unchanged (lines 301-302), so the value `24.5` and any negative number passed as a number are not altered. Strings whose first non-space character is `=`, `+`, `-`, or `@` get a leading `'`. The spec mandates that rule. A phone number like `+886...` stored as text would be changed, but no current export has a phone number. No current export writes a numeric value as a string, so no value is changed wrongly today.

- [tests/test_signups.py:448, `test_sequential_sign_ups_on_full_shift_rank_in_clock_order`] The test runs its three sign-ups one after another, so it also passes on the code from before F1.1. The F1.1 regression is covered by `SignUpClockTests.test_clock_is_read_while_the_write_transaction_is_open`, which checks `in_transaction`. Rename the sequential test or make it interleave two connections.

- [tests/test_reports.py:166-180] The relaxed test checks the five keys one by one and then `name`. It no longer checks that the item has no extra keys. Add `self.assertEqual(set(item), {"signup_id", "volunteer_id", "name", "shift_id", "status"})` to keep that guarantee. This is an accepted decision, so the change is optional.

- [tests/test_http_e2e.py:237, `test_overview_after_import_marks_full_and_short_shifts`] The loop recomputes the state rule for every shift, which duplicates `reports._state`. Keep the fixed expected counts (19 short, 5 ok, 2 full) and the S001/S002 checks, and remove the loop.

- [vsched/signups.py:203-221, `cancel`] The checks run in this order: NOT_FOUND, then ALREADY_CANCELLED, then FORBIDDEN. A volunteer can therefore tell unknown, cancelled, and other people's signup IDs apart. Security is owned by the security reviewer, so this is passed on there.

- [vsched/importer.py, `MAX_DATA_ROWS`] The 5,000-row cap is not in the spec. A larger file gets BAD_CSV with no explanation in the spec or README. Document it or remove it.

- [vsched/reports.py, `hours_report`] The bucket key `minutes` holds hours (`bucket["minutes"] += hours`). Rename it to `hours`.

- [vsched/reports.py, `hours_report` and `_MONTH_RE`] `month=2026-13` passes the format check and returns zero rows. Reject months 01-12 with BAD_REQUEST.

- [vsched/seed.py:65-66] A duplicate attendance record is dropped without comparing `result`. If a later duplicate says 出席 while the kept record says 缺席, the conflict is not logged. The current data has no such case. Add the result to the `data_issues` detail when the two records differ.

- [static/app.js, `buildOverview`] The spec says a row click shows the roster. The code adds a 「名單」 button in each row. The button is keyboard-accessible, so it is arguably better. Record the change in `decisions.md`, or make the row clickable as well.

### Rules checked (no finding)
- Suspension: `vsched/rules.py:10` (`SUSPEND_THRESHOLD = 2`); `rules.py:22-44` (`suspension_status`); `rules.py:39` (`suspended = absence_count >= SUSPEND_THRESHOLD and lift is None`). De-duplication happens in the seed (`seed.py:57-68`, first record kept per date, slot, and volunteer), and the `attendance` table has `UNIQUE(date, slot, volunteer_id)` (`vsched/db.py` SCHEMA). Data check: V011 has two distinct 缺席 events (A012 2026-11-04 下午, A020 2026-11-06 下午) and is suspended. V010 has A005 and A105 with the same key, A105 is dropped as `duplicate_attendance`, and V010 is not suspended. V031 (A108) is stored as `unknown_volunteer` and never inserted.
- Sign-up validation order: `signups.py:49-96`. Order is volunteer (`:54`), shift (`:59`), SUSPENDED (`:63-74`), DUPLICATE_SIGNUP (`:76-79`), SLOT_CONFLICT (`:81-93`), capacity (`:96`). The suspension message is built in `rules.py:102-104` in the spec's format.
- Clock inside the write transaction: `signups.py:49-50` (`stored_at` is read after `db.tx` begins with BEGIN IMMEDIATE). Covered by F1.1 test.
- Capacity: `signups.py:96`, inside `db.tx` (`db.py`, `tx`, BEGIN IMMEDIATE). Concurrency test: `test_signups.py` ConcurrencyTests (20 threads, exactly 3 confirmed and 17 waitlisted) and `test_http_e2e.py` ConcurrencyTests (12 threads, exactly 3 confirmed). Both pass.
- Waitlist order: `signups.py:26-35` (`_waitlist_rank`, `ORDER BY created_at, id`); `fill_open_seats` `signups.py:146-149` (same order) and `:154-155` (suspended candidates skipped, row kept).
- Cancel: `signups.py:203-233`. Owner or captain only (`:222`), ALREADY_CANCELLED (`:217`), promotion only for a confirmed row (`:231-232`). Re-sign-up after cancel works because of the partial unique index `WHERE status != 'cancelled'` (`db.py` SCHEMA).
- Lift: `rules.py:46-77`. Blank or whitespace reason gives BAD_REQUEST (`:54-56`). NOT_SUSPENDED (`:64`). Append-only INSERT (`:67`). The endpoint `server.py:216-226` calls `rules.lift_suspension` and `signups.fill_open_seats_for_volunteer` inside one `with db.tx(req.conn)` (`:223-225`).
- Paper import: `importer.py:58-70` (one `db.tx`; each row goes through `signups.sign_up`). Rows are sorted by `(created_at, row_no)` (`:59`). The original 列號 is kept in the report (`:53`, `_normalise` `:142-171`). The 32/28/24/4 result and rejected rows 11, 18, 19, 20 are checked by `test_importer.py` and `test_http_e2e.py` and pass.
- Hours: `reports.py:12` (`_SLOT_RE`), `reports.py:38-53` (`parse_slot_hours`, 3.5 h for both slot strings), `reports.py:198-255` (`hours_report`, attended only, roster order, V031 skipped at the `bucket is None` check). V006 = 7 attended = 24.5 h, tested.
- Overview states: `reports.py:56-61` (`_state`: short when confirmed < min_people, then full when confirmed >= capacity, else ok). `overview` at `reports.py:64-130`. `suspended_signups` is built at the end of that function.
- CSV: BOM added in `server.py:274`. Headers and `Content-Disposition` in `_export_csv` (`server.py:265-280`). Neutralisation in `reports.py:298-308`.
- HTTP routes: the table in `server.py:314-338` covers every row of the spec's HTTP API table, plus `/` and `/static/<path>`. Auth and role checks: `server.py:131-153`. Body limit: `server.py:406-413`. Static containment: `server.py:282-300` (both root and target are resolved; backslash and NUL rejected; `is_relative_to` at `:291`). One connection per request, closed in `finally` (`server.py:454-456`). Tracebacks go to stderr only (`server.py:449`, `:452`). Bind address: `app.py` `--host` default 127.0.0.1. `--open` is opt-in (`server.py:524-545`).
- Frontend: all data goes in through `textContent` and `createElement` (`static/app.js` `h()` at line 40, `:69-70`). No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `style=`, inline script, or `http(s)://` URL (grep, no hits). Only relative `/static/` references in `static/index.html`. Every fetched path is in the spec's API table. Identity headers are sent in `api()` (`app.js:73-77`). Errors go to `role="alert"` (`index.html`, `#alert`). CSP header (`server.py:45-50`) allows only `'self'` for scripts and styles, so the current inline-free HTML works.
- Font and button sizes: `style.css` `body` 18px, `.btn` and `.tab` `min-height: 44px`.
- Static traversal: `tests/test_http_e2e.py` `test_static_path_traversal_is_404` passes for `/static/../app.py` and `/static/%2e%2e/app.py`.
- Test integrity: `git diff HEAD -- tests/` shows only additions, plus the accepted relaxation in `test_reports.py`. No other existing assertion was removed or loosened.
- No `sleep`, no `subprocess`, no `Popen` in `tests/` or `vsched/` (grep).
- `.gitignore` covers `var/`, `.tmp-verify/`, `__pycache__/`, `*.db`, `*.db-wal`, `*.db-shm`. `var/` is empty. No stray DB, log, or `requirements.txt` in the product tree.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . -v`: Ran 111 tests, OK. `tests.test_http_e2e` run twice more: 18 tests OK each time.
- [x] Test coverage adequate (≥ 80%). Approximate: 1,017 of 1,253 executable lines (81.2%) in `app.py` and `vsched/*.py`. Measured in memory with the stdlib `trace` module, because coverage.py is not available under the stdlib-only rule. `server.py` alone is 79.7%. `vsched/errors.py` showed zero hits in the tracer; I did not resolve that, and it affects 13 lines. Treat the figure as approximate.
- [ ] No untested critical paths. `app.py` is untested (Warning above). Also untested: the 503 BUSY and 500 branches in `server.py` `_run_route` (lines 444-453), HEAD and OPTIONS handling (`server.py:416-424`), and the `run()` function (`server.py:524-545`).
- [ ] Edge cases covered. Gaps: unparseable slot at seed (Warning), `month=2026-13` (Suggestion), HEAD (Suggestion), 413 readable branch (Suggestion).

### Dependencies & Skills
- [x] Dependency versions pinned. No third-party dependencies. No `requirements.txt`, `pyproject.toml`, or `package.json` in the product. The `package.json` files under `.kiro/archive/` are archived and not product code.
- [x] Dependencies released ≥ 7 days ago. Not applicable; no dependency was added.
- [x] Skills referenced are up-to-date. Not applicable; the code references no skill. `docs/tech.md` was not re-verified in this cycle.
- [x] No deprecated APIs used. Checked `http.server`, `sqlite3`, `csv`, `datetime`, and `pathlib.Path.is_relative_to` (Python 3.9+; the spec targets 3.11+). No deprecated API found.

### Verdict: FAIL
Five Warnings: the unimplemented seed slot rule, the English source labels in the roster, the missing volunteer status chips, the `app.main` docstring, and the untested `app.py` entry point. The test suite passes and no Critical finding was found.

## Cycle 2 — 2026-12-07
Reviewing: Fix Group 2 (F2.1 seed slot rule, F2.2 `app.py` tests and docstrings, F2.3 frontend labels and chips) and the F1.1 clock fix carried into this cycle. The JS was checked by reading and with a Python-only lexer. No browser, Node, npm, or other script host was run, and the app server was not started. Tests ran in-process with `unittest`.

### Critical
None.

### Warning
- [app.py:57-58, `_reconfigure_stdio`] The F2.2 Accept says `_reconfigure_stdio` is "tolerated" when stdout has no `reconfigure()`. The same bullet says to patch it out in tests instead of changing production code. Production code does neither. `sys.stdout.reconfigure` and `sys.stderr.reconfigure` run unguarded, so `main()` raises AttributeError before the server starts when a stream has no `reconfigure` (for example `sys.stdout is None` under `pythonw.exe`). `tests/test_app.py:42` patches the function out, so the suite cannot see the problem. Fix: guard each call with `hasattr(stream, "reconfigure")`, or amend the F2.2 wording to require a console stream and record that in `decisions.md`. The architect can downgrade this to a Suggestion if the second option is chosen.

### Suggestion
Still open from Cycle 1. None of these blocks the verdict.
- [server.py:217, :238, :244] Comments still say the promotion helper and importer "may still be in flight". Both modules exist. Remove the comments.
- [server.py:416-424] OPTIONS and the `Allow` header on 405 were not re-checked this cycle. HEAD now has a handler (`do_HEAD`, server.py:377-378), and HEAD writes no body (server.py:482).
- [server.py:406-413] The 413 path still closes without draining the body. Not re-checked this cycle.
- [tests/test_http_e2e.py:333-349] The first 413 test still passes when `readable` stays `None`. Remove the branch. Not changed this cycle.
- [tests/test_http_e2e.py:237] The per-shift state loop still duplicates `reports._state`. Not changed this cycle.
- [vsched/reports.py:220, :234, :247] The bucket key `minutes` still holds hours. Rename it to `hours`.
- [vsched/reports.py:13] `_MONTH_RE` still accepts `2026-13`. Reject months outside 01-12 with BAD_REQUEST.
- [vsched/seed.py:76] A duplicate attendance record is still dropped without comparing `result`. Add the difference to the `data_issues` detail.
- [app.py:70, `_reset_database`] The notice still prints after the delete. The spec says print, then delete. Swap the order, or amend the spec.
- [tests/test_signups.py:448] `test_sequential_sign_ups_on_full_shift_rank_in_clock_order` runs without threads, so it does not guard the F1.1 race. Rename it, or make it interleave two connections.
- [tests/test_reports.py:166] The relaxed `name` test still lacks the exact-key-set assertion. Optional.
- [vsched/importer.py:18] `MAX_DATA_ROWS = 5000` is in neither the spec nor the README. Document it or remove it.
- [static/app.js:349] The 名單 button stands in for the spec's row click. Record the change in `decisions.md`, or make the row clickable.
- [static/app.js:312-323] New. The disabled 報名 button gets its reason only from `title` and the visible `conflict-note`. Add `aria-describedby` pointing at the note's id.
- [static/app.js] New. The file is 698 lines against the spec limit of under 700. The next change to this file should split it.
- [repo root] New. The untracked file `cortex xdr 警報資訊.txt` is the user's alert note, not a temp file from these fixes. Keep it out of product commits.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . -v`: Ran 136 tests, OK. A second run also gave Ran 136 tests, OK. No failures or flaky results across the two runs, including the concurrency and HTTP race tests.
- [x] Test coverage adequate for changes. `app.py` measured in-process with the stdlib `trace` module: 70 of 75 executable lines (93%). Not hit: `app.py:57-58` (stdio reconfigure, patched on purpose) and `app.py:151` (`__main__` guard). Whole-product coverage was not re-measured this cycle.
- [x] No untested critical paths in the changed code. The seed rule, the argument and exit-code paths, `--reset`, and the address-in-use path have tests. The stdio gap is the Warning above.
- [x] Edge cases covered for the changed code: unparseable slot (4 seed tests), port above range, negative port, `--reset` with no DB, reset failure, Windows `winerror` for address in use.
- JS, checked by reading and by a Python-only lexer. The lexer covered brackets, strings, template literals, and regex literals over 698 lines and found no errors. It is not a JS parser, so this is by reading only. No construct I found would be a JS syntax error.
  - Changed ranges read: `app.js:13`, `:286-298` (`groupByDate`), `:300-302` (`conflictFor`), `:304-325` (`shiftCard`), `:408` (roster source). `style.css:130-133` and `:169-170`.
  - `conflictFor`: matches on same date and same slot with a different shift id. Cancelled rows never reach it, because `/api/my/signups` returns only `confirmed` and `waitlist` (`signups.py:247-262`). The own shift is never a conflict (`clash = my ? undefined : ...`).
  - `h()`: `null`, `undefined`, and `false` children and attributes are skipped. `0` and `''` render as text, so `absence_count: 0` shows. Attributes go through `setAttribute` or properties.
  - Disabled state: `run()` (`app.js:113`) disables only buttons that are not already disabled and re-enables only those. The conflict 報名 button stays disabled. Each action also re-renders the card.
  - Captain proxy flow (`proxyForm`, `proxySignUp`) is unchanged and still posts to `/api/signups` with the captain role.
  - Data insertion uses `textContent`, text nodes, or `setAttribute`. The forbidden-pattern search (`innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|https?://`) over `static/*.js`, `*.html`, `*.css` returned no hits.
  - Names in scope were checked by reading. A crude identifier count was too noisy to be conclusive.
- Repo state: no temp files in the repo tree. `.tmp-verify/` and `var/` are empty, and there are no `*.db`, `*.log`, or backup files. The test count matches the changes: 111 before, plus 21 `test_app` tests, plus 4 seed tests, gives 136.

### Dependencies & Skills
- [x] Dependency versions pinned. No third-party packages; the stdlib only.
- [x] Dependencies released ≥ 7 days ago. Not applicable; nothing was added.
- [x] Skills referenced are up-to-date. Not applicable to this change.
- [x] No deprecated APIs used. The only new API is `sys.stdout.reconfigure` (Python 3.7+), and its guard is the Warning above.

### Cycle 1 warnings, verified
- Seed slot rule: fixed. `vsched/seed.py:47-51` calls `reports.parse_slot_hours` per shift and skips a bad one with an `unparseable_slot` `data_issues` row. Tests: `tests/test_seed.py:95` (`UnparseableSlotSeedTests`). Real-data counts still 30 / 26 / 104 / 4 (`tests/test_seed.py:16`).
- Roster source labels: fixed. `static/app.js:13` and `:408`, with a raw-value fallback. The server sends the raw `source` (`vsched/reports.py:179`).
- Status chips: fixed. `static/app.js:312` (disabled 報名), `:321` (額滿 chip), `:322` (時段衝突不可報 chip), `:323` (reason text). CSS at `static/style.css:130-133` and `:169-170`.
- `main()` docstring: fixed. `app.py:92-112`, with parameters, return value, and exit codes.
- `app.py` untested: fixed. `tests/test_app.py`, 21 tests (classes at lines 68-205). See Tests above.

### Verdict: FAIL
One Warning: `app.py:57-58` calls `reconfigure` without a guard, and the F2.2 Accept says it should be tolerated. The suite passes (136 OK, twice), and no Critical finding was found.

## Cycle 3 — 2026-12-07
Reviewing: Fix Group 3 (F3.1, the Cycle 2 stdio Warning) and re-checks of the Cycle 1 and Cycle 2 fixes. Tests ran in-process with `unittest`, in the foreground. No browser, Node, npm, or other script host was run, and no server was started. No state-changing git command was run.

### Critical
None.

### Warning
None.

### Cycle 2 Warning, verified fixed
- `vsched/server.py:524-537`, `reconfigure_stdio()`: each stream is checked for `None` (`:533-534`). `getattr(stream, "reconfigure", None)` and `callable` (`:535-536`) handle a missing or non-callable `reconfigure`. Real streams get `reconfigure(encoding="utf-8", errors="replace")` (`:537`), so console behaviour is unchanged.
- `vsched/server.py:542`: `run()` calls `reconfigure_stdio()`, so the server path has the same guard.
- `app.py:50-59`: `_reconfigure_stdio` only delegates to `server.reconfigure_stdio()`. It has no separate logic.
- `app.py:114`: `main()` calls `_reconfigure_stdio()`.
- Direct `.reconfigure(` calls: `Select-String` on `app.py` and `vsched\*.py` finds only `app.py:59`, `server.py:535-537`, and the call sites `app.py:114` and `server.py:542`. No leftover direct calls.

### New tests (`tests/test_app.py:227-298`, `ReconfigureStdioTests`)
- The tests call the real `app._reconfigure_stdio` (not patched). The class docstring says so, and the `stdio_patch` used by `MainArgumentTests` is not applied here.
- Stream restore: `_swap_streams` uses `mock.patch.object(sys, name, value)` with `start()` and `addCleanup(patch.stop)` (`:230-240`). The originals come back even when a test fails. The `TextIOWrapper` objects are closed by `addCleanup` (`:236-237`).
- The UTF-8 test (`:260-268`) checks `encoding` and `errors` on real `TextIOWrapper` streams. It does not touch the real console.
- `test_run_with_none_streams_does_not_raise` (`:288-298`) patches `vsched.server.make_server` with a Mock, so no socket is opened and no port is bound. `serve_forever` raises `KeyboardInterrupt`, which `run()` catches (`vsched/server.py:552`). `server_close` runs in `finally` (`:554-555`), and the test asserts it was called. The `webbrowser` path is not reached (`open_browser` defaults to False). No thread is started, so nothing is left running. The patch is stopped by `addCleanup`.
- No test writes to `var/`. `var/` and `.tmp-verify/` are empty.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . -v`: Ran 142 tests, OK. Run twice, both OK. The count is 136 from Cycle 2 plus the 6 `ReconfigureStdioTests`.
- [x] Test coverage adequate for changes. Not re-measured in this cycle. The new stdio code is covered by the 6 new tests; the only branch not explicitly tested is `callable` returning False for a non-callable `reconfigure`.
- [x] No untested critical paths in the changed code.
- [x] Edge cases covered: `None` stdout, `None` stderr, `StringIO` streams, mixed `None` and text stream, and `run()` with `None` streams.

### Cycle 1 and Cycle 2 fixes, re-checked
- Seed slot rule: `vsched/seed.py:47-51` parses each slot and writes an `unparseable_slot` `data_issues` row on failure. Present.
- Roster source labels: `static/app.js:13` maps `web`, `captain`, and `paper` to 線上, 隊長代報, and 紙本匯入. `static/app.js:408` uses `SOURCE_TEXT`. Present. Checked by reading the file, not by the terminal output, which shows the bytes wrongly in this shell.
- Status chips: `static/app.js:317-323` show 已報名/候補 status (`statusChip`, `:170`), the 額滿 chip (`:321`), the 時段衝突不可報 chip (`:322`), and the disabled 報名 button with its reason (`:318-320`). Present.
- `app.py:62-73`: `_reset_database` deletes the file, then prints. This still matches the Cycle 1 Suggestion's current order. The Suggestion is still open.
- Forbidden-pattern search on `static/*.js`, `*.html`, `*.css` for `innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|https?://`: no hits.

### Repo state (`git status --short`, read-only)
- Modified: `.kiro/specs/.../decisions.md`, `.kiro/specs/.../tasks.md`, `static/app.js`, `static/style.css`, `tests/test_reports.py`, `tests/test_seed.py`, `tests/test_signups.py`, `vsched/seed.py`.
- Untracked: `.kiro/specs/.../review.md`, `app.py`, `tests/test_app.py`, `tests/test_http_e2e.py`, `vsched/importer.py`, `vsched/reports.py`, `vsched/rules.py`, `vsched/server.py`, `vsched/signups.py`, and the user's `cortex xdr 警報資訊.txt`.
- All of these belong to the spec, except the user's alert note, which stays out of product commits.
- No stray files under `var/` or `.tmp-verify/`, and no temp files in the repo tree.

### Suggestions carried from Cycles 1-2 (none blocks the verdict)
1. `vsched/server.py:217, :238, :244`: the "may still be in flight" comments are still there. Both modules exist. Remove them. Re-checked: still present.
2. `vsched/server.py:416-424`: OPTIONS still returns 405, and the 405 has no `Allow` header. Not re-checked this cycle. HEAD is now handled (`do_HEAD`, `:377-378`).
3. `vsched/server.py:406-413`: the 413 path still closes without draining the body. Not re-checked.
4. `tests/test_http_e2e.py:333-349`: the first 413 test still passes when `readable` stays `None`. Remove the branch. Not re-checked.
5. `tests/test_http_e2e.py:237`: the per-shift state loop still duplicates `reports._state`. Not re-checked.
6. `vsched/reports.py:234, :247`: the bucket key `minutes` still holds hours. Rename it to `hours`. Re-checked: still present.
7. `vsched/reports.py:13`: `_MONTH_RE` still accepts `2026-13`. Reject months outside 01-12 with BAD_REQUEST. Re-checked: still present.
8. `vsched/seed.py:65-76`: a duplicate attendance record is still dropped without comparing `result`. Not re-checked.
9. `app.py:62-73`: `--reset` still prints after the delete. Swap the order, or amend the spec. Re-checked: still present.
10. `tests/test_signups.py:448`: the "sequential" test does not guard the F1.1 race. Rename it, or make it interleave two connections. Not re-checked.
11. `tests/test_reports.py:166`: the exact key-set assertion is still missing. Optional.
12. `vsched/importer.py:18`: `MAX_DATA_ROWS = 5000` is in neither the spec nor the README. Document it or remove it. Re-checked: still present.
13. `static/app.js:349`: the 名單 button stands in for the spec's row click. Record the change in `decisions.md`, or make the row clickable. Not re-checked.
14. `static/app.js:312-323`: the disabled 報名 button needs `aria-describedby` pointing at the `conflict-note` id. Not re-checked.
15. `static/app.js`: about 698 lines against the spec limit of under 700. Not re-measured. Split the file before the next change to it.
16. `vsched/server.py:340-353`: a 405 `Allow` header is missing (see item 2).

### Verdict: PASS
The Cycle 2 Warning is fixed in `vsched/server.py:524-537` and `app.py:50-59`. The suite passes (142 OK, twice). No Critical or Warning finding remains.

## Fix Group 4 — Review cycle 1 — 2026-12-07
Reviewing: F4.1 (static path allow-list, Host check) and F4.2 (`--reset` backup, bind first, `ResetTests` rewrite). This is a delta review of the changed code, plus the full suite. Only foreground Python ran (unittest, and short `python -c` probes in-process). No server process, browser, script host, network request, or git command was used. Probes that created files used temp directories, which were removed afterwards. This file is the only file changed.

### Critical
None.

### Warning
- [vsched/server.py:557-576, `_check_reset_target`] `--reset` with `--db` pointing at a directory renames that directory. Verified in-process on a temp folder: on this Windows machine the directory reports `st_size` 0, so the check returns without error. `_backup_database` (`:579`) then calls `os.replace` on the folder and moves it to `folder.bak-<stamp>`. On a platform where a directory reports a non-zero size, the call instead raises `IsADirectoryError`. That error is not `ResetRefused`, so the user sees an English `strerror` message from `app.main`. The W3 remedy required refusal of non-SQLite targets. Fix: raise `ResetRefused` when `db_file.is_dir()` before any stat, and check the size only for regular files. Add a `ResetServerTests` case that a directory target is refused, left unchanged, and produces no `.bak-` entry.
- [vsched/server.py:322, `_STATIC_REL_RE`] The regex accepts Windows device names and segments that start with a dot. In-process check: `NUL`, `CON.js`, `COM1`, `LPT9.css`, `.env`, and `...` all fullmatch, so they reach `Path.resolve()` at `_static_response`. The W1 remedy listed `/static/NUL` and required that no `Path` call happens for such input. `StaticPathTests.REJECTED` (`tests/test_http_e2e.py:398`) has no device-name case, so the test passes while the gap remains. I did not call `resolve()` on a device name, so I did not verify whether Windows opens the device. Fix: reject any segment that starts with `.`. Also reject a segment whose part before the first `.` is, case-insensitively, `CON`, `PRN`, `AUX`, `NUL`, `COM0-9`, or `LPT0-9`. Add `/static/NUL`, `/static/con.js`, `/static/COM1`, and `/static/.env` to `REJECTED`.
- [tests/test_app.py:128-160, `ResetTests`] One `ResetTests` case was removed. The class has 2 cases now. The suite count is 155, which equals 142 at Cycle 3, plus 14 new cases (`StaticPathTests` 3, `HostHeaderTests` 5, `ResetServerTests` 6), minus 1. `tests/test_app.py` is untracked, so git cannot show the previous version. The cached bytecode holds only the new names, so the removed case cannot be identified from the repo. The class docstring calls the rewrite intentional, but no `decisions.md` entry names the removed case or the behaviour it covered. Fix: name the removed case and the behaviour it covered in `decisions.md`, or restore it adjusted to the new contract. Then re-run the suite.

### Suggestion
- [vsched/server.py:133, 136, `_host_is_local`] The port suffix is not range-checked. `localhost:99999` and `localhost:0` are accepted (verified). The W2 remedy said the port must equal the server's port. An attacker still needs a name that resolves to the server, so I found no attack. Any IP literal is also accepted (`0.0.0.0`, `203.0.113.7`, verified). W2 named only `127.0.0.1`, `localhost`, and `[::1]`. `[localhost]:8000` and `localhost..` also pass. Tighten to the W2 list, or record the choice in `decisions.md`.
- Host parser tests: add the negative cases the parser already rejects (verified): `::1` without brackets, `[::1` unclosed, `localhost:abc`, `localhost:` (empty port), `a@localhost`, `localhost@evil.example`, `localhost :8000`, and fullwidth `ｌｏｃａｌｈｏｓｔ`. Add a positive case for `[::1]` with no port.
- [vsched/server.py:_process] The 403 BAD_HOST and 413 paths close the connection without reading the body. A client that is still sending may see a connection reset instead of the status. This matches the open general Suggestion on 413. Accept it and state it in the README, or drain a bounded amount.
- [vsched/server.py:688-707, `run`] `print` and `webbrowser.open` run outside the `try/finally`. If either raises, the bound socket stays open until the process exits. Move them inside the `try`.
- [app.py, `main`; vsched/server.py:579 `_backup_database`] User-facing messages include the English `exc.strerror` text. The spec requires Traditional Chinese messages. Put a Chinese prefix in front of the original error, or map common errno values.
- [tests/test_app.py:303] `mock.patch("vsched.server.os.replace")` patches the process-wide `os.replace`, not a name local to the server. The test is safe today because it runs single-threaded. Route the moves through a small helper in `server.py` and patch that helper instead.
- [tests/test_app.py:283-285] The `if wal.exists()` guards skip their assertions when the file is absent. Make both assertions unconditional.
- [vsched/server.py:579, `_backup_database`] A second instance started on another port with `--reset` renames the database the first instance is still using. Later requests from the first instance write to the new file, and the backup keeps the old data. No data is lost, but the two halves diverge. The help text warns about this. Consider a live-server probe, or keep the warning.
- `tests/test_app.py`, `ResetServerTests.test_non_sqlite_file_is_refused_untouched_and_port_is_released` (about lines 244-258) picks a port with `free_port`, which closes the probe socket before the test uses the port. Another process could take the port in between. This is a low flake risk.
- Carried from earlier cycles, not re-checked this cycle: the "in flight" comments (`vsched/server.py:254`, `:275`, `:281`) are still present, although both modules exist.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 6`: Ran 155 tests, OK. The second run also gave Ran 155 tests, OK.
- [x] No leftover files. `var/` and `.tmp-verify/` are empty. No `*.bak-*` file exists in the repo tree.
- [ ] Test coverage adequate for changes. Not re-measured. The directory-target and device-name branches are not tested (Warnings above).
- [x] Stale wording. The only "delete" hits are the intended "nothing is deleted" and "未刪除" text (`vsched/server.py:584`, `:626`, `app.py:7`, `:50`, `tests/test_app.py:129-136`). No text says the reset deletes the database. `docs/` has no hit. `README.md` does not exist yet.
- [x] No code path deletes a file. The only file moves in product code are `os.replace` in `_backup_database` and its rollback. The only removals are `shutil.rmtree` calls on the tests' own temp dirs (`tests/helpers.py:23`).
- [x] Test quality. `StaticPathTests` checks a 404 and that `resolve` is never called, and it includes a positive control that proves the patch works. `HostHeaderTests` sends real HTTP and checks that `db.connect` is not called on a bad Host. `ResetServerTests` runs the real `make_server` on temp files and compares backup bytes with the originals. Sockets and temp dirs are released through cleanups. No `sleep` is used.
- [x] Static path cases that already hold (checked by reading and in-process): `..`, `%2e%2e`, `%252e%252e`, `%00`, a leading slash, an empty segment, a trailing slash, a 201-character name, a drive letter, an alternate data stream, and a UNC-shaped path (`//host/share`). Query strings and fragments are split off by `urlsplit` before routing. `%3F` decodes to `?`, which the regex rejects. The assets that the frontend needs (`app.js`, `style.css`, `index.html`) and the references in `index.html` and `app.js` all pass the regex.
- [x] Host forms that hold (verified): `localhost`, `LOCALHOST`, `localhost.`, `127.0.0.1`, `[::1]:port`, and a port suffix that is not numeric are handled. An unbracketed `::1`, `a@localhost`, `localhost@evil.example`, `localhost.evil.example`, and a fullwidth `localhost` are rejected. A missing or duplicate Host gets 403 before auth and before the DB opens. `HEAD` and `OPTIONS` order: Host check, then body read, then 405.
- [x] `make_server` ordering: bind (the constructor closes its own socket on failure), then the reset checks and backup, then init and seed. Any failure after bind calls `server_close()` and re-raises. The rollback of moved files is covered by a test. Backup names get a counter suffix on collision. `reset=False` changes only the bind-first order.
- [x] Docstrings: `make_server`, `run`, `reconfigure_stdio`, `ResetRefused`, `VSchedServer`, `main`, and `_host_is_local` have them. Exit codes are documented in `main` (0, 1, 2).

### Dependencies & Skills
- [x] Stdlib only. `vsched/server.py` imports `ipaddress`, `re`, `os`, `datetime`, `sqlite3`, and `http.server`. `app.py` imports `argparse`, `errno`, `os`, `sqlite3`, and `pathlib`. The new tests import `unittest`, `socket`, `io`, and `mock`.
- [x] No deprecated APIs. `Path.is_relative_to` needs Python 3.9 or later, and the spec targets 3.11+.

### Verdict: FAIL
Three Warnings: `--reset` renames a folder when `--db` points at one, the static regex lets Windows device names and leading-dot names reach `Path.resolve()`, and one `ResetTests` case was dropped without a `decisions.md` entry. The suite passes (155 OK, twice). No Critical finding.

## Fix Group 4 — Review cycle 2 — 2026-12-07
Reviewing: F5.1 (fixes for the three Cycle 1 Warnings) and the full suite. Delta review of the changed code. Foreground Python only: `unittest` runs and short in-process `python -c` probes. The allow-list probe passed plain strings and made no filesystem call. No device name touched the filesystem. The sibling-directory probe ran in a temp directory that the context manager removed. No server was started, no background process, no network, no script host. Only `review.md` was edited, and only by appending. No state-changing git command was run.

### Critical
None.

### Warning
None.

### Cycle 1 Warnings, verified
1. Directory target. Fixed. `vsched/server.py:587-592` (`_check_reset_target`) calls `exists()`, then `is_file()`, and raises `ResetRefused` before the size check (`:594`) and before `_backup_database` runs. `make_server` (`:655`) runs the check before the rename, so a refused target is never renamed. A directory and a device both fail `is_file()`. Tests: `tests/test_app.py:313-329` (`test_directory_target_is_refused_untouched_and_port_is_released`) checks that the directory and `keep.txt` are unchanged, that no `.bak-` entry exists, and that the port can be bound afterwards. `tests/test_app.py:331-346` (`test_two_resets_in_the_same_second_get_dash_1_suffix`) checks the `-1` suffix.
2. Static allow-list. Fixed. Regex at `vsched/server.py:327`, reserved-name set at `:329-332`, check function at `:336-343`. `_static_response` (`:346`) calls the check before any `Path` call. `tests/test_http_e2e.py:418-431` adds `NUL`, `nul.js`, `CON.css`, `COM1`, `com0`, `LPT9.css`, `aux.txt`, `dir/NUL`, `a/PRN.b.c`, `.env`, `...`, and `.hidden.js` to `StaticPathTests.REJECTED` (`:398`). The test at `:433` asserts 404 and that `Path.resolve` is never reached.
3. Dropped `ResetTests` case. Resolved. The `decisions.md` entry "ResetTests rewritten (intentional), reviewer warning 3" is accurate against `tests/test_app.py`. It names the three old cases and what each covered. The current coverage of each behaviour:
   - Delete with files present: `ResetTests.test_reset_flag_is_passed_to_run_and_app_deletes_nothing` (`test_app.py:137`) and `ResetServerTests.test_wal_and_shm_are_moved_with_the_same_backup_suffix` (`:270`).
   - Notice without a DB: `test_reset_without_existing_db_creates_one_and_backs_up_nothing` (`:260`) asserts the "找不到既有資料庫" output.
   - Failed delete gives exit 1: `ResetTests.test_refused_reset_returns_1_and_prints_the_message` (`:150`), plus the non-SQLite and busy-port server tests (`:228`, `:245`), which check the port is released.
   - Coverage is larger, not smaller. The old three cases mocked the delete. The reset behaviour now runs against the real `make_server` in 8 tests (`ResetServerTests`, `:171-347`).
   - Limits of this check: `tests/test_app.py` is untracked, so I could not read the old text. I checked the decision against the current tests only. Case (c) said the server "does not run", but `ResetTests:150` asserts `run` was called, because `run` is patched and raises. The port-release tests cover the "no server serving" part.

### Allow-list probe (`vsched.server._static_rel_is_allowed`, plain strings, no filesystem call)
Every result matches the expected answer. No wrong accept or reject.
- Rejected, as intended: `NUL`, `nul.js`, `CON.css`, `COM1`, `COM0`, `LPT9.css`, `.env`, `...`, `a/PRN.b.c`, `NUL.tar.gz`.
- Accepted, as intended: `app.js`, `style.css`, `index.html`, `a/b-c_d.e`, `COMX`, `CONSOLE.js`, `AUXILIARY`.
- Trailing-dot and double-dot names are accepted: `app.js.`, `index.html.`, `a..b`, `x.html..`. Windows drops a trailing dot, so `app.js.` can resolve to `app.js` inside the static root. This is a Suggestion below.

### Checks for new Critical or Warning from F5.1
- No legitimate asset is blocked. Only `index.html`, `app.js`, and `style.css` are served, and all three pass.
- The reset path cannot rename or delete the `--db` target when it is not a regular file. The one remaining rename gap is a sibling (see Suggestions).
- Sockets: every refusal path in `make_server` calls `server_close()` before re-raising (`:668-672`). The port tests confirm the release.
- Stale comments: the new comments at `vsched/server.py:319-326` and `:336-343` match the code. The docstrings at `app.py` (`main`) and `make_server` still say "not SQLite" only, which is a Suggestion.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t .`: Ran 157 tests, OK. Run twice (16.9 s and 17.4 s).
- [x] No leftovers. `var/` and `.tmp-verify/` are empty. No `*.bak-*` file exists in the repo tree.
- [x] Test coverage for the three fixes: the directory refusal, the `-1` suffix, and every reserved-name and dot-name case in `REJECTED` have tests. The percentage was not measured this cycle.
- [ ] Positive controls for near-miss names. `CONSOLE.js`, `COMX`, and `AUXILIARY` are accepted by the function but no test asserts it. Suggestion below.

### Dependencies & Skills
- [x] Stdlib only. No dependency was added.
- [x] No deprecated API in the changed code.

### Suggestions (none blocks the verdict)
New this cycle:
- [vsched/server.py:319-326, :336-343] Trailing-dot segments pass (`app.js.`, `x.html..`). Reject a segment that ends with `.` to match the Windows naming rules. Not tested on disk.
- [app.py, `main` docstring; vsched/server.py, `make_server` docstring] Both say a non-SQLite file is refused. The check now also refuses directories and other non-regular files. Update the wording.
- [decisions.md, "ResetTests rewritten"] The entry says "six ResetServerTests". There are eight now (`:313` and `:331` were added in F5.1). Update the count.
- [tests/test_http_e2e.py, `StaticPathTests`] Add a positive case for `CONSOLE.js`, `COMX`, and `AUXILIARY` so a future regex change cannot reject them silently.

Carried from earlier cycles. The F5.1 coder's notes are included:
- [vsched/server.py `_backup_database`] A sibling directory is renamed. Probe: a directory named `x.db-wal` was renamed to `x.db.bak-<stamp>-wal`, with its contents, and no error was raised. This is a rename, not a delete. The Warning 1 fix covers only the `--db` target. Raise to Warning if the architect wants sibling targets refused too.
- [vsched/server.py `_check_reset_target`, `:587`] `exists()` runs on the user-supplied `--db` before the regular-file check. A device name reaches the stat call. I did not probe this, per the security rule.
- [vsched/server.py `run`, `:730-733`] `print` and `webbrowser.open` run before the `try` at about `:734`. If either raises, the bound socket stays open until exit.
- [vsched/server.py `_host_is_local`] Port is not range-checked. Negative host-parser cases are not added. Not re-checked this cycle.
- [vsched/server.py `_process`] 403 and 413 close without draining the body. Not re-checked this cycle.
- [app.py `main`, `_backup_database`] Messages print the English `strerror` text.
- [tests/test_app.py:284, :286] `if wal.exists()` and `if shm.exists()` skip their assertions when a file is missing.
- [tests/test_app.py:304] `mock.patch("vsched.server.os.replace")` patches the process-wide function.
- [tests/test_app.py, `ResetServerTests.test_non_sqlite_file_...`, `free_port`] The probe port is released before the test uses it. Low flake risk.
- [vsched/server.py `_backup_database`] A second instance started with `--reset` renames a database that the first instance still uses. The help text warns about this.
- Cycle 3 Suggestions 1-16 (for example the "in flight" comments, the 405 `Allow` header, `reports.py` `minutes` key, `_MONTH_RE`, and `MAX_DATA_ROWS`) were not re-checked this cycle. None touches the F5.1 code.

### Verdict: PASS
The three Cycle 1 Warnings are fixed or resolved. The suite passes (157 OK, twice). No Critical or Warning finding remains. Suggestions do not block.

## Task 4.2 and F6.1 — Review cycle 1 — 2026-12-08
Reviewing: task 4.2 (`tests/ui_smoke/run_ui_smoke.py`, `tests/ui_smoke/run.mjs`), F6.1 (`static/style.css` table rules, `static/app.js` line 396 region label), and the full suite. Delta review by reading code and `Select-String`. I read the screenshots `captain-1024.png`, `volunteer-1024.png`, `captain-375.png`, and `volunteer-375.png`. No `node`, `npm`, `npx`, Playwright, browser, or smoke run was started. Foreground `python -X utf8 -m unittest` and `py_compile` only. No state-changing git command. This section is the only edit to `review.md`.

### Critical
None.

### Warning
- [tests/ui_smoke/run.mjs, check 4, `observed.statusLogs > observed.httpErrors`] The check tolerates any console line that matches `Failed to load resource: the server responded with a status of NNN`. Those lines are excluded from `consoleErrors`, and the only test is that their count does not exceed the count of local HTTP responses with status 400 or more. An unexpected 500 or 404 from the app, which the UI then shows as an alert, passes check 4. The run reports "0 console errors" only because of this exclusion. The report's "(from the deliberate 403 in check 2)" is an assumption, not an assertion. Fix: record each local response with status 400 or more as method, path, and status. Require exactly the expected set, one `403` on `POST /api/signups` for V011 in check 2, and fail on anything else.
- [tests/ui_smoke/run.mjs, check 2, `filter({ hasText: '2026-11-' })`; check 3, `shortCount`; `captureView`, `closest('.table-wrap')`] Three assertions are weaker than their titles and the report. (a) Check 2 asserts only the prefix `2026-11-`. The spec requires the message to contain both absence dates, `2026-11-04` and `2026-11-06`. (b) Check 3 counts the `缺 N 人` rows and returns the number, but never compares it to the expected 26 shortage rows that the report states. The `row-short` highlight is not checked either. (c) The overflow measure in `captureView` skips every element for which `closest('.table-wrap')` is true. That includes the `.table-wrap` element itself, so a wrapper wider than the viewport goes unmeasured. Fix: assert the exact expected dates, the exact shortage count from the seed data, and measure each `.table-wrap` element's own `getBoundingClientRect().right` separately.
- [.kiro/specs/2026-12-07-volunteer-scheduling/tasks.md 4.2 and F6.1; README.md:296-297, 301-313] The docs group must fix these, because they are stale or wrong against the shipped UI and the passed run.
  - README.md:296 says "任務 4.2 尚未交付" and that the browser test is on hold. Task 4.2 is `[x]`, and the report at `.tmp-verify/ui-smoke/report.txt` shows a passing run.
  - README.md:297 says the frontend JavaScript has not been checked in a browser and has no `node --check`. The decisions entry of 2026-12-08 records that `node --check static/app.js` exited 0, and the smoke run ran the page in Chromium.
  - README.md:306 tells the user that a 已報名 button returns to "可報名". No such chip exists. The card shows the 報名 button again. Check 1 in `run.mjs` also has a title saying "恢復為可報名狀態" that its code does not assert. Use the real wording in both places.
  - `tasks.md` 4.2 Verify says `node tests/ui_smoke/run.mjs` exits 0. The entry point is `python -X utf8 tests/ui_smoke/run_ui_smoke.py`, which runs `run.mjs` as a child. Correct the command.
  - `run.mjs` loads Playwright from `.tmp-verify/node_modules`, which was deleted at the end of 4.2. The launcher cannot run until the install step is repeated. Document the install command, or state that the smoke test is verification-only and needs a reinstall before it runs.
  - The manual checklist at README.md:301-313 is the one to keep. Once the wording above is fixed, it is consistent with the screenshots. Item 9 (375 px, no horizontal scrollbar) matches check 4.

### Suggestion
- [static/style.css, `.table-wrap td:nth-child(-n+2) { white-space: nowrap }`] The rule applies to the first two columns of every table, including name columns such as 姓名 in 已確認名單, 候補名單, and 志工名單. A long name does not wrap, so its column widens and scrolls inside `.table-wrap`. The page does not overflow, so this is a readability cost, not a break. Consider nowrap only on the date and time columns.
- [static/style.css] There is no `@media print` rule, so no print layout exists to break. The hours, roster, import rejected, and volunteers tables share the `table()` wrapper and the 42 rem `min-width`. At 1024 px they fit inside `.container`. The 1024 px screenshots show no regression.
- [tests/ui_smoke/run.mjs, check 1 title] The title promises a return to 可報名 status. Rename it with the README fix above.
- [tests/ui_smoke/run_ui_smoke.py, `subprocess.run` timeout] On timeout, `subprocess.run` kills the `node` child, but a Chromium process may outlive it. Add a note in the README, or kill the browser by the PID the script recorded.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . -v` ran twice in the foreground: "Ran 157 tests, OK" each time (17.5 s). This matches the expected 157.
- [x] `tests/ui_smoke/` is not discovered. A loader check lists no module from that folder. The launcher is not named `test*.py`, and the folder has no `__init__.py`.
- [x] `py_compile` of `tests/ui_smoke/run_ui_smoke.py` exits 0.
- [ ] Smoke results are not re-verified this cycle, because running Node is forbidden here. The pass results rest on `.tmp-verify/ui-smoke/report.txt`. The Warnings above say the checks in that report are weaker than the report claims.
- [x] Launcher review by reading. `subprocess.run` gets a list with no `shell=True`, no `Popen`, a 240 s timeout, and no `PLAYWRIGHT_BROWSERS_PATH` override. The server is `make_server("127.0.0.1", 0, <temp db>)`, served from a daemon thread. `shutdown()` and `server_close()` run in `finally`, the temp folder is removed after that, and `main()` returns the child exit code. The DB is in a temp folder, not `var/`.
- [x] `run.mjs` launch. Only `chromium.launch({ headless: true })`. No `channel`, no `executablePath`, and one browser. `browser.close()` runs in `finally`. The only host accepted is `127.0.0.1`. The only URLs in the file are the base URL and the `data:` and `blob:` prefixes. No secrets.
- [x] Selectors match the rendered text. I checked `article`, `拒絕的列`, `解除停權`, `確認解除`, `解除原因（必填）`, `志工與停權`, `紙本匯入`, `匯入示範資料`, `請填寫解除原因`, `已取消報名`, `⚠ 停權中`, `✖ 時段衝突不可報`, `● 額滿`, `排候補`, `目前身分`, `h4` card titles with U+3000, and the `role="status"` and `role="alert"` regions in `index.html`. Each one exists in `static/app.js` or `static/index.html`.
- [x] Forbidden-pattern search over `static/`: `innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|https?://` returns no hits.
- [x] Old label. The table region is now 班別明細 (`static/app.js:396`). 班別總覽 remains on the section heading `h-overview` (`static/app.js:390`) and is the section's accessible name. The duplicate landmark is gone. `run.mjs` checks 3 and 5 look up the section by 班別總覽, which is correct, and check 4 looks up the table by 班別明細, which is correct. README.md:226 uses 班別總覽 as a plain description, which is fine.
- [x] CSS at 1024 px (screenshots). The overview table fits with no scroll, and the rows, the 缺 N 人 state text, and the 操作 column are all visible. The captain and volunteer layouts match the earlier cycles.
- [x] CSS at 375 px (screenshots). The date cell stays on one line. The table scrolls inside its region, and the 班別 and 崗位 columns are reachable by scrolling. The volunteer cards stack in one column. Neither view overflows the page.
- [x] Keyboard focus. The `.table-wrap` div has `tabindex="0"`, `role="region"`, and an accessible name. The global `:focus-visible { outline: 3px solid var(--focus) }` applies to it, and the outline is outside the element, so the `overflow-x: auto` clipping does not hide it.
- [x] Contrast. `--muted #4b5563` on `--bg #f4f6f8` is about 6.9:1. `--primary #1d4f91` and `--danger #9b1c1c` on white are above 4.5:1. The chip pairs are dark text on light backgrounds. Disabled buttons use `opacity 0.6`, which WCAG exempts.
- [x] Leftovers. `var/` is empty. `.tmp-verify/` holds `package.json`, `package-lock.json`, and `ui-smoke/` with four PNG files and `report.txt`. `node_modules` is absent. `.gitignore` covers `.tmp-verify/`, `var/`, and `__pycache__/`. This cycle's `py_compile` left `tests/ui_smoke/__pycache__/`, which is git-ignored. It is harmless and needs no action.

### Dependencies & Skills
- [x] No product dependency added. Playwright 1.64.1 is verification-only in `.tmp-verify/`, as the spec requires.
- [x] Playwright 1.64.1 and Chromium revision 1248 match the spec's pin. This cycle did not check the version against `browsers.json`, because the package is no longer installed.
- [x] No deprecated API in the new Python launcher (`subprocess.run`, `tempfile.TemporaryDirectory(ignore_cleanup_errors=True)`, `threading`).

### Verdict: FAIL
Three Warnings: the console-error tolerance in check 4, the weak assertions in checks 2, 3, and the overflow measure, and the stale docs in README and tasks.md. The suite passes (157 OK, twice), and no Critical finding was found. The F6.1 CSS and label changes are correct at 1024 px and 375 px.

## Task 4.2 and F6.1 — Review cycle 2 — 2026-12-08
Reviewing: F7.1 (`tests/ui_smoke/run.mjs` checks 2 to 4 and the `captureView` overflow measure), the 4.2 launcher `tests/ui_smoke/run_ui_smoke.py`, `tasks.md` 4.2 Verify, README sections 1, 9, 10, 11 and the manual checklist, and the full suite. Read-only delta review: no `node`, `npm`, `npx`, Playwright, browser, or smoke run was started. Only foreground `python -X utf8 -m unittest` runs, file reads, and `Select-String` were used. No git command was run. This section is the only edit to `review.md`.

### Critical
None.

### Warning
- [`.tmp-verify/ui-smoke/report.txt`, `tests/ui_smoke/run.mjs:194`] `report.txt` (written 08:25:39) is older than the current `run.mjs` (08:26:14). Its check 1 line still shows the old title "取消後恢復為可報名狀態", which the script no longer prints. Its last two lines ("Tightened: ...") are not script output. The PASS lines therefore describe an earlier version of `run.mjs`. The check 1 detail text matches the current code, so the visible change appears to be the title only. F7.1 still requires the report to come from the final run, so the verdict rests on a run of a different file. Fix: run the launcher once more in the foreground and save its stdout as the report, with no added lines.
- [`.kiro/specs/2026-12-07-volunteer-scheduling/decisions.md`, end of file] No entry records the F6.1 frontend fix. `tasks.md` 4.2 Constraints (line 124) require a note in `decisions.md` for each fix in `static/`. `static/style.css` (`.table-wrap` scrolling and the nowrap rule) and `static/app.js:396` (table label 班別明細) changed, but `decisions.md` (62 lines, last written 08:02:45) has only the 2026-12-08 approval entry. Fix: add a dated entry for F6.1 with its reason (the 375 px overview in `captain-375.png`).
- [`.kiro/specs/2026-12-07-volunteer-scheduling/tasks.md:118-119`] The 4.2 Accept criteria no longer match the UI or check 2. Item 1 says the chip "returns to 可報名", but no such chip exists (README section 1, line 11). Item 2 asks only for `2026-11-`, while check 2 now requires both 2026-11-04 and 2026-11-06. Fix: update the Accept wording to the checked behavior, or record the change in `decisions.md`.

### Suggestion
- [`tests/ui_smoke/run.mjs:194`] The check 1 PASS detail prints "no 可報名 chip exists in app.js", a source-code claim that the run never tests. Return only what the run observed.
- [`tests/ui_smoke/run.mjs:344`] Check 4 requires the overview table to overflow its `.table-wrap` at 375 px. A layout that fits without scrolling would fail check 4 even though the F6.1 defect is gone. Keep the non-wrap assertion and the focusable, named region. Drop the overflow requirement, or document it as the intended design.
- [`tests/ui_smoke/run.mjs:118`] Console status lines are not tied to a URL. Pair each 403 with its request using `msg.location().url`. The exact HTTP-response list already blocks most false passes, so this is hardening only.
- [`tests/ui_smoke/run_ui_smoke.py:30`; `tasks.md:115`] The launcher timeout is 240 s, but the `tasks.md` design text says 180 s. Align them. On timeout, `subprocess.run` kills `node`, but a Chromium child may survive. This was carried over from cycle 1.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest discover -s tests -t . -v` ran twice in the foreground. Both runs print "Ran 157 tests" and "OK", with exit code 0.
- [x] `tests/ui_smoke/` is not discovered. The verbose output mentions no ui_smoke module.
- [x] `var/` is empty after both runs. `.tmp-verify/node_modules` is absent.
- [ ] The smoke run was not repeated this cycle because Node is forbidden here. The pass results rest on `report.txt`; see Warning 1.
- [x] Check 2 is precise. It requires both 2026-11-04 and 2026-11-06 in the alert text, and a missing date throws.
- [x] Check 3 counts are deterministic from `data/`. Before import: 26 rows, 26 with 缺 N 人, 26 `row-short`. After import: chips 19/5/2 and 19 shortage rows. Import: 28 accepted, 4 rejected. The seed has 26 shifts.
- [x] No flakiness trap found in check 3. The chip reads follow a `waitFor` on the import notice. `paint()` replaces the overview panel with a loading node on tab click, so the chip reads see the post-import render. The other reads wait on rendered elements, not on timers.
- [x] Recording starts before the first navigation. `observe(page)` runs in `openAs` before `page.goto` (lines 130-131), so responses, console errors, and page errors from the first load are recorded.
- [x] Overflow measure. Each `.table-wrap` is measured by its own right edge (line 159 skips only children of a wrapper). The failure condition is a strict `>` against `innerWidth`.
- [x] 403 matching. A false pass would need an extra 403 console line. Any extra 403 response also fails the HTTP-list check, so the risk is low.
- [x] Launcher. Binds `127.0.0.1` (`make_server("127.0.0.1", 0, …)`), uses list arguments with no shell, has a 240 s timeout, uses a temp DB, and runs `shutdown()` and `server_close()` in `finally`.
- [x] Forbidden patterns (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`) over `static/` and `tests/ui_smoke/`: no hits. The only `https?://` match is the launcher's local base URL.

### Documentation
- [x] README section 9 per-file counts (21, 15, 28, 19, 14, 34, 26) sum to 157 and match the `def test_` counts in each file.
- [x] The README install line and launcher command match `tasks.md` 4.2 (`npm install --prefix .tmp-verify … playwright@1.64.1` and `python -X utf8 tests/ui_smoke/run_ui_smoke.py`).
- [x] No claim that 4.2 is undelivered, and none that JS never ran. README line 322 cites `node --check` and the Chromium run.
- [x] 可報名 appears in README only at line 11, as explanatory text.
- [x] The reset and backup text (README section 3) matches the `decisions.md` 2026-12-07 entry: rename to `.bak-<timestamp>`, never delete. The raw-counting procedure (README lines 112-122) and its hours effect (line 127) match the correction entry.
- [x] The manual checklist (README lines 351-363) is consistent with the 6b SKIP.

### Dependencies & Skills
- [x] Playwright 1.64.1 is pinned exactly in `.tmp-verify/package.json`, with a lock file present. It is verification-only, and `.gitignore` covers `.tmp-verify/`.
- [x] No product dependency was added. The release date of 1.64.1 was not re-checked this cycle.

### Verdict: FAIL
Three Warnings: `report.txt` predates the current `run.mjs`, `decisions.md` has no entry for the F6.1 `static/` change, and the 4.2 Accept text still describes a 可報名 chip. The suite passes (157 OK, twice), and no Critical finding was found. Suggestions do not block.

## Task 4.2 and F6.1 — Review cycle 3 — 2026-12-08
Reviewing: the cycle 2 Warning fixes (`.tmp-verify/ui-smoke/report.txt`, the `decisions.md` entry "2026-12-08 — Smoke test results and the static/ changes it caused", and `tasks.md` 4.2 Accept items 1 and 2), plus the full suite and artifact state. Read-only delta review: no `node`, `npm`, `npx`, Playwright, browser, or smoke run was started. Only foreground `python -X utf8 -m unittest` runs, file reads, and `Select-String` were used. No git command was run. This section is the only edit to `review.md`.

### Critical
None.

### Warning
None.

### Suggestion
- [`tests/ui_smoke/run.mjs:194`] The check 1 PASS detail still prints "no 可報名 chip exists in app.js", a source-code claim that the run does not test. This is cycle 2 Suggestion 1, still open. Return only what the run observed, or keep it as documented wording. Does not block.

### Tests
- [x] All tests passing. `python -X utf8 -m unittest` ran twice in the foreground. Both runs print "Ran 157 tests" and "OK", exit code 0.
- [x] Report comes from the final run. `.tmp-verify/ui-smoke/report.txt` is written 2026-12-08 08:35:41, later than `tests/ui_smoke/run.mjs` (08:26:14). Its PASS and SKIP titles match the script: check 1 at `run.mjs:184` (new wording), check 2 at `:201` (both dates), checks 3, 4, 5, 6a at `:222`, `:321`, `:307`, `:282`, and the 6b SKIP text at `:290`. The "Tightened:" lines are gone.
- [x] Report lines are output, not hand-added text. `UI smoke server on …` is `tests/ui_smoke/run_ui_smoke.py:86`. The PASS, SKIP, and RESULT lines come from `run.mjs:85` and `:383`. The `METHOD path status` lines are written by `vsched/server.py:459` to stderr in the same process during the run. The file alone does not show how the report was saved; that step rests on the architect's statement.
- [x] Screenshots come from the same run. The four PNGs in `.tmp-verify/ui-smoke/` (`captain-1024`, `captain-375`, `volunteer-1024`, `volunteer-375`) are all written 08:35:41.
- [x] `var/` is empty. `.tmp-verify/node_modules` is absent.
- [x] Warning 2 fixed. `decisions.md` records `static/app.js:396` (table label 班別明細, confirmed) and `static/style.css` lines 189-194 (`.table-wrap table { min-width: 42rem }`, `break-word`, and the nowrap rules, confirmed).
- [x] Warning 3 fixed. `tasks.md` 4.2 Accept item 1 says cancel removes the status chip and the 報名 button returns. Item 2 lists both `2026-11-04` and `2026-11-06`. Both match checks 1 and 2 in `run.mjs`.
- [ ] README unchanged since cycle 2. Not verifiable from the workspace. No snapshot or cycle 2 timestamp exists, and git reports README as untracked. Its LastWriteTime is 2026-12-08 08:29:44, which is later than `run.mjs`. The architect should confirm this.

### Verdict: PASS
Zero Critical and zero Warning. Cycle 2 Warnings 1 to 3 are closed. This is cycle 3, the last allowed cycle. The README item above is an open confirmation, not a finding.