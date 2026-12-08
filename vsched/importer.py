"""Paper sign-up CSV import. Each row goes through the normal sign-up rules inside one transaction."""

from __future__ import annotations

import csv
import datetime
import io
import json
import sqlite3
from pathlib import Path
from typing import Union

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
    now: str | None = None,
) -> dict:
    """Apply a paper sign-up CSV through the sign-up rules and record the import in `paper_imports`.

    Rows are applied in order of (登記時間, 列號), not file order. Rows that fail to parse or that
    the rules reject are reported and skipped. Any unexpected exception rolls back the whole import.
    Raises RuleError("BAD_CSV") before writing anything when the header or row count is invalid.
    Returns a dict with import_id, total, accepted, confirmed, waitlist, and rejected.
    """
    rows = _read_rows(csv_text)

    valid: list[tuple[str, int, int, str, str]] = []  # (created_at, row_no, index, volunteer_id, shift_id)
    outcomes: list[tuple[int, int, dict]] = []  # (row_no, index, rejected entry)
    for index, raw in enumerate(rows, start=1):
        entry, problem = _normalise(raw, index)
        if problem is not None:
            outcomes.append((problem["row"], index, problem))
            continue
        valid.append((entry["created_at"], entry["row"], index, entry["volunteer_id"], entry["shift_id"]))

    accepted = 0
    confirmed = 0
    waitlist = 0
    with db.tx(conn):
        for created_at, row_no, index, volunteer_id, shift_id in sorted(valid):
            try:
                result = signups.sign_up(
                    conn, volunteer_id, shift_id, source="paper", created_at=created_at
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
            accepted += 1
            if result["status"] == "confirmed":
                confirmed += 1
            else:
                waitlist += 1

        rejected = [entry for _, _, entry in sorted(outcomes, key=lambda item: (item[0], item[1]))]
        report = {
            "total": len(rows),
            "accepted": accepted,
            "confirmed": confirmed,
            "waitlist": waitlist,
            "rejected": rejected,
        }
        imported_at = now or db.now_str()
        cursor = conn.execute(
            "INSERT INTO paper_imports(imported_at, imported_by, total, accepted, rejected, report_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                imported_at,
                imported_by,
                len(rows),
                accepted,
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
