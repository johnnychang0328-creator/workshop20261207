# PM 回覆第一輪：規則調整 (PM feedback round 1)

Source: `pm回覆.txt` (PM answers to `.kiro/specs/2026-12-07-volunteer-scheduling/prd/pm-open-questions.md`). Previous spec: `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` (complete, committed as `7e04c92`). This spec only describes the deltas.

## Context
The PM answered nine questions. Six answers match the shipped behaviour and need no code change (listed below). Three change behaviour, one is ambiguous and is parked as an open question.

### Answers that need no change (verified against the code)
| PM answer | Current behaviour |
|---|---|
| Attendance only comes from `data/attendance_nov.json`; only 出席/缺席; no 請假/遲到/早退 | Same. No attendance entry screen. |
| Suspension looks at November only, manual lift with reason, de-duplicate same person/date/slot | Same (`rules.py`, `seed.py`). V010 not suspended, V011 suspended, import 28/24/4/4. |
| No automatic notifications | Same. |
| No real login | Same (dropdown identity). README already warns not to expose it. |
| Volunteers do not see their own suspension; it appears only when they try to sign up, with the November absence dates; captain sees a suspension list / flags | Same (`SUSPENDED` message; 「志工與停權」 tab). |
| 3.5 h per slot, only 出席, de-duplicate | Same. |

### Answers that change behaviour
1. **Start-time deadline** (PM Q: 報名與取消的截止時間).
2. **Unknown volunteers in attendance are listed in the hours report** instead of being dropped (PM Q: 服務時數怎麼算).
3. **Hours export column names** follow the PM's wording (PM Q: 匯出報表的格式與欄位).

### Open question (not implemented)
**PM-F1** "系統不分線上或紙本，誰的登記時間早，誰就優先佔到名額." Today a paper row imported after a shift is already full of online confirmations goes to the waitlist, even if its 登記時間 is earlier than some confirmed online sign-ups (waitlist order is by time, but confirmed seats are not taken away). Taking a confirmed seat away from an online volunteer (who was told 已確認, and gets no notification) is a different rule with real consequences. Default until the PM answers: **no change**. The sample import on a fresh database already gives the time-ordered result 28/24/4/4.

## Decisions

### D1 Start-time deadline for volunteers
- A shift **starts** at the start time in its slot string on its date (`上午 08:30–12:00` starts 08:30, `下午 13:30–17:00` starts 13:30), local time. A shift has **ended** (用語：已結束) when `now >= start` (at exactly the start time it is already ended; "開始時間前皆可" means strictly before).
- When the acting role is `volunteer`: sign-up and cancel on an ended shift are rejected with `RuleError("SHIFT_STARTED", ..., 409)`. Messages: `班別已開始，無法報名` and `班別已開始，無法取消`.
- Captain actions (proxy sign-up, proxy cancel) and the paper import are NOT restricted (assumption A1, to be confirmed by the PM: the PM wrote "志工端").
- Waitlist promotion after a captain cancel is unchanged (assumption A2).
- Validation order in `sign_up`: UNKNOWN_VOLUNTEER, UNKNOWN_SHIFT, **SHIFT_STARTED**, SUSPENDED, DUPLICATE_SIGNUP, SLOT_CONFLICT, capacity. In `cancel`: existing checks first, then SHIFT_STARTED.
- The volunteer UI shows an `已結束` chip (symbol + text) on ended shifts and no 報名 / 取消 / 排候補 buttons. A volunteer's own status chip (已報名 / 候補第N位) stays visible. The 「我的報名」 list shows no 取消 button for ended shifts.
- Server-side enforcement is the rule; the UI hiding is only convenience.

### D2 Clock injection (needed so tests do not depend on today's date)
Shift dates in the sample data are 2026-12-14 to 2026-12-27, so any test or demo run after 2026-12-14 would fail without an injectable clock.
- `signups.sign_up(..., enforce_start: bool = False, clock=None)` and `signups.cancel(..., enforce_start: bool = False, clock=None)`. `clock` is a zero-argument callable returning `"YYYY-MM-DD HH:MM:SS"`; default `db.now_str`. The clock is called INSIDE the write transaction (keeps the F1.1 invariant: one value is used for both `created_at` and the deadline check). A caller-supplied `created_at` is still stored unchanged.
- `signups.list_shifts_for_volunteer(conn, volunteer_id, clock=None)` and `signups.list_for_volunteer(conn, volunteer_id, clock=None)` add `ended: bool` to every shift/signup item. `/api/shifts` adds `ended` for every role.
- `server.make_server(host, port, db_path, data_dir=None, reset=False, clock=None)`: the clock is stored on the server object and passed to the domain functions; `run()` uses the real clock. The handler passes `enforce_start=(role == "volunteer")`.
- Existing tests that act as a volunteer on 2026-12 shifts must pass a fixed clock (default in the test helpers: `2026-12-08 10:00:00`) so they stay green after 2026-12-14.
- Production (`python app.py`) always uses the real local clock.

### D3 Unknown volunteers in the hours report
- Attendance rows whose volunteer id is not in `volunteers.json` (today: A108, V031, 缺席 2026-11-18) are kept in a new table `attendance_unknown(id TEXT PRIMARY KEY, date TEXT NOT NULL, slot TEXT NOT NULL, volunteer_id TEXT NOT NULL, result TEXT NOT NULL CHECK(result IN ('出席','缺席')), UNIQUE(date, slot, volunteer_id))`. The `data_issues` row (kind `unknown_volunteer`) is still written, so `data_issues` stays at 4 rows and `attendance` at 104 rows.
- De-duplication is the same as for known volunteers: first record per (date, slot, volunteer) wins; later copies go to `data_issues` as `duplicate_attendance`.
- Existing databases: `seed_if_empty` stays a no-op for the main data, but it calls an idempotent `ensure_unknown_attendance(conn, data_dir)` on every start that inserts missing unknown rows (`INSERT OR IGNORE`). `init_schema` creates the table with `IF NOT EXISTS`. The `--reset` backup flow is not needed for this change.
- `reports.hours_report(conn, month=None)` returns, besides `rows` and `totals`, a list `unknown`: `[{volunteer_id, name: "未知志工", team: "", attended, absent, hours}]`, one entry per unknown id, sorted by id, same 3.5 h rule, same optional month filter. `totals` stays roster-only (assumption A3).
- Hours CSV order: roster rows, the 合計 row (roster only), then unknown rows with 姓名 `未知志工（不在名冊）`.
- The captain's hours panel shows the unknown rows in the same table after the totals, with a short note 「以下志工編號不在名冊中，請確認」.
- The `skipped_slots` behaviour is unchanged.

### D4 Hours export column names
Hours CSV header becomes `編號, 姓名, 隊伍, 出席次數, 缺席次數, 服務時數` (was `志工編號, 姓名, 隊別, 出席次數, 缺席次數, 服務時數`). The PM listed 編號, 姓名, 隊伍, 次數, 時數 as fields that must be included; the extra 缺席次數 column stays because without it an unknown volunteer with only an absence (V031) would show as 0 / 0 (assumption A4: 次數 = 出席次數). The signups export already contains 日期, 班別, 志工, 狀態 and is unchanged.

## Assumptions to confirm with the PM
- A1 Captain proxy actions and the paper import are not blocked by the start time.
- A2 A waitlisted volunteer may still be promoted after the shift started when a captain cancels late.
- A3 The 合計 row covers roster volunteers only; unknown ids are listed separately.
- A4 "次數" means 出席次數; 缺席次數 stays as an extra column.
- A5 The "志工匯出" in the PM's text is the per-volunteer hours export, which only the captain can download in this system.
- PM-F1 above.

## Constraints
- Python standard library only; SQL with `?` placeholders; DOM via `textContent`/`createElement`; no `http(s)://` in `static/`; `static/app.js` stays under 700 lines (currently 698: extract helpers or shorten to make room, do not exceed).
- Test command: `python -X utf8 -m unittest discover -s tests -t . -v` (157 tests today; the count will grow).
- Cortex XDR rules from `.kiro/specs/2026-12-07-volunteer-scheduling/tasks.md` Global rules still apply: foreground commands only; no hidden/background/detached processes; no `Start-Process`/`cmd /c`; servers only in-process inside Python. Node + Playwright (bundled headless Chromium, `.tmp-verify/`, pinned 1.64.1) are allowed ONLY for the smoke-test task, which the user already approved for this project; stop and report on any security prompt or alert.
- Max 3 review cycles per group.

## Risks
- Time handling: a naive local clock string is compared lexicographically with `YYYY-MM-DD HH:MM:00`; correct only because both use the same fixed-width format. Tests cover the boundary (one second before and exactly at start).
- Existing tests and the UI smoke test rely on 2026-12-14 shifts being open; they need the injected clock (D2).
- The 700-line limit of `static/app.js` is tight.
- PM-F1 may later require a displacement rule and a visible status change for demoted volunteers; this spec does not prepare for it.
