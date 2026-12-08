"""Shift sign-up, capacity, waitlist promotion, and cancellation rules."""

from __future__ import annotations

import re
import sqlite3

from vsched import db, rules
from vsched.errors import RuleError

VALID_SOURCES = ("web", "captain", "paper")
ACTIVE_STATUSES = ("confirmed", "waitlist")
_SLOT_START_RE = re.compile(r"\S+\s+(\d{2}):(\d{2})[–-]")


def _is_ended(date: str, slot: str, now: str) -> bool:
    """Return True when the shift on `date` with slot string `slot` has ended by `now`.

    A shift starts at the start time in its slot (`上午 08:30–12:00` starts 08:30 on `date`)
    and has ended when `now >= start`, so exactly at the start time it is already ended.
    `now` and the start are both `YYYY-MM-DD HH:MM:SS` text of fixed width, so a plain string
    comparison orders them correctly. A slot without a parseable start time counts as not ended.

    Args:
        date: shift date, `YYYY-MM-DD`.
        slot: slot string from the shift row.
        now: current time, `YYYY-MM-DD HH:MM:SS`.

    Returns:
        True when the shift has started at or before `now`.
    """
    match = _SLOT_START_RE.match(slot) if isinstance(slot, str) else None
    if match is None:
        return False
    start = f"{date} {match.group(1)}:{match.group(2)}:00"
    return now >= start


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
    enforce_start: bool = False,
    clock=None,
) -> dict:
    """Register a volunteer for a shift as confirmed or waitlisted, enforcing all sign-up rules atomically.

    Checks run in this order: UNKNOWN_VOLUNTEER, UNKNOWN_SHIFT, SHIFT_STARTED (only when
    `enforce_start` is true), SUSPENDED, DUPLICATE_SIGNUP, SLOT_CONFLICT, then capacity.

    Args:
        conn: open database connection.
        volunteer_id: id of the volunteer who signs up.
        shift_id: id of the shift.
        source: one of VALID_SOURCES ("web", "captain", "paper").
        created_at: explicit sign-up timestamp. When None, the value read from `clock` is stored.
        enforce_start: when true, a shift that has started is rejected. The volunteer role
            sets this; captain actions and the paper import leave it false.
        clock: zero-argument callable returning "YYYY-MM-DD HH:MM:SS". Defaults to db.now_str.
            It is called once, inside the write transaction, and that one value drives both
            the start check and the stored `created_at`.

    Returns:
        dict with id, volunteer_id, shift_id, status ("confirmed" or "waitlist"), position
        (1-based waitlist rank, or None), source, and created_at.

    Raises:
        ValueError: source is not in VALID_SOURCES.
        RuleError: a rule above is violated. For example SHIFT_STARTED (409) when the shift
            has started, or SUSPENDED (403). A rejected call writes nothing.
    """
    if source not in VALID_SOURCES:
        raise ValueError(f"source must be one of {VALID_SOURCES}, got {source!r}")
    read_clock = clock if clock is not None else db.now_str
    with db.tx(conn):
        now = read_clock()
        stored_at = created_at if created_at is not None else now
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

        if enforce_start and _is_ended(shift["date"], shift["slot"], now):
            raise RuleError("SHIFT_STARTED", "班別已開始，無法報名", 409)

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


def rebalance_shift(
    conn: sqlite3.Connection,
    shift_id: str,
    *,
    now: str | None = None,
) -> dict:
    """Re-rank a shift's active sign-ups by (created_at, id) and reassign confirmed and waitlist states.

    Active means `confirmed` or `waitlist`; cancelled rows are ignored. A suspended volunteer's
    confirmed row keeps its seat and counts toward capacity. A suspended volunteer's waitlist
    row stays waitlisted. The remaining seats (capacity minus occupied suspended seats) go to
    the other rows in time order, and the rest of those rows are waitlisted. Only rows whose
    status changes are updated. `waitlist -> confirmed` sets `promoted_at` to `now`, and
    `confirmed -> waitlist` clears `promoted_at`. `created_at` is never changed, so a second
    call on the same state changes nothing.

    The function runs inside the caller's transaction when one is open (db.tx nests), or in
    its own transaction otherwise.

    Args:
        conn: open database connection.
        shift_id: id of the shift to rebalance.
        now: timestamp `YYYY-MM-DD HH:MM:SS` written to `promoted_at`. Defaults to db.now_str().

    Returns:
        dict with "demoted" and "moved_up" lists. Each entry has signup_id, volunteer_id, name,
        shift_id, from, to, and position. For demoted entries, position is the 1-based waitlist
        rank after the rebalance. For moved-up entries, position is None. Every changed row on the
        shift is reported, including rows created earlier in the same transaction (for example
        paper rows that `sign_up` waitlisted and this call then confirmed). `importer.import_paper`
        reports `demoted` unfiltered, so it includes this import's paper rows, and filters only
        `moved_up` down to signups that existed before the import started.

    Raises:
        RuleError: UNKNOWN_SHIFT (404) when the shift does not exist.
    """
    demoted: list[dict] = []
    moved_up: list[dict] = []
    with db.tx(conn):
        timestamp = now or db.now_str()
        shift = conn.execute(
            "SELECT id, capacity FROM shifts WHERE id = ?", (shift_id,)
        ).fetchone()
        if shift is None:
            raise RuleError("UNKNOWN_SHIFT", f"找不到班別：{shift_id}", 404)

        rows = conn.execute(
            "SELECT g.id, g.volunteer_id, g.status, v.name FROM signups g "
            "JOIN volunteers v ON v.id = g.volunteer_id "
            "WHERE g.shift_id = ? AND g.status IN ('confirmed', 'waitlist') "
            "ORDER BY g.created_at, g.id",
            (shift_id,),
        ).fetchall()

        suspended: dict[str, bool] = {}
        for row in rows:
            if row["volunteer_id"] not in suspended:
                suspended[row["volunteer_id"]] = rules.suspension_status(
                    conn, row["volunteer_id"]
                )["suspended"]

        occupied = sum(
            1
            for row in rows
            if row["status"] == "confirmed" and suspended[row["volunteer_id"]]
        )
        remaining = shift["capacity"] - occupied
        changes: list[tuple[sqlite3.Row, str]] = []
        for row in rows:
            if suspended[row["volunteer_id"]]:
                target = row["status"]
            elif remaining > 0:
                target = "confirmed"
                remaining -= 1
            else:
                target = "waitlist"
            if target != row["status"]:
                changes.append((row, target))

        for row, target in changes:
            entry = {
                "signup_id": row["id"],
                "volunteer_id": row["volunteer_id"],
                "name": row["name"],
                "shift_id": shift_id,
                "from": row["status"],
                "to": target,
                "position": None,
            }
            if target == "confirmed":
                conn.execute(
                    "UPDATE signups SET status = 'confirmed', promoted_at = ? WHERE id = ?",
                    (timestamp, row["id"]),
                )
                moved_up.append(entry)
            else:
                conn.execute(
                    "UPDATE signups SET status = 'waitlist', promoted_at = NULL WHERE id = ?",
                    (row["id"],),
                )
                demoted.append(entry)

        for entry in demoted:
            entry["position"] = _waitlist_rank(conn, entry["signup_id"], shift_id)

    return {"demoted": demoted, "moved_up": moved_up}


def cancel(
    conn: sqlite3.Connection,
    signup_id: int,
    *,
    actor_role: str,
    actor_id: str,
    enforce_start: bool = False,
    clock=None,
) -> dict:
    """Cancel a sign-up and promote the next eligible waitlisted volunteer when a confirmed seat is freed.

    Checks run in this order: NOT_FOUND, ALREADY_CANCELLED, FORBIDDEN (a volunteer may cancel
    only their own sign-up; a captain may cancel any), then SHIFT_STARTED when `enforce_start`
    is true.

    Args:
        conn: open database connection.
        signup_id: id of the sign-up row to cancel.
        actor_role: "volunteer" or "captain".
        actor_id: volunteer id, or "captain" for the captain role.
        enforce_start: when true, a shift that has started cannot be cancelled. The volunteer
            role sets this; captain cancellations are not restricted.
        clock: zero-argument callable returning "YYYY-MM-DD HH:MM:SS". Defaults to db.now_str.
            It is called once, inside the write transaction. That value is used for the start
            check, `cancelled_at`, and `promoted_at`.

    Returns:
        dict with "cancelled" (id, volunteer_id, shift_id, status, cancelled_at, cancelled_by)
        and "promoted" (the promoted sign-up dict, or None).

    Raises:
        RuleError: NOT_FOUND (404), ALREADY_CANCELLED (409), FORBIDDEN (403), or
            SHIFT_STARTED (409). A rejected call changes no rows and promotes nobody.
    """
    read_clock = clock if clock is not None else db.now_str
    with db.tx(conn):
        now = read_clock()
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

        if enforce_start:
            shift = conn.execute(
                "SELECT date, slot FROM shifts WHERE id = ?", (row["shift_id"],)
            ).fetchone()
            if _is_ended(shift["date"], shift["slot"], now):
                raise RuleError("SHIFT_STARTED", "班別已開始，無法取消", 409)

        timestamp = now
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


def list_for_volunteer(conn: sqlite3.Connection, volunteer_id: str, clock=None) -> list[dict]:
    """Return a volunteer's active (confirmed or waitlisted) sign-ups ordered by shift date and slot.

    Each item has id, status, position (waitlist rank or None), `ended` (True when the shift
    has started by the clock time), and a shift dict with id, date, slot, and post.
    `clock` is a zero-argument callable returning "YYYY-MM-DD HH:MM:SS"; it defaults to
    db.now_str and is called once per call.
    """
    now = (clock if clock is not None else db.now_str)()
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
                "ended": _is_ended(row["date"], row["slot"], now),
                "shift": {
                    "id": row["shift_id"],
                    "date": row["date"],
                    "slot": row["slot"],
                    "post": row["post"],
                },
            }
        )
    return result


def list_shifts_for_volunteer(
    conn: sqlite3.Connection, volunteer_id: str | None = None, clock=None
) -> list[dict]:
    """Return every shift with seat counts, and the volunteer's own active sign-up when an id is given.

    Each item carries `ended` (True when the shift has started by the clock time). Captain
    calls pass no volunteer id, and every item then has `my` set to None. `clock` is a
    zero-argument callable returning "YYYY-MM-DD HH:MM:SS"; it defaults to db.now_str and is
    called once per call.
    """
    now = (clock if clock is not None else db.now_str)()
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
                "ended": _is_ended(row["date"], row["slot"], now),
                "my": mine.get(row["id"]) if volunteer_id is not None else None,
            }
        )
    return result
