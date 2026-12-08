"""Absence-based suspension rules. Suspension is derived from attendance; lifts are append-only."""

from __future__ import annotations

import sqlite3

from vsched import db
from vsched.errors import RuleError

SUSPEND_THRESHOLD = 2


def absences(conn: sqlite3.Connection, volunteer_id: str) -> list[dict]:
    """Return the volunteer's absence records as `{"date", "slot"}`, ordered by date then slot."""
    rows = conn.execute(
        "SELECT date, slot FROM attendance WHERE volunteer_id = ? AND result = '缺席' ORDER BY date, slot",
        (volunteer_id,),
    ).fetchall()
    return [{"date": row["date"], "slot": row["slot"]} for row in rows]


def suspension_status(conn: sqlite3.Connection, volunteer_id: str) -> dict:
    """Return absence count, absence list, and the latest lift; `suspended` is true when absences reach the threshold and no lift exists."""
    absence_rows = absences(conn, volunteer_id)
    lift_row = conn.execute(
        "SELECT id, reason, lifted_by, lifted_at FROM suspension_lifts "
        "WHERE volunteer_id = ? ORDER BY id DESC LIMIT 1",
        (volunteer_id,),
    ).fetchone()
    lift = None
    if lift_row is not None:
        lift = {
            "reason": lift_row["reason"],
            "lifted_by": lift_row["lifted_by"],
            "lifted_at": lift_row["lifted_at"],
        }
    absence_count = len(absence_rows)
    return {
        "suspended": absence_count >= SUSPEND_THRESHOLD and lift is None,
        "absence_count": absence_count,
        "absences": absence_rows,
        "lift": lift,
    }


def lift_suspension(
    conn: sqlite3.Connection,
    volunteer_id: str,
    reason: str | None,
    lifted_by: str,
    now: str | None = None,
) -> dict:
    """Record a suspension lift for a currently suspended volunteer and return the new lift row."""
    if reason is None or not reason.strip():
        raise RuleError("BAD_REQUEST", "請填寫解除原因", 400)
    clean_reason = reason.strip()
    with db.tx(conn):
        volunteer = conn.execute(
            "SELECT id FROM volunteers WHERE id = ?", (volunteer_id,)
        ).fetchone()
        if volunteer is None:
            raise RuleError("UNKNOWN_VOLUNTEER", f"找不到志工：{volunteer_id}", 404)
        if not suspension_status(conn, volunteer_id)["suspended"]:
            raise RuleError("NOT_SUSPENDED", f"志工 {volunteer_id} 目前未被停權", 409)
        lifted_at = now or db.now_str()
        cursor = conn.execute(
            "INSERT INTO suspension_lifts(volunteer_id, reason, lifted_by, lifted_at) VALUES (?, ?, ?, ?)",
            (volunteer_id, clean_reason, lifted_by, lifted_at),
        )
        lift_id = cursor.lastrowid
    return {
        "id": lift_id,
        "volunteer_id": volunteer_id,
        "reason": clean_reason,
        "lifted_by": lifted_by,
        "lifted_at": lifted_at,
    }


def list_volunteers_with_status(conn: sqlite3.Connection) -> list[dict]:
    """Return every volunteer with suspension state, ordered by id."""
    volunteers = conn.execute(
        "SELECT id, name, team FROM volunteers ORDER BY id"
    ).fetchall()
    result = []
    for volunteer in volunteers:
        status = suspension_status(conn, volunteer["id"])
        result.append(
            {
                "id": volunteer["id"],
                "name": volunteer["name"],
                "team": volunteer["team"],
                "suspended": status["suspended"],
                "absence_count": status["absence_count"],
                "absences": status["absences"],
                "lift": status["lift"],
            }
        )
    return result


def suspension_message(name: str, absences: list[dict]) -> str:
    """Return the Chinese message shown when a suspended volunteer tries to sign up."""
    dates = "、".join(f"{item['date']} {item['slot']}" for item in absences)
    return f"{name}因缺席紀錄過多已被停權，無法報名。缺席日期：{dates}"
