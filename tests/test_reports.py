"""RED-phase tests for vsched.reports: slot hours, hours report, captain overview, CSV neutralising."""

import csv
import io
import json
import os
import unittest

from tests.helpers import DATA_DIR, SLOT_AM, SLOT_PM, add_shift, make_db

ROSTER = [f"V{i:03d}" for i in range(1, 31)]


def _reports():
    # Imported at test time so that each test reports its own failure while vsched.reports is missing.
    from vsched import reports

    return reports


def _dedup_records():
    """Attendance records from data/attendance_nov.json, first record wins per (date, slot, volunteer)."""
    with open(os.path.join(DATA_DIR, "attendance_nov.json"), encoding="utf-8") as fh:
        records = json.load(fh)
    first_seen = {}
    for rec in records:
        first_seen.setdefault((rec["date"], rec["slot"], rec["volunteer"]), rec)
    return [rec for rec in first_seen.values() if rec["volunteer"] in ROSTER]


def _insert_signup(conn, volunteer_id, shift_id, status="confirmed"):
    cursor = conn.execute(
        "INSERT INTO signups (volunteer_id, shift_id, status, source, created_at) "
        "VALUES (?, ?, ?, 'web', '2026-12-01 09:00:00')",
        (volunteer_id, shift_id, status),
    )
    return cursor.lastrowid


class _ReportTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)


class SlotHoursTests(unittest.TestCase):
    def test_morning_and_afternoon_slots_are_three_and_a_half_hours(self):
        reports = _reports()

        self.assertEqual(reports.parse_slot_hours(SLOT_AM), 3.5)
        self.assertEqual(reports.parse_slot_hours(SLOT_PM), 3.5)

    def test_unparseable_slot_raises_value_error(self):
        with self.assertRaises(ValueError):
            _reports().parse_slot_hours("無效的時段")


class HoursReportTests(_ReportTestCase):
    def test_report_has_all_30_roster_volunteers_and_no_non_roster_id(self):
        rows = _reports().hours_report(self.conn)["rows"]

        self.assertEqual(len(rows), 30)
        self.assertEqual(sorted(row["volunteer_id"] for row in rows), ROSTER)
        self.assertNotIn("V031", [row["volunteer_id"] for row in rows])

    def test_v006_attended_seven_times_for_24_5_hours(self):
        rows = {row["volunteer_id"]: row for row in _reports().hours_report(self.conn)["rows"]}

        self.assertEqual(rows["V006"]["attended"], 7)
        self.assertAlmostEqual(rows["V006"]["hours"], 24.5)

    def test_attended_and_absent_counts_match_deduplicated_json_for_every_volunteer(self):
        records = _dedup_records()
        rows = {row["volunteer_id"]: row for row in _reports().hours_report(self.conn)["rows"]}

        for volunteer_id in ROSTER:
            attended = sum(1 for r in records if r["volunteer"] == volunteer_id and r["result"] == "出席")
            absent = sum(1 for r in records if r["volunteer"] == volunteer_id and r["result"] == "缺席")
            with self.subTest(volunteer_id=volunteer_id):
                self.assertEqual(rows[volunteer_id]["attended"], attended)
                self.assertEqual(rows[volunteer_id]["absent"], absent)

    def test_every_row_hours_equal_attended_times_3_5(self):
        for row in _reports().hours_report(self.conn)["rows"]:
            with self.subTest(volunteer_id=row["volunteer_id"]):
                self.assertAlmostEqual(row["hours"], row["attended"] * 3.5)

    def test_totals_equal_sums_of_rows(self):
        report = _reports().hours_report(self.conn)
        rows = report["rows"]

        self.assertEqual(report["totals"]["attended"], sum(row["attended"] for row in rows))
        self.assertEqual(report["totals"]["absent"], sum(row["absent"] for row in rows))
        self.assertAlmostEqual(report["totals"]["hours"], sum(row["hours"] for row in rows))

    def test_month_2026_11_matches_unfiltered_report(self):
        reports = _reports()

        self.assertEqual(reports.hours_report(self.conn, month="2026-11"), reports.hours_report(self.conn))

    def test_month_2026_10_has_no_attendance(self):
        report = _reports().hours_report(self.conn, month="2026-10")

        self.assertEqual(report["totals"]["attended"], 0)
        self.assertEqual(report["totals"]["absent"], 0)
        for row in report["rows"]:
            self.assertEqual(row["attended"], 0)
            self.assertEqual(row["hours"], 0)


class OverviewTests(_ReportTestCase):
    def test_fresh_seed_has_26_short_shifts_each_short_by_two(self):
        overview = _reports().overview(self.conn)

        self.assertEqual(len(overview["shifts"]), 26)
        for shift in overview["shifts"]:
            with self.subTest(shift_id=shift["id"]):
                self.assertEqual(shift["state"], "short")
                self.assertEqual(shift["shortage"], 2)
                self.assertEqual(shift["open_seats"], shift["capacity"])

    def test_shift_with_one_confirmed_of_min_one_is_ok(self):
        add_shift(self.conn, "S900", "2026-12-20", SLOT_AM, "測試崗位", 2, 1)
        _insert_signup(self.conn, "V001", "S900")

        shifts = {s["id"]: s for s in _reports().overview(self.conn)["shifts"]}

        self.assertEqual(shifts["S900"]["state"], "ok")
        self.assertEqual(shifts["S900"]["shortage"], 0)
        self.assertEqual(shifts["S900"]["open_seats"], 1)

    def test_shift_with_confirmed_reaching_capacity_is_full(self):
        add_shift(self.conn, "S900", "2026-12-20", SLOT_AM, "測試崗位", 2, 1)
        _insert_signup(self.conn, "V001", "S900")
        _insert_signup(self.conn, "V002", "S900")

        shifts = {s["id"]: s for s in _reports().overview(self.conn)["shifts"]}

        self.assertEqual(shifts["S900"]["state"], "full")
        self.assertEqual(shifts["S900"]["open_seats"], 0)

    def test_only_short_hides_ok_and_full_shifts(self):
        add_shift(self.conn, "S900", "2026-12-20", SLOT_AM, "測試崗位", 2, 1)
        _insert_signup(self.conn, "V001", "S900")
        _insert_signup(self.conn, "V002", "S900")

        overview = _reports().overview(self.conn, only_short=True)

        self.assertEqual(len(overview["shifts"]), 26)
        self.assertTrue(all(shift["state"] == "short" for shift in overview["shifts"]))
        self.assertNotIn("S900", [shift["id"] for shift in overview["shifts"]])

    def test_summary_counts_add_up_to_shift_count(self):
        add_shift(self.conn, "S900", "2026-12-20", SLOT_AM, "測試崗位", 2, 1)
        _insert_signup(self.conn, "V001", "S900")
        _insert_signup(self.conn, "V002", "S900")

        overview = _reports().overview(self.conn)
        summary = overview["summary"]

        self.assertEqual(summary["short"], 26)
        self.assertEqual(summary["ok"], 0)
        self.assertEqual(summary["full"], 1)
        self.assertEqual(summary["short"] + summary["ok"] + summary["full"], len(overview["shifts"]))

    def test_suspended_volunteer_active_signup_is_flagged(self):
        signup_id = _insert_signup(self.conn, "V011", "S001")

        flagged = _reports().overview(self.conn)["suspended_signups"]

        matches = [item for item in flagged if item["signup_id"] == signup_id]
        self.assertEqual(len(matches), 1)
        item = matches[0]
        self.assertEqual(item["signup_id"], signup_id)
        self.assertEqual(item["volunteer_id"], "V011")
        self.assertEqual(item["shift_id"], "S001")
        self.assertEqual(item["status"], "confirmed")
        name = self.conn.execute("SELECT name FROM volunteers WHERE id = 'V011'").fetchone()["name"]
        self.assertEqual(item["name"], name)

    def test_cancelled_signup_of_suspended_volunteer_is_not_flagged(self):
        signup_id = _insert_signup(self.conn, "V011", "S001", status="cancelled")

        flagged = _reports().overview(self.conn)["suspended_signups"]

        self.assertNotIn(signup_id, [item["signup_id"] for item in flagged])


class ToCsvTests(unittest.TestCase):
    def test_formula_like_strings_get_a_leading_apostrophe(self):
        text = _reports().to_csv(
            [{"a": "=SUM(1)", "b": "+1", "c": "-1", "d": "@x"}],
            [("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")],
        )

        data_row = list(csv.reader(io.StringIO(text)))[1]
        self.assertEqual(data_row, ["'=SUM(1)", "'+1", "'-1", "'@x"])

    def test_numeric_values_are_not_altered(self):
        text = _reports().to_csv([{"a": 24.5, "b": 0}], [("a", "時數"), ("b", "出席")])

        data_row = list(csv.reader(io.StringIO(text)))[1]
        self.assertEqual(data_row, ["24.5", "0"])
        self.assertNotIn("'24.5", text)

    def test_header_row_uses_column_headers_and_crlf_terminator(self):
        text = _reports().to_csv([{"a": 1, "b": "x"}], [("a", "姓名"), ("b", "時數")])

        self.assertTrue(text.startswith("姓名,時數\r\n"))
        self.assertTrue(text.endswith("\r\n"))


if __name__ == "__main__":
    unittest.main()
