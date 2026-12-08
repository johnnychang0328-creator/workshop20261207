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
    """Load volunteers, shifts, and attendance from `data_dir` once.

    Returns `{"seeded": False}` if the `meta` table already has a `seeded` row. Otherwise
    inserts everything in one transaction and returns the row counts. Attendance records
    that are invalid (bad result, unknown volunteer, or repeated date/slot/volunteer) are
    skipped and written to `data_issues`. Shifts whose slot cannot be parsed into a time
    range are also skipped and recorded as `unparseable_slot` issues.
    """
    data_dir = Path(data_dir)
    with db.tx(conn):
        already = conn.execute("SELECT 1 FROM meta WHERE key = 'seeded'").fetchone()
        if already is not None:
            return {"seeded": False}

        volunteers = _load(data_dir / "volunteers.json")
        shifts = _load(data_dir / "shifts.json")
        attendance = _load(data_dir / "attendance_nov.json")

        roster = {v["id"] for v in volunteers}
        kept_by_key: dict[tuple[str, str, str], str] = {}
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
