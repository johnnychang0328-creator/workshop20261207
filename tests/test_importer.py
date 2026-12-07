"""RED-phase tests for vsched.importer: paper CSV import through the sign-up rules, atomic per file."""

import os
import unittest
from unittest import mock

from tests.helpers import DATA_DIR, SLOT_AM, add_shift, make_db
from vsched.errors import RuleError

HEADER = "列號,志工編號,班別編號,登記時間\n"


def _importer():
    # Imported at test time so that each test reports its own failure while vsched.importer is missing.
    from vsched import importer

    return importer


def _rules():
    from vsched import rules

    return rules


def _sample_text():
    with open(os.path.join(DATA_DIR, "paper_signups.csv"), encoding="utf-8-sig") as fh:
        return fh.read()


class _ImportTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)

    def _import(self, text):
        return _importer().import_paper(self.conn, text, imported_by="captain")

    def _scalar(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()[0]

    def _shift_members(self, shift_id, status):
        rows = self.conn.execute(
            "SELECT volunteer_id FROM signups WHERE shift_id = ? AND status = ? ORDER BY created_at, id",
            (shift_id, status),
        ).fetchall()
        return [row[0] for row in rows]


class PaperSampleImportTests(_ImportTestCase):
    def test_sample_file_totals_match_acceptance_numbers(self):
        report = self._import(_sample_text())

        self.assertEqual(report["total"], 32)
        self.assertEqual(report["accepted"], 28)
        self.assertEqual(report["confirmed"], 24)
        self.assertEqual(report["waitlist"], 4)
        self.assertEqual(len(report["rejected"]), 4)

    def test_rejected_rows_and_codes_are_in_processing_order(self):
        report = self._import(_sample_text())

        self.assertEqual([item["row"] for item in report["rejected"]], [11, 18, 19, 20])
        self.assertEqual(
            [item["code"] for item in report["rejected"]],
            ["SUSPENDED", "DUPLICATE_SIGNUP", "UNKNOWN_VOLUNTEER", "UNKNOWN_SHIFT"],
        )
        self.assertEqual(report["rejected"][0]["volunteer_id"], "V011")
        self.assertEqual(report["rejected"][1]["volunteer_id"], "V001")
        self.assertEqual(report["rejected"][2]["volunteer_id"], "V031")
        self.assertEqual(report["rejected"][3]["shift_id"], "S027")

    def test_s001_has_v001_to_v004_confirmed_and_v005_to_v008_waitlisted_in_order(self):
        self._import(_sample_text())

        self.assertEqual(self._shift_members("S001", "confirmed"), ["V001", "V002", "V003", "V004"])
        self.assertEqual(self._shift_members("S001", "waitlist"), ["V005", "V006", "V007", "V008"])

    def test_s003_has_four_confirmed_and_no_waitlist(self):
        self._import(_sample_text())

        self.assertEqual(
            sorted(self._shift_members("S003", "confirmed")), ["V009", "V010", "V012", "V013"]
        )
        self.assertEqual(self._shift_members("S003", "waitlist"), [])

    def test_accepted_rows_are_stored_as_paper_signups(self):
        self._import(_sample_text())

        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 28)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups WHERE source != 'paper'"), 0)

    def test_one_paper_imports_row_is_written(self):
        self._import(_sample_text())

        self.assertEqual(self._scalar("SELECT COUNT(*) FROM paper_imports"), 1)

    def test_reimport_rejects_everything_and_changes_nothing(self):
        self._import(_sample_text())

        report = self._import(_sample_text())

        self.assertEqual(report["accepted"], 0)
        self.assertEqual(len(report["rejected"]), 32)
        codes = [item["code"] for item in report["rejected"]]
        self.assertEqual(codes.count("DUPLICATE_SIGNUP"), 29)
        self.assertEqual(codes.count("SUSPENDED"), 1)
        self.assertEqual(codes.count("UNKNOWN_VOLUNTEER"), 1)
        self.assertEqual(codes.count("UNKNOWN_SHIFT"), 1)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 28)


class PaperCsvFormatTests(_ImportTestCase):
    def test_bom_at_start_of_text_is_tolerated(self):
        text = "\ufeff" + HEADER + "1,V001,S001,2026-12-01 09:16\n"

        report = self._import(text)

        self.assertEqual(report["total"], 1)
        self.assertEqual(report["accepted"], 1)

    def test_missing_header_column_raises_bad_csv_and_writes_nothing(self):
        text = "列號,志工編號,班別編號,時間\n1,V001,S001,2026-12-01 09:16\n"

        with self.assertRaises(RuleError) as cm:
            self._import(text)

        self.assertEqual(cm.exception.code, "BAD_CSV")
        self.assertEqual(cm.exception.status, 400)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 0)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM paper_imports"), 0)

    def test_bad_time_format_is_rejected_as_invalid_row(self):
        report = self._import(HEADER + "1,V001,S001,2026-13-45 99:99\n")

        self.assertEqual(report["accepted"], 0)
        self.assertEqual([(item["row"], item["code"]) for item in report["rejected"]], [(1, "INVALID_ROW")])
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 0)

    def test_blank_volunteer_id_is_rejected_as_invalid_row(self):
        report = self._import(HEADER + "1,,S001,2026-12-01 09:16\n")

        self.assertEqual(report["accepted"], 0)
        self.assertEqual([(item["row"], item["code"]) for item in report["rejected"]], [(1, "INVALID_ROW")])


class PaperOrderingTests(_ImportTestCase):
    def test_rows_are_applied_by_time_not_file_order(self):
        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        text = (
            HEADER
            + "1,V002,S910,2026-12-01 10:00\n"
            + "2,V001,S910,2026-12-01 09:00\n"
        )

        report = self._import(text)

        self.assertEqual(self._shift_members("S910", "confirmed"), ["V001"])
        self.assertEqual(self._shift_members("S910", "waitlist"), ["V002"])
        self.assertEqual(report["confirmed"], 1)
        self.assertEqual(report["waitlist"], 1)


class PaperAtomicityTests(_ImportTestCase):
    def test_failure_partway_through_rolls_back_the_whole_file(self):
        from vsched import signups as signups_module

        original_sign_up = signups_module.sign_up
        calls = {"n": 0}

        def fail_on_fifth_call(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 5:
                raise RuntimeError("simulated failure on fifth row")
            return original_sign_up(*args, **kwargs)

        with mock.patch("vsched.signups.sign_up", side_effect=fail_on_fifth_call):
            with self.assertRaises(RuntimeError):
                self._import(_sample_text())

        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 0)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM paper_imports"), 0)


class PaperAfterLiftTests(_ImportTestCase):
    def test_lifted_v011_is_accepted_into_s003(self):
        _rules().lift_suspension(self.conn, "V011", "面談後解除", "captain")

        report = self._import(_sample_text())

        self.assertEqual(report["accepted"], 29)
        self.assertEqual([item["row"] for item in report["rejected"]], [18, 19, 20])
        self.assertEqual(
            sorted(self._shift_members("S003", "confirmed")), ["V009", "V010", "V011", "V012"]
        )
        self.assertEqual(self._shift_members("S003", "waitlist"), ["V013"])
        self.assertEqual(report["confirmed"], 24)
        self.assertEqual(report["waitlist"], 5)


if __name__ == "__main__":
    unittest.main()
