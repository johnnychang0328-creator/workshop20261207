"""Shift sign-up, capacity, waitlist promotion, and cancellation rules."""

from __future__ import annotations

import sqlite3

from vsched import db, rules
from vsched.errors import RuleError

VALID_SOURCES = ("web", "captain", "paper")
ACTIVE_STATUSES = ("confirmed", "waitlist")


def _signup_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "volunteer_id": row["volunteer_id"],
        "shift_id": row["shift_id"],
        "status": row["status"],
        "position": row["position"],
        "source": row["source"],
        "created_at": row["created_at"],
    }


def _waitlist_rank(conn: sqlite3.Connection, signup_id: int, shift_id: str) -> int:
    """Return the 1-based rank of a waitlist row among waitlist rows of its shift, by (created_at, id)."""
    ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM signups WHERE shift_id = ? AND status = 'waitlist' ORDER BY created_at, id",
            (shift_id,),
        ).fetchall()
    ]
    return ids.index(signup_id) + 1


def sign_up(
    conn: sqlite3.Connection,
    volunteer_id: str,
    shift_id: str,
    *,
    source: str,
    created_at: str | None = None,
) -> dict:
    """Register a volunteer for a shift as confirmed or waitlisted, enforcing all sign-up rules atomically."""
    if source not in VALID_SOURCES:
        raise ValueError(f"source must be one of {VALID_SOURCES}, got {source!r}")
    with db.tx(conn):
        stored_at = created_at if created_at is not None else db.now_str()
        volunteer = conn.execute(
            "SELECT id, name FROM volunteers WHERE id = ?", (volunteer_id,)
        ).fetchone()
        if volunteer is None:
            raise RuleError("UNKNOWN_VOLUNTEER", f"找不到志工：{volunteer_id}", 404)
        shift = conn.execute(
            "SELECT id, date, slot, post, capacity FROM shifts WHERE id = ?", (shift_id,)
        ).fetchone()
        if shift is None:
            raise RuleError("UNKNOWN_SHIFT", f"找不到班別：{shift_id}", 404)

        status = rules.suspension_status(conn, volunteer_id)
        if status["suspended"]:
            message = rules.suspension_message(volunteer["name"], status["absences"])
            raise RuleError(
                "SUSPENDED",
                message,
                403,
                {"volunteer_id": volunteer_id, "absences": status["absences"]},
            )

        duplicate = conn.execute(
            "SELECT id FROM signups WHERE volunteer_id = ? AND shift_id = ? AND status != 'cancelled'",
            (volunteer_id, shift_id),
        ).fetchone()
        if duplicate is not None:
            raise RuleError("DUPLICATE_SIGNUP", "已報名過此班別", 409)

        conflict = conn.execute(
            "SELECT s.id, s.post FROM signups g JOIN shifts s ON s.id = g.shift_id "
            "WHERE g.volunteer_id = ? AND g.status != 'cancelled' AND g.shift_id != ? "
            "AND s.date = ? AND s.slot = ? ORDER BY s.id LIMIT 1",
            (volunteer_id, shift_id, shift["date"], shift["slot"]),
        ).fetchone()
        if conflict is not None:
            raise RuleError(
                "SLOT_CONFLICT",
                f"同一時段已報名其他班別：{conflict['id']}（{conflict['post']}）",
                409,
            )

        confirmed_count = conn.execute(
            "SELECT COUNT(*) FROM signups WHERE shift_id = ? AND status = 'confirmed'",
            (shift_id,),
        ).fetchone()[0]
        new_status = "confirmed" if confirmed_count < shift["capacity"] else "waitlist"

        cursor = conn.execute(
            "INSERT INTO signups (volunteer_id, shift_id, status, source, created_at) VALUES (?, ?, ?, ?, ?)",
            (volunteer_id, shift_id, new_status, source, stored_at),
        )
        signup_id = cursor.lastrowid
        position = None
        if new_status == "waitlist":
            position = _waitlist_rank(conn, signup_id, shift_id)

    return {
        "id": signup_id,
        "volunteer_id": volunteer_id,
        "shift_id": shift_id,
        "status": new_status,
        "position": position,
        "source": source,
        "created_at": stored_at,
    }


def fill_open_seats(
    conn: sqlite3.Connection,
    shift_id: str,
    now: str | None = None,
) -> list[dict]:
    """Promote waitlisted volunteers into open seats of a shift, earliest (created_at, id) first.

    Suspended volunteers are skipped and keep their waitlist row. Returns the promoted
    sign-ups in promotion order; an empty list means no seat was open or no one was eligible.
    Raises RuleError UNKNOWN_SHIFT when the shift does not exist.
    """
    promoted: list[dict] = []
    with db.tx(conn):
        shift = conn.execute(
            "SELECT id, capacity FROM shifts WHERE id = ?", (shift_id,)
        ).fetchone()
        if shift is None:
            raise RuleError("UNKNOWN_SHIFT", f"找不到班別：{shift_id}", 404)
        confirmed_count = conn.execute(
            "SELECT COUNT(*) FROM signups WHERE shift_id = ? AND status = 'confirmed'",
            (shift_id,),
        ).fetchone()[0]
        open_seats = shift["capacity"] - confirmed_count
        if open_seats <= 0:
            return promoted

        timestamp = now or db.now_str()
        candidates = conn.execute(
            "SELECT g.id, g.volunteer_id, v.name FROM signups g "
            "JOIN volunteers v ON v.id = g.volunteer_id "
            "WHERE g.shift_id = ? AND g.status = 'waitlist' ORDER BY g.created_at, g.id",
            (shift_id,),
        ).fetchall()
        for candidate in candidates:
            if open_seats <= 0:
                break
            if rules.suspension_status(conn, candidate["volunteer_id"])["suspended"]:
                continue
            conn.execute(
                "UPDATE signups SET status = 'confirmed', promoted_at = ? WHERE id = ?",
                (timestamp, candidate["id"]),
            )
            promoted.append(
                {
                    "id": candidate["id"],
                    "volunteer_id": candidate["volunteer_id"],
                    "name": candidate["name"],
                    "shift_id": shift_id,
                    "status": "confirmed",
                    "promoted_at": timestamp,
                }
            )
            open_seats -= 1
    return promoted


def fill_open_seats_for_volunteer(
    conn: sqlite3.Connection,
    volunteer_id: str,
    now: str | None = None,
) -> list[dict]:
    """Run fill_open_seats on every shift where the volunteer is waitlisted, in one transaction.

    Shifts are processed in date, slot, id order. Returns all promoted sign-ups concatenated.
    Raises RuleError UNKNOWN_VOLUNTEER when the volunteer does not exist.
    """
    promoted: list[dict] = []
    with db.tx(conn):
        volunteer = conn.execute(
            "SELECT id FROM volunteers WHERE id = ?", (volunteer_id,)
        ).fetchone()
        if volunteer is None:
            raise RuleError("UNKNOWN_VOLUNTEER", f"找不到志工：{volunteer_id}", 404)
        timestamp = now or db.now_str()
        shift_rows = conn.execute(
            "SELECT g.shift_id FROM signups g JOIN shifts s ON s.id = g.shift_id "
            "WHERE g.volunteer_id = ? AND g.status = 'waitlist' ORDER BY s.date, s.slot, s.id",
            (volunteer_id,),
        ).fetchall()
        shift_ids = list(dict.fromkeys(row["shift_id"] for row in shift_rows))
        for shift_id in shift_ids:
            promoted.extend(fill_open_seats(conn, shift_id, now=timestamp))
    return promoted


def cancel(
    conn: sqlite3.Connection,
    signup_id: int,
    *,
    actor_role: str,
    actor_id: str,
    now: str | None = None,
) -> dict:
    """Cancel a sign-up and promote the next eligible waitlisted volunteer when a confirmed seat is freed."""
    with db.tx(conn):
        row = conn.execute("SELECT * FROM signups WHERE id = ?", (signup_id,)).fetchone()
        if row is None:
            raise RuleError("NOT_FOUND", f"找不到報名紀錄：{signup_id}", 404)
        if row["status"] == "cancelled":
            raise RuleError("ALREADY_CANCELLED", "此報名已取消", 409)
        allowed = actor_role == "captain" or (
            actor_role == "volunteer" and actor_id == row["volunteer_id"]
        )
        if not allowed:
            raise RuleError("FORBIDDEN", "沒有權限取消此報名", 403)

        timestamp = now or db.now_str()
        conn.execute(
            "UPDATE signups SET status = 'cancelled', cancelled_at = ?, cancelled_by = ? WHERE id = ?",
            (timestamp, f"{actor_role}:{actor_id}", signup_id),
        )
        promoted = None
        if row["status"] == "confirmed":
            promoted_rows = fill_open_seats(conn, row["shift_id"], now=timestamp)
            promoted = promoted_rows[0] if promoted_rows else None

    return {
        "cancelled": {
            "id": signup_id,
            "volunteer_id": row["volunteer_id"],
            "shift_id": row["shift_id"],
            "status": "cancelled",
            "cancelled_at": timestamp,
            "cancelled_by": f"{actor_role}:{actor_id}",
        },
        "promoted": promoted,
    }


def list_for_volunteer(conn: sqlite3.Connection, volunteer_id: str) -> list[dict]:
    """Return a volunteer's active (confirmed or waitlisted) sign-ups ordered by shift date and slot."""
    rows = conn.execute(
        "SELECT g.id, g.status, g.shift_id, g.created_at, s.date, s.slot, s.post "
        "FROM signups g JOIN shifts s ON s.id = g.shift_id "
        "WHERE g.volunteer_id = ? AND g.status IN ('confirmed', 'waitlist') "
        "ORDER BY s.date, s.slot, s.id",
        (volunteer_id,),
    ).fetchall()
    result = []
    for row in rows:
        position = None
        if row["status"] == "waitlist":
            position = _waitlist_rank(conn, row["id"], row["shift_id"])
        result.append(
            {
                "id": row["id"],
                "status": row["status"],
                "position": position,
                "shift": {
                    "id": row["shift_id"],
                    "date": row["date"],
                    "slot": row["slot"],
                    "post": row["post"],
                },
            }
        )
    return result


def list_shifts_for_volunteer(conn: sqlite3.Connection, volunteer_id: str | None = None) -> list[dict]:
    """Return every shift with seat counts, and the volunteer's own active sign-up when an id is given."""
    shift_rows = conn.execute(
        "SELECT s.id, s.date, s.slot, s.post, s.capacity, s.min_people, "
        "COALESCE(SUM(CASE WHEN g.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed, "
        "COALESCE(SUM(CASE WHEN g.status = 'waitlist' THEN 1 ELSE 0 END), 0) AS waitlist "
        "FROM shifts s LEFT JOIN signups g ON g.shift_id = s.id AND g.status != 'cancelled' "
        "GROUP BY s.id ORDER BY s.date, s.slot, s.id"
    ).fetchall()

    mine: dict[str, dict] = {}
    if volunteer_id is not None:
        for row in conn.execute(
            "SELECT id, shift_id, status FROM signups WHERE volunteer_id = ? AND status != 'cancelled'",
            (volunteer_id,),
        ).fetchall():
            position = None
            if row["status"] == "waitlist":
                position = _waitlist_rank(conn, row["id"], row["shift_id"])
            mine[row["shift_id"]] = {
                "signup_id": row["id"],
                "status": row["status"],
                "position": position,
            }

    result = []
    for row in shift_rows:
        confirmed = row["confirmed"]
        result.append(
            {
                "id": row["id"],
                "date": row["date"],
                "slot": row["slot"],
                "post": row["post"],
                "capacity": row["capacity"],
                "min_people": row["min_people"],
                "confirmed": confirmed,
                "waitlist": row["waitlist"],
                "open_seats": max(row["capacity"] - confirmed, 0),
                "my": mine.get(row["id"]) if volunteer_id is not None else None,
            }
        )
    return result
