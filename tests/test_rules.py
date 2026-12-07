"""RED-phase tests for vsched.rules: suspension is derived from absences, lifts are append-only."""

import json
import os
import unittest

from tests.helpers import DATA_DIR, SLOT_AM, SLOT_PM, add_volunteer, make_db
from vsched.errors import RuleError

ROSTER = [f"V{i:03d}" for i in range(1, 31)]


def _rules():
    # Imported at test time so that each test reports its own failure while vsched.rules is missing.
    from vsched import rules

    return rules


def _json_absences(volunteer_id):
    """Sorted (date, slot) absence pairs for one volunteer, de-duplicated like the seed does."""
    with open(os.path.join(DATA_DIR, "attendance_nov.json"), encoding="utf-8") as fh:
        records = json.load(fh)
    first_seen = {}
    for rec in records:
        first_seen.setdefault((rec["date"], rec["slot"], rec["volunteer"]), rec)
    return sorted(
        (rec["date"], rec["slot"])
        for rec in first_seen.values()
        if rec["volunteer"] == volunteer_id and rec["result"] == "缺席"
    )


def _as_dicts(pairs):
    return [{"date": date, "slot": slot} for date, slot in pairs]


class _RulesTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)

    def _scalar(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()[0]

    def _insert_absence(self, row_id, date, slot, volunteer_id):
        self.conn.execute(
            "INSERT INTO attendance (id, date, slot, volunteer_id, result) VALUES (?, ?, ?, ?, '缺席')",
            (row_id, date, slot, volunteer_id),
        )


class SuspensionDerivationTests(_RulesTestCase):
    def test_v011_is_suspended_with_two_absences_on_derived_dates(self):
        status = _rules().suspension_status(self.conn, "V011")

        self.assertTrue(status["suspended"])
        self.assertEqual(status["absence_count"], 2)
        self.assertEqual(
            status["absences"],
            [{"date": "2026-11-04", "slot": SLOT_PM}, {"date": "2026-11-06", "slot": SLOT_PM}],
        )
        self.assertEqual(status["absences"], _as_dicts(_json_absences("V011")))
        self.assertIsNone(status["lift"])

    def test_v010_with_one_absence_after_dedup_is_not_suspended(self):
        status = _rules().suspension_status(self.conn, "V010")

        self.assertEqual(status["absence_count"], 1)
        self.assertFalse(status["suspended"])

    def test_volunteers_with_one_absence_are_not_suspended(self):
        for volunteer_id in ("V004", "V007", "V009", "V028"):
            with self.subTest(volunteer_id=volunteer_id):
                status = _rules().suspension_status(self.conn, volunteer_id)
                self.assertEqual(status["absence_count"], 1)
                self.assertFalse(status["suspended"])

    def test_suspend_threshold_constant_is_two(self):
        self.assertEqual(_rules().SUSPEND_THRESHOLD, 2)

    def test_volunteer_with_no_absences_is_not_suspended(self):
        status = _rules().suspension_status(self.conn, "V001")

        self.assertEqual(status["absence_count"], 0)
        self.assertEqual(status["absences"], [])
        self.assertFalse(status["suspended"])

    def test_absences_lists_v011_rows_sorted_by_date_then_slot(self):
        rows = _rules().absences(self.conn, "V011")

        self.assertEqual(rows, _as_dicts(_json_absences("V011")))
        self.assertEqual(rows[0]["date"], "2026-11-04")

    def test_one_absence_does_not_suspend_but_second_distinct_absence_does(self):
        add_volunteer(self.conn, "V900", "測試志工", "測試隊")
        self._insert_absence("T900-1", "2026-11-02", SLOT_AM, "V900")

        status = _rules().suspension_status(self.conn, "V900")
        self.assertEqual(status["absence_count"], 1)
        self.assertFalse(status["suspended"])

        self._insert_absence("T900-2", "2026-11-03", SLOT_AM, "V900")

        status = _rules().suspension_status(self.conn, "V900")
        self.assertEqual(status["absence_count"], 2)
        self.assertTrue(status["suspended"])


class LiftSuspensionTests(_RulesTestCase):
    def test_blank_or_whitespace_reason_raises_bad_request_and_writes_nothing(self):
        for reason in ("", "   "):
            with self.subTest(reason=reason):
                with self.assertRaises(RuleError) as cm:
                    _rules().lift_suspension(self.conn, "V011", reason, "captain")
                self.assertEqual(cm.exception.code, "BAD_REQUEST")
                self.assertEqual(cm.exception.status, 400)
                self.assertEqual(self._scalar("SELECT COUNT(*) FROM suspension_lifts"), 0)

    def test_lifting_non_suspended_volunteer_raises_not_suspended(self):
        with self.assertRaises(RuleError) as cm:
            _rules().lift_suspension(self.conn, "V010", "面談後解除", "captain")

        self.assertEqual(cm.exception.code, "NOT_SUSPENDED")
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM suspension_lifts"), 0)

    def test_successful_lift_inserts_one_row_and_clears_suspension(self):
        _rules().lift_suspension(self.conn, "V011", "已與志工面談", "captain")

        self.assertEqual(self._scalar("SELECT COUNT(*) FROM suspension_lifts"), 1)
        status = _rules().suspension_status(self.conn, "V011")
        self.assertFalse(status["suspended"])
        self.assertEqual(status["absence_count"], 2)
        self.assertEqual(status["lift"]["reason"], "已與志工面談")
        self.assertEqual(status["lift"]["lifted_by"], "captain")
        self.assertTrue(status["lift"]["lifted_at"])

    def test_second_lift_raises_not_suspended_and_keeps_one_row(self):
        _rules().lift_suspension(self.conn, "V011", "已與志工面談", "captain")

        with self.assertRaises(RuleError) as cm:
            _rules().lift_suspension(self.conn, "V011", "重複解除", "captain")

        self.assertEqual(cm.exception.code, "NOT_SUSPENDED")
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM suspension_lifts"), 1)

    def test_lift_does_not_change_attendance_rows(self):
        before = self._scalar("SELECT COUNT(*) FROM attendance")

        _rules().lift_suspension(self.conn, "V011", "已與志工面談", "captain")

        self.assertEqual(self._scalar("SELECT COUNT(*) FROM attendance"), before)
        self.assertEqual(len(_rules().absences(self.conn, "V011")), 2)


class VolunteerStatusListTests(_RulesTestCase):
    def test_list_has_all_30_roster_volunteers(self):
        rows = _rules().list_volunteers_with_status(self.conn)

        self.assertEqual(len(rows), 30)
        self.assertEqual(sorted(row["id"] for row in rows), ROSTER)

    def test_only_v011_is_suspended_on_fresh_seed(self):
        rows = _rules().list_volunteers_with_status(self.conn)

        self.assertEqual([row["id"] for row in rows if row["suspended"]], ["V011"])

    def test_v011_drops_out_of_suspended_list_after_lift(self):
        _rules().lift_suspension(self.conn, "V011", "已與志工面談", "captain")

        rows = _rules().list_volunteers_with_status(self.conn)

        self.assertEqual([row["id"] for row in rows if row["suspended"]], [])


if __name__ == "__main__":
    unittest.main()
