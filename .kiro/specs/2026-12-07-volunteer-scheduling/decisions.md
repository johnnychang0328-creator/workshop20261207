# Decisions: 志工排班系統

## 2026-12-07 — Stack: Python stdlib + SQLite, no third-party packages
**Context**: Requirement says one command to start, offline, SQLite. Python 3.14.6 and Node 24 are both installed; no `pip`/`npm` network guarantee.
**Decision**: Python standard library only. `python app.py`.
**Rationale**: Nothing to install, nothing to pin, nothing to scan. Cost is a hand-written router (about 150 lines).

## 2026-12-07 — Absence counting de-duplicates identical records
**Context**: User rule: "同一位志工有 2 筆或以上的缺席紀錄即停權". `attendance_nov.json` has A005 and A105 with identical date, slot, volunteer (V010, 缺席). Counted raw, V010 has 2 absences; counted as events, 1.
**Decision**: Count distinct (date, slot, volunteer) absence events. V011 is suspended (2 events), V010 is not.
**Rationale**: A volunteer cannot be absent twice from the same slot. The copies are data-entry duplicates (A105-A107 sit at the end of the file). Threshold constant `SUSPEND_THRESHOLD = 2` and the counting function live in one place, so switching to raw counting is a one-line change. The user is told this in the hand-off.
**Effect**: With raw counting, V010 would also be suspended and their S003 paper signup rejected (import result 27 accepted instead of 28).

## 2026-12-07 — Unknown volunteer V031 in attendance is excluded
**Decision**: A108 is stored in `data_issues` and not counted anywhere. The captain sees it in the data-issues list.

## 2026-12-07 — Lifting a suspension is permanent for the November record
**Context**: User rule: captain may lift with a reason; the lift record must be kept.
**Decision**: A lift row means `suspended=false` from then on. Rows are append-only. No re-suspension logic, because attendance only covers November.

## 2026-12-07 — Browser not auto-opened
**Decision**: `python app.py` prints the URL. `--open` is opt-in.
**Rationale**: Agents run the server during tests; launching the default browser conflicts with `.kiro/steering/browser-usage.md`.

## 2026-12-07 — Captain proxy sign-up
**Context**: Interview: older volunteers insist on paper and the captain keys them in.
**Decision**: Captain can use `POST /api/signups` for any volunteer. Same rules apply, `source='captain'`. Not a seventh feature, it reuses the sign-up path.

## 2026-12-07 — Task 2.3 runs alongside Group 3
**Context**: Task 2.1 found a gap: a suspended waitlister is skipped on promotion; after the captain lifts the suspension, a free seat stays empty until the next cancellation.
**Decision**: Add `signups.fill_open_seats` / `fill_open_seats_for_volunteer` (task 2.3) and have the lift endpoint call it in the same transaction as the lift. 2.3 is dispatched in parallel with Group 3 because it touches only `vsched/signups.py` and two test files, which Group 3 tasks do not edit. Group 3 depends on it only by function name.
**Also**: `overview().suspended_signups` keeps the `name` key (frontend needs it). The test that rejected it was too strict and is relaxed in 2.3.

## 2026-12-07 — Group 2 report details accepted
- `hours_report` returns an extra `skipped_slots` list (normally empty). Unparseable slots on attended records are skipped from attended and hours; absences still count.
- `make_db` parameter is `seed_data`, not `seed`.
- Importer must call `signups.sign_up` through the module attribute so `unittest.mock.patch("vsched.signups.sign_up")` in the atomicity test works.
## 2026-12-07 — Cortex XDR alert after task 3.2: no background processes, no JS runtimes
**Context**: Cortex XDR raised `amsi_malicious_js_activity` (code c0400067, behavioural/dynamic analysis, host app Windows Terminal Host) at 16:03:07. File times show task 3.2's verify step started `python app.py --port 8765` as a background process at 16:03:05 and called it over HTTP at 16:03:06. The alert gives no process name, so the exact trigger is not proven. A hidden background server plus a loopback request is the best match. `node --check static/app.js` (task 1.3) ran earlier with no alert reported.
**Decision**: (1) Remaining tasks run in the foreground only, with no hidden or detached processes. (2) Task 4.1 starts the server in-process from the Python test (`make_server` on port 0, in a thread). (3) No `node`, `npm`, `npx`, Playwright or other script host is run until the user decides. (4) Task 4.2 (browser smoke test) is on hold. (5) The README will carry a short manual UI checklist if 4.2 is dropped.
**Evidence of state**: the 3.2 server process (PID 26484) had already exited; `var/test-3-2.db` and `.tmp-verify/srv.*` were removed. Full suite: 91 tests OK.
**Task state**: 2.2, 2.3, 3.1, 3.2 were ticked by the architect after the subagent reports were lost to the interruption. Evidence: the full suite passes and the lift route calls `signups.fill_open_seats_for_volunteer` inside one `db.tx`. The 3.2 static path traversal check moves into task 4.1 (test 7).

## 2026-12-07 — Security review cycle 1 fixes (Fix Group 4) and review cycle counting
**Context**: Security review cycle 1 FAIL with three Warnings: W1 UNC path reachable through `/static///host/share/x`, W2 no `Host` header check (DNS rebinding against header-only identity), W3 `--reset` deleted the DB before the listening socket was bound.
**Decision**: W1: strict allow-list regex on the static path before any `Path` call. W2: reject any request whose Host is not `localhost` or an IP literal (403 `BAD_HOST`). W3: `--reset` binds the socket first, renames the DB to `<name>.bak-<timestamp>` (siblings `<name>.bak-<timestamp>-wal/-shm`, so a backup copy opens correctly in SQLite), refuses non-SQLite files, never deletes. This supersedes the earlier "`--reset` deletes the DB file" wording in task 3.2 and in the spec; the README must say "backed up".
**Review counting**: the general review passed in cycle 3 before the security fixes existed. The security fixes touch `server.py`, `app.py` and tests, so they get their own delta review as review cycle 1 of Fix Group 4 (not cycle 4 of Group 5), followed by security review cycle 2.
**Not fixed, tracked as Suggestions**: socket timeout and slow-client exhaustion, `signups.cancel` id probing, log control characters, backup clean-up. The README must state: the identity dropdown is not authentication; binding to `0.0.0.0` gives LAN users captain rights; `/api/identities` is public; personal data stays out of git.

## 2026-12-07 — ResetTests rewritten (intentional), reviewer warning 3
**Context**: Review (Fix Group 4, cycle 1) asked what happened to one of the three old `ResetTests`.
**Decision**: The three old tests asserted that `main` deletes the DB, its `-wal` and `-shm` files, and prints a notice (delete with files present, notice without a DB, failure of a delete returns 1 and does not run the server). Deleting moved out of `app.main`. They are replaced by two `ResetTests` (flag passed through as `reset=True` and `main` deletes nothing; `ResetRefused` gives exit 1 with the message) plus six `ResetServerTests` against the real `make_server` that cover backup, busy port, non-SQLite refusal, no DB, `-wal`/`-shm` moved together, and rename rollback. Net coverage of the reset behaviour is larger, not smaller.

## 2026-12-07 — Correction: switching to raw absence counting is NOT a one-line change
**Context**: The earlier entry "Absence counting de-duplicates identical records" and spec.md say switching to raw counting is a one-line change in `rules.py`. The docs task found this is wrong. De-duplication happens when seeding (`vsched/seed.py` around lines 75-79 drops repeated records and logs `duplicate_attendance`), and `vsched/db.py:46` has `UNIQUE(date, slot, volunteer_id)` on `attendance`, which would reject the copies anyway. `rules.absences()` only counts stored rows.
**Decision**: The README states the real procedure (seed change, drop the UNIQUE constraint, then `--reset`) and that raw counting would also add 3.5 h each for the duplicate attended rows A106 (V023) and A107 (V001) in the hours report. `SUSPEND_THRESHOLD` stays the single place for the threshold number. The earlier decision text is superseded by this entry; spec.md is left as written and this entry is the correction of record.
**Effect on the user hand-off**: do not promise a one-line switch.

## 2026-12-08 — User approves node --check and the Playwright smoke test (task 4.2)
**Decision**: The user approved running `node --check static/app.js` (done: exit 0) and trying the Playwright test. Playwright 1.64.1 is pinned (released 2026-10-14; bundled Chromium revision 1248 matches the cached `chromium-1248`; 1.65.x needs revision 1255 which is not cached and is not downloaded). Installed under `.tmp-verify/` only.
**Run design**: the server stays in the Python process (in-process thread); a Python launcher runs Node as a foreground child with `subprocess.run`, no background or hidden process, no shell redirection. This keeps the process pattern different from the one that preceded the 2026-12-07 alert. Playwright's bundled headless Chromium only, no `channel`, no installed Chrome/Edge (browser-usage.md exception not needed).
**Stop rule**: if Cortex XDR alerts again, stop at once, do not retry, report to the architect.

## 2026-12-08 — Smoke test results and the static/ changes it caused (task 4.2, F6.1, F7.1)
**Result**: Playwright 1.64.1, bundled headless Chromium 1248, server in-process, foreground only. Final run: 6 PASS, 0 FAIL, 1 SKIP (6b: no two shifts share a date and slot, so the 時段衝突不可報 chip is not exercised in a browser). No Cortex XDR alert reported during these runs.
**static/ changes made because of defects the test found** (each one recorded as task 4.2 requires):
- `static/app.js` line 396: overview table region label 班別總覽 -> 班別明細. Reason: two landmarks with the same accessible name (section heading and table wrapper).
- `static/style.css` (about lines 189-194): `.table-wrap table { min-width: 42rem }`, `overflow-wrap: break-word` instead of `anywhere`, `white-space: nowrap` on table headers and the first two columns. Reason: at 375 px the tables compressed, dates and times broke across lines; now they scroll inside their own focusable region.
**UI wording**: the UI has no 可報名 chip. An open shift shows only the 報名 button. The spec's "可報名" is description wording; tests and README say so.
**Not covered by any automated test**: the 時段衝突不可報 chip path (needs two shifts with the same date and slot), Excel opening of the CSV exports, other devices and LAN.
