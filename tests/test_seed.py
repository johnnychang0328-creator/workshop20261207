"""Tests for schema constraints, transaction helper, and one-time seeding."""

from __future__ import annotations

import sqlite3
import unittest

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


if __name__ == "__main__":
    unittest.main()
