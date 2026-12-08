"""Spec R1 tests for vsched.signups.rebalance_shift: re-ranking by created_at, suspensions, idempotence, transactions."""

import unittest

from tests.helpers import SLOT_AM, add_shift, make_db
from vsched import db
from vsched.errors import RuleError


def _signups():
    # Imported at test time so that each test reports its own failure while vsched.signups is missing.
    from vsched import signups

    return signups


def _at(now):
    """Return a zero-argument clock that always returns `now`."""
    return lambda: now


class RebalanceShiftTests(unittest.TestCase):
    """Spec R1: rebalance_shift re-ranks a shift by (created_at, id) and keeps states consistent."""

    NOW = "2026-12-08 10:00:00"
    DAY = "2026-12-20"

    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)

    def _sign_up(self, vid, shift_id, created_at, source="web"):
        return _signups().sign_up(
            self.conn, vid, shift_id, source=source, created_at=created_at, clock=_at(self.NOW)
        )

    def _rebalance(self, shift_id):
        return _signups().rebalance_shift(self.conn, shift_id, now=self.NOW)

    def _states(self, shift_id):
        rows = self.conn.execute(
            "SELECT volunteer_id, status FROM signups WHERE shift_id = ? AND status != 'cancelled'",
            (shift_id,),
        ).fetchall()
        return {row["volunteer_id"]: row["status"] for row in rows}

    def _row(self, vid, shift_id):
        row = self.conn.execute(
            "SELECT * FROM signups WHERE volunteer_id = ? AND shift_id = ? AND status != 'cancelled'",
            (vid, shift_id),
        ).fetchone()
        return dict(row)

    def _snapshot(self, shift_id):
        return [
            dict(row)
            for row in self.conn.execute(
                "SELECT * FROM signups WHERE shift_id = ? ORDER BY id", (shift_id,)
            ).fetchall()
        ]

    def _insert_direct(self, vid, shift_id, status, created_at):
        """Insert a row without the sign-up rules, to build states that sign_up would refuse."""
        self.conn.execute(
            "INSERT INTO signups (volunteer_id, shift_id, status, source, created_at) "
            "VALUES (?, ?, ?, 'web', ?)",
            (vid, shift_id, status, created_at),
        )

    def _displaced_scenario(self):
        """S900 (capacity 3): online V001-V003 confirmed; paper V004 (earlier than all) is waitlisted."""
        add_shift(self.conn, "S900", self.DAY, SLOT_AM, "測試崗位", 3)
        self._sign_up("V001", "S900", "2026-12-01 09:00:00")
        self._sign_up("V002", "S900", "2026-12-01 09:00:05")
        self._sign_up("V003", "S900", "2026-12-01 09:00:10")
        paper = self._sign_up("V004", "S900", "2026-12-01 08:00:00", source="paper")
        self.assertEqual(paper["status"], "waitlist")

    def test_earlier_paper_row_takes_a_seat_and_latest_online_row_is_demoted(self):
        self._displaced_scenario()

        result = self._rebalance("S900")

        self.assertEqual(
            self._states("S900"),
            {"V001": "confirmed", "V002": "confirmed", "V003": "waitlist", "V004": "confirmed"},
        )
        self.assertEqual(len(result["demoted"]), 1)
        demoted = result["demoted"][0]
        name = self.conn.execute("SELECT name FROM volunteers WHERE id = 'V003'").fetchone()[0]
        self.assertEqual(demoted["volunteer_id"], "V003")
        self.assertEqual(demoted["name"], name)
        self.assertEqual(demoted["shift_id"], "S900")
        self.assertEqual((demoted["from"], demoted["to"], demoted["position"]), ("confirmed", "waitlist", 1))
        self.assertEqual(len(result["moved_up"]), 1)
        moved = result["moved_up"][0]
        self.assertEqual(moved["volunteer_id"], "V004")
        self.assertEqual((moved["from"], moved["to"], moved["position"]), ("waitlist", "confirmed", None))
        self.assertEqual(self._row("V004", "S900")["promoted_at"], self.NOW)
        self.assertIsNone(self._row("V003", "S900")["promoted_at"])

    def test_already_ordered_shift_changes_nothing_and_second_call_is_idempotent(self):
        add_shift(self.conn, "S900", self.DAY, SLOT_AM, "測試崗位", 3)
        for vid, at in (("V001", "09:00:00"), ("V002", "09:00:05"), ("V003", "09:00:10")):
            self._sign_up(vid, "S900", f"2026-12-01 {at}")
        self._sign_up("V004", "S900", "2026-12-01 09:00:20")
        before = self._snapshot("S900")

        first = self._rebalance("S900")
        second = self._rebalance("S900")

        self.assertEqual(first, {"demoted": [], "moved_up": []})
        self.assertEqual(second, {"demoted": [], "moved_up": []})
        self.assertEqual(self._snapshot("S900"), before)

    def test_two_earlier_rows_displace_the_two_latest_online_rows(self):
        add_shift(self.conn, "S900", self.DAY, SLOT_AM, "測試崗位", 3)
        for vid, at in (("V001", "09:00:00"), ("V002", "09:00:05"), ("V003", "09:00:10")):
            self._sign_up(vid, "S900", f"2026-12-01 {at}")
        self._sign_up("V004", "S900", "2026-12-01 08:00:00", source="paper")
        self._sign_up("V005", "S900", "2026-12-01 08:00:01", source="paper")

        result = self._rebalance("S900")

        self.assertEqual(
            self._states("S900"),
            {"V001": "confirmed", "V002": "waitlist", "V003": "waitlist", "V004": "confirmed", "V005": "confirmed"},
        )
        self.assertEqual(
            sorted((e["volunteer_id"], e["position"]) for e in result["demoted"]),
            [("V002", 1), ("V003", 2)],
        )
        self.assertEqual(sorted(e["volunteer_id"] for e in result["moved_up"]), ["V004", "V005"])

    def test_exact_created_at_tie_goes_to_the_earlier_inserted_row(self):
        add_shift(self.conn, "S901", self.DAY, SLOT_AM, "測試崗位", 1)
        self._sign_up("V001", "S901", "2026-12-01 09:00:00")
        self._sign_up("V002", "S901", "2026-12-01 09:00:00", source="paper")

        result = self._rebalance("S901")

        self.assertEqual(result, {"demoted": [], "moved_up": []})
        self.assertEqual(self._states("S901"), {"V001": "confirmed", "V002": "waitlist"})

    def test_suspended_confirmed_seat_is_kept_and_occupies_capacity(self):
        add_shift(self.conn, "S902", self.DAY, SLOT_AM, "測試崗位", 2)
        self._insert_direct("V011", "S902", "confirmed", "2026-12-01 09:30:00")
        self._sign_up("V001", "S902", "2026-12-01 09:00:00")
        self._sign_up("V002", "S902", "2026-12-01 09:05:00")
        self._sign_up("V003", "S902", "2026-12-01 08:00:00", source="paper")
        self.assertEqual(
            self._states("S902"),
            {"V011": "confirmed", "V001": "confirmed", "V002": "waitlist", "V003": "waitlist"},
        )

        result = self._rebalance("S902")

        self.assertEqual(
            self._states("S902"),
            {"V011": "confirmed", "V003": "confirmed", "V001": "waitlist", "V002": "waitlist"},
        )
        self.assertEqual([e["volunteer_id"] for e in result["demoted"]], ["V001"])
        self.assertEqual(result["demoted"][0]["position"], 1)
        self.assertEqual([e["volunteer_id"] for e in result["moved_up"]], ["V003"])
        self.assertIsNone(self._row("V011", "S902")["promoted_at"])

    def test_suspended_waitlister_is_never_promoted_even_when_earliest(self):
        add_shift(self.conn, "S903", self.DAY, SLOT_AM, "測試崗位", 1)
        self._insert_direct("V011", "S903", "waitlist", "2026-12-01 08:00:00")
        self._sign_up("V001", "S903", "2026-12-01 09:00:00")
        self._sign_up("V002", "S903", "2026-12-01 09:30:00")

        result = self._rebalance("S903")

        self.assertEqual(result, {"demoted": [], "moved_up": []})
        self.assertEqual(
            self._states("S903"), {"V011": "waitlist", "V001": "confirmed", "V002": "waitlist"}
        )
        self.assertIsNone(self._row("V011", "S903")["promoted_at"])

    def test_cancelled_rows_are_ignored(self):
        add_shift(self.conn, "S904", self.DAY, SLOT_AM, "測試崗位", 1)
        early = self._sign_up("V002", "S904", "2026-12-01 08:00:00")
        _signups().cancel(self.conn, early["id"], actor_role="captain", actor_id="captain")
        self._sign_up("V001", "S904", "2026-12-01 09:00:00")

        result = self._rebalance("S904")

        self.assertEqual(result, {"demoted": [], "moved_up": []})
        self.assertEqual(self._states("S904"), {"V001": "confirmed"})
        cancelled = self.conn.execute("SELECT status FROM signups WHERE id = ?", (early["id"],)).fetchone()
        self.assertEqual(cancelled[0], "cancelled")

    def test_created_at_is_never_modified(self):
        self._displaced_scenario()
        before = self.conn.execute("SELECT id, created_at FROM signups ORDER BY id").fetchall()

        self._rebalance("S900")

        after = self.conn.execute("SELECT id, created_at FROM signups ORDER BY id").fetchall()
        self.assertEqual([tuple(r) for r in after], [tuple(r) for r in before])

    def test_waitlist_positions_match_waitlist_rank_and_the_volunteer_view(self):
        self._displaced_scenario()

        result = self._rebalance("S900")

        demoted = result["demoted"][0]
        self.assertEqual(
            demoted["position"], _signups()._waitlist_rank(self.conn, demoted["signup_id"], "S900")
        )
        mine = _signups().list_for_volunteer(self.conn, "V003", clock=_at(self.NOW))
        self.assertEqual(mine[0]["status"], "waitlist")
        self.assertEqual(mine[0]["position"], demoted["position"])

    def test_unknown_shift_raises_unknown_shift(self):
        with self.assertRaises(RuleError) as cm:
            self._rebalance("S999")

        self.assertEqual(cm.exception.code, "UNKNOWN_SHIFT")
        self.assertEqual(cm.exception.status, 404)

    def test_rebalance_inside_caller_transaction_rolls_back_with_it(self):
        self._displaced_scenario()
        before = self._states("S900")

        with self.assertRaises(RuntimeError):
            with db.tx(self.conn):
                self._rebalance("S900")
                self.assertEqual(self._states("S900")["V004"], "confirmed")
                raise RuntimeError("outer failure")

        self.assertEqual(self._states("S900"), before)
        self.assertIsNone(self._row("V004", "S900")["promoted_at"])


if __name__ == "__main__":
    unittest.main()
