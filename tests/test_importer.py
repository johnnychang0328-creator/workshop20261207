"""RED-phase tests for vsched.importer: paper CSV import through the sign-up rules, atomic per file."""

import json
import os
import unittest
from unittest import mock

from tests.helpers import DATA_DIR, SLOT_AM, add_shift, fixed_clock, make_db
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


class PaperRebalanceImportTests(_ImportTestCase):
    """Spec R2: an import re-ranks each affected shift by 登記時間 across online and paper sign-ups."""

    NOW = "2026-12-08 10:00:00"

    def _online(self, vid, shift_id, created_at):
        from vsched import signups

        return signups.sign_up(
            self.conn, vid, shift_id, source="web", created_at=created_at, clock=fixed_clock(self.NOW)
        )

    def _import_at(self, text, clock_value):
        return _importer().import_paper(
            self.conn, text, imported_by="captain", clock=fixed_clock(clock_value)
        )

    def _states(self, shift_id):
        rows = self.conn.execute(
            "SELECT volunteer_id, status FROM signups WHERE shift_id = ? AND status != 'cancelled'",
            (shift_id,),
        ).fetchall()
        return {row["volunteer_id"]: row["status"] for row in rows}

    def test_online_signup_is_demoted_by_sample_import_and_listed(self):
        self._online("V001", "S003", "2026-12-02 08:00:00")

        report = self._import_at(_sample_text(), self.NOW)

        self.assertEqual(
            (report["total"], report["accepted"], report["confirmed"], report["waitlist"]), (32, 28, 24, 4)
        )
        self.assertEqual([item["row"] for item in report["rejected"]], [11, 18, 19, 20])
        self.assertEqual(len(report["demoted"]), 1)
        demoted = report["demoted"][0]
        self.assertEqual(demoted["volunteer_id"], "V001")
        self.assertEqual(demoted["shift_id"], "S003")
        self.assertEqual((demoted["from"], demoted["to"], demoted["position"]), ("confirmed", "waitlist", 1))
        self.assertEqual(report["demoted_count"], 1)
        self.assertEqual(
            [(e["volunteer_id"], e["from"], e["to"]) for e in report["moved_up"]],
            [],
        )
        self.assertEqual(report["not_rebalanced"], [])
        self.assertEqual(
            self._states("S003"),
            {"V009": "confirmed", "V010": "confirmed", "V012": "confirmed", "V013": "confirmed", "V001": "waitlist"},
        )
        self.assertEqual(self._shift_members("S001", "waitlist"), ["V005", "V006", "V007", "V008"])

    def test_paper_row_later_than_all_online_rows_is_waitlisted_without_demotion(self):
        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S910", "2026-12-01 08:00:00")

        report = self._import_at(HEADER + "1,V002,S910,2026-12-01 09:00\n", self.NOW)

        self.assertEqual((report["accepted"], report["confirmed"], report["waitlist"]), (1, 0, 1))
        self.assertEqual(report["demoted"], [])
        self.assertEqual(report["demoted_count"], 0)
        self.assertEqual(self._states("S910"), {"V001": "confirmed", "V002": "waitlist"})

    def test_first_waitlisted_paper_row_ends_confirmed_and_is_counted_as_confirmed(self):
        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S910", "2026-12-01 09:00:00")

        report = self._import_at(HEADER + "1,V002,S910,2026-12-01 08:00\n", self.NOW)

        self.assertEqual((report["accepted"], report["confirmed"], report["waitlist"]), (1, 1, 0))
        self.assertEqual([(e["volunteer_id"], e["position"]) for e in report["demoted"]], [("V001", 1)])
        self.assertEqual(
            [(e["volunteer_id"], e["from"], e["to"]) for e in report["moved_up"]],
            [],
        )
        self.assertEqual(self._states("S910"), {"V001": "waitlist", "V002": "confirmed"})

    def test_sample_import_on_fresh_db_lists_nothing_and_changes_nothing_internally(self):
        from vsched import signups as signups_module

        real_rebalance = signups_module.rebalance_shift
        raw_moves: list[dict] = []

        def record(conn, shift_id, **kwargs):
            result = real_rebalance(conn, shift_id, **kwargs)
            raw_moves.extend(result["demoted"] + result["moved_up"])
            return result

        with mock.patch("vsched.signups.rebalance_shift", side_effect=record):
            report = self._import_at(_sample_text(), self.NOW)

        self.assertEqual(report["demoted"], [])
        self.assertEqual(report["moved_up"], [])
        self.assertEqual(report["demoted_count"], 0)
        # On a fresh DB sign_up already applies the rows in 登記時間 order, so the rebalance
        # has nothing to change.
        self.assertEqual(raw_moves, [])
        for shift_id, expected_waitlist in (("S001", 4), ("S003", 0)):
            statuses = [
                row[0]
                for row in self.conn.execute(
                    "SELECT status FROM signups WHERE shift_id = ? AND status != 'cancelled' "
                    "ORDER BY created_at, id",
                    (shift_id,),
                ).fetchall()
            ]
            self.assertEqual(statuses, ["confirmed"] * 4 + ["waitlist"] * expected_waitlist)

    def test_paper_row_moved_up_internally_is_not_listed(self):
        from vsched import signups as signups_module

        self._online("V001", "S003", "2026-12-02 08:00:00")
        real_rebalance = signups_module.rebalance_shift
        raw_moves: list[dict] = []

        def record(conn, shift_id, **kwargs):
            result = real_rebalance(conn, shift_id, **kwargs)
            raw_moves.extend(result["moved_up"])
            return result

        with mock.patch("vsched.signups.rebalance_shift", side_effect=record):
            report = self._import_at(_sample_text(), self.NOW)

        # The rebalance itself moved paper row V013 up from the waitlist, but the report lists
        # only pre-existing sign-ups, so V013 is absent from moved_up.
        self.assertIn("V013", [e["volunteer_id"] for e in raw_moves])
        self.assertEqual(report["moved_up"], [])
        self.assertEqual([e["volunteer_id"] for e in report["demoted"]], ["V001"])

    def test_pre_existing_waitlisted_volunteer_moves_up_and_is_listed(self):
        from vsched import signups

        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        # V001 is confirmed at 09:00. V002 is waitlisted with an earlier explicit time (08:00),
        # which online sign-up never produces; this state stands in for a waitlisted row that a
        # rebalance has left behind.
        self._online("V001", "S910", "2026-12-01 09:00:00")
        signups.sign_up(
            self.conn, "V002", "S910", source="web", created_at="2026-12-01 08:00:00",
            clock=fixed_clock(self.NOW),
        )

        report = self._import_at(HEADER + "1,V003,S910,2026-12-01 10:00\n", self.NOW)

        self.assertEqual([(e["volunteer_id"], e["position"]) for e in report["demoted"]], [("V001", 1)])
        self.assertEqual(
            [(e["volunteer_id"], e["from"], e["to"]) for e in report["moved_up"]],
            [("V002", "waitlist", "confirmed")],
        )
        self.assertEqual(report["demoted_count"], 1)
        self.assertEqual(
            self._states("S910"), {"V002": "confirmed", "V001": "waitlist", "V003": "waitlist"}
        )

    def test_paper_row_moved_up_by_rebalance_is_not_listed_in_moved_up(self):
        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S910", "2026-12-01 09:30:00")
        text = HEADER + "1,V002,S910,2026-12-01 09:10\n2,V003,S910,2026-12-01 09:00\n"

        report = self._import_at(text, self.NOW)

        # V003 (09:00) is earlier than V002 (09:10); both paper rows are waitlisted by sign_up.
        # The rebalance confirms V003, a paper row, so moved_up omits it. V002 keeps its waitlist
        # status and is not in demoted. V001 is the only listed change.
        self.assertEqual((report["accepted"], report["confirmed"], report["waitlist"]), (2, 1, 1))
        self.assertEqual(
            [(e["volunteer_id"], e["position"]) for e in report["demoted"]],
            [("V001", 2)],
        )
        self.assertEqual(report["moved_up"], [])
        self.assertEqual(report["demoted_count"], 1)
        self.assertEqual(
            self._states("S910"), {"V003": "confirmed", "V002": "waitlist", "V001": "waitlist"}
        )

    def test_paper_row_confirmed_then_demoted_by_rebalance_is_listed_in_demoted(self):
        # Reviewer W1 reproduction. V002 (08:00) is waitlisted behind V001 (09:00). Cancelling V001
        # with SQL frees the seat and leaves V002 waitlisted, a stale state the rebalance has not
        # yet fixed. V003 is imported at 08:30 into the free seat. sign_up confirms V003, then the
        # rebalance moves V002 up and V003 down. The captain must see V003 in demoted.
        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S910", "2026-12-01 09:00:00")
        self._online("V002", "S910", "2026-12-01 08:00:00")
        self.conn.execute(
            "UPDATE signups SET status = 'cancelled' WHERE shift_id = 'S910' AND volunteer_id = 'V001'"
        )
        self.conn.commit()

        report = self._import_at(HEADER + "1,V003,S910,2026-12-01 08:30\n", self.NOW)

        self.assertEqual((report["accepted"], report["confirmed"], report["waitlist"]), (1, 0, 1))
        self.assertEqual(
            [
                (e["volunteer_id"], e["shift_id"], e["from"], e["to"], e["position"])
                for e in report["demoted"]
            ],
            [("V003", "S910", "confirmed", "waitlist", 1)],
        )
        self.assertEqual(report["demoted_count"], 1)
        self.assertEqual(
            [(e["volunteer_id"], e["from"], e["to"]) for e in report["moved_up"]],
            [("V002", "waitlist", "confirmed")],
        )
        self.assertEqual(self._states("S910"), {"V002": "confirmed", "V003": "waitlist"})
        self.assertEqual(
            self._scalar("SELECT COUNT(*) FROM signups WHERE shift_id = 'S910' AND status = 'waitlist'"),
            1,
        )

    def test_ended_shift_is_not_rebalanced_and_keeps_sign_up_status(self):
        add_shift(self.conn, "S911", "2026-12-10", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S911", "2026-12-01 08:00:00")

        report = self._import_at(HEADER + "1,V002,S911,2026-12-01 09:00\n", "2026-12-10 09:00:00")

        self.assertEqual(report["not_rebalanced"], ["S911"])
        self.assertEqual(report["demoted"], [])
        self.assertEqual(report["demoted_count"], 0)
        self.assertEqual((report["confirmed"], report["waitlist"]), (0, 1))
        self.assertEqual(self._states("S911"), {"V001": "confirmed", "V002": "waitlist"})

    def test_failure_in_second_shift_rolls_back_the_whole_import(self):
        from vsched import signups as signups_module

        add_shift(self.conn, "S910", "2026-12-20", SLOT_AM, "測試崗位", 1, 1)
        add_shift(self.conn, "S911", "2026-12-21", SLOT_AM, "測試崗位", 1, 1)
        self._online("V001", "S910", "2026-12-01 09:00:00")
        self._online("V003", "S911", "2026-12-01 09:00:00")
        real_rebalance = signups_module.rebalance_shift
        calls = {"n": 0}

        def fail_on_second_shift(conn, shift_id, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("simulated failure in the second shift")
            return real_rebalance(conn, shift_id, **kwargs)

        text = HEADER + "1,V002,S910,2026-12-01 08:00\n2,V004,S911,2026-12-01 08:00\n"
        with mock.patch("vsched.signups.rebalance_shift", side_effect=fail_on_second_shift):
            with self.assertRaises(RuntimeError):
                self._import_at(text, self.NOW)

        self.assertEqual(calls["n"], 2)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM signups"), 2)
        self.assertEqual(self._states("S910"), {"V001": "confirmed"})
        self.assertEqual(self._states("S911"), {"V003": "confirmed"})
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM paper_imports"), 0)

    def test_report_keys_are_stored_and_reimport_rebalances_nothing(self):
        self._online("V001", "S003", "2026-12-02 08:00:00")
        self._import_at(_sample_text(), self.NOW)

        stored = json.loads(
            self._scalar("SELECT report_json FROM paper_imports ORDER BY id DESC LIMIT 1")
        )
        for key in ("demoted", "moved_up", "not_rebalanced", "demoted_count"):
            self.assertIn(key, stored)
        self.assertEqual(stored["demoted_count"], 1)

        again = self._import_at(_sample_text(), self.NOW)

        self.assertEqual(again["accepted"], 0)
        self.assertEqual(len(again["rejected"]), 32)
        self.assertEqual(again["demoted"], [])
        self.assertEqual(again["moved_up"], [])
        self.assertEqual(again["not_rebalanced"], [])
        self.assertEqual(again["demoted_count"], 0)
        self.assertEqual(
            self._states("S003")["V001"], "waitlist"
        )


if __name__ == "__main__":
    unittest.main()
