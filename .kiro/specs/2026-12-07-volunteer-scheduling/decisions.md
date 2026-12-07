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
