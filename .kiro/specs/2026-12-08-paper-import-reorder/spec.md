# 紙本匯入後重新排序與分配名額 (US-4 reorder)

Source: PM/隊長 instruction in the conversation of 2026-12-08, resolving open question PM-F1 of `.kiro/specs/2026-12-08-pm-feedback-round1/` (option a: strict registration-time order). Base specs: `.kiro/specs/2026-12-07-volunteer-scheduling/spec.md` ("Paper import") and `.kiro/specs/2026-12-08-pm-feedback-round1/spec.md` (D1 start-time rule).

## Context
Today `importer.import_paper` pushes every paper row through `signups.sign_up`. A paper row arriving after a shift is already full of online confirmations becomes a waitlist entry, even if its 登記時間 is earlier than some confirmed online sign-ups. The captain's requirement: people who registered on paper in the volunteer room earlier must not lose their seat to people who signed up online later. Therefore an import must **re-rank the whole shift**, not just append.

## Requirement (as given)
When the captain runs the paper import:
1. **Re-sort**: for each affected shift, put the shift's existing online sign-ups and the imported paper sign-ups together and sort them all by 登記時間, earliest first.
2. **Re-assign seats**: in that order, the first N (N = the shift's capacity) are 成功 (confirmed); the (N+1)-th and later are 候補 (waitlist).
3. **Consequence accepted by the captain**: an online volunteer who was confirmed may be moved to the waitlist because their registration time is later than a paper entry.

## Decisions

### R1 Rebalance function
New `signups.rebalance_shift(conn, shift_id, *, now=None) -> dict` in `vsched/signups.py`, called inside the caller's transaction (`db.tx` is nested-safe):
- Collect the shift's **active** signups (`confirmed` and `waitlist`; cancelled are ignored), ordered by `(created_at, id)` (same ordering as the waitlist rank everywhere else; `created_at` is `YYYY-MM-DD HH:MM:SS`).
- **Suspended volunteers** (assumption A8): a suspended volunteer's signup that is currently `confirmed` keeps its seat and occupies one of the N seats; a suspended volunteer's `waitlist` signup stays on the waitlist and is never promoted (the existing "skip suspended on promotion" rule). The remaining seats `N - occupied` go to the non-suspended signups in time order.
- Everyone else: the first `remaining` (in time order) are `confirmed`, the rest `waitlist`.
- Only rows whose status changes are updated. `waitlist -> confirmed` sets `promoted_at = now`; `confirmed -> waitlist` sets `promoted_at = NULL`. `created_at` is never changed.
- Returns `{"demoted": [...], "moved_up": [...]}`. Each entry: `{signup_id, volunteer_id, name, shift_id, from, to, position}` where `position` is the 1-based waitlist rank after the rebalance for demoted entries (null for moved-up).
- Idempotent: running it twice changes nothing the second time.
- Ties: equal `created_at` is broken by `id` (the earlier-inserted row wins). Paper rows are inserted after existing online rows, so on an exact tie the online entry keeps priority (documented, assumption A9).
- No schema change (no `demoted_at` column): existing databases need no migration. The record of who was demoted lives in the import report.

### R2 Import integration (`importer.import_paper`)
- Every row still goes through `signups.sign_up(..., source="paper", created_at=登記時間+":00")` first, so all validation rules (unknown volunteer/shift, suspended, duplicate, slot conflict) are unchanged and rejected rows store nothing.
- After the loop, for each distinct shift that received at least one accepted paper row, call `rebalance_shift` (inside the same transaction as the import; the whole import stays atomic).
- **Ended shifts are not rebalanced** (assumption A7): if the shift's start time has passed on the server clock, the paper row keeps the status `sign_up` gave it and nobody is demoted (demoting a volunteer after the shift started would contradict the real attendance). The shift id is listed in `not_rebalanced`. `import_paper` gets a `clock=None` parameter (same contract as D2: zero-argument callable returning `YYYY-MM-DD HH:MM:SS`, default `db.now_str`), and the server passes its clock.
- **Report counts use final statuses**: `confirmed` and `waitlist` count this import's accepted paper rows by their status AFTER the rebalance (a paper row that `sign_up` first waitlisted can end up confirmed). `accepted`, `total` and `rejected` are unchanged in meaning.
- New report keys: `demoted` (list from `rebalance_shift`, all shifts), `moved_up` (existing waitlisted online volunteers who moved up, normally empty), `not_rebalanced` (list of shift ids), `demoted_count`. `paper_imports.report_json` stores them; the import history list also exposes `demoted_count` (read from the stored report; old rows without the key give 0).
- Re-importing the same file: every row is a duplicate, no shift receives an accepted row, so no rebalance runs and nothing changes.
- Acceptance numbers on a fresh seeded database must NOT change: `total=32, accepted=28, confirmed=24, waitlist=4, rejected rows [11, 18, 19, 20]`, `demoted=[]`, S001 waitlist order V005, V006, V007, V008, S003 4 confirmed and 0 waitlist.

### R3 What the captain and volunteers see
- No automatic notification (PM decision). The demoted volunteer sees the new status (候補第N位) the next time the page loads; the captain must be told who was affected. Therefore the captain's import result screen shows a table 「被擠到候補的志工」 (shift, volunteer, new waitlist position) with the note 「系統不會自動通知，請聯絡這些志工」, and the same list is part of the stored report (visible later in the import history detail if the UI shows it).
- The captain's shift roster and the volunteer's own list already read statuses from the database, so they update without further change.

### R4 Unchanged
Online sign-up and cancel/promotion rules, waitlist ordering rule `(created_at, id)`, suspension, start-time rule (volunteers only), CSV exports.

## Assumptions to confirm with the PM (defaults apply until answered)
- A6 **Same volunteer on paper and online for the same shift**: still rejected as `DUPLICATE_SIGNUP` (the online registration and its time stay). Alternative: keep whichever registration is earlier.
- A7 Ended shifts are not rebalanced (above).
- A8 A suspended volunteer's existing confirmed seat is kept; a suspended waitlister is never promoted.
- A9 Exact-second ties: the earlier-inserted (online) signup wins.
- A10 Only the paper import re-ranks. Online sign-ups never displace anyone (their time is always later than all existing rows).

## Constraints
- Python standard library only; SQL with `?` placeholders; one transaction for the whole import; docstrings on new public functions.
- `static/` rules: DOM via `textContent`/`createElement`, no `http(s)://`, every file under 700 lines (`app.js` 651, `ui.js` 72), no inline script (CSP).
- Cortex XDR rules from `.kiro/specs/2026-12-07-volunteer-scheduling/tasks.md` Global rules still apply: foreground commands only, no hidden/background/detached processes, no `Start-Process`/`cmd /c`/`Popen`, servers only in-process in Python tests. Node + Playwright (pinned 1.64.1 in git-ignored `.tmp-verify/`, bundled headless Chromium) only in task 2.1, already approved by the user for this project.
- Do not open, modify or delete `var/volunteer.db` (the user's data).
- Max 3 review cycles per group.

## Risks
- A confirmed volunteer silently loses a seat. Mitigation: the captain's result table, the stored report, and the volunteer's own screen. The PM accepted this trade-off explicitly.
- Real-clock vs registration-time: online `created_at` comes from the server clock, paper `登記時間` is typed by hand; a wrong date typed on paper reorders people. The importer already rejects bad formats (`INVALID_ROW`) but cannot detect a plausible wrong date.
- Large imports touch many shifts; everything runs in one `BEGIN IMMEDIATE` transaction, as before.
