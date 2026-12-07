"""RED-phase tests for vsched.signups: validation order, waitlist promotion, cancel rules, concurrency."""

import itertools
import threading
import unittest

from tests.helpers import SLOT_AM, SLOT_PM, add_shift, db_path, make_db
from vsched import db
from vsched.errors import RuleError

ROSTER = [f"V{i:03d}" for i in range(1, 31)]
SHIFT_DATE = "2026-12-20"
V011_ABSENCES = [{"date": "2026-11-04", "slot": SLOT_PM}, {"date": "2026-11-06", "slot": SLOT_PM}]


def _signups():
    # Imported at test time so that each test reports its own failure while vsched.signups is missing.
    from vsched import signups

    return signups


def _rules():
    from vsched import rules

    return rules


class _SignupTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)
        self._seq = itertools.count(1)

    def _sign_up(self, volunteer_id, shift_id):
        """Sign up with a strictly increasing explicit created_at so waitlist order is clock-independent."""
        created_at = f"2026-12-01 10:{next(self._seq):02d}:00"
        return _signups().sign_up(self.conn, volunteer_id, shift_id, source="web", created_at=created_at)

    def _cancel(self, signup_id, actor_role, actor_id):
        return _signups().cancel(self.conn, signup_id, actor_role=actor_role, actor_id=actor_id)

    def _status(self, signup_id):
        return self.conn.execute("SELECT status FROM signups WHERE id = ?", (signup_id,)).fetchone()["status"]

    def _fill_s900_with_three_confirmed_and_two_waitlist(self):
        """S900 (capacity 3): V001..V003 confirmed, V004 and V005 waitlisted in that order."""
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        return [self._sign_up(vid, "S900") for vid in ("V001", "V002", "V003", "V004", "V005")]


class SignUpCapacityTests(_SignupTestCase):
    def test_first_three_confirmed_then_waitlist_positions_one_and_two(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)

        first_three = [self._sign_up(vid, "S900") for vid in ("V001", "V002", "V003")]
        fourth = self._sign_up("V004", "S900")
        fifth = self._sign_up("V005", "S900")

        for result in first_three:
            self.assertEqual(result["status"], "confirmed")
            self.assertIsNone(result["position"])
        self.assertEqual(fourth["status"], "waitlist")
        self.assertEqual(fourth["position"], 1)
        self.assertEqual(fifth["status"], "waitlist")
        self.assertEqual(fifth["position"], 2)

    def test_waitlist_entry_also_blocks_a_conflicting_sign_up(self):
        results = self._fill_s900_with_three_confirmed_and_two_waitlist()
        self.assertEqual(results[3]["status"], "waitlist")
        add_shift(self.conn, "S901", SHIFT_DATE, SLOT_AM, "測試崗位", 3)

        with self.assertRaises(RuleError) as cm:
            self._sign_up("V004", "S901")

        self.assertEqual(cm.exception.code, "SLOT_CONFLICT")


class SignUpValidationTests(_SignupTestCase):
    def test_duplicate_active_sign_up_raises_duplicate_signup(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        self._sign_up("V001", "S900")

        with self.assertRaises(RuleError) as cm:
            self._sign_up("V001", "S900")

        self.assertEqual(cm.exception.code, "DUPLICATE_SIGNUP")
        self.assertEqual(cm.exception.status, 409)
        count = self.conn.execute(
            "SELECT COUNT(*) FROM signups WHERE volunteer_id = 'V001' AND shift_id = 'S900'"
        ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_same_date_and_slot_on_another_shift_raises_slot_conflict(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        add_shift(self.conn, "S901", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        self._sign_up("V001", "S900")

        with self.assertRaises(RuleError) as cm:
            self._sign_up("V001", "S901")

        self.assertEqual(cm.exception.code, "SLOT_CONFLICT")
        self.assertEqual(cm.exception.status, 409)

    def test_same_date_different_slot_is_allowed(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        add_shift(self.conn, "S902", SHIFT_DATE, SLOT_PM, "測試崗位", 3)
        self._sign_up("V001", "S900")

        result = self._sign_up("V001", "S902")

        self.assertEqual(result["status"], "confirmed")

    def test_unknown_volunteer_raises_unknown_volunteer(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)

        with self.assertRaises(RuleError) as cm:
            self._sign_up("V999", "S900")

        self.assertEqual(cm.exception.code, "UNKNOWN_VOLUNTEER")
        self.assertEqual(cm.exception.status, 404)

    def test_unknown_shift_raises_unknown_shift(self):
        with self.assertRaises(RuleError) as cm:
            self._sign_up("V001", "S999")

        self.assertEqual(cm.exception.code, "UNKNOWN_SHIFT")
        self.assertEqual(cm.exception.status, 404)

    def test_unknown_volunteer_is_checked_before_unknown_shift(self):
        with self.assertRaises(RuleError) as cm:
            self._sign_up("V999", "S999")

        self.assertEqual(cm.exception.code, "UNKNOWN_VOLUNTEER")

    def test_suspended_volunteer_raises_suspended_with_absence_dates_in_message(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)

        with self.assertRaises(RuleError) as cm:
            self._sign_up("V011", "S900")

        error = cm.exception
        self.assertEqual(error.code, "SUSPENDED")
        self.assertEqual(error.status, 403)
        self.assertIn("2026-11-04", error.message)
        self.assertIn("2026-11-06", error.message)
        self.assertEqual(error.detail["absences"], V011_ABSENCES)
        count = self.conn.execute("SELECT COUNT(*) FROM signups WHERE volunteer_id = 'V011'").fetchone()[0]
        self.assertEqual(count, 0)

    def test_lifted_volunteer_can_sign_up(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        _rules().lift_suspension(self.conn, "V011", "已與志工面談", "captain")

        result = self._sign_up("V011", "S900")

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["volunteer_id"], "V011")


class CancelAndPromotionTests(_SignupTestCase):
    def test_cancel_confirmed_promotes_earliest_waitlisted_volunteer(self):
        results = self._fill_s900_with_three_confirmed_and_two_waitlist()
        v002_signup = results[1]

        outcome = self._cancel(v002_signup["id"], "volunteer", "V002")

        self.assertEqual(outcome["promoted"]["volunteer_id"], "V004")
        self.assertEqual(outcome["promoted"]["status"], "confirmed")
        self.assertEqual(self._status(v002_signup["id"]), "cancelled")
        promoted_at = self.conn.execute(
            "SELECT promoted_at FROM signups WHERE volunteer_id = 'V004' AND shift_id = 'S900' AND status = 'confirmed'"
        ).fetchone()["promoted_at"]
        self.assertTrue(promoted_at)

    def test_remaining_waitlist_moves_up_after_a_promotion(self):
        results = self._fill_s900_with_three_confirmed_and_two_waitlist()
        self._cancel(results[1]["id"], "volunteer", "V002")

        outcome = self._cancel(results[0]["id"], "captain", "captain")

        self.assertEqual(outcome["promoted"]["volunteer_id"], "V005")

    def test_cancelling_a_waitlist_entry_promotes_nobody(self):
        results = self._fill_s900_with_three_confirmed_and_two_waitlist()
        waitlisted_v005 = results[4]

        outcome = self._cancel(waitlisted_v005["id"], "volunteer", "V005")

        self.assertIsNone(outcome["promoted"])
        self.assertEqual(self._status(results[0]["id"]), "confirmed")
        self.assertEqual(self._status(results[3]["id"]), "waitlist")

    def test_promotion_skips_suspended_waitlisted_volunteer(self):
        add_shift(self.conn, "S904", SHIFT_DATE, SLOT_AM, "測試崗位", 2)
        confirmed_v001 = self._sign_up("V001", "S904")
        self._sign_up("V002", "S904")
        cursor = self.conn.execute(
            "INSERT INTO signups (volunteer_id, shift_id, status, source, created_at) "
            "VALUES ('V011', 'S904', 'waitlist', 'web', '2026-12-01 09:00:00')"
        )
        v011_signup_id = cursor.lastrowid
        waitlisted_v003 = _signups().sign_up(
            self.conn, "V003", "S904", source="web", created_at="2026-12-02 10:00:00"
        )

        outcome = self._cancel(confirmed_v001["id"], "volunteer", "V001")

        self.assertEqual(outcome["promoted"]["volunteer_id"], "V003")
        self.assertEqual(self._status(v011_signup_id), "waitlist")
        self.assertEqual(self._status(waitlisted_v003["id"]), "confirmed")

    def test_explicit_earlier_created_at_ranks_ahead_on_waitlist(self):
        add_shift(self.conn, "S905", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        confirmed_v001 = self._sign_up("V001", "S905")
        _signups().sign_up(self.conn, "V003", "S905", source="web", created_at="2026-12-05 10:00:00")
        early = _signups().sign_up(self.conn, "V004", "S905", source="web", created_at="2026-12-01 08:00:00")

        outcome = self._cancel(confirmed_v001["id"], "volunteer", "V001")

        self.assertEqual(early["position"], 1)
        self.assertEqual(outcome["promoted"]["volunteer_id"], "V004")

    def test_cancelling_twice_raises_already_cancelled(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        signup = self._sign_up("V001", "S900")
        self._cancel(signup["id"], "volunteer", "V001")

        with self.assertRaises(RuleError) as cm:
            self._cancel(signup["id"], "volunteer", "V001")

        self.assertEqual(cm.exception.code, "ALREADY_CANCELLED")
        self.assertEqual(cm.exception.status, 409)

    def test_other_volunteer_cannot_cancel_raises_forbidden(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        signup = self._sign_up("V001", "S900")

        with self.assertRaises(RuleError) as cm:
            self._cancel(signup["id"], "volunteer", "V002")

        self.assertEqual(cm.exception.code, "FORBIDDEN")
        self.assertEqual(cm.exception.status, 403)
        self.assertEqual(self._status(signup["id"]), "confirmed")

    def test_captain_can_cancel_any_signup(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        signup = self._sign_up("V001", "S900")

        outcome = self._cancel(signup["id"], "captain", "captain")

        self.assertEqual(outcome["cancelled"]["id"], signup["id"])
        self.assertEqual(self._status(signup["id"]), "cancelled")

    def test_volunteer_can_sign_up_again_after_cancelling(self):
        add_shift(self.conn, "S900", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        first = self._sign_up("V001", "S900")
        self._cancel(first["id"], "volunteer", "V001")

        second = self._sign_up("V001", "S900")

        self.assertNotEqual(second["id"], first["id"])
        self.assertEqual(second["status"], "confirmed")
        rows = self.conn.execute(
            "SELECT COUNT(*) FROM signups WHERE volunteer_id = 'V001' AND shift_id = 'S900'"
        ).fetchone()[0]
        self.assertEqual(rows, 2)


class ConcurrencyTests(_SignupTestCase):
    def test_twenty_parallel_sign_ups_fill_capacity_three_exactly(self):
        signups = _signups()
        add_shift(self.conn, "S906", SHIFT_DATE, SLOT_AM, "測試崗位", 3)
        volunteers = [vid for vid in ROSTER if vid != "V011"][:20]
        self.assertEqual(len(volunteers), 20)
        barrier = threading.Barrier(len(volunteers))
        errors = []
        path = db_path(self.conn)

        def worker(volunteer_id):
            conn = db.connect(path)
            try:
                barrier.wait(timeout=30)
                signups.sign_up(conn, volunteer_id, "S906", source="web")
            except Exception as exc:  # collected here and asserted empty below
                errors.append((volunteer_id, repr(exc)))
            finally:
                conn.close()

        threads = [threading.Thread(target=worker, args=(vid,)) for vid in volunteers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)

        self.assertEqual(errors, [])
        self.assertFalse(any(thread.is_alive() for thread in threads))
        counts = {
            row[0]: row[1]
            for row in self.conn.execute(
                "SELECT status, COUNT(*) FROM signups WHERE shift_id = 'S906' GROUP BY status"
            ).fetchall()
        }
        self.assertEqual(counts.get("confirmed"), 3)
        self.assertEqual(counts.get("waitlist"), 17)


if __name__ == "__main__":
    unittest.main()
