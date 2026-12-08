"""RED-phase tests for vsched.signups: validation order, waitlist promotion, cancel rules, concurrency."""

import itertools
import threading
import unittest
from unittest import mock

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


class FillOpenSeatsTests(unittest.TestCase):
    """Each test gets its own database through setUp."""

    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)

    def _insert_waitlist(self, volunteer_id, shift_id, created_at):
        """Insert a waitlist row directly so a seat can be open while the row is still waiting."""
        self.conn.execute(
            "INSERT INTO signups (volunteer_id, shift_id, status, source, created_at) "
            "VALUES (?, ?, 'waitlist', 'web', ?)",
            (volunteer_id, shift_id, created_at),
        )

    def _status(self, volunteer_id, shift_id):
        return self.conn.execute(
            "SELECT status FROM signups WHERE volunteer_id = ? AND shift_id = ? AND status != 'cancelled'",
            (volunteer_id, shift_id),
        ).fetchone()["status"]

    def _signup_dump(self):
        return [dict(row) for row in self.conn.execute("SELECT * FROM signups ORDER BY id").fetchall()]

    def test_lifted_suspended_waitlister_is_promoted_by_fill_after_lift(self):
        add_shift(self.conn, "S910", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        signups = _signups()
        confirmed = signups.sign_up(self.conn, "V001", "S910", source="web", created_at="2026-12-01 10:00:00")
        self._insert_waitlist("V011", "S910", "2026-12-01 09:00:00")

        outcome = signups.cancel(self.conn, confirmed["id"], actor_role="volunteer", actor_id="V001")

        self.assertIsNone(outcome["promoted"])
        self.assertEqual(self._status("V011", "S910"), "waitlist")

        _rules().lift_suspension(self.conn, "V011", "測試解除", "captain")
        promoted = signups.fill_open_seats_for_volunteer(self.conn, "V011")

        self.assertEqual(len(promoted), 1)
        self.assertEqual(promoted[0]["volunteer_id"], "V011")
        self.assertEqual(promoted[0]["status"], "confirmed")
        row = self.conn.execute(
            "SELECT status, promoted_at FROM signups WHERE volunteer_id = 'V011' AND shift_id = 'S910'"
        ).fetchone()
        self.assertEqual(row["status"], "confirmed")
        self.assertIsNotNone(row["promoted_at"])

    def test_two_open_seats_promote_in_created_at_order_and_stop_at_capacity(self):
        add_shift(self.conn, "S911", SHIFT_DATE, SLOT_AM, "測試崗位", 2)
        signups = _signups()
        first = signups.sign_up(self.conn, "V001", "S911", source="web", created_at="2026-12-01 10:00:00")
        second = signups.sign_up(self.conn, "V002", "S911", source="web", created_at="2026-12-01 10:01:00")
        signups.cancel(self.conn, first["id"], actor_role="volunteer", actor_id="V001")
        signups.cancel(self.conn, second["id"], actor_role="volunteer", actor_id="V002")
        # Insert the latest created_at first so that id order and created_at order disagree.
        self._insert_waitlist("V013", "S911", "2026-12-01 11:00:00")
        self._insert_waitlist("V012", "S911", "2026-12-01 10:00:00")
        self._insert_waitlist("V011", "S911", "2026-12-01 09:00:00")
        _rules().lift_suspension(self.conn, "V011", "測試解除", "captain")

        promoted = signups.fill_open_seats(self.conn, "S911")

        self.assertEqual([item["volunteer_id"] for item in promoted], ["V011", "V012"])
        self.assertEqual(self._status("V011", "S911"), "confirmed")
        self.assertEqual(self._status("V012", "S911"), "confirmed")
        self.assertEqual(self._status("V013", "S911"), "waitlist")
        confirmed_count = self.conn.execute(
            "SELECT COUNT(*) FROM signups WHERE shift_id = 'S911' AND status = 'confirmed'"
        ).fetchone()[0]
        self.assertEqual(confirmed_count, 2)

    def test_no_open_seat_returns_empty_and_leaves_signups_unchanged(self):
        add_shift(self.conn, "S912", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        signups = _signups()
        signups.sign_up(self.conn, "V001", "S912", source="web", created_at="2026-12-01 10:00:00")
        signups.sign_up(self.conn, "V003", "S912", source="web", created_at="2026-12-01 10:01:00")
        before = self._signup_dump()

        promoted = signups.fill_open_seats(self.conn, "S912")

        self.assertEqual(promoted, [])
        self.assertEqual(self._signup_dump(), before)

    def test_nobody_waitlisted_returns_empty_and_leaves_signups_unchanged(self):
        add_shift(self.conn, "S913", SHIFT_DATE, SLOT_AM, "測試崗位", 2)
        signups = _signups()
        signups.sign_up(self.conn, "V001", "S913", source="web", created_at="2026-12-01 10:00:00")
        before = self._signup_dump()

        promoted = signups.fill_open_seats(self.conn, "S913")

        self.assertEqual(promoted, [])
        self.assertEqual(self._signup_dump(), before)

    def test_volunteer_waitlisted_on_two_shifts_is_promoted_on_both(self):
        add_shift(self.conn, "S920", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        add_shift(self.conn, "S921", SHIFT_DATE, SLOT_PM, "測試崗位", 1)
        signups = _signups()
        am_holder = signups.sign_up(self.conn, "V001", "S920", source="web", created_at="2026-12-01 10:00:00")
        pm_holder = signups.sign_up(self.conn, "V002", "S921", source="web", created_at="2026-12-01 10:01:00")
        signups.cancel(self.conn, am_holder["id"], actor_role="volunteer", actor_id="V001")
        signups.cancel(self.conn, pm_holder["id"], actor_role="volunteer", actor_id="V002")
        self._insert_waitlist("V021", "S921", "2026-12-01 10:00:00")
        self._insert_waitlist("V021", "S920", "2026-12-01 10:01:00")

        promoted = signups.fill_open_seats_for_volunteer(self.conn, "V021")

        self.assertEqual([item["shift_id"] for item in promoted], ["S920", "S921"])
        self.assertEqual(self._status("V021", "S920"), "confirmed")
        self.assertEqual(self._status("V021", "S921"), "confirmed")

    def test_unknown_shift_raises_unknown_shift(self):
        with self.assertRaises(RuleError) as cm:
            _signups().fill_open_seats(self.conn, "S999")

        self.assertEqual(cm.exception.code, "UNKNOWN_SHIFT")
        self.assertEqual(cm.exception.status, 404)


class SignUpClockTests(unittest.TestCase):
    """Regression for F1.1: sign_up must read the clock inside the write transaction, not before it."""

    def setUp(self):
        self.conn = make_db()
        self.addCleanup(self.conn.close)

    def test_clock_is_read_while_the_write_transaction_is_open(self):
        add_shift(self.conn, "S930", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        observed_in_transaction = []

        def fake_now():
            observed_in_transaction.append(self.conn.in_transaction)
            return "2026-12-01 12:00:01"

        with mock.patch.object(db, "now_str", side_effect=fake_now):
            _signups().sign_up(self.conn, "V001", "S930", source="web")

        self.assertEqual(observed_in_transaction, [True])

    def test_sequential_sign_ups_on_full_shift_rank_in_clock_order(self):
        add_shift(self.conn, "S931", SHIFT_DATE, SLOT_AM, "測試崗位", 1)
        clock = iter(["2026-12-01 12:00:01", "2026-12-01 12:00:02", "2026-12-01 12:00:03"])
        signups = _signups()

        with mock.patch.object(db, "now_str", side_effect=lambda: next(clock)):
            confirmed = signups.sign_up(self.conn, "V001", "S931", source="web")
            first_waiter = signups.sign_up(self.conn, "V002", "S931", source="web")
            second_waiter = signups.sign_up(self.conn, "V003", "S931", source="web")

        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["created_at"], "2026-12-01 12:00:01")
        self.assertEqual(first_waiter["status"], "waitlist")
        self.assertEqual(first_waiter["position"], 1)
        self.assertEqual(second_waiter["status"], "waitlist")
        self.assertEqual(second_waiter["position"], 2)


def _at(now):
    """Return a zero-argument clock that always returns `now`."""
    return lambda: now


def _signup_rows(conn):
    return [dict(row) for row in conn.execute("SELECT * FROM signups ORDER BY id").fetchall()]


# S001 is 2026-12-14 上午 08:30–12:00 and S002 is 2026-12-14 下午 13:30–17:00 in the seeded data.


class StartDeadlineSignUpTests(_SignupTestCase):
    """Spec D1: a volunteer cannot sign up for a shift that has started."""

    def _volunteer_sign_up(self, volunteer_id, shift_id, now):
        return _signups().sign_up(
            self.conn, volunteer_id, shift_id, source="web", enforce_start=True, clock=_at(now)
        )

    def test_morning_sign_up_allowed_one_second_before_start(self):
        result = self._volunteer_sign_up("V001", "S001", "2026-12-14 08:29:59")

        self.assertEqual(result["status"], "confirmed")

    def test_morning_sign_up_rejected_at_exact_start(self):
        with self.assertRaises(RuleError) as cm:
            self._volunteer_sign_up("V001", "S001", "2026-12-14 08:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(cm.exception.message, "班別已開始，無法報名")
        count = self.conn.execute("SELECT COUNT(*) FROM signups WHERE volunteer_id = 'V001'").fetchone()[0]
        self.assertEqual(count, 0)

    def test_afternoon_sign_up_allowed_one_second_before_start(self):
        result = self._volunteer_sign_up("V001", "S002", "2026-12-14 13:29:59")

        self.assertEqual(result["status"], "confirmed")

    def test_afternoon_sign_up_rejected_at_exact_start(self):
        with self.assertRaises(RuleError) as cm:
            self._volunteer_sign_up("V001", "S002", "2026-12-14 13:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")

    def test_captain_sign_up_is_not_restricted_after_start(self):
        result = _signups().sign_up(
            self.conn, "V001", "S001", source="captain", clock=_at("2026-12-14 09:00:00")
        )
        explicit_off = _signups().sign_up(
            self.conn, "V002", "S001", source="captain", enforce_start=False, clock=_at("2026-12-14 09:00:00")
        )

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(explicit_off["status"], "confirmed")

    def test_started_check_comes_before_suspension(self):
        with self.assertRaises(RuleError) as cm:
            self._volunteer_sign_up("V011", "S001", "2026-12-14 08:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")

    def test_unknown_shift_is_checked_before_start(self):
        with self.assertRaises(RuleError) as cm:
            self._volunteer_sign_up("V001", "S999", "2026-12-15 09:00:00")

        self.assertEqual(cm.exception.code, "UNKNOWN_SHIFT")

    def test_unparseable_slot_is_treated_as_not_started(self):
        add_shift(self.conn, "S950", "2026-12-14", "全天", "測試崗位", 3)

        result = self._volunteer_sign_up("V001", "S950", "2026-12-14 23:59:59")

        self.assertEqual(result["status"], "confirmed")

    def test_rejected_sign_up_leaves_no_row_and_promotes_nobody(self):
        self._fill_s900_with_three_confirmed_and_two_waitlist()
        before = _signup_rows(self.conn)

        with self.assertRaises(RuleError) as cm:
            self._volunteer_sign_up("V006", "S900", "2026-12-20 08:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")
        self.assertEqual(_signup_rows(self.conn), before)


class StartDeadlineCancelTests(_SignupTestCase):
    """Spec D1: a volunteer cannot cancel a sign-up on a shift that has started."""

    def _volunteer_cancel(self, signup_id, volunteer_id, now):
        return _signups().cancel(
            self.conn,
            signup_id,
            actor_role="volunteer",
            actor_id=volunteer_id,
            enforce_start=True,
            clock=_at(now),
        )

    def test_volunteer_cancel_allowed_one_second_before_start(self):
        signup = self._sign_up("V001", "S001")

        outcome = self._volunteer_cancel(signup["id"], "V001", "2026-12-14 08:29:59")

        self.assertEqual(outcome["cancelled"]["status"], "cancelled")
        self.assertEqual(self._status(signup["id"]), "cancelled")

    def test_volunteer_cancel_rejected_at_exact_start(self):
        signup = self._sign_up("V001", "S001")

        with self.assertRaises(RuleError) as cm:
            self._volunteer_cancel(signup["id"], "V001", "2026-12-14 08:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(cm.exception.message, "班別已開始，無法取消")
        self.assertEqual(self._status(signup["id"]), "confirmed")

    def test_captain_cancel_is_not_restricted_after_start(self):
        signup = self._sign_up("V001", "S001")

        _signups().cancel(
            self.conn, signup["id"], actor_role="captain", actor_id="captain", clock=_at("2026-12-14 09:00:00")
        )

        self.assertEqual(self._status(signup["id"]), "cancelled")

    def test_rejected_cancel_promotes_nobody_and_changes_nothing(self):
        results = self._fill_s900_with_three_confirmed_and_two_waitlist()
        before = _signup_rows(self.conn)

        with self.assertRaises(RuleError) as cm:
            self._volunteer_cancel(results[1]["id"], "V002", "2026-12-20 08:30:00")

        self.assertEqual(cm.exception.code, "SHIFT_STARTED")
        self.assertEqual(_signup_rows(self.conn), before)

    def test_already_cancelled_is_checked_before_start(self):
        signup = self._sign_up("V001", "S001")
        _signups().cancel(self.conn, signup["id"], actor_role="captain", actor_id="captain")

        with self.assertRaises(RuleError) as cm:
            self._volunteer_cancel(signup["id"], "V001", "2026-12-14 09:00:00")

        self.assertEqual(cm.exception.code, "ALREADY_CANCELLED")

    def test_forbidden_is_checked_before_start(self):
        signup = self._sign_up("V001", "S001")

        with self.assertRaises(RuleError) as cm:
            self._volunteer_cancel(signup["id"], "V002", "2026-12-14 09:00:00")

        self.assertEqual(cm.exception.code, "FORBIDDEN")


class StartDeadlineClockTests(_SignupTestCase):
    """Spec D2: the clock is read once, inside the write transaction, and its value is shared."""

    def test_sign_up_reads_clock_once_inside_transaction(self):
        calls = []

        def clock():
            calls.append(self.conn.in_transaction)
            return "2026-12-08 10:00:00"

        _signups().sign_up(self.conn, "V001", "S001", source="web", clock=clock)

        self.assertEqual(calls, [True])

    def test_sign_up_with_explicit_created_at_still_reads_clock_once(self):
        calls = []

        def clock():
            calls.append(self.conn.in_transaction)
            return "2026-12-08 10:00:00"

        _signups().sign_up(
            self.conn, "V001", "S001", source="web", created_at="2026-12-01 09:00:00", clock=clock
        )

        self.assertEqual(calls, [True])

    def test_cancel_reads_clock_once_inside_transaction(self):
        signup = self._sign_up("V001", "S001")
        calls = []

        def clock():
            calls.append(self.conn.in_transaction)
            return "2026-12-08 10:00:00"

        _signups().cancel(
            self.conn, signup["id"], actor_role="volunteer", actor_id="V001", enforce_start=True, clock=clock
        )

        self.assertEqual(calls, [True])

    def test_clock_value_becomes_created_at_when_not_supplied(self):
        result = _signups().sign_up(self.conn, "V001", "S001", source="web", clock=_at("2026-12-08 10:00:00"))

        stored = self.conn.execute("SELECT created_at FROM signups WHERE id = ?", (result["id"],)).fetchone()[0]
        self.assertEqual(result["created_at"], "2026-12-08 10:00:00")
        self.assertEqual(stored, "2026-12-08 10:00:00")

    def test_supplied_created_at_is_kept_and_clock_drives_the_start_check(self):
        with self.assertRaises(RuleError) as cm:
            _signups().sign_up(
                self.conn,
                "V001",
                "S001",
                source="web",
                created_at="2026-12-01 09:00:00",
                enforce_start=True,
                clock=_at("2026-12-14 08:30:00"),
            )
        self.assertEqual(cm.exception.code, "SHIFT_STARTED")

        result = _signups().sign_up(
            self.conn,
            "V001",
            "S001",
            source="web",
            created_at="2026-12-01 09:00:00",
            enforce_start=True,
            clock=_at("2026-12-14 08:29:59"),
        )
        self.assertEqual(result["created_at"], "2026-12-01 09:00:00")


class EndedFlagTests(_SignupTestCase):
    """Spec D1: `ended` is True when the clock time is at or after the shift start."""

    def test_list_shifts_ended_before_between_and_after_two_shifts_of_one_day(self):
        cases = {
            "2026-12-13 23:59:59": {"S001": False, "S002": False},
            "2026-12-14 08:00:00": {"S001": False, "S002": False},
            "2026-12-14 12:00:00": {"S001": True, "S002": False},
            "2026-12-14 17:00:00": {"S001": True, "S002": True},
        }
        for now, expected in cases.items():
            with self.subTest(now=now):
                by_volunteer = {
                    s["id"]: s for s in _signups().list_shifts_for_volunteer(self.conn, "V001", clock=_at(now))
                }
                captain_view = {
                    s["id"]: s for s in _signups().list_shifts_for_volunteer(self.conn, clock=_at(now))
                }
                for shift_id, ended in expected.items():
                    self.assertIs(by_volunteer[shift_id]["ended"], ended)
                    self.assertIs(captain_view[shift_id]["ended"], ended)

    def test_list_for_volunteer_ended_flag_per_signup(self):
        self._sign_up("V001", "S001")
        self._sign_up("V001", "S002")

        items = _signups().list_for_volunteer(self.conn, "V001", clock=_at("2026-12-14 12:00:00"))

        self.assertEqual(
            {item["shift"]["id"]: item["ended"] for item in items},
            {"S001": True, "S002": False},
        )



if __name__ == "__main__":
    unittest.main()
