"""Read-only reports: slot hours, captain overview, roster, hours summary, and CSV export."""

from __future__ import annotations

import csv
import io
import re
import sqlite3

from vsched.errors import RuleError

_SLOT_RE = re.compile(r"\S+\s+(\d{2}):(\d{2})[–-](\d{2}):(\d{2})")
_MONTH_RE = re.compile(r"[0-9]{4}-[0-9]{2}")
_FORMULA_PREFIXES = ("=", "+", "-", "@")
_WHITESPACE = " \t\r\n"

OVERVIEW_COLUMNS = [
    ("id", "班別編號"), ("date", "日期"), ("slot", "時段"), ("post", "崗位"),
    ("capacity", "名額"), ("min_people", "最低人數"), ("confirmed", "已確認"),
    ("waitlist", "候補"), ("open_seats", "剩餘名額"), ("shortage", "缺額"),
    ("state_label", "狀態"),
]
SIGNUP_COLUMNS = [
    ("signup_id", "報名編號"), ("shift_id", "班別編號"), ("date", "日期"), ("slot", "時段"),
    ("post", "崗位"), ("volunteer_id", "志工編號"), ("name", "姓名"), ("team", "隊別"),
    ("status_label", "狀態"), ("position", "候補順位"), ("source_label", "來源"),
    ("created_at", "報名時間"),
]
HOURS_COLUMNS = [
    ("volunteer_id", "編號"), ("name", "姓名"), ("team", "隊伍"),
    ("attended", "出席次數"), ("absent", "缺席次數"), ("hours", "服務時數"),
]
UNKNOWN_NAME = "未知志工"
UNKNOWN_CSV_NAME = "未知志工（不在名冊）"
STATE_LABELS = {"short": "人手不足", "ok": "正常", "full": "額滿"}
STATUS_LABELS = {"confirmed": "已確認", "waitlist": "候補"}
SOURCE_LABELS = {"web": "線上", "captain": "隊長代報", "paper": "紙本匯入"}


def parse_slot_hours(slot: str) -> float:
    """Return the length in hours of a slot string such as `上午 08:30–12:00`.

    Raises ValueError when the string does not match the pattern or the end is not after the start.
    """
    match = _SLOT_RE.fullmatch(slot) if isinstance(slot, str) else None
    if match is None:
        raise ValueError(f"unparseable slot: {slot!r}")
    sh, sm, eh, em = (int(group) for group in match.groups())
    if not (sh < 24 and eh < 24 and sm < 60 and em < 60):
        raise ValueError(f"slot time out of range: {slot!r}")
    start = sh * 60 + sm
    end = eh * 60 + em
    if end <= start:
        raise ValueError(f"slot end is not after start: {slot!r}")
    return (end - start) / 60.0


def _state(confirmed: int, min_people: int, capacity: int) -> str:
    if confirmed < min_people:
        return "short"
    if confirmed >= capacity:
        return "full"
    return "ok"


def overview(conn: sqlite3.Connection, only_short: bool = False) -> dict:
    """Return per-shift staffing state, state counts, and active signups held by suspended volunteers.

    `summary` always counts every shift. `only_short=True` filters only the `shifts` list.
    """
    from vsched import rules  # lazy: rules may import other modules that depend on this one

    rows = conn.execute(
        """
        SELECT s.id, s.date, s.slot, s.post, s.capacity, s.min_people,
               COALESCE(SUM(CASE WHEN g.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed,
               COALESCE(SUM(CASE WHEN g.status = 'waitlist' THEN 1 ELSE 0 END), 0) AS waitlist
        FROM shifts s
        LEFT JOIN signups g ON g.shift_id = s.id AND g.status IN ('confirmed', 'waitlist')
        GROUP BY s.id
        ORDER BY s.date, s.slot, s.id
        """
    ).fetchall()

    shifts = []
    summary = {"short": 0, "ok": 0, "full": 0}
    for row in rows:
        confirmed = row["confirmed"]
        state = _state(confirmed, row["min_people"], row["capacity"])
        summary[state] += 1
        shift = {
            "id": row["id"],
            "date": row["date"],
            "slot": row["slot"],
            "post": row["post"],
            "capacity": row["capacity"],
            "min_people": row["min_people"],
            "confirmed": confirmed,
            "waitlist": row["waitlist"],
            "open_seats": max(0, row["capacity"] - confirmed),
            "shortage": max(0, row["min_people"] - confirmed),
            "state": state,
        }
        if only_short and state != "short":
            continue
        shifts.append(shift)

    active = conn.execute(
        """
        SELECT g.id AS signup_id, g.volunteer_id, v.name, g.shift_id, g.status
        FROM signups g
        JOIN volunteers v ON v.id = g.volunteer_id
        WHERE g.status IN ('confirmed', 'waitlist')
        ORDER BY g.id
        """
    ).fetchall()
    suspended_cache: dict[str, bool] = {}
    suspended_signups = []
    for row in active:
        vid = row["volunteer_id"]
        if vid not in suspended_cache:
            suspended_cache[vid] = rules.suspension_status(conn, vid)["suspended"]
        if suspended_cache[vid]:
            suspended_signups.append({
                "signup_id": row["signup_id"],
                "volunteer_id": vid,
                "name": row["name"],
                "shift_id": row["shift_id"],
                "status": row["status"],
            })

    return {"shifts": shifts, "summary": summary, "suspended_signups": suspended_signups}


def roster(conn: sqlite3.Connection, shift_id: str) -> dict:
    """Return the shift details plus confirmed and waitlisted signups in order.

    Raises RuleError UNKNOWN_SHIFT (404) when the shift does not exist.
    """
    shift = conn.execute(
        "SELECT id, date, slot, post, capacity, min_people FROM shifts WHERE id = ?",
        (shift_id,),
    ).fetchone()
    if shift is None:
        raise RuleError("UNKNOWN_SHIFT", "找不到此班別", 404)

    confirmed_rows = conn.execute(
        """
        SELECT g.id AS signup_id, g.volunteer_id, v.name, v.team, g.source, g.created_at
        FROM signups g JOIN volunteers v ON v.id = g.volunteer_id
        WHERE g.shift_id = ? AND g.status = 'confirmed'
        ORDER BY g.created_at, g.id
        """,
        (shift_id,),
    ).fetchall()
    waitlist_rows = conn.execute(
        """
        SELECT g.id AS signup_id, g.volunteer_id, v.name, v.team, g.created_at
        FROM signups g JOIN volunteers v ON v.id = g.volunteer_id
        WHERE g.shift_id = ? AND g.status = 'waitlist'
        ORDER BY g.created_at, g.id
        """,
        (shift_id,),
    ).fetchall()

    return {
        "shift": {
            "id": shift["id"],
            "date": shift["date"],
            "slot": shift["slot"],
            "post": shift["post"],
            "capacity": shift["capacity"],
            "min_people": shift["min_people"],
        },
        "confirmed": [
            {
                "signup_id": r["signup_id"],
                "volunteer_id": r["volunteer_id"],
                "name": r["name"],
                "team": r["team"],
                "source": r["source"],
                "created_at": r["created_at"],
            }
            for r in confirmed_rows
        ],
        "waitlist": [
            {
                "signup_id": r["signup_id"],
                "volunteer_id": r["volunteer_id"],
                "name": r["name"],
                "team": r["team"],
                "position": position,
                "created_at": r["created_at"],
            }
            for position, r in enumerate(waitlist_rows, start=1)
        ],
    }


def _month_clause(month, column: str) -> tuple[str, list]:
    """Return a WHERE clause and parameters that keep rows of one `YYYY-MM` month.

    Returns ("", []) when `month` is None. Raises RuleError BAD_REQUEST (400) for a malformed month.
    """
    if month is None:
        return "", []
    if not isinstance(month, str) or _MONTH_RE.fullmatch(month) is None:
        raise RuleError("BAD_REQUEST", "月份格式須為 YYYY-MM", 400)
    return f"WHERE {column} LIKE ?", [f"{month}-%"]


def _tally(records, skipped_slots: list[str]) -> dict[str, dict]:
    """Count attended and absent records per volunteer id and sum their slot hours.

    An attended record whose slot cannot be parsed is not counted. Its id is appended to
    `skipped_slots`.
    """
    tallies: dict[str, dict] = {}
    for rec in records:
        bucket = tallies.setdefault(
            rec["volunteer_id"], {"attended": 0, "absent": 0, "hours": 0.0}
        )
        if rec["result"] == "出席":
            try:
                hours = parse_slot_hours(rec["slot"])
            except ValueError:
                skipped_slots.append(rec["id"])
                continue
            bucket["attended"] += 1
            bucket["hours"] += hours
        elif rec["result"] == "缺席":
            bucket["absent"] += 1
    return tallies


def hours_report(conn: sqlite3.Connection, month: str | None = None) -> dict:
    """Return attended/absent counts and service hours for roster and unknown volunteers.

    `rows` has one entry per roster volunteer, and `totals` sums only those rows.
    `unknown` has one entry per attendance id that is not on the roster, sorted by id, with
    name 未知志工 and an empty team. Unknown volunteers appear only if they have a record in
    the period. `month` is None or "YYYY-MM". Attended records whose slot cannot be parsed
    are left out of the counts and their attendance ids are listed in `skipped_slots`.
    Raises RuleError BAD_REQUEST (400) for a malformed month.
    """
    where, params = _month_clause(month, "a.date")
    where_unknown, params_unknown = _month_clause(month, "u.date")

    volunteers = conn.execute("SELECT id, name, team FROM volunteers ORDER BY id").fetchall()
    records = conn.execute(
        f"SELECT a.id, a.volunteer_id, a.slot, a.result FROM attendance a {where}",
        params,
    ).fetchall()
    unknown_records = conn.execute(
        f"SELECT u.id, u.volunteer_id, u.slot, u.result FROM attendance_unknown u {where_unknown}",
        params_unknown,
    ).fetchall()

    skipped_slots: list[str] = []
    tallies = _tally(records, skipped_slots)
    unknown_tallies = _tally(unknown_records, skipped_slots)

    rows = []
    for v in volunteers:
        bucket = tallies.get(v["id"], {"attended": 0, "absent": 0, "hours": 0.0})
        rows.append({
            "volunteer_id": v["id"],
            "name": v["name"],
            "team": v["team"],
            "attended": bucket["attended"],
            "absent": bucket["absent"],
            "hours": round(bucket["hours"], 2),
        })

    unknown = [
        {
            "volunteer_id": volunteer_id,
            "name": UNKNOWN_NAME,
            "team": "",
            "attended": bucket["attended"],
            "absent": bucket["absent"],
            "hours": round(bucket["hours"], 2),
        }
        for volunteer_id, bucket in sorted(unknown_tallies.items())
    ]

    totals = {
        "attended": sum(r["attended"] for r in rows),
        "absent": sum(r["absent"] for r in rows),
        "hours": round(sum(r["hours"] for r in rows), 2),
    }
    return {
        "rows": rows,
        "totals": totals,
        "skipped_slots": sorted(skipped_slots),
        "unknown": unknown,
    }


def signups_export_rows(conn: sqlite3.Connection) -> list[dict]:
    """Return every active signup, ordered by shift and status, with waitlist position filled in."""
    rows = conn.execute(
        """
        SELECT g.id AS signup_id, g.shift_id, s.date, s.slot, s.post,
               g.volunteer_id, v.name, v.team, g.status, g.source, g.created_at
        FROM signups g
        JOIN shifts s ON s.id = g.shift_id
        JOIN volunteers v ON v.id = g.volunteer_id
        WHERE g.status IN ('confirmed', 'waitlist')
        ORDER BY s.date, s.slot, s.id,
                 CASE g.status WHEN 'confirmed' THEN 0 ELSE 1 END,
                 g.created_at, g.id
        """
    ).fetchall()

    waitlist_position: dict[str, int] = {}
    result = []
    for r in rows:
        position = None
        if r["status"] == "waitlist":
            waitlist_position[r["shift_id"]] = waitlist_position.get(r["shift_id"], 0) + 1
            position = waitlist_position[r["shift_id"]]
        result.append({
            "signup_id": r["signup_id"],
            "shift_id": r["shift_id"],
            "date": r["date"],
            "slot": r["slot"],
            "post": r["post"],
            "volunteer_id": r["volunteer_id"],
            "name": r["name"],
            "team": r["team"],
            "status": r["status"],
            "position": position,
            "source": r["source"],
            "created_at": r["created_at"],
        })
    return result


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    text = str(value)
    stripped = text.lstrip(_WHITESPACE)
    if stripped.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def to_csv(rows: list[dict], columns: list[tuple[str, str]]) -> str:
    """Render rows as CSV text with a header line, neutralising spreadsheet formula prefixes.

    Returns text without a BOM. Lines end with CRLF.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([header for _, header in columns])
    for row in rows:
        writer.writerow([_cell(row.get(key)) for key, _ in columns])
    return buffer.getvalue()


def overview_csv_rows(conn: sqlite3.Connection) -> list[dict]:
    """Return overview shift rows with a Chinese `state_label` added."""
    return [
        {**shift, "state_label": STATE_LABELS.get(shift["state"], shift["state"])}
        for shift in overview(conn)["shifts"]
    ]


def signups_csv_rows(conn: sqlite3.Connection) -> list[dict]:
    """Return active signup rows with Chinese `status_label` and `source_label` added."""
    return [
        {
            **row,
            "status_label": STATUS_LABELS.get(row["status"], row["status"]),
            "source_label": SOURCE_LABELS.get(row["source"], row["source"]),
        }
        for row in signups_export_rows(conn)
    ]


def hours_csv_rows(report: dict) -> list[dict]:
    """Return roster hours rows, then the 合計 totals row (roster only), then one row per unknown volunteer.

    Unknown rows use the name 未知志工（不在名冊） and an empty team.
    """
    totals = report["totals"]
    rows = list(report["rows"])
    rows.append({
        "volunteer_id": "合計",
        "name": "",
        "team": "",
        "attended": totals["attended"],
        "absent": totals["absent"],
        "hours": totals["hours"],
    })
    rows.extend(
        {
            "volunteer_id": unknown["volunteer_id"],
            "name": UNKNOWN_CSV_NAME,
            "team": "",
            "attended": unknown["attended"],
            "absent": unknown["absent"],
            "hours": unknown["hours"],
        }
        for unknown in report["unknown"]
    )
    return rows
