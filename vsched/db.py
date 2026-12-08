"""SQLite connection setup, schema, and transaction helper (standard library only)."""

from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path
from typing import Iterator, Union

from vsched import clock

DbPath = Union[str, Path]

SCHEMA = """
CREATE TABLE IF NOT EXISTS volunteers(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    team TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shifts(
    id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    slot TEXT NOT NULL,
    post TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    min_people INTEGER NOT NULL CHECK(min_people>=0)
);
CREATE TABLE IF NOT EXISTS signups(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
    shift_id TEXT NOT NULL REFERENCES shifts(id),
    status TEXT NOT NULL CHECK(status IN ('confirmed','waitlist','cancelled')),
    source TEXT NOT NULL CHECK(source IN ('web','captain','paper')),
    created_at TEXT NOT NULL,
    cancelled_at TEXT,
    cancelled_by TEXT,
    promoted_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_signups_active
    ON signups(volunteer_id, shift_id) WHERE status != 'cancelled';
CREATE TABLE IF NOT EXISTS attendance(
    id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    slot TEXT NOT NULL,
    volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
    result TEXT NOT NULL CHECK(result IN ('出席','缺席')),
    UNIQUE(date, slot, volunteer_id)
);
CREATE TABLE IF NOT EXISTS attendance_unknown(
    id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    slot TEXT NOT NULL,
    volunteer_id TEXT NOT NULL,
    result TEXT NOT NULL CHECK(result IN ('出席','缺席')),
    UNIQUE(date, slot, volunteer_id)
);
CREATE TABLE IF NOT EXISTS suspension_lifts(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volunteer_id TEXT NOT NULL REFERENCES volunteers(id),
    reason TEXT NOT NULL CHECK(length(trim(reason))>0),
    lifted_by TEXT NOT NULL,
    lifted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_imports(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    imported_at TEXT NOT NULL,
    imported_by TEXT NOT NULL,
    total INTEGER NOT NULL,
    accepted INTEGER NOT NULL,
    rejected INTEGER NOT NULL,
    report_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS data_issues(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    ref TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: DbPath) -> sqlite3.Connection:
    """Open a SQLite connection in autocommit mode with foreign keys and WAL enabled.

    Creates the parent directory of `path` when it is missing. Use ":memory:" for an
    in-memory database.
    """
    target = str(path)
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, isolation_level=None)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create all tables and indexes if they do not exist. Safe to call repeatedly."""
    conn.executescript(SCHEMA)


@contextlib.contextmanager
def tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block inside `BEGIN IMMEDIATE`, committing on success and rolling back on error.

    If a transaction is already open, the block joins it and the outer scope decides
    the commit or rollback.
    """
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def now_str() -> str:
    """Return the current Asia/Taipei local time as `YYYY-MM-DD HH:MM:SS`.

    Delegates to `vsched.clock.now_str`; the zone comes from `VSCHED_TZ`.
    """
    return clock.now_str()
