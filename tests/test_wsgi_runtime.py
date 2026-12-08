"""WSGI tests for error mapping, connection handling, lazy initialisation and concurrency.

Split from tests/test_wsgi.py to keep each file under the line limit. The app is called
directly. Only the two concurrency tests start threads, and they do not open sockets.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import threading
from unittest import mock

from tests import helpers
from tests.test_http_e2e import RACE_VOLUNTEERS
from tests.test_wsgi import AppTestCase, CAPTAIN, START_NOW, as_volunteer, call, error_code, patched_route
from vsched import db, routes, seed
from vsched.wsgi import create_app


class ErrorTests(AppTestCase):
    def test_unexpected_error_is_a_generic_500_and_the_traceback_goes_to_wsgi_errors(self) -> None:
        def boom(req):
            raise RuntimeError("secret-detail-xyz")

        errors = io.StringIO()
        with patched_route("/api/identities", fn=boom):
            status, _, body = call(
                self.make_app(), "GET", "/api/identities", extra_environ={"wsgi.errors": errors}
            )
        self.assertEqual((status, error_code(body)), (500, "INTERNAL"))
        self.assertEqual(json.loads(body)["error"]["message"], routes.INTERNAL_MESSAGE)
        self.assertNotIn(b"secret-detail-xyz", body)
        self.assertNotIn(b"Traceback", body)
        self.assertIn("Traceback", errors.getvalue())
        self.assertIn("secret-detail-xyz", errors.getvalue())

    def test_locked_database_is_503_busy_without_a_traceback(self) -> None:
        def locked(req):
            raise sqlite3.OperationalError("database is locked")

        errors = io.StringIO()
        with patched_route("/api/identities", fn=locked):
            status, _, body = call(self.make_app(), "GET", "/api/identities", extra_environ={"wsgi.errors": errors})
        self.assertEqual((status, error_code(body)), (503, "BUSY"))
        self.assertEqual(errors.getvalue(), "")

    def test_other_operational_error_is_500_with_traceback_in_wsgi_errors(self) -> None:
        def broken(req):
            raise sqlite3.OperationalError("no such table: nothing")

        errors = io.StringIO()
        with patched_route("/api/identities", fn=broken):
            status, _, _ = call(self.make_app(), "GET", "/api/identities", extra_environ={"wsgi.errors": errors})
        self.assertEqual(status, 500)
        self.assertIn("no such table", errors.getvalue())

    def test_rule_error_keeps_its_status_and_detail(self) -> None:
        app = self.make_app(now=START_NOW)
        status, data = self.signup(app, "V001", "S001")
        self.assertEqual(status, 409)
        self.assertEqual(data["error"]["detail"], {})


class ConnectionTests(AppTestCase):
    def test_each_database_connection_is_closed_after_its_request(self) -> None:
        app = self.make_app()
        opened: list = []
        real_connect = db.connect

        def spy(path):
            conn = real_connect(path)
            opened.append(conn)
            return conn

        with mock.patch("vsched.db.connect", side_effect=spy):
            call(app, "GET", "/api/shifts", headers=as_volunteer("V001"))
            call(app, "POST", "/api/signups", headers=as_volunteer("V001"), body=b"{")
        self.assertEqual(len(opened), 2)
        for conn in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")

    def test_static_and_index_open_no_database_connection(self) -> None:
        app = self.make_app()
        with mock.patch("vsched.db.connect", side_effect=AssertionError("DB opened")) as connect:
            self.assertEqual(call(app, "GET", "/")[0], 200)
            self.assertEqual(call(app, "GET", "/static/app.js")[0], 200)
        connect.assert_not_called()

    def test_connection_is_closed_when_the_handler_raises(self) -> None:
        def boom(req):
            raise RuntimeError("fail")

        opened: list = []
        real_connect = db.connect

        def spy(path):
            conn = real_connect(path)
            opened.append(conn)
            return conn

        with patched_route("/api/shifts", fn=boom), mock.patch("vsched.db.connect", side_effect=spy):
            status, _, _ = call(self.make_app(), "GET", "/api/shifts", headers=as_volunteer("V001"))
        self.assertEqual(status, 500)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].execute("SELECT 1")


class InitTests(AppTestCase):
    def test_init_true_creates_and_seeds_the_database_at_creation(self) -> None:
        app = self.make_app()
        self.assertTrue(os.path.exists(self.db_path))
        _, _, body = call(app, "GET", "/api/identities")
        self.assertEqual(len(json.loads(body)["volunteers"]), 30)

    def test_init_false_touches_nothing_until_the_first_request(self) -> None:
        app = create_app(self.db_path, clock=helpers.fixed_clock(), init=False)
        self.assertFalse(os.path.exists(self.db_path))
        self.assertEqual(call(app, "GET", "/api/identities")[0], 200)
        self.assertTrue(os.path.exists(self.db_path))

    def test_init_true_propagates_a_seeding_failure_to_the_caller(self) -> None:
        with mock.patch("vsched.seed.seed_if_empty", side_effect=RuntimeError("disk broke")):
            with self.assertRaises(RuntimeError):
                self.make_app()

    def test_failed_lazy_init_is_500_and_the_next_request_retries(self) -> None:
        app = create_app(self.db_path, clock=helpers.fixed_clock(), init=False)
        errors = io.StringIO()
        with mock.patch("vsched.seed.seed_if_empty", side_effect=RuntimeError("disk broke")):
            status, _, body = call(app, "GET", "/api/identities", extra_environ={"wsgi.errors": errors})
        self.assertEqual((status, error_code(body)), (500, "INTERNAL"))
        self.assertIn("disk broke", errors.getvalue())
        status, _, body = call(app, "GET", "/api/identities")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["volunteers"]), 30)


class ConcurrencyTests(AppTestCase):
    def test_eight_first_requests_seed_once(self) -> None:
        app = create_app(self.db_path, clock=helpers.fixed_clock(), init=False)
        real_seed = seed.seed_if_empty
        barrier = threading.Barrier(8)
        statuses: list = []

        def worker() -> None:
            barrier.wait(timeout=10)
            statuses.append(call(app, "GET", "/api/identities")[0])

        with mock.patch("vsched.seed.seed_if_empty", side_effect=real_seed) as spy:
            threads = [threading.Thread(target=worker) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
            self.assertFalse(any(thread.is_alive() for thread in threads), "a worker hung")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(statuses, [200] * 8)
        _, _, body = call(app, "GET", "/api/captain/data-issues", headers=CAPTAIN)
        self.assertEqual(len(json.loads(body)["issues"]), 4)

    def test_twelve_threads_fill_a_three_seat_shift_exactly(self) -> None:
        app = self.make_app()
        replies: list = [None] * len(RACE_VOLUNTEERS)
        barrier = threading.Barrier(len(RACE_VOLUNTEERS))

        def worker(index: int, vid: str) -> None:
            barrier.wait(timeout=10)
            replies[index] = self.signup(app, vid, "S002")

        threads = [threading.Thread(target=worker, args=(i, v)) for i, v in enumerate(RACE_VOLUNTEERS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertFalse(any(thread.is_alive() for thread in threads), "a worker hung")
        self.assertTrue(all(reply is not None for reply in replies), "a worker did not finish")
        self.assertEqual([status for status, _ in replies], [201] * len(RACE_VOLUNTEERS))
        statuses = [data["status"] for _, data in replies]
        self.assertEqual(statuses.count("confirmed"), 3)
        self.assertEqual(statuses.count("waitlist"), 9)


