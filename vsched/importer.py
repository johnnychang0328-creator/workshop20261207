"""Paper sign-up CSV import. Each row goes through the normal sign-up rules inside one transaction."""

from __future__ import annotations

import csv
import datetime
import io
import json
import sqlite3
from pathlib import Path
from typing import Callable, Optional, Union

from vsched import db, signups
from vsched.errors import RuleError

SAMPLE_FILENAME = "paper_signups.csv"
REQUIRED_HEADERS = ("列號", "志工編號", "班別編號", "登記時間")
MAX_DATA_ROWS = 5000
BOM = "\ufeff"
INPUT_TIME_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S")
STORED_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def load_sample(data_dir: Union[str, Path]) -> str:
    """Return the text of `data_dir/paper_signups.csv`, decoded as UTF-8 with any BOM removed."""
    with open(Path(data_dir) / SAMPLE_FILENAME, encoding="utf-8-sig") as fh:
        return fh.read()


def import_paper(
    conn: sqlite3.Connection,
    csv_text: str,
    *,
    imported_by: str,
    now: Optional[str] = None,
    clock: Optional[Callable[[], str]] = None,
) -> dict:
    """Apply a paper sign-up CSV through the sign-up rules, re-rank the affected shifts, and record the import.

    Rows are applied in order of (登記時間, 列號), not file order. Each accepted row goes through
    `signups.sign_up`, so the usual rules (unknown ids, suspension, duplicates, slot conflicts)
    apply. Afterwards every shift that received an accepted row is re-ranked with
    `signups.rebalance_shift`, by 登記時間 across online and paper sign-ups together. A shift
    whose start has passed on the clock is listed in `not_rebalanced` and keeps the statuses
    `sign_up` gave it. Rows that fail to parse or that the rules reject are reported and skipped.
    The whole import is one transaction, so an unexpected exception rolls everything back.

    `demoted` lists every sign-up the rebalance moved from confirmed to waitlist, including this
    import's paper rows. A paper row that `sign_up` confirmed and the rebalance then waitlisted
    is listed, because the captain needs to know who lost the seat. Its position is the waitlist
    rank after the re-ranking.

    `moved_up` lists only pre-existing sign-ups, meaning rows that existed before this import
    started. A paper row that the rebalance moved from waitlist to confirmed is not listed. Its
    final status is already counted in `confirmed`, and no one lost a seat because of it.

    Args:
        conn: open database connection.
        csv_text: CSV text with the header 列號,志工編號,班別編號,登記時間.
        imported_by: who ran the import, stored in `paper_imports`.
        now: optional fixed timestamp used for every time value in the import (tests only).
        clock: zero-argument callable returning "YYYY-MM-DD HH:MM:SS". Defaults to db.now_str.
            It is read once, inside the write transaction, and that value drives the start
            check, `promoted_at`, and `imported_at`.

    Returns:
        dict with import_id, total, accepted, confirmed, waitlist, rejected, demoted, moved_up,
        not_rebalanced, and demoted_count. `accepted`, `confirmed`, and `waitlist` describe this
        import's accepted rows. `confirmed` and `waitlist` use their final statuses after the
        re-ranking. `demoted` lists every sign-up moved to the waitlist, paper rows of this import
        included. `moved_up` lists pre-existing sign-ups moved to confirmed (see the note above).
        `demoted_count` equals `len(demoted)`. Entries have the shape that
        `signups.rebalance_shift` returns.

    Raises:
        RuleError: BAD_CSV (400) before any write when the header or the row count is invalid.
    """
    rows = _read_rows(csv_text)
    read_clock = clock if clock is not None else db.now_str

    valid: list[tuple[str, int, int, str, str]] = []  # (created_at, row_no, index, volunteer_id, shift_id)
    outcomes: list[tuple[int, int, dict]] = []  # (row_no, index, rejected entry)
    for index, raw in enumerate(rows, start=1):
        entry, problem = _normalise(raw, index)
        if problem is not None:
            outcomes.append((problem["row"], index, problem))
            continue
        valid.append((entry["created_at"], entry["row"], index, entry["volunteer_id"], entry["shift_id"]))

    accepted_ids: list[int] = []
    touched_shifts: list[str] = []
    with db.tx(conn):
        stamp = now or read_clock()
        for created_at, row_no, index, volunteer_id, shift_id in sorted(valid):
            try:
                result = signups.sign_up(
                    conn,
                    volunteer_id,
                    shift_id,
                    source="paper",
                    created_at=created_at,
                    clock=lambda: stamp,
                )
            except RuleError as exc:
                outcomes.append(
                    (
                        row_no,
                        index,
                        _rejected(row_no, volunteer_id, shift_id, exc.code, exc.message),
                    )
                )
                continue
            accepted_ids.append(result["id"])
            if shift_id not in touched_shifts:
                touched_shifts.append(shift_id)

        paper_ids = set(accepted_ids)
        demoted: list[dict] = []
        moved_up: list[dict] = []
        not_rebalanced: list[str] = []
        for shift_id in touched_shifts:
            shift = conn.execute(
                "SELECT date, slot FROM shifts WHERE id = ?", (shift_id,)
            ).fetchone()
            if signups._is_ended(shift["date"], shift["slot"], stamp):
                not_rebalanced.append(shift_id)
                continue
            moves = signups.rebalance_shift(conn, shift_id, now=stamp)
            demoted.extend(moves["demoted"])
            moved_up.extend(e for e in moves["moved_up"] if e["signup_id"] not in paper_ids)

        confirmed = 0
        waitlist = 0
        for signup_id in accepted_ids:
            status = conn.execute(
                "SELECT status FROM signups WHERE id = ?", (signup_id,)
            ).fetchone()["status"]
            if status == "confirmed":
                confirmed += 1
            elif status == "waitlist":
                waitlist += 1

        rejected = [entry for _, _, entry in sorted(outcomes, key=lambda item: (item[0], item[1]))]
        report = {
            "total": len(rows),
            "accepted": len(accepted_ids),
            "confirmed": confirmed,
            "waitlist": waitlist,
            "rejected": rejected,
            "demoted": demoted,
            "moved_up": moved_up,
            "not_rebalanced": not_rebalanced,
            "demoted_count": len(demoted),
        }
        imported_at = stamp
        cursor = conn.execute(
            "INSERT INTO paper_imports(imported_at, imported_by, total, accepted, rejected, report_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                imported_at,
                imported_by,
                len(rows),
                len(accepted_ids),
                len(rejected),
                json.dumps(report, ensure_ascii=False),
            ),
        )
        import_id = cursor.lastrowid

    return {"import_id": import_id, **report}


def _bad_csv(message: str) -> RuleError:
    return RuleError("BAD_CSV", message, 400)


def _read_rows(csv_text: str) -> list[dict]:
    """Parse the CSV text into dict rows, validating the header and the row cap."""
    text = csv_text[1:] if csv_text.startswith(BOM) else csv_text
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames
    if not headers:
        raise _bad_csv("CSV 欄位不符，需要：列號, 志工編號, 班別編號, 登記時間")
    stripped = [name.strip() for name in headers]
    if any(name not in stripped for name in REQUIRED_HEADERS):
        raise _bad_csv("CSV 欄位不符，需要：列號, 志工編號, 班別編號, 登記時間")
    reader.fieldnames = stripped
    rows = list(reader)
    if len(rows) > MAX_DATA_ROWS:
        raise _bad_csv(f"資料列數過多（上限 {MAX_DATA_ROWS} 列）")
    return rows


def _field(raw: dict, name: str) -> str | None:
    """Return a stripped field value, or None when the column is missing from a short row."""
    value = raw.get(name)
    return None if value is None else value.strip()


def _rejected(row_no: int, volunteer_id: str, shift_id: str, code: str, message: str) -> dict:
    return {
        "row": row_no,
        "volunteer_id": volunteer_id,
        "shift_id": shift_id,
        "code": code,
        "message": message,
    }


def _normalise(raw: dict, index: int) -> tuple[dict | None, dict | None]:
    """Validate one CSV row. Returns (entry, None) when usable, or (None, rejected entry) otherwise."""
    row_text = _field(raw, "列號")
    volunteer_id = _field(raw, "志工編號")
    shift_id = _field(raw, "班別編號")
    time_text = _field(raw, "登記時間")
    volunteer_id_out = volunteer_id or ""
    shift_id_out = shift_id or ""

    try:
        row_no = int(row_text) if row_text is not None else index
    except ValueError:
        return None, _rejected(index, volunteer_id_out, shift_id_out, "INVALID_ROW",
                               f"第 {index} 筆資料：列號不是整數（{row_text}）")

    if row_text is None or time_text is None or volunteer_id is None or shift_id is None:
        return None, _rejected(row_no, volunteer_id_out, shift_id_out, "INVALID_ROW",
                               f"第 {row_no} 列欄位數量不足")
    if not volunteer_id or not shift_id:
        return None, _rejected(row_no, volunteer_id_out, shift_id_out, "INVALID_ROW",
                               f"第 {row_no} 列缺少志工編號或班別編號")

    created_at = _parse_time(time_text)
    if created_at is None:
        return None, _rejected(row_no, volunteer_id, shift_id, "INVALID_ROW",
                               f"第 {row_no} 列登記時間格式錯誤（{time_text}），需為 YYYY-MM-DD HH:MM")

    return {"row": row_no, "volunteer_id": volunteer_id, "shift_id": shift_id,
            "created_at": created_at}, None


def _parse_time(value: str) -> str | None:
    """Return `value` as `YYYY-MM-DD HH:MM:SS`, or None when it matches no accepted format."""
    for fmt in INPUT_TIME_FORMATS:
        try:
            parsed = datetime.datetime.strptime(value, fmt)
        except ValueError:
            continue
        return parsed.strftime(STORED_TIME_FORMAT)
    return None
