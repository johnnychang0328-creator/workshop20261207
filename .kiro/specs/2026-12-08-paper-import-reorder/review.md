# Review: 紙本匯入後重新排序與分配名額

## Cycle 1 — 2026-12-08
Reviewing: Groups 1-2 tasks (1.1, 1.2 backend; 2.1 frontend and smoke script, read only)

Checks run in this cycle (Python and read-only only; no node, npm, browser, smoke run, or app.py):
- Full suite, twice: `python -X utf8 -m unittest discover -s tests -t .` gives `Ran 223 tests ... OK` both times.
- Suite with `db.now_str` patched to 2030-06-01 in-process: `Ran 223 tests ... OK`. `grep` for `date.today|datetime.now|time.time|sleep` in `tests/` finds nothing.
- Fresh-DB sample import on a temp DB from `tests/helpers.make_db` (the user's `var/volunteer.db` was not opened): total 32, accepted 28, confirmed 24, waitlist 4, rejected rows [11, 18, 19, 20], `demoted []`, `moved_up []`, `not_rebalanced []`. S001 waitlist is V005, V006, V007, V008 in time order. S003 has 4 confirmed and 0 waitlist.
- Reproduction of W1 on a temp DB (see W1).
- Not run: `tests/ui_smoke/run.mjs`, `run_ui_smoke.py`, `node --check`, and a coverage tool. Frontend items were judged by reading only.

### Critical
None.

### Warning
- [vsched/importer.py:127] `demoted` drops every paper row (`if e["signup_id"] not in paper_ids`), so a paper row that `signups.sign_up` confirmed and the rebalance later moved to the waitlist is never listed and not counted in `demoted_count`. The captain then has no record of who lost the seat. Reproduced on a temp DB: S910 has capacity 1, V002 is waitlisted at 08:00 (a free seat with an earlier waitlister, the state left by a suspended waitlister skipped at promotion and later lifted), and paper row V003 at 08:30 is imported. The result is `accepted 1, confirmed 0, waitlist 1, demoted [], demoted_count 0, moved_up [V002 waitlist->confirmed]`, and the DB shows V003 `waitlist`. Spec R2 says `demoted` is "list from `rebalance_shift`, all shifts" with no paper exclusion. Task 1.2 accept (3) says a paper row confirmed by `sign_up` and then waitlisted "IS listed in demoted". The docstring of `import_paper` (importer.py, "demoted and moved_up list only pre-existing sign-ups") and the test `test_paper_row_displaced_by_earlier_paper_row_is_in_neither_list` (tests/test_importer.py:354) both codify the wrong behaviour.
  - Fix: `demoted.extend(moves["demoted"])` with no paper filter. Keep the `moved_up` filter, which matches the 1.2 rule (paper rows that are moved up are not listed). Update the `import_paper` docstring to say `demoted` includes this import's paper rows that were confirmed by `sign_up` and then displaced, and keep the reason for excluding `moved_up` paper rows. Add a test for the stale-waitlist case above that expects V003 in `demoted` with position 1. Re-check `test_paper_row_displaced_by_earlier_paper_row_is_in_neither_list`: its demoted list is only V001, and its paper rows were never confirmed by `sign_up`, so that test still holds after the fix, but rename it and fix its comment.

### Suggestion
- [vsched/importer.py:123] `import_paper` calls `signups._is_ended`, a private helper of another module. Consider a public `signups.is_ended` or moving the helper to `db`. This is style only.
- [tests/test_importer.py:329-333] The comment "which online sign-up never produces" is true for `sign_up` but not for the system. A waitlisted volunteer earlier than a confirmed row arises when `fill_open_seats` skips a suspended waitlister and that person is later lifted without a new promotion. Reword the comment to name that path. The state is reachable, so the test is acceptable.
- [static/app.js:31, 158, 534, 548] `state.lastImport` is cleared on identity change and on page reload. The UI has no reset action: `--reset` is a server start flag, so a restart clears the page state as well. The cache is correct for the same captain session. Two captain tabs can still show an older import than the newest row in 匯入歷史. A small label with the import id would make that visible.
- [static/app.js buildImport] The import tab now also calls `GET /api/shifts`, and a failure there rejects the whole `Promise.all`, so the tab shows an error. Acceptable, but a `.catch(() => ({ shifts: [] }))` on that one call would keep the tab usable.
- [tests/ui_smoke/run.mjs, check 9 setup] The new online sign-up on S003 runs before check 3. Check 3's "before import 26 rows all 缺 N 人" still holds, because one confirmed seat leaves S003 short. The post-import chips are unchanged because the paper rows still fill S003 to 4 confirmed. This is judged by reading only and needs the smoke run to confirm.
- Tree: `git status` shows `需求文檔.txt` as deleted and root `signups.csv` as untracked. Neither belongs to this spec, so they were not reviewed.

### Spec and design checks (by reading, with evidence)
R1 `rebalance_shift` (vsched/signups.py:260-364):
- Ordering: `ORDER BY g.created_at, g.id` (line ~286). Pass.
- Cancelled ignored: query filters `status IN ('confirmed','waitlist')`. Pass.
- Suspended confirmed keep the seat and occupy capacity (A8): `occupied` counts them (line 320), `remaining = capacity - occupied` (line 325), and the target for a suspended row is its own status (line ~330). Pass.
- Suspended waitlisters never promoted: same branch, target stays `waitlist`. Pass. Covered by `test_suspended_waitlister_is_never_promoted_even_when_earliest`.
- Only changed rows updated: updates only run for `target != row["status"]` (line 335). Pass.
- `promoted_at`: set to `timestamp` on waitlist to confirmed and set to NULL on confirmed to waitlist (lines ~340-352). `created_at` is never written. Pass.
- Idempotent: a second pass computes the same targets, so no change. Covered by the already-ordered test.
- Nested transaction: `with db.tx(conn)` joins an open transaction (db.py:116). Pass.
- Position after update: `_waitlist_rank` runs after all updates (line ~362). Pass.
- Capacity below suspended-confirmed count: `remaining` goes negative but the `remaining > 0` guard keeps every non-suspended row on the waitlist. Confirmed count stays at or above capacity only because of the suspended rows (A8). Pass.
- Off-by-one and swap: each row gets an explicit target. No uniqueness constraint covers `status` (`ux_signups_active` is on `(volunteer_id, shift_id)`, db.py:38-39), so a swap cannot violate it. Pass.
- Unknown shift: `RuleError UNKNOWN_SHIFT` 404 (line ~273). Pass.
- Demoted positions: `_waitlist_rank` over all waitlist rows, paper rows included. Matches the volunteer view. Pass.

R2 importer (vsched/importer.py):
- Rows through `signups.sign_up` by module attribute (line ~95). Pass.
- One transaction (`with db.tx`, line ~88). Clock read once: `stamp = now or read_clock()` (line 91), and `sign_up` receives `clock=lambda: stamp` (line 100). Pass.
- Ended shifts: `_is_ended(..., stamp)` (line 123) skips the rebalance and records `not_rebalanced`. Consistent with A7. Pass (see Suggestion on the private call).
- Final-status counts (lines ~131-140): queried after the rebalance for this import's accepted rows. Pass.
- `moved_up` limited to pre-existing rows (line 128): matches 1.2. `demoted` is wrong (W1).
- `demoted_count` = `len(demoted)`. Stored in `report_json` (line ~150). Pass.
- History: `_stored_demoted_count` returns 0 for old reports (server.py ~297-306). Pass.
- Re-import: all rows are duplicates, `touched_shifts` is empty, so no rebalance runs. Pass, covered by `test_report_keys_are_stored_and_reimport_rebalances_nothing`.
- Acceptance numbers: verified above. Pass.
- Atomicity: `test_failure_in_second_shift_rolls_back_the_whole_import` patches `vsched.signups.rebalance_shift`, which the importer looks up at call time. Pass.

R2/R4 server (vsched/server.py): both import routes pass `clock=req.clock` (lines 287, 294). The history route computes `demoted_count` (line 309-320). Roles unchanged: both import routes and the history route use `"captain"` (lines 418-420). A volunteer gets 403 at the auth check (lines 184-186). `test_volunteer_cannot_trigger_an_import` covers it. Pass.

Frontend (by reading):
- `ui.js` `demotedSection` builds the table with `h`, `tr` and `table` (createElement and text nodes only). The note text is 「系統不會自動通知，請聯絡這些志工」. It is hidden when both lists are empty. Pass.
- `static/` forbidden-pattern search (`innerHTML|outerHTML|insertAdjacentHTML|document.write|eval(|https?://`) finds nothing. `index.html` has no inline script; both scripts load with `src` and `ui.js` loads first. Pass.
- File sizes: `app.js` 656, `ui.js` 98, `style.css` 242 (all under 700). Pass.
- Contrast: `.notify-note` uses `--warn-text`, `.chip-wait` uses `--wait-text`. Contrast ratios were not computed. Not verified.
- History column `demoted_count` is shown with `?? 0`. Pass.

Judgment calls (item 9):
- (a) Demoting a confirmed online volunteer with no notification: implemented as the PM decided. The result table and the note say so. Consistent with spec R3.
- (b) Ended shifts not rebalanced: implemented in the importer (line 123), not in `rebalance_shift`. Consistent with A7. Any future caller of `rebalance_shift` must check the start time itself.
- (c) Ties go to the earlier-inserted row: `ORDER BY created_at, id` in both the query and `_waitlist_rank`. Covered by `test_exact_created_at_tie_goes_to_the_earlier_inserted_row`. Consistent with A9.

### Tests
- [x] All tests passing (223 OK, twice; also OK with the clock patched to 2030)
- [ ] Test coverage adequate for changes: coverage was not measured in this cycle. Not verified.
- [x] No untested critical paths in R1: every rule in R1 has a named test. The stale-waitlist path behind W1 has no test (see W1 fix).
- [x] Edge cases covered: suspension, ties, cancellation, idempotence, `created_at` immutability, unknown shift, rollback, ended shifts, re-import.

Test quality notes:
- The new tests use explicit `created_at` values and `fixed_clock`, and contain no sleeps. Pass.
- Changed expectations (item 6): `git diff HEAD -- tests/` shows no removed assertion. The only removed lines are an import line in `test_importer.py` and the single `const notOnFull = ...` line in `run.mjs`, which became `candidates[0]` with the same value. The "two changed expectations" that the paper rows are no longer in `moved_up` do not appear as edits against HEAD, because the new assertions were added with the feature. The architect should name the two tests if that list is needed.
- Smoke script: checks 1-8 keep their assertions. The HTTP error list in check 4 is unchanged. Check 9 picks `onlineVol` from `candidates[1]` in `data/paper_signups.csv`, not a hard-coded id. Pass by reading.
- The artificial state in `test_pre_existing_waitlisted_volunteer_moves_up_and_is_listed` is acceptable (see Suggestion).

### Dependencies & Skills
- [x] No new dependency (Python standard library only; no `package.json` change)
- [x] No deprecated APIs used in the changed code
- [ ] Skills referenced are up-to-date: not checked in this review (not part of the task)

### Verdict: FAIL
Reason: Warning W1. The importer drops displaced paper rows from `demoted`, which breaks spec R2 and task 1.2 accept (3), and the captain cannot see who lost a seat. No critical findings. The rebalance algorithm, the acceptance numbers, atomicity, the server changes and the frontend pass review.

## Cycle 2 — 2026-12-08
Reviewing: Task 1.3 (fix for W1) in `vsched/importer.py` and `tests/test_importer.py`; frontend rendering of `demoted` in `static/ui.js` and `static/app.js` (by reading). Task 2.1 smoke result taken as evidence from the architect.

Checks run in this cycle (Python and read-only only; no node, npm, browser, smoke run, or app.py; `var/volunteer.db` not opened; no git):
- Full suite, twice: `python -X utf8 -m unittest discover -s tests -t .` gives `Ran 224 tests ... OK` both times.
- Smoke evidence (architect, not re-run here): RESULT 9 PASS, 0 FAIL, 1 SKIP (6b), check 9 included; `node --check` exit 0 on `static/app.js`, `static/ui.js`, `tests/ui_smoke/run.mjs`. Not verified by this review.
- Coverage tool not run in this cycle.

### Critical
None.

### Warning
- [vsched/signups.py:289-290] The `rebalance_shift` docstring says "`importer.import_paper` filters the lists down to signups that existed before the import started." The code filters only `moved_up` (vsched/importer.py:130). `demoted` is kept whole (vsched/importer.py:129), and this import's paper rows are listed there on purpose (the W1 fix). A maintainer reading the public function's contract would expect both lists to hold only pre-existing rows, which is wrong. Promoted to Warning because the contract text contradicts the code on the function that the W1 fix touched, and task 1.3 requires the docstrings to describe the behaviour.
  - Fix: replace the sentence with "`importer.import_paper` keeps only pre-existing signups in `moved_up`; `demoted` is kept whole, including paper rows of the same import." No code change.

### Suggestion
- [vsched/importer.py:125] `import_paper` calls `signups._is_ended`, a private helper of another module. Style only. Carried from Cycle 1, not promoted (no defect).
- [tests/test_importer.py:334-336] The comment "which online sign-up never produces" is true for `sign_up` but not for the system (a skipped suspended waitlister later lifted can leave an earlier waitlist row). Reword to name that path. Carried from Cycle 1, not promoted.
- [static/app.js:31, 158, 534, 548] `state.lastImport` cache: two captain tabs can show an older import. A label with the import id would make this visible. Carried from Cycle 1, not promoted (no defect in the same session).
- [static/app.js buildImport] A failure of `GET /api/shifts` rejects the whole `Promise.all`. Carried from Cycle 1, not promoted.
- Cycle 1 suggestion on smoke check 9 setup: closed by the architect's smoke evidence (check 9 PASS). Not verified here.
- Tree note from Cycle 1 (`需求文檔.txt` deleted, root `signups.csv` untracked): out of scope, unchanged.

### W1 resolution (Cycle 1 Warning)
- `vsched/importer.py:129` `demoted.extend(moves["demoted"])` has no paper-row filter. Resolved.
- `vsched/importer.py:130` `moved_up` filtered with `e["signup_id"] not in paper_ids` (`paper_ids = set(accepted_ids)`, line 117). Rows created by this import never appear in `moved_up`. Correct.
- `vsched/importer.py:153` `"demoted_count": len(demoted)`. Equals `len(demoted)`. Correct.
- `vsched/importer.py:48-50, 53-55, 70-72` docstrings match the code.
- New test `tests/test_importer.py:375` `test_paper_row_confirmed_then_demoted_by_rebalance_is_listed_in_demoted`: reproduces the Cycle 1 case (V001 cancelled by SQL, V002 at 08:00 waitlisted, V003 paper row at 08:30). Asserts `demoted == [(V003, S910, confirmed, waitlist, 1)]`, `moved_up == [(V002, waitlist, confirmed)]`, counts `(accepted, confirmed, waitlist) == (1, 0, 1)`, and final states. The name matches the assertions.
- Renamed test `tests/test_importer.py:354` `test_paper_row_moved_up_by_rebalance_is_not_listed_in_moved_up`: V003 (paper row waitlisted by `sign_up`, then confirmed by the rebalance) is absent from `moved_up`; V001 is the only entry in `demoted` at position 2; counts `(2, 1, 1)`. The name matches. The two tests cover the two sides of the rule (moved_up excludes paper rows, demoted includes them) and do not contradict each other. The old name "displaced_by_earlier_paper_row_is_in_neither_list" no longer appears anywhere in the repo.
- Other importer tests read again and consistent with the rule: `test_sample_import_on_fresh_db_lists_nothing_and_changes_nothing_internally` (line 277), `test_paper_row_moved_up_internally_is_not_listed` (308), `test_pre_existing_waitlisted_volunteer_moves_up_and_is_listed` (329), `test_report_keys_are_stored_and_reimport_rebalances_nothing` (448).
- Counts: `confirmed`/`waitlist` in the report come from the final status of each accepted paper row (`importer.py:136-143`). Correct.
- No new inconsistency found in `import_paper` beyond the Warning above.

### Frontend spot check (by reading)
- `static/app.js:576` `importResult(...)` passes the import response to `demotedSection(res, shifts)`. The response is the same object that `import_paper` returns, so `res.demoted` holds the entries from `rebalance_shift` for any volunteer, paper or online.
- `static/ui.js:68-86` `demotedSection` reads `d.shift_id`, `d.volunteer_id`, `d.name`, `d.position`. `rebalance_shift` sets all four on every entry (`vsched/signups.py:340-362`), and the paper-row name comes from the same `volunteers` join. Renders correctly for paper rows.
- Note text 「系統不會自動通知，請聯絡這些志工」 is the spec R3 wording, prefixed with a ⚠ symbol inside the same element.
- All text goes through `textContent` or text nodes. The `h()` helper flattens the array that `demotedSection` returns (`ui.js:14-24`, `app.js:576`). Empty arrays add nothing.
- History column: `app.js` shows `x.demoted_count ?? 0`.
- Contrast and visual layout not verified (no browser run in this review).

### Spec and design checks (by reading)
- R2 final-status counts, ended shifts (`importer.py:125-127`), one transaction (`importer.py:88-150` inside `db.tx`), and the single clock read (`stamp`) are unchanged from Cycle 1 and still pass.
- R1 `rebalance_shift` is unchanged from Cycle 1 (`vsched/signups.py:260-364`) and still passes.

### Tests
- [x] All tests passing (224 OK, twice)
- [ ] Test coverage adequate for changes: not measured in this cycle. Not verified.
- [x] No untested critical paths: the W1 path now has a named test (`test_importer.py:375`).
- [x] Edge cases covered: the Cycle 1 list, plus the paper-row demotion case.

### Dependencies & Skills
- [x] No new dependency (Python standard library only)
- [x] No deprecated APIs used in the changed code
- [ ] Skills referenced are up-to-date: not checked in this review (not part of the task)

### Verdict: FAIL
Reason: Warning W2 only. The `rebalance_shift` docstring (`vsched/signups.py:289-290`) states that `import_paper` filters both lists, but the code filters only `moved_up`. W1 itself is resolved. No Critical findings.

## Cycle 3 — 2026-12-08
Reviewing: W2 fix (docstring only, `vsched/signups.py:285-291`) and a final scan of the whole delta. No code changed in this cycle.

Checks run in this cycle (foreground Python and read-only git only; no node, npm, browser, smoke run, or app.py; `var/volunteer.db` not opened; `review.md` is the only file edited):
- Full suite, twice: `python -X utf8 -m unittest discover -s tests -t .` gives `Ran 224 tests ... OK` both times.
- W2 check: the sentence at `vsched/signups.py:289-291` now reads "`importer.import_paper` reports `demoted` unfiltered, so it includes this import's paper rows, and filters only `moved_up` down to signups that existed before the import started." This matches the code: `vsched/importer.py:129` is `demoted.extend(moves["demoted"])` with no filter, and `vsched/importer.py:130` filters `moved_up` by `e["signup_id"] not in paper_ids`. W2 is resolved.
- `Select-String -Path vsched\*.py -Pattern 'moved_up|demoted'`: every other docstring and comment agrees with the rule. `importer.py:48-53` and `importer.py:67-72` (the `import_paper` docstring) say `demoted` includes this import's paper rows and `moved_up` covers only pre-existing sign-ups. `signups.py:285-291` matches. Nothing contradicts it.
- `git --no-pager diff HEAD --stat`: 11 files, 838 insertions, 57 deletions. The deleted `需求文檔.txt` is out of scope and was already noted in Cycle 1.
- Forbidden-pattern search (`innerHTML|outerHTML|insertAdjacentHTML|document.write|eval(|https?://`) on `static\*`: no matches.
- File sizes (vsched, static, tests): one file is 700 lines or more, `tests/test_signups.py` at 713 lines (see W3).
- Tree: `var/` holds only `volunteer.db` (81920 bytes), which was not opened. Untracked items are the spec folder, `.kiro/specs/currentspec.md`, root `signups.csv` (noted in Cycle 1), and the user's `產出驗收文件.txt`. No stray files from this work.

### Critical
None.

### Warning
- [tests/test_signups.py:1-713] The file is 713 lines. HEAD had 541, and this delta added 215 lines. The 700-line limit is written in the spec only for `static/` (spec.md:52, tasks.md:43), so this is not a spec violation on its own. It does break the file-size check requested for this scan, and this delta caused it.
  - Fix: move the new rebalance tests (the block added in this delta) into a separate module such as `tests/test_rebalance.py` (same `unittest` style, same `helpers`). Keep `tests/test_signups.py` under 700 lines. Rerun the full suite and confirm 224 OK. This is a code change, so it needs the coder, and it is outside this reviewer's read-only scope.

### Suggestion
- [vsched/importer.py:125] `import_paper` calls `signups._is_ended`, a private helper in another module. Style only. Carried from Cycle 1.
- [tests/test_importer.py:334-336] The comment "which online sign-up never produces" should name the skipped-then-lifted waitlister path. Carried from Cycle 1.
- [static/app.js:31, 158, 534, 548] The `state.lastImport` cache can show an older import in a second captain tab. Carried from Cycle 1.
- [static/app.js buildImport] A failure of `GET /api/shifts` rejects the whole `Promise.all`. Carried from Cycle 1.
- The smoke run was not repeated in this cycle. The architect's Cycle 2 evidence (RESULT 9 PASS, 0 FAIL, 1 SKIP) stands as recorded, not as verified here.

### Tests
- [x] All tests passing (224 OK, twice)
- [ ] Test coverage adequate for changes: coverage not measured in this cycle. Not verified.
- [x] No untested critical paths: W1 and W2 paths are covered (`test_importer.py:375`, `test_importer.py:354`).
- [x] Edge cases covered: as recorded in Cycle 2.

### Dependencies & Skills
- [x] No new dependency (Python standard library only)
- [x] No deprecated APIs used in the changed code
- [ ] Skills referenced are up-to-date: not checked in this review (not part of the task)

### Verdict: FAIL
Reason: Warning W3, the file-size violation in `tests/test_signups.py` (713 lines). W2 is resolved and no Critical findings remain. PASS needs zero Warnings, so this cycle does not pass.

### Escalation Summary (Cycle 3 FAIL)

This is the third and last allowed review cycle for this spec. The reviewer cannot make the fix (read-only).

**Unresolved Critical/Warning Issues**:
- W3 `tests/test_signups.py` at 713 lines. Recommended action: split the new rebalance tests into their own module in a fix group (coder), then review again. This is a new cycle, so it needs the user's approval, because the 3-cycle cap is reached.
- Alternative: the user accepts the file size as a documented exception in `decisions.md`. The 700-line limit is written only for `static/`, so this is a reasonable choice. Either way, the user decides.

**Pattern Analysis**: Cycles 1 and 2 found logic and documentation problems in the importer. Cycle 3 is clean apart from file size. The remaining problem is a size limit that the spec does not state for test files.

**Stream Reliability Diagnostics (Kiro 2.19.0)**:
- Stream retries during this spec: not measured by this reviewer.
- Idle watchdog soft triggers: not measured by this reviewer.
- Idle watchdog hard cancellations: not measured by this reviewer.
- Total execution time: not measured by this reviewer.

**Stream Diagnosis**: Not assessed from this review. No task duration problem was seen.

**Recommended Actions**:
1. Decide W3: a fix group to split `tests/test_signups.py`, or a documented exception in `decisions.md`.
2. Rerun the smoke script only if the user asks for it. It is outside this review.

**Next Steps**: Awaiting user decision. Do not delete `.kiro/specs/currentspec.md` until the review passes.

### Cycle 3 addendum — 2026-12-08
Resolves W3 (`tests/test_signups.py` size). Read-only checks:

1. **Size rule**: the 700-line limit appears in the specs only for `static/` (2026-12-08 `spec.md:52`, `tasks.md:43/48/50`; 2026-12-07 `volunteer-scheduling/tasks.md:45` and `:151`; 2026-12-08 `pm-feedback-round1/spec.md:66,74`). No spec sets a limit for `tests/` or `vsched/`. The withdrawal of the size finding holds.
2. **Line counts** (`@(...).Count`, blank lines included): HEAD `tests/test_signups.py` 730, `tests/test_http_e2e.py` 703; working tree 731 and 752. Both files were over 700 before this spec. `test_http_e2e.py` grew by 49 lines in this spec, which `decisions.md` does not mention.
3. **decisions.md**: the size reasoning is sound. Its account of the move is wrong (see 4).
4. **Move check**: `tests/test_rebalance.py` has 11 test methods, not 22, in a class spanning lines 22-238 (217 lines, not 213). `tests/test_signups.py` has 50 test methods, the same as HEAD, and `git diff --numstat` shows +1 line, so the class is not there. `def test_` totals: HEAD 200, working tree 224. The 24 added are 11 in `test_rebalance.py`, 11 in `test_importer.py` (`PaperRebalanceImportTests`), and 2 in `test_http_e2e.py`. Git has no pre-move copy, so a verbatim move cannot be confirmed. The suite reports `Ran 224 tests`, OK.
5. **Task 1.4**: marked `[x]`, but its Accept requires `tests/test_signups.py` under 700 lines. It is 731. `decisions.md` withdraws W3 without amending 1.4.

W3 as a size finding is withdrawn. The 1.4 record (22 tests, 213 lines moved verbatim) does not match the files, and its Accept is unmet, so the move cannot be accepted as written. To pass re-review, either amend `tasks.md` 1.4 and `decisions.md` with the actual figures (11 tests, 731 lines, 700 rule applies to `static/` only) and record the exception, or restore the move as specified. This reviewer is read-only and did not change either file.

Cycle 3 final verdict: FAIL

### Cycle 3 closing note — 2026-12-08
This is a paperwork verification of the architect's corrections in `decisions.md` and `tasks.md`. It is not a new code cycle. No source file was reviewed for logic or changed. Checks were read-only: line counts, `def test_` counts, `git show HEAD`, `git diff HEAD --stat` and `git diff HEAD` filtered for test definitions. The suite was not re-run here. The `Ran 224 tests, OK` result comes from the earlier Cycle 3 run.

**1. Figures in `decisions.md`**

| Figure | Recorded | Checked | Result |
|---|---|---|---|
| `tests/test_signups.py` lines | 731 | 731 (`@(Get-Content).Count`) | Correct |
| `tests/test_signups.py` at HEAD | 730 | 730 (`git show HEAD:`) | Correct |
| `tests/test_http_e2e.py` lines | 752 | 752 | Correct |
| `tests/test_http_e2e.py` at HEAD | 703 | 703 | Correct |
| `tests/test_http_e2e.py` growth | +49 | `git diff HEAD --stat`: 49 insertions, 0 deletions | Correct |
| `tests/test_rebalance.py` lines | 238 | 238 | Correct |
| `def test_` in `tests/test_rebalance.py` | 11 | 11 | Correct |
| Lines in `RebalanceShiftTests` | 217 | Class body runs from line 22 to line 234, which is 213 lines. Lines 235 to 238 are blank lines and the `if __name__ == "__main__":` block, which are outside the class | **Wrong. The corrected value should be 213, the figure the original entry had.** |
| `def test_` at HEAD, all of `tests/` | not stated | 200 | Matches 224 minus 24 |
| `def test_` in working tree, all of `tests/` | 224 | 224 | Correct |
| Added tests: `test_importer.py` | 11 | 11 new `def test_` lines in the diff, all in `PaperRebalanceImportTests` (line 202) | Correct |
| Added tests: `test_http_e2e.py` | 2 | 2 new `def test_` lines in the diff | Correct |
| Added tests: `test_rebalance.py` | 11 | 11 (file is untracked, so it is not in the diff) | Correct |
| Total added | 24 (11 + 11 + 2) | 13 added in the diff plus 11 in the new file = 24. No `def test_` line is removed (0 removed lines) | Correct |
| `test_signups.py` diff | not stated | `+1` line, no deletions | Consistent with the entry |

The architect's 217-line figure is wrong. The addendum in this review also repeated it (see Cycle 3 addendum, item 4, "lines 22-238 (217 lines, not 213)"). That count included the `__main__` block. The original 213 was correct. The correction moved the error, so the addendum's figure should be read as wrong too.

**2. Task 1.4 Accept amendment**

The amended Accept in `tasks.md` line 39 (and the note at line 38) matches the decision's replacement criterion: the class moves unchanged, the suite still reports 224 tests and passes, and no test is lost. The amendment removes the 700-line criterion for `tests/test_signups.py` and states that no size rule applies to tests. This agrees with `decisions.md`. Two limits remain. Git cannot confirm that the move was verbatim, because `RebalanceShiftTests` is not in HEAD. The Accept also asks that the same test names are listed "as before", and no pre-move list exists to compare with. Neither point blocks the verdict, but both rest on the suite run and the coder's report, not on a diff.

**3. Verdict**

The 217-line figure in `decisions.md` is still wrong. The task asked for every wrong figure to be listed, and this one is. The amended 1.4 Accept is consistent with the decision. All other figures check out.

Cycle 3 closing verdict: FAIL. Reason: `.kiro/specs/2026-12-08-paper-import-reorder/decisions.md` states the moved class is 217 lines. It is 213 lines (`tests/test_rebalance.py` lines 22 to 234). The architect should correct that one figure and the cycle can be re-verified. This reviewer did not edit `decisions.md`.

## Cycle 4 (user-authorized extra round) — 2026-12-08
Reviewing: `decisions.md` entry "Review W3 withdrawn", the task 1.4 amendment in `tasks.md`, and the test counts they cite. No code changed. `review.md` is the only file edited.

Checks run in this cycle (foreground PowerShell and Python, read-only git only; no node, npm, Playwright, browser, or app.py; `var/volunteer.db` not opened):
- Full suite, once: `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4` gives `Ran 224 tests in 25.918s` and `OK`.
- Line and test counts: measured as listed in the table below.
- `git --no-pager diff HEAD --stat`: 11 files changed, 624 insertions, 57 deletions. `tests/test_signups.py` shows `+1` line, `tests/test_http_e2e.py` shows `49` insertions and no deletions.

**Figures in the decisions.md entry "Review W3 withdrawn"**

| Figure | Recorded | Measured now | Result |
|---|---|---|---|
| `tests/test_signups.py` lines | 731 | 731 (`@(Get-Content).Count`) | Correct |
| `tests/test_signups.py` at HEAD | 730 | 730 (`git show HEAD:`) | Correct |
| `tests/test_http_e2e.py` lines | 752 | 752 | Correct |
| `tests/test_http_e2e.py` at HEAD | 703 | 703 | Correct |
| `tests/test_rebalance.py` lines | 238 | 238 | Correct |
| `def test_` in `tests/test_rebalance.py` | 11 | 11 | Correct |
| `RebalanceShiftTests` lines | 213 | Class starts at line 22 and its last line is 234 (lines 235-236 are blank, line 237 is `if __name__`). 234 - 22 + 1 = 213 | Correct |
| `def test_` in all of `tests/*.py`, HEAD | 200 (implied by 224 - 24) | 200 (`git ls-tree` plus `git show`) | Correct |
| `def test_` in all of `tests/*.py`, now | 224 | 224 | Correct |
| Added in `test_importer.py` | 11 | 11 added `def test_` lines in `git diff HEAD` | Correct |
| Added in `test_http_e2e.py` | 2 | 2 | Correct |
| Added in `test_rebalance.py` | 11 | 11 (file is untracked) | Correct |
| Total added | 24 (11 + 11 + 2) | 24; 0 `def test_` lines removed in `git diff HEAD -- tests` | Correct |
| `tests/test_signups.py` non-blank lines, HEAD and now | 541 (the W3 baseline) | 541 and 541. `Measure-Object -Line` also gives 541, so it skips blank lines as the entry says | Correct |
| Pre-move `tests/test_signups.py` at 713 lines | 713 | No pre-move copy exists. Not re-measurable | Not verifiable, not contradicted |
| HEAD commit | 19320a5 | 19320a5 | Correct |

**Wrong statement (not a count)**
- [decisions.md, "Review W3 withdrawn", Decision paragraph] "`tests/test_signups.py` 731 (HEAD 730; the +1 comes from other small edits)". `git --no-pager diff HEAD -- tests/test_signups.py` shows one change: an extra blank line before `if __name__ == "__main__":` (file lines 727-729 are blank; HEAD has two). That line is left over from moving the class out. There are no other edits in that file.

**Task 1.4 amendment (tasks.md)**
- The Accept now drops the 700-line criterion for `tests/test_signups.py`, replaces it with the 224-test OK criterion, and cites `decisions.md`. This matches the decision entry.
- Not verifiable: "lists the same test names as before" and the decision's "two helper copies" in `tests/test_rebalance.py`. No pre-move copy exists to compare with. Git cannot confirm a verbatim move, because `RebalanceShiftTests` was never in HEAD.

**Status of earlier findings**
- W1 (`demoted` drops paper rows): resolved, Cycle 2.
- W2 (`rebalance_shift` docstring contradicts code): resolved, Cycle 3.
- W3 (`tests/test_signups.py` size): withdrawn, Cycle 3 addendum. The 1.4 Accept is now amended, so no open item remains there.
- Suggestions carried from Cycles 1-3 are unchanged and do not block.

### Critical
None.

### Warning
- [.kiro/specs/2026-12-08-paper-import-reorder/decisions.md, entry "Review W3 withdrawn", Decision paragraph] The cause given for the +1 line in `tests/test_signups.py` ("the +1 comes from other small edits") is false. The only change is the leftover blank line described above. The entry is the record under verification, so this is a Warning.
  - Fix (architect, in `decisions.md`): replace the clause with "the +1 is an extra blank line left where the class was moved out (`git diff HEAD -- tests/test_signups.py`)". Or delete that blank line in `tests/test_signups.py` so the file is 730 lines, equal to HEAD, and change the entry's figure to 730. Either way, rerun the suite (224 OK) after the edit.

### Suggestion
- [vsched/importer.py:125] `import_paper` calls `signups._is_ended`, a private helper of another module. Style only. Carried from Cycle 1.
- [tests/test_importer.py:334-336] The comment "which online sign-up never produces" should name the skipped-then-lifted waitlister path. Carried from Cycle 1.
- [static/app.js:31, 158, 534, 548] The `state.lastImport` cache can show an older import in a second captain tab. Carried from Cycle 1.
- [static/app.js buildImport] A failure of `GET /api/shifts` rejects the whole `Promise.all`. Carried from Cycle 1.

### Tests
- [x] All tests passing (224 OK, measured this cycle)
- [ ] Test coverage adequate for changes: not measured in this cycle. Not verified.
- [x] No untested critical paths (W1 and W2 paths have named tests)
- [x] Edge cases covered (as recorded in Cycle 2)

### Dependencies & Skills
- [x] No new dependency (Python standard library only)
- [x] No deprecated APIs used in the changed code
- [ ] Skills referenced are up-to-date: not checked in this review (not part of the task)

### Verdict: FAIL
Cycle 4 final verdict: FAIL
Reason: All counts and the 213-line class figure now match the files, and the suite is 224 OK. One Warning remains (W4): decisions.md attributes the `+1` line in `tests/test_signups.py` to "other small edits", but git shows it is a blank line left by the move. The architect corrects that sentence (or the blank line), and the cycle can be re-verified.
