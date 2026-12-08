"""Shared test fixtures: temp-file databases seeded from the real data directory."""

from __future__ import annotations

import atexit
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Callable

from vsched import db, seed

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SLOT_AM = "上午 08:30–12:00"
SLOT_PM = "下午 13:30–17:00"

# Fixed "now" for tests. Sample shifts start on 2026-12-14, so any wall-clock-based test
# would start failing once that date passes. Tests inject this clock instead.
FIXED_NOW = "2026-12-08 10:00:00"

_TEMP_DIRS: list[str] = []


def fixed_clock(value: str = FIXED_NOW) -> Callable[[], str]:
    """Return a zero-argument clock that always returns `value` ("YYYY-MM-DD HH:MM:SS")."""
    return lambda: value


def _cleanup_temp_dirs() -> None:
    for d in _TEMP_DIRS:
        shutil.rmtree(d, ignore_errors=True)


atexit.register(_cleanup_temp_dirs)


def make_db(seed_data: bool = True) -> sqlite3.Connection:
    """Create a fresh database file in a new temp directory with the schema applied.

    When `seed_data` is true, the real `data/` files are loaded. Test code that needs a
    second connection to the same file can call `db.connect(db_path(conn))`.
    """
    tmp = tempfile.mkdtemp(prefix="vsched-test-")
    _TEMP_DIRS.append(tmp)
    conn = db.connect(Path(tmp) / "test.db")
    db.init_schema(conn)
    if seed_data:
        seed.seed_if_empty(conn, DATA_DIR)
    return conn


def db_path(conn: sqlite3.Connection) -> str:
    """Return the file path of the main database attached to `conn`."""
    for row in conn.execute("PRAGMA database_list"):
        if row[1] == "main":
            return row[2]
    raise RuntimeError("no main database attached")


def add_shift(conn: sqlite3.Connection, id: str, date: str, slot: str, post: str,
              capacity: int, min_people: int = 2) -> None:
    """Insert a shift row directly."""
    conn.execute(
        "INSERT INTO shifts(id, date, slot, post, capacity, min_people) VALUES (?, ?, ?, ?, ?, ?)",
        (id, date, slot, post, capacity, min_people),
    )


def add_volunteer(conn: sqlite3.Connection, id: str, name: str, team: str) -> None:
    """Insert a volunteer row directly."""
    conn.execute("INSERT INTO volunteers(id, name, team) VALUES (?, ?, ?)", (id, name, team))
