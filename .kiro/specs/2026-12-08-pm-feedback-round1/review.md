# Review: PM 回覆第一輪規則調整

## Cycle 1 — 2026-12-08
Reviewing: Groups 1-3 (tasks 1.1, 2.1, 3.1). Spec D1-D4 and assumptions A1-A5 checked. PM-F1 is not implemented and is not flagged.

Status: the review stopped early. A PreToolUse hook blocked a Python check script (its text contained a `DROP TABLE` statement against a temporary database). The review rules say to stop and report when a command is blocked, so no further commands ran. Line numbers below are given by function name because the files were read, not line-indexed.

### Critical
None found.

### Warning
- [verification gap, not a code defect] Four checks were not run, so this group cannot be signed off yet:
  1. Existing-database upgrade on a temporary copy. Seed a database, drop `attendance_unknown`, then run `db.init_schema` and `seed.seed_if_empty` as `make_server` does. Expected: one `attendance_unknown` row (A108 / V031), `data_issues` = 4, `attendance` = 104, and no growth on a second run. Reading `seed_if_empty` → `ensure_unknown_attendance` (`INSERT OR IGNORE`, no `data_issues` writes) suggests this works, but it is not executed.
  2. Sample import on a temporary database, to confirm 28/24/4/4 and the smoke assumptions: V001 is confirmed on S001, and S003 ends with 4 confirmed and no waitlist. The paper CSV fits (V011 is suspended, so its S003 row is rejected), but the capacity of S003 in `data/shifts.json` was not read.
  3. Executed boundary spot check of `signups._is_ended` (`08:29:59` open, `08:30:00` ended, en dash and ASCII hyphen, `全天` not ended). The unit tests cover the same cases, so this is a second check.
  4. Smoke test `tests/ui_smoke/run.mjs` check 6b. `samePair` is taken from the data. Confirm its date is not 2026-12-14 上午. If it is, the shift is ended at the smoke clock and 6b cannot pass.

  Clearing this item needs those four checks run in a later cycle. The code findings below do not require a change.

### Suggestion
1. `static/ui.js` `table()` and `static/app.js` `buildHours`: the unknown rows go into a `tbody` that is appended after the `tfoot`. The HTML content model requires `tfoot` last, so the markup is out of spec. Chromium renders DOM-built tables correctly, so this is a markup issue only. A separate small table with its own heading would keep the totals row last.
2. `static/style.css`: the rule `.row-short td:first-child` now appears twice. The second copy was added in this change. Delete it.
3. `vsched/seed.py` `seed_if_empty`: every start now reads `volunteers.json` and `attendance_nov.json`. Before, an already-seeded database started without reading `data/`. A missing or malformed file now stops startup. This follows the spec's design (D3), but the spec does not mention it. Document it in the 6.1 README update, or log a warning instead of failing.
4. `.kiro/specs/2026-12-08-pm-feedback-round1/tasks.md` task 3.1 and `spec.md` D1: "In 「我的報名」 an ended signup shows no 取消 button" is vacuous. The 我的報名 list has never had a 取消 button; the HEAD `static/app.js` shows 取消 only on shift cards and roster rows. The intent is met: an ended shift has no action in the UI, and the server refuses it with `SHIFT_STARTED`. No code change. Reword the criterion in the 6.1 docs update.
5. `tests/test_app.py` `ResetServerTests.make` calls `make_server` without `clock=`. Those tests only seed and use captain actions, so no wall-clock dependency exists. The D2 wording ("every e2e server passes clock=") is about `tests/test_http_e2e.py`, and every call there passes `clock=`. No change needed.
6. Repository root: `signups.csv` is untracked, and `需求文檔.txt` is deleted in the working tree. Both are outside this spec. Confirm they are intended before the security review.

### Checked, no finding
- Full suite: 200 tests OK in two foreground runs (24.7 s and 25.0 s). The suite also passes with `vsched.db.now_str` patched to `2027-01-01 10:00:00` (200 OK), so no test depends on the wall clock.
- `var/`: `volunteer.db` size and timestamp unchanged across both runs. The file was not opened.
- D1 (`vsched/signups.py`): `_is_ended` builds `date HH:MM:00` from the slot, compares `now >= start` as fixed-width strings, and returns False for an unparseable slot (fail-open, as specified). `sign_up` and `cancel` read the clock once inside `db.tx`. The tests assert `in_transaction` is True. A supplied `created_at` is stored unchanged.
- Validation order in `sign_up`: UNKNOWN_VOLUNTEER, UNKNOWN_SHIFT, SHIFT_STARTED, SUSPENDED, DUPLICATE_SIGNUP, SLOT_CONFLICT, capacity. In `cancel`: NOT_FOUND, ALREADY_CANCELLED, FORBIDDEN, SHIFT_STARTED. `fill_open_seats*` is unchanged, and `cancel` passes the same timestamp to it.
- `vsched/server.py` `_create_signup` and `_cancel_signup`: `enforce_start` is `req.role == "volunteer"`. The clock comes from the server object set in `make_server`, never from the request. Captain and the paper import pass no `enforce_start`.
- `ended` is present in `/api/shifts` (all roles) and `/api/my/signups` (volunteer).
- D2: `make_server` defaults to `db.now_str`. `run()` passes no clock. No route can set the clock.
- D3/D4 (`db.py`, `seed.py`, `reports.py`): table definition matches the spec. Duplicate unknown records are de-duplicated and logged as `duplicate_attendance`. `hours_report` returns `unknown` with the month filter, and `totals` covers the roster only. The CSV header is exactly `編號, 姓名, 隊伍, 出席次數, 缺席次數, 服務時數`. Row order is roster, 合計, unknown. The name is `未知志工（不在名冊）`. `_cell` neutralisation is unchanged.
- Frontend: the forbidden-pattern scan (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `https?://`, inline `style=`, inline script, `javascript:`) matched nothing. Line counts: `app.js` 651, `ui.js` 72, `style.css` 241, `index.html` 28. Script order is `ui.js` (defer) then `app.js` (defer), both with `/static/` relative paths. The ended chip is `■ 已結束`, which is text, not colour alone. Ended shift cards carry no action button, and the own status chip stays. A `SHIFT_STARTED` error goes to `#alert` (`role="alert"`) and then refreshes the view. Unknown rows are built with text nodes. The note row appears only when `unknown` is non-empty.
- Global names across the two classic scripts do not collide (`$`, `h`, `tr`, `table`, `weekday`, `shiftLabel`, `statusChip`, `endedChip`, `readText` exist only in `ui.js`).
- Tests: the only changed existing assertion is `test_hours_csv_has_thirty_rows_totals_and_v006_hours`. Its header is renamed, the row count goes from 31 to 32, and a roster-order assertion is added. The other test changes are additions. No test was weakened. Every `make_server` call in `test_http_e2e.py` passes `clock=`. Grep found no `date.today`, `datetime.now` or `time.time` in `tests/`; the only `now_str` references are `mock.patch.object` in `test_signups.py`.
- Smoke test (read only): check 4 compares exact arrays with `sameList`. The expected list `['POST /api/signups 403', 'POST /api/signups 409']` matches the execution order (check 2 runs before check 7). The launcher passes one constant clock to `make_server` and to node, and `run.mjs` validates the `now` argument.
- Not run: coverage tool, linter (`npm`), smoke test, and the four items in the Warning above.

### Tests
- [x] All tests passing: 200 OK in two runs, and 200 OK with the clock patched to 2027-01-01.
- [ ] Test coverage adequate: not measured. No coverage tool is in the allowed command list.
- [x] No untested critical paths: D1 boundaries, validation order, HTTP enforcement and unknown attendance have tests.
- [x] Edge cases covered: unparseable slot, duplicate unknown record, month filter, roster-only totals.

### Dependencies & Skills
- N/A: this group adds no dependency.

### Verdict: FAIL
No Critical finding. The FAIL comes only from the Warning above: four checks were not run after a blocked command. Run them in the next cycle, then issue the verdict again. Suggestions do not block.

## Cycle 2 — 2026-12-08
Reviewing: Groups 1-3, current working tree. Scope: the Cycle 1 Warning (four unexecuted checks), the Cycle 1 Suggestions, and the 「我的報名」 取消 criterion. The reviewer ran no `node`, `npm`, browser, smoke test or server. `var/volunteer.db` was not opened.

Status of the Cycle 1 Warning: cleared, on the architect's evidence and this reviewer's code reading. The architect ran the four checks with a throwaway script on a temporary database. This reviewer did not re-run them. Each result was re-derived as follows:
1. Upgrade path: `vsched/seed.py` `seed_if_empty` calls `ensure_unknown_attendance` on every call, inside `db.tx`. That function uses `INSERT OR IGNORE` and writes no `data_issues` rows (lines 117-141). `vsched/db.py` creates `attendance_unknown` with `IF NOT EXISTS` (line 48). The architect's numbers (unknown 1, `data_issues` 4, attendance 104, no growth on rerun) match this.
2. Sample import: `tests/test_http_e2e.py:653` asserts (accepted, confirmed, waitlist) = (28, 24, 4). `tests/test_importer.py:79-85` asserts that S003 has 4 confirmed and no waitlist. The rejected row numbers [11, 18, 19, 20] were not re-derived by this reviewer. The rejected count of 4 follows from 32 - 28.
3. `_is_ended` (`vsched/signups.py:16-37`): the regex accepts an en dash or an ASCII hyphen after the start time, so `全天` is not ended. Strings compare at fixed width. `tests/test_signups.py:487-510` covers 08:29:59 (open) and 08:30:00 (ended) for both the 上午 and 下午 slots. The day-before case (`2026-12-13 23:59:59`) follows from string order but has no explicit test (see Suggestion 7).
4. Smoke check 6b: `data/shifts.json` has 26 shifts and no repeated (date, slot) pair. Check 6b cannot run and is allowed to SKIP by Group 3 (task 3.1). S001 = 2026-12-14 上午 cap 4, S002 = 2026-12-14 下午 cap 3, S003 = 2026-12-15 上午 cap 4, as reported.

### Critical
None found.

### Warning
None found.

### Suggestion
1. `static/ui.js` `table()` and `static/app.js` `buildHours` (lines 597-605): the `tbody` of unknown rows still follows `tfoot`, which is non-conforming HTML order. Keep it a Suggestion. Accessibility check: the unknown rows are rows of the same `table` element, so assistive technology reads them in DOM order after 合計, under the `thead` column headers. The note row is a single `td` with `colspan="6"` and reads as one cell of that table. No functional or accessibility defect found. A conforming option that keeps the CSV order is to move the unknown `tbody` before `tfoot`, which puts 合計 after the unknown rows, so it is a product decision, not a fix.
2. `static/style.css` lines 198 and 200: the identical rule `.row-short td:first-child` still appears twice. Delete one copy.
3. `vsched/seed.py` `seed_if_empty` → `ensure_unknown_attendance`: every start now reads `data/volunteers.json` and `data/attendance_nov.json`. A missing or malformed file stops startup, even for an already-seeded database. This follows spec D3. Document it in the 6.1 README update.
4. 「我的報名」 取消 criterion (spec D1, tasks 3.1): no code change needed. `static/app.js` `mineList` (about lines 279-290) renders only the shift label, the ended chip and the status chip. The 我的報名 list has never had a 取消 button. The 取消 buttons are in `shiftCard` (about lines 261-267), and that block is skipped when `s.ended` is true. The server also refuses the action with `SHIFT_STARTED`. The intent is met. Reword the criterion in spec D1 and in tasks 3.1 during the 6.1 docs update.
5. Cycle 1 Suggestion 5 (`tests/test_app.py` `ResetServerTests.make` without `clock=`): no change needed, as Cycle 1 said.
6. Working tree outside this spec: `需求文檔.txt` is deleted, and `signups.csv`, `pm回覆.txt` and `static/ui.js` are untracked (`git status --short`, read only). The architect should confirm the deletion is intended, and add `static/ui.js` to the commit, before the security review.
7. Not run in the browser: check 6b, so the 時段衝突不可報 chip is not seen in a rendered page. The server-side SLOT_CONFLICT rule is covered by existing unit tests. Add an explicit `2026-12-13 23:59:59` case to `tests/test_signups.py` if you want the day-before boundary pinned.

### Tests
- [x] All tests passing: 200 OK in two foreground runs (`python -X utf8 -m unittest discover -s tests -t .`, 24.7 s and 24.8 s).
- [ ] Test coverage adequate: not measured. No coverage tool is in the allowed command list. Unchanged from Cycle 1.
- [x] No untested critical paths: the deadline boundary, the validation order, server-side enforcement of SHIFT_STARTED, and unknown attendance have tests.
- [x] Edge cases covered: unparseable slot, duplicate unknown record, month filter, roster-only totals. The day-before deadline case is only implied (Suggestion 7).

### Dependencies & Skills
- N/A: this group adds no dependency.

### Verdict: PASS
No Critical or Warning finding remains. The Cycle 1 Warning is cleared on the evidence above. Suggestions do not block.
