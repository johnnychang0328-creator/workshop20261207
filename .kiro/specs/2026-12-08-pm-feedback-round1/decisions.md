# Decisions: PM 回覆第一輪規則調整 (PM feedback round 1)

Spec: `spec.md`. Reviews: `review.md` (general review Cycle 2 PASS), `security-review.md` (Cycle 1 PASS). Source of the PM answers: `pm回覆.txt` (project root). Test count at closure: 200.

## 2026-12-08 — D1 Start-time deadline for volunteers (decided)
**Context**: PM answer on 報名與取消的截止時間: sign-up and cancel allowed before the shift start; after it the volunteer screen shows 已結束 or no buttons.
**Decision**: A shift has ended when `now >= start` (上午 08:30, 下午 13:30, server local time). For role `volunteer` only, sign-up and cancel on an ended shift fail with `SHIFT_STARTED` (409). Enforced in `signups.sign_up` and `signups.cancel`. Captain proxy actions, paper import and waitlist promotion are not restricted (A1, A2, open).
**Rationale**: The server enforces the rule; the hidden buttons are only a convenience. Exactly at the start time the shift is already closed, which matches "開始時間前".

## 2026-12-08 — D2 Injectable clock (decided)
**Context**: Sample shifts are dated 2026-12-14 to 2026-12-27. Tests and the smoke test must not depend on today's date.
**Decision**: `clock` parameter (default `db.now_str`) on `sign_up`, `cancel`, the two volunteer list functions and `make_server`. The clock is read once per call, inside the write transaction, and used for both the deadline check and `created_at`. `enforce_start` comes from the authenticated role only. No request can set the clock; `run()` uses the real clock.
**Rationale**: Keeps the F1.1 invariant (one timestamp per write) and keeps tests stable.

## 2026-12-08 — D3 Unknown volunteers kept and listed (decided)
**Context**: PM answer on 服務時數: unknown volunteer ids "請在報表中另列，不要直接丟棄".
**Decision**: Attendance for ids not in the roster is stored in the new table `attendance_unknown` (same de-duplication as known rows; the `data_issues` row is still written). The hours report returns an `unknown` list, shown after the totals and in the hours CSV after 合計. `totals` covers the roster only (A3). Existing databases receive the missing row on the next start through the idempotent `ensure_unknown_attendance` (`INSERT OR IGNORE`); no `--reset` is needed.
**Rationale**: The PM asked for a separate listing. Keeping the row in a separate table leaves `attendance` at 104 rows and `data_issues` at 4 rows.

## 2026-12-08 — D4 Hours CSV header (decided)
**Context**: PM listed the hours export fields as 編號, 姓名, 隊伍, 次數, 時數.
**Decision**: Header is `編號, 姓名, 隊伍, 出席次數, 缺席次數, 服務時數` (was `志工編號, 姓名, 隊別, ...`). 缺席次數 stays as an extra column (A4).
**Rationale**: Without 缺席次數 an unknown volunteer with only an absence (V031) would show 0 次 and 0 時. The rename is an intended change; any spreadsheet that depends on the old header must be updated.

## 2026-12-08 — PM-F1 Earlier paper registration displacing a confirmed online seat (open, default: no change)
**Context**: PM wrote that the earlier 登記時間 takes the seat. Current behaviour: a paper row imported after the shift is full of confirmed online sign-ups goes to the waitlist, even if its time is earlier. Confirmed sign-ups are not displaced.
**Decision**: No change until the PM answers. Default b (keep the current behaviour). Recommended combination: b and c (import paper before online sign-up opens for that shift).
**Rationale**: Displacing a confirmed online volunteer would silently remove a seat the person was told they had. The PM ruled out automatic notifications (Q5), so the displaced person would learn of it only by reloading the page. The change needs its own spec for displacement and status-change rules.

## Assumptions A1-A5 (open, awaiting PM confirmation)
- **A1** Captain proxy sign-up and cancel and the paper import are not restricted by the start time. Default: not restricted. The PM wrote 「志工端」, so this is an interpretation.
- **A2** A waitlisted volunteer can still be promoted after the shift has started, when a captain cancels a confirmed sign-up or lifts a suspension. Default: promotion allowed.
- **A3** The 合計 row covers roster volunteers only; unknown ids are listed separately. Default: as shipped.
- **A4** 次數 means 出席次數. 缺席次數 stays as an extra column. Default: as shipped.
- **A5** 「志工匯出」 means the per-volunteer hours export. Only the captain can download it in this system. Default: captain only.

## Coder and review resolutions that matter
- `ended` is a top-level field of each item in `/api/shifts` and `/api/my/signups`.
- `signups.cancel` lost its unused `now` parameter and gained `clock`. No caller passed `now`.
- The clock is read once per `sign_up` call, also when the caller supplies `created_at`. The supplied value is stored unchanged.
- The month filter on unknown rows returns an empty list when the month has no unknown record, not a zero row.
- Unknown rows whose slot cannot be parsed go to `skipped_slots`, as known rows do.
- Smoke test: fixed clock `2026-12-14 09:00:00` passed in-process by the launcher. Shifts: S002 (2026-12-14 下午, open) for checks 1 and 2; S003 (2026-12-15 上午, full after the sample import, open) for check 6a; S001 (2026-12-14 上午, ended) for check 7. Check 8 covers the V031 unknown row. Result: 8 PASS, 0 FAIL, 1 SKIP (6b).
- Spec wording "In 「我的報名」 an ended signup shows no 取消 button" is vacuous: that list has never had a 取消 button. The intent holds, because an ended shift has no action in the UI and the server refuses the action with 409. The README states the actual behaviour. Spec and tasks wording left as written (task files are not edited in this task).
- Review Cycle 1 stopped on a blocked command, with four checks not run. Cycle 2 PASS relied on the architect's re-run of those checks on a temporary database; the reviewer re-derived them from code and did not re-run them.

## Review suggestions not fixed
- **Hours table order**: in `static/ui.js` `table()` and `static/app.js` `buildHours`, the unknown-volunteer `tbody` follows `tfoot`. The HTML content model requires `tfoot` last, so the markup is out of order. Chromium renders it, and the rows stay in DOM order under the column headers. Moving the `tbody` before `tfoot` would put 合計 after the unknown rows, which is a product decision.
- **Duplicate CSS rule**: `.row-short td:first-child` appears twice in `static/style.css` (lines 198 and 200). Still present at closure.

## Security review suggestions not fixed (tracked)
- **S1** (informational, base finding S1): the deadline is only as trustworthy as the `X-Role` header. Stated as residual risk 1 in README section 8.
- **S2**: `_is_ended` and `reports.parse_slot_hours` use `\d`, which also matches non-ASCII digits, and do not range-check hour or minute. A malformed slot fails open (the shift stays open). Not reachable over the network; shifts come only from `data/shifts.json`. Hardening: use `[0-9]` or `re.ASCII`, and reject bad slots at seed time.
- **S3**: `ensure_unknown_attendance` takes the roster from `data/volunteers.json`, not from the `volunteers` table. If the two drift, one id can appear in both the roster rows and the unknown rows. Hardening: `SELECT id FROM volunteers`. README section 8 residual 5 describes the current behaviour.
- **S4**: a missing or malformed `volunteers.json` or `attendance_nov.json` stops startup on every run, including for an existing database. It fails closed. `json.JSONDecodeError` and `KeyError` show a traceback instead of the short message. Documented in README section 2 and section 8.
- **S5**: a file with mixed integer and string volunteer ids would make `sorted(unknown_tallies.items())` raise `TypeError`, which returns a 500 on the captain hours screen. File content only, not reachable from the network.

## Verification at closure
- Unit and e2e suite: 200 tests (`python -X utf8 -m unittest discover -s tests -t .`), OK.
- Browser smoke test: 8 PASS, 0 FAIL, 1 SKIP (6b, no two shifts share a date and slot).
