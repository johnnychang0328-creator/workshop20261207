"""One-time import of the November roster, shift list, and attendance from JSON."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Union

from vsched import db, reports

VALID_RESULTS = ("出席", "缺席")


def _load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def seed_if_empty(conn: sqlite3.Connection, data_dir: Union[str, Path]) -> dict:
    """Load volunteers, shifts, and attendance from `data_dir` once, then fill in unknown-volunteer rows.

    The first call inserts the main data in one transaction and returns the row counts.
    Attendance records that are invalid (bad result, repeated date/slot/volunteer) are
    skipped and written to `data_issues`. Records for volunteers who are not on the roster
    are kept in `attendance_unknown`, and each one also gets an `unknown_volunteer` issue.
    Shifts whose slot cannot be parsed into a time range are skipped and recorded as
    `unparseable_slot` issues.

    Later calls return `{"seeded": False}` and leave the main data alone. Every call,
    including later ones, runs `ensure_unknown_attendance`, so a database seeded before
    `attendance_unknown` existed gains its rows without `--reset`.
    """
    data_dir = Path(data_dir)
    with db.tx(conn):
        already = conn.execute("SELECT 1 FROM meta WHERE key = 'seeded'").fetchone()
        result = {"seeded": False} if already is not None else _seed_main(conn, data_dir)
        ensure_unknown_attendance(conn, data_dir)
    return result


def _seed_main(conn: sqlite3.Connection, data_dir: Path) -> dict:
    """Insert the roster, shifts, attendance, and issues. Caller holds the transaction."""
    volunteers = _load(data_dir / "volunteers.json")
    shifts = _load(data_dir / "shifts.json")
    attendance = _load(data_dir / "attendance_nov.json")

    roster = {v["id"] for v in volunteers}
    kept_by_key: dict[tuple[str, str, str], str] = {}
    kept_unknown: dict[tuple[str, str, str], str] = {}
    now = db.now_str()
    issues: list[tuple] = []

    kept_shifts = []
    for s in shifts:
        try:
            reports.parse_slot_hours(s["slot"])
        except ValueError:
            issues.append(("shifts", s["id"], "unparseable_slot",
                           f"slot {s['slot']} could not be parsed as a time range", now))
            continue
        kept_shifts.append(s)

    conn.executemany(
        "INSERT INTO volunteers(id, name, team) VALUES (?, ?, ?)",
        [(v["id"], v["name"], v["team"]) for v in volunteers],
    )
    conn.executemany(
        "INSERT INTO shifts(id, date, slot, post, capacity, min_people) VALUES (?, ?, ?, ?, ?, ?)",
        [(s["id"], s["date"], s["slot"], s["post"], s["capacity"], s["min_people"]) for s in kept_shifts],
    )

    for rec in attendance:
        rid = rec["id"]
        vol = rec["volunteer"]
        key = (rec["date"], rec["slot"], vol)
        if rec["result"] not in VALID_RESULTS:
            issues.append(("attendance_nov.json", rid, "invalid_result",
                           f"result {rec['result']!r} is not one of {VALID_RESULTS}", now))
            continue
        if vol not in roster:
            # Unknown volunteers are kept in attendance_unknown (see ensure_unknown_attendance).
            # The first copy gets the unknown_volunteer issue; later copies are duplicates.
            if key in kept_unknown:
                issues.append(("attendance_nov.json", rid, "duplicate_attendance",
                               f"same date/slot/volunteer as kept unknown record {kept_unknown[key]}", now))
            else:
                kept_unknown[key] = rid
                issues.append(("attendance_nov.json", rid, "unknown_volunteer",
                               f"volunteer {vol} is not in volunteers.json", now))
            continue
        if key in kept_by_key:
            issues.append(("attendance_nov.json", rid, "duplicate_attendance",
                           f"same date/slot/volunteer as kept record {kept_by_key[key]}", now))
            continue
        kept_by_key[key] = rid
        conn.execute(
            "INSERT INTO attendance(id, date, slot, volunteer_id, result) VALUES (?, ?, ?, ?, ?)",
            (rid, rec["date"], rec["slot"], vol, rec["result"]),
        )

    conn.executemany(
        "INSERT INTO data_issues(source, ref, kind, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        issues,
    )
    conn.execute("INSERT INTO meta(key, value) VALUES ('seeded', ?)", (now,))

    counts = {
        "volunteers": conn.execute("SELECT COUNT(*) FROM volunteers").fetchone()[0],
        "shifts": conn.execute("SELECT COUNT(*) FROM shifts").fetchone()[0],
        "attendance": conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0],
        "data_issues": conn.execute("SELECT COUNT(*) FROM data_issues").fetchone()[0],
    }
    return {"seeded": True, **counts}


def ensure_unknown_attendance(conn: sqlite3.Connection, data_dir: Union[str, Path]) -> int:
    """Insert attendance records for volunteers who are not on the roster into `attendance_unknown`.

    A volunteer is unknown when the id is not in `volunteers.json`. Records with an invalid
    result are skipped. The first record per (date, slot, volunteer) wins, because the
    table's UNIQUE constraint and `INSERT OR IGNORE` drop later copies.

    This function writes no `data_issues` rows; `seed_if_empty` records those once, when it
    seeds. Running it again adds nothing. Returns the number of rows this call inserted.
    """
    data_dir = Path(data_dir)
    roster = {v["id"] for v in _load(data_dir / "volunteers.json")}
    attendance = _load(data_dir / "attendance_nov.json")
    inserted = 0
    with db.tx(conn):
        for rec in attendance:
            if rec["volunteer"] in roster or rec["result"] not in VALID_RESULTS:
                continue
            cursor = conn.execute(
                "INSERT OR IGNORE INTO attendance_unknown(id, date, slot, volunteer_id, result) "
                "VALUES (?, ?, ?, ?, ?)",
                (rec["id"], rec["date"], rec["slot"], rec["volunteer"], rec["result"]),
            )
            inserted += cursor.rowcount
    return inserted
