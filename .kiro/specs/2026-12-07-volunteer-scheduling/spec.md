# 志工排班系統 (Volunteer Scheduling)

Source of requirements: `需求文檔.txt` (interview + PM spec). Research notes: `docs/tech.md`.

## Context
A hospital volunteer team schedules shifts on paper. The captain phones 40-50 people per period, over-booking and silent cancellations leave shifts overfull or empty, and attendance hours are tallied by hand. We build a small offline web app so volunteers sign up and cancel online, the captain sees shortages at a glance, paper records can be batch-imported, absences trigger suspension, and service hours are computed.

## Decision
- **Stack**: Python 3.11+ standard library only (`http.server`, `sqlite3`, `csv`, `unittest`). One command: `python app.py`. Rejected: Flask/FastAPI (needs `pip install`, breaks "one command" on an offline machine), Node (no advantage here).
- **Frontend**: static HTML/CSS/vanilla JS in `static/`. No CDN, no external fonts, no external URLs anywhere.
- **Persistence**: SQLite file at `var/volunteer.db` (override with `--db` or env `VSCHED_DB`). Seeded once from `data/` on first start.
- **Identity**: dropdown (志工 list + 隊長). The browser sends `X-Role` and `X-Volunteer-Id` headers. This is a UI convenience required by the PM spec, not security.
- **Suspension is derived, not stored.** A volunteer is suspended iff they have ≥2 distinct absence events in `attendance` and no row in `suspension_lifts`. Lifts are append-only.
- **Absence counting de-duplicates** records with the same (date, slot, volunteer). See `decisions.md`.
- **No auto-open of a browser.** `python app.py` prints the URL. `--open` opts in.

## Constraints
- Zero third-party packages. Do not create `requirements.txt`, `package.json` or a venv for the product.
- Offline: the string `http://` or `https://` must not appear anywhere in `static/` (grep returns nothing). No `<script src=`, `<link href=` or `@import` to anything outside `/static`.
- All writes that check capacity run inside `BEGIN IMMEDIATE`.
- All SQL uses `?` placeholders.
- All user-supplied text rendered in the UI via `textContent` (never `innerHTML` with data).
- CSV exports: UTF-8 with BOM; cells starting with `=`, `+`, `-`, `@` get a leading `'`.
- Request body limit 1 MB. Static file serving restricted to `static/` (no path traversal).
- Bind `127.0.0.1` by default.
- Max 3 review cycles per group; escalate to user after the third FAIL.
- Browser rule: never launch installed Chrome/Edge. Use Playwright bundled Chromium, headless, no `channel` (see `.kiro/steering/browser-usage.md`).

## Business rules

### Sign-up (`signups.sign_up`)
Validation order; the first failure wins:
1. `UNKNOWN_VOLUNTEER` (404) volunteer id not in roster.
2. `UNKNOWN_SHIFT` (404) shift id not in shifts.
3. `SUSPENDED` (403) volunteer is suspended. `detail.absences` = `[{date, slot}]` sorted by date. Message must list the concrete dates, for example: `志工11（虛構）因缺席紀錄過多已被停權，無法報名。缺席日期：2026-11-03 上午 08:30–12:00、2026-11-04 下午 13:30–17:00`.
4. `DUPLICATE_SIGNUP` (409) the volunteer already has an active (confirmed or waitlist) signup for this shift.
5. `SLOT_CONFLICT` (409) the volunteer has an active signup for a different shift with the same date and the same slot.
6. Capacity: if confirmed count < capacity then `confirmed`, else `waitlist`.

Signups store `created_at` as `YYYY-MM-DD HH:MM:SS` local time. Ordering for waitlist and for paper import is `(created_at, id)`.

### Cancel (`signups.cancel`)
- Owner or captain may cancel. A volunteer cancelling someone else's signup gets 403.
- Cancelling an already cancelled signup: `ALREADY_CANCELLED` (409).
- If the cancelled signup was `confirmed`, promote the earliest waitlisted signup of the same shift (by `(created_at, id)`) whose volunteer is not suspended: set `status='confirmed'`, `promoted_at=now`. Return the promoted signup (or `null`).
- Cancelling a `waitlist` signup promotes nobody.
- After cancellation, the volunteer may sign up for the same shift again (new row, partial unique index allows it).

### Suspension (`rules`)
- `absences(conn, volunteer_id)` returns rows with `result='缺席'`, sorted by date then slot.
- `suspension_status(conn, volunteer_id)` returns `{suspended: bool, absence_count: int, absences: [{date, slot}], lift: null | {reason, lifted_by, lifted_at}}`. `suspended = absence_count >= 2 and lift is null`. `SUSPEND_THRESHOLD = 2` is a single module constant.
- `lift_suspension(conn, volunteer_id, reason, lifted_by)`: reason is required, non-blank after trimming (else `BAD_REQUEST` 400). Volunteer not suspended (including already lifted) gives `NOT_SUSPENDED` (409). Inserts a `suspension_lifts` row; rows are never updated or deleted.
- Lifting does not delete or alter attendance records.
- Existing active signups of a newly suspended volunteer are left as they are and flagged in the captain overview (`suspended_signups`). Nothing auto-cancels them.

### Hours (`reports.hours_report`)
- Duration of a slot is parsed from the slot string: `上午 08:30–12:00` = 3.5 h, `下午 13:30–17:00` = 3.5 h. Unparseable slot raises `ValueError` at seed time and is recorded in `data_issues` instead of being inserted.
- Per volunteer: `attended` (count of `出席`), `absent` (count of `缺席`), `hours = sum of durations of 出席 records`. Absence earns 0.
- Optional `month='YYYY-MM'` filter on `attendance.date`.
- All 30 roster volunteers appear, even with 0 hours. A totals row is added in the CSV export, not in the JSON list (JSON carries `totals` separately).

### Paper import (`importer.import_paper`)
- Input: CSV text with header `列號,志工編號,班別編號,登記時間` (BOM tolerated). Missing columns give `BAD_CSV` (400).
- Rows are applied in order of `(登記時間, 列號)` through the same `sign_up` function with `source='paper'` and `created_at = 登記時間 + ":00"`. No separate rule path.
- A row that fails a rule is rejected, not stored, and reported with its original `列號`. Extra code `INVALID_ROW` for blank fields or a bad time format.
- Single transaction for the whole file. Report is stored in `paper_imports`.
- Report shape: `{import_id, total, accepted, confirmed, waitlist, rejected: [{row, volunteer_id, shift_id, code, message}]}`.
- **Expected result for `data/paper_signups.csv` on a freshly seeded database** (used as an acceptance test): `total=32, accepted=28, confirmed=24, waitlist=4, rejected=4` with rejected rows exactly: 11 (`SUSPENDED`, V011), 18 (`DUPLICATE_SIGNUP`, V001/S001), 19 (`UNKNOWN_VOLUNTEER`, V031), 20 (`UNKNOWN_SHIFT`, S027). Waitlist = four of S001's volunteers: V005, V006, V007, V008 in that order. V010 is accepted (1 absence after de-dup).
- Re-importing the same file rejects all 32 rows (29 `DUPLICATE_SIGNUP`, plus 11 `SUSPENDED`, 19 `UNKNOWN_VOLUNTEER`, 20 `UNKNOWN_SHIFT`) and changes nothing. Row 18 is a duplicate on the first run too, so it is one of the 29.

### Captain overview (`reports.overview`)
Per shift: `id, date, slot, post, capacity, min_people, confirmed, waitlist, open_seats (= max(0, capacity - confirmed)), shortage (= max(0, min_people - confirmed)), state`. `state` is `short` if `confirmed < min_people`, else `full` if `confirmed >= capacity`, else `ok`. Plus `suspended_signups` = list of active signups held by suspended volunteers. `only_short=True` returns only `short` shifts. Summary: counts of short/ok/full shifts.

## Data model (SQLite)
```
volunteers(id TEXT PK, name TEXT NOT NULL, team TEXT NOT NULL)
shifts(id TEXT PK, date TEXT NOT NULL, slot TEXT NOT NULL, post TEXT NOT NULL,
       capacity INTEGER NOT NULL CHECK(capacity>0), min_people INTEGER NOT NULL CHECK(min_people>=0))
signups(id INTEGER PK AUTOINCREMENT, volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
        shift_id TEXT NOT NULL REFERENCES shifts(id),
        status TEXT NOT NULL CHECK(status IN ('confirmed','waitlist','cancelled')),
        source TEXT NOT NULL CHECK(source IN ('web','captain','paper')),
        created_at TEXT NOT NULL, cancelled_at TEXT, cancelled_by TEXT, promoted_at TEXT)
  UNIQUE INDEX ux_signups_active ON signups(volunteer_id, shift_id) WHERE status != 'cancelled'
attendance(id TEXT PK, date TEXT NOT NULL, slot TEXT NOT NULL,
           volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
           result TEXT NOT NULL CHECK(result IN ('出席','缺席')),
           UNIQUE(date, slot, volunteer_id))
suspension_lifts(id INTEGER PK AUTOINCREMENT, volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
                 reason TEXT NOT NULL CHECK(length(trim(reason))>0), lifted_by TEXT NOT NULL, lifted_at TEXT NOT NULL)
paper_imports(id INTEGER PK AUTOINCREMENT, imported_at TEXT NOT NULL, imported_by TEXT NOT NULL,
              total INTEGER NOT NULL, accepted INTEGER NOT NULL, rejected INTEGER NOT NULL, report_json TEXT NOT NULL)
data_issues(id INTEGER PK AUTOINCREMENT, source TEXT NOT NULL, ref TEXT NOT NULL, kind TEXT NOT NULL,
            detail TEXT NOT NULL, created_at TEXT NOT NULL)
meta(key TEXT PK, value TEXT NOT NULL)   -- 'seeded' = 'YYYY-MM-DD HH:MM:SS'
```

### Seed (`seed.seed_if_empty(conn, data_dir)`)
Runs only when `meta.seeded` is absent. Loads volunteers, shifts, attendance in one transaction. Attendance: first record of each (date, slot, volunteer) wins; later copies go to `data_issues` with kind `duplicate_attendance` (A105, A106, A107). A record whose volunteer is not in the roster (A108/V031) goes to `data_issues` with kind `unknown_volunteer`. Result after seeding: 30 volunteers, 26 shifts, 104 attendance rows, 4 data_issues. Paper signups are NOT auto-imported.

## Module layout
```
app.py                 entry point (argparse: --host --port --db --open --reset)
vsched/__init__.py
vsched/db.py           connect(path) -> sqlite3.Connection; init_schema(conn); tx(conn) context manager (BEGIN IMMEDIATE/COMMIT/ROLLBACK)
vsched/seed.py         seed_if_empty(conn, data_dir) -> dict counts
vsched/errors.py       class RuleError(Exception): code, message, status, detail
vsched/rules.py        SUSPEND_THRESHOLD, absences, suspension_status, lift_suspension, list_volunteers_with_status
vsched/signups.py      sign_up, cancel, list_for_volunteer, list_shifts_for_volunteer
vsched/reports.py      parse_slot_hours, overview, roster, hours_report, to_csv, signups_export_rows
vsched/importer.py     import_paper
vsched/server.py       handler + routing + static serving
static/index.html, static/app.js, static/style.css
tests/                 helpers.py, test_seed.py, test_rules.py, test_signups.py, test_reports.py, test_importer.py, test_http_e2e.py
var/                   runtime db (gitignored / not shipped)
```
Function signatures (all take an open `sqlite3.Connection` first; times default to local now, injectable via `now=` kwarg for tests):
```
signups.sign_up(conn, volunteer_id, shift_id, *, source, created_at=None) -> dict   # {id, status, position|None, ...}
signups.cancel(conn, signup_id, *, actor_role, actor_id, now=None) -> dict          # {cancelled: {...}, promoted: {...}|None}
rules.suspension_status(conn, volunteer_id) -> dict
rules.lift_suspension(conn, volunteer_id, reason, lifted_by, now=None) -> dict
reports.overview(conn, only_short=False) -> dict
reports.hours_report(conn, month=None) -> dict   # {rows: [...], totals: {...}}
importer.import_paper(conn, csv_text, *, imported_by, now=None) -> dict
```
`RuleError` instances are raised for every rule failure; the HTTP layer maps `status` and returns the error JSON.

## HTTP API
All JSON UTF-8. Errors: `{"error": {"code": "...", "message": "...", "detail": {...}}}`.
Auth headers: `X-Role: volunteer|captain`, `X-Volunteer-Id: Vxxx` (required when role is volunteer). Missing/invalid gives 401 `UNAUTHENTICATED`; a volunteer calling a captain endpoint gives 403 `FORBIDDEN`.

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/api/identities` | none | `{volunteers:[{id,name,team}], roles:["volunteer","captain"]}` |
| GET | `/api/shifts` | any | all shifts with `confirmed, waitlist, open_seats` and, for a volunteer, `my: {signup_id,status,position}|null` |
| POST | `/api/signups` | any | body `{volunteer_id, shift_id}`. Volunteer: `volunteer_id` must equal own id (else 403). Captain: any id, `source='captain'`. 201 `{id,status,position}` |
| POST | `/api/signups/{id}/cancel` | any | 200 `{cancelled, promoted}` |
| GET | `/api/my/signups` | volunteer | active signups with shift info and waitlist position |
| GET | `/api/captain/overview?only_short=1` | captain | per `reports.overview` |
| GET | `/api/captain/shifts/{id}/roster` | captain | confirmed + waitlist lists |
| GET | `/api/captain/volunteers` | captain | roster with `suspension_status` and lift history |
| POST | `/api/captain/suspensions/{vid}/lift` | captain | body `{reason}` |
| GET | `/api/captain/hours?month=2026-11` | captain | hours report |
| POST | `/api/captain/import/paper` | captain | body raw CSV text (`Content-Type: text/csv`) |
| POST | `/api/captain/import/paper/sample` | captain | imports `data/paper_signups.csv` from disk |
| GET | `/api/captain/import/history` | captain | past imports (without full report) |
| GET | `/api/captain/data-issues` | captain | `data_issues` rows |
| GET | `/api/captain/export/overview.csv` `/signups.csv` `/hours.csv` | captain | `Content-Disposition: attachment` |

`/` serves `static/index.html`; `/static/<file>` serves from `static/` only.

## UI (Traditional Chinese, large type for older volunteers)
- Top bar: title + 「目前身分」dropdown (30 volunteers + 隊長). Choice persisted in `localStorage` key `vsched.identity`.
- Base font ≥ 18 px, buttons ≥ 44 px tall, status never conveyed by colour alone (text label plus icon character). WCAG AA contrast.
- **Volunteer view**: shift list grouped by date, showing post, slot, `已報 x/容量`, my status chip (已報名 / 候補第N位 / 額滿 / 時段衝突不可報); 報名 and 取消 buttons; a 我的報名 panel. Error messages from the API are shown verbatim in an alert region (suspension message lists the dates).
- **Captain view**: tabs 總覽 | 志工與停權 | 紙本匯入 | 時數報表 | 匯出.
  - 總覽: table of shifts, shortage rows highlighted with text 「缺 N 人」, filter 「只看人手不足」, summary counts, flagged suspended signups, row click shows roster, and a form to sign someone up on behalf of a volunteer (代為報名), plus cancel buttons.
  - 志工與停權: each volunteer with state; suspended ones show absence dates and a 解除停權 button that requires a reason; lift history list.
  - 紙本匯入: file picker + 「匯入示範資料」 button; result panel with counts and a table of rejected rows with the reason; data-issues list.
  - 時數報表: table with month filter. 匯出: three download links.

## Risks
- **Absence rule reading**: the PM said "2 or more 缺席 records". Identical duplicate records are one event; counting them raw would suspend V010 wrongly. Mitigation: one constant and one function; documented in `decisions.md`; user told.
- **Concurrency**: two simultaneous sign-ups for the last seat. Mitigation: `BEGIN IMMEDIATE`, plus a test that fires parallel requests.
- **Frontend wiring with no browser tests by default**: Mitigation: Group 4 UI smoke with Playwright bundled Chromium; if the Playwright package cannot be obtained offline, the task is marked `[!]` and the architect asks the user.
- **Time zone / clock**: signups use server local time. Tests inject `now`.

## Review limits
Maximum 3 review cycles per group. Security review follows review PASS.
