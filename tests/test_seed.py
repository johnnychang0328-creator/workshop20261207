"""Tests for schema constraints, transaction helper, and one-time seeding."""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tests import helpers
from vsched import db, seed


class SeedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = helpers.make_db(seed_data=True)
        self.addCleanup(self.conn.close)

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_counts_match_real_data(self) -> None:
        self.assertEqual(self.count("volunteers"), 30)
        self.assertEqual(self.count("shifts"), 26)
        self.assertEqual(self.count("attendance"), 104)
        self.assertEqual(self.count("data_issues"), 4)

    def test_data_issues_refs_and_kinds(self) -> None:
        rows = self.conn.execute(
            "SELECT source, ref, kind, detail FROM data_issues ORDER BY ref"
        ).fetchall()
        found = {(r["ref"], r["kind"]) for r in rows}
        self.assertEqual(
            found,
            {
                ("A105", "duplicate_attendance"),
                ("A106", "duplicate_attendance"),
                ("A107", "duplicate_attendance"),
                ("A108", "unknown_volunteer"),
            },
        )
        for r in rows:
            self.assertEqual(r["source"], "attendance_nov.json")
        by_ref = {r["ref"]: r["detail"] for r in rows}
        self.assertIn("A005", by_ref["A105"])
        self.assertIn("A041", by_ref["A106"])
        self.assertIn("A078", by_ref["A107"])
        self.assertIn("V031", by_ref["A108"])

    def test_second_seed_is_noop(self) -> None:
        before = (self.count("volunteers"), self.count("shifts"),
                  self.count("attendance"), self.count("data_issues"))
        result = seed.seed_if_empty(self.conn, helpers.DATA_DIR)
        self.assertEqual(result, {"seeded": False})
        after = (self.count("volunteers"), self.count("shifts"),
                 self.count("attendance"), self.count("data_issues"))
        self.assertEqual(before, after)

    def test_first_seed_returns_real_counts(self) -> None:
        conn = helpers.make_db(seed_data=False)
        self.addCleanup(conn.close)
        result = seed.seed_if_empty(conn, helpers.DATA_DIR)
        self.assertEqual(
            result,
            {"seeded": True, "volunteers": 30, "shifts": 26, "attendance": 104, "data_issues": 4},
        )

    def test_volunteer_v011_has_two_absences(self) -> None:
        n = self.conn.execute(
            "SELECT COUNT(*) FROM attendance WHERE volunteer_id = 'V011' AND result = '缺席'"
        ).fetchone()[0]
        self.assertEqual(n, 2)

    def test_volunteer_v010_has_one_absence(self) -> None:
        n = self.conn.execute(
            "SELECT COUNT(*) FROM attendance WHERE volunteer_id = 'V010' AND result = '缺席'"
        ).fetchone()[0]
        self.assertEqual(n, 1)

    def test_unknown_volunteer_has_no_attendance_row(self) -> None:
        n = self.conn.execute(
            "SELECT COUNT(*) FROM attendance WHERE volunteer_id = 'V031'"
        ).fetchone()[0]
        self.assertEqual(n, 0)

    def test_slot_strings_stored_verbatim(self) -> None:
        n = self.conn.execute(
            "SELECT COUNT(*) FROM shifts WHERE slot = ?", (helpers.SLOT_AM,)
        ).fetchone()[0]
        self.assertEqual(n, 14)


class UnparseableSlotSeedTests(unittest.TestCase):
    """A shift whose slot cannot be parsed is skipped and recorded, not inserted."""

    BAD_SLOT = "晚上 7點"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = Path(tmp.name) / "data"
        shutil.copytree(helpers.DATA_DIR, self.data_dir)

        shifts_path = self.data_dir / "shifts.json"
        with shifts_path.open(encoding="utf-8") as fh:
            shifts = json.load(fh)
        self.bad_id = shifts[0]["id"]
        shifts[0]["slot"] = self.BAD_SLOT
        with shifts_path.open("w", encoding="utf-8") as fh:
            json.dump(shifts, fh, ensure_ascii=False, indent=2)

        self.conn = helpers.make_db(seed_data=False)
        self.addCleanup(self.conn.close)
        self.result = seed.seed_if_empty(self.conn, self.data_dir)

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_bad_shift_is_not_inserted(self) -> None:
        self.assertEqual(self.count("shifts"), 25)
        n = self.conn.execute("SELECT COUNT(*) FROM shifts WHERE id = ?", (self.bad_id,)).fetchone()[0]
        self.assertEqual(n, 0)

    def test_unparseable_slot_recorded_in_data_issues(self) -> None:
        self.assertEqual(self.count("data_issues"), 5)
        rows = self.conn.execute(
            "SELECT source, ref, kind, detail, created_at FROM data_issues WHERE kind = 'unparseable_slot'"
        ).fetchall()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["source"], "shifts")
        self.assertEqual(row["ref"], self.bad_id)
        self.assertIn(self.BAD_SLOT, row["detail"])
        self.assertTrue(row["created_at"])

    def test_result_counts_reflect_skipped_shift(self) -> None:
        self.assertEqual(self.result["shifts"], 25)
        self.assertEqual(self.result["data_issues"], 5)
        self.assertEqual(self.result["attendance"], 104)
        self.assertEqual(self.result["volunteers"], 30)

    def test_second_seed_is_noop(self) -> None:
        again = seed.seed_if_empty(self.conn, self.data_dir)
        self.assertEqual(again, {"seeded": False})
        self.assertEqual(self.count("shifts"), 25)
        self.assertEqual(self.count("data_issues"), 5)


class SchemaConstraintTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = helpers.make_db(seed_data=True)
        self.addCleanup(self.conn.close)

    def test_active_signup_index_exists(self) -> None:
        row = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='ux_signups_active'"
        ).fetchone()
        self.assertIsNotNone(row)

    def test_duplicate_active_signup_rejected(self) -> None:
        self.conn.execute(
            "INSERT INTO signups(volunteer_id, shift_id, status, source, created_at) "
            "VALUES ('V001', 'S001', 'confirmed', 'web', '2026-12-01 10:00:00')"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO signups(volunteer_id, shift_id, status, source, created_at) "
                "VALUES ('V001', 'S001', 'waitlist', 'web', '2026-12-01 10:01:00')"
            )

    def test_signup_allowed_after_cancelling_previous(self) -> None:
        cur = self.conn.execute(
            "INSERT INTO signups(volunteer_id, shift_id, status, source, created_at) "
            "VALUES ('V001', 'S001', 'confirmed', 'web', '2026-12-01 10:00:00')"
        )
        first_id = cur.lastrowid
        self.conn.execute(
            "UPDATE signups SET status='cancelled', cancelled_at='2026-12-01 11:00:00', "
            "cancelled_by='V001' WHERE id = ?",
            (first_id,),
        )
        self.conn.execute(
            "INSERT INTO signups(volunteer_id, shift_id, status, source, created_at) "
            "VALUES ('V001', 'S001', 'confirmed', 'web', '2026-12-01 11:05:00')"
        )
        n = self.conn.execute(
            "SELECT COUNT(*) FROM signups WHERE volunteer_id='V001' AND shift_id='S001'"
        ).fetchone()[0]
        self.assertEqual(n, 2)

    def test_suspension_lift_blank_reason_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO suspension_lifts(volunteer_id, reason, lifted_by, lifted_at) "
                "VALUES ('V001', '   ', 'captain', '2026-12-01 10:00:00')"
            )

    def test_attendance_unique_per_date_slot_volunteer(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO attendance(id, date, slot, volunteer_id, result) "
                "VALUES ('X999', '2026-11-02', ?, 'V028', '出席')",
                (helpers.SLOT_AM,),
            )


class TxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = helpers.make_db(seed_data=False)
        self.addCleanup(self.conn.close)

    def volunteer_exists(self, vid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM volunteers WHERE id = ?", (vid,)).fetchone() is not None

    def test_rollback_on_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with db.tx(self.conn):
                helpers.add_volunteer(self.conn, "T-1", "name", "一隊")
                raise RuntimeError("boom")
        self.assertFalse(self.volunteer_exists("T-1"))
        self.assertFalse(self.conn.in_transaction)

    def test_commit_on_success(self) -> None:
        with db.tx(self.conn):
            helpers.add_volunteer(self.conn, "T-2", "name", "一隊")
        self.assertTrue(self.volunteer_exists("T-2"))
        self.assertFalse(self.conn.in_transaction)

    def test_nested_tx_does_not_raise_and_commits_with_outer(self) -> None:
        with db.tx(self.conn):
            with db.tx(self.conn):
                helpers.add_volunteer(self.conn, "T-3", "name", "二隊")
        self.assertTrue(self.volunteer_exists("T-3"))

    def test_inner_exception_rolls_back_outer(self) -> None:
        with self.assertRaises(ValueError):
            with db.tx(self.conn):
                helpers.add_volunteer(self.conn, "T-4", "name", "二隊")
                with db.tx(self.conn):
                    raise ValueError("inner")
        self.assertFalse(self.volunteer_exists("T-4"))


class UnknownAttendanceSeedTests(unittest.TestCase):
    """Unknown-volunteer attendance goes to attendance_unknown, and ensure_unknown_attendance restores it."""

    def setUp(self) -> None:
        self.conn = helpers.make_db(seed_data=True)
        self.addCleanup(self.conn.close)

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_real_data_keeps_the_unknown_record_in_attendance_unknown(self) -> None:
        self.assertEqual(self.count("attendance_unknown"), 1)
        row = self.conn.execute("SELECT * FROM attendance_unknown").fetchone()
        self.assertEqual(
            dict(row),
            {"id": "A108", "date": "2026-11-18", "slot": helpers.SLOT_AM, "volunteer_id": "V031", "result": "缺席"},
        )

    def test_deleted_unknown_row_is_restored_by_next_seed_without_new_issues(self) -> None:
        self.conn.execute("DELETE FROM attendance_unknown")
        result = seed.seed_if_empty(self.conn, helpers.DATA_DIR)
        self.assertEqual(result, {"seeded": False})
        self.assertEqual(self.count("attendance_unknown"), 1)
        self.assertEqual(self.count("data_issues"), 4)
        self.assertEqual(self.count("attendance"), 104)

    def test_ensure_inserts_once_then_adds_nothing(self) -> None:
        self.conn.execute("DELETE FROM attendance_unknown")
        self.assertEqual(seed.ensure_unknown_attendance(self.conn, helpers.DATA_DIR), 1)
        self.assertEqual(seed.ensure_unknown_attendance(self.conn, helpers.DATA_DIR), 0)
        self.assertEqual(self.count("attendance_unknown"), 1)
        self.assertEqual(self.count("data_issues"), 4)

    def test_duplicate_unknown_record_keeps_first_and_logs_later_copy(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data_dir = Path(tmp.name) / "data"
        shutil.copytree(helpers.DATA_DIR, data_dir)
        path = data_dir / "attendance_nov.json"
        with path.open(encoding="utf-8") as fh:
            records = json.load(fh)
        records.append({"id": "A999", "date": "2026-11-18", "slot": helpers.SLOT_AM,
                        "volunteer": "V031", "result": "出席"})
        with path.open("w", encoding="utf-8") as fh:
            json.dump(records, fh, ensure_ascii=False, indent=2)

        conn = helpers.make_db(seed_data=False)
        self.addCleanup(conn.close)
        result = seed.seed_if_empty(conn, data_dir)

        kept = conn.execute("SELECT id, result FROM attendance_unknown").fetchall()
        self.assertEqual([(r["id"], r["result"]) for r in kept], [("A108", "缺席")])
        self.assertEqual(result["data_issues"], 5)
        dup = conn.execute(
            "SELECT kind FROM data_issues WHERE ref = 'A999'"
        ).fetchall()
        self.assertEqual([r["kind"] for r in dup], ["duplicate_attendance"])

    def test_unique_key_and_result_check_on_attendance_unknown(self) -> None:
        db.init_schema(self.conn)  # a second run must not fail
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO attendance_unknown(id, date, slot, volunteer_id, result) "
                "VALUES ('X1', '2026-11-18', ?, 'V031', '出席')",
                (helpers.SLOT_AM,),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO attendance_unknown(id, date, slot, volunteer_id, result) "
                "VALUES ('X2', '2026-11-19', ?, 'V031', '遲到')",
                (helpers.SLOT_AM,),
            )


if __name__ == "__main__":
    unittest.main()
