"""Tests for the WSGI application in `vsched.wsgi`.

The application is called directly with hand-built WSGI `environ` dicts. No socket is opened
and no thread is started. Each test gets its own temporary database and a fixed clock. The
request pipeline mirrors the former `http.server` handler, so these tests also pin the behaviour that
the HTTP end-to-end tests check through a real server. Static-file and path-decoding tests
live in tests/test_wsgi_paths.py. Error, connection, init and concurrency tests live in
tests/test_wsgi_runtime.py.
"""

from __future__ import annotations

import dataclasses
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import helpers
from vsched import routes
from vsched.wsgi import create_app

CAPTAIN = {"X-Role": "captain"}
START_NOW = "2026-12-14 09:00:00"
UTF8_BOM = b"\xef\xbb\xbf"
MAX_BODY = routes.MAX_BODY_BYTES
CAPTAIN_ROUTES = (
    ("GET", "/api/captain/overview"),
    ("GET", "/api/captain/shifts/S001/roster"),
    ("GET", "/api/captain/volunteers"),
    ("POST", "/api/captain/suspensions/V001/lift"),
    ("GET", "/api/captain/hours"),
    ("POST", "/api/captain/import/paper"),
    ("POST", "/api/captain/import/paper/sample"),
    ("GET", "/api/captain/import/history"),
    ("GET", "/api/captain/data-issues"),
    ("GET", "/api/captain/export/signups.csv"),
)


def as_volunteer(vid: str) -> dict:
    """Return the identity headers for a volunteer."""
    return {"X-Role": "volunteer", "X-Volunteer-Id": vid}


def call_pairs(app, method, path, headers=None, body=b"", query="",
               host="127.0.0.1:8000", extra_environ=None):
    """Call the WSGI app once. Return (status_int, [(name, value), ...], body_bytes)."""
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "SERVER_NAME": "127.0.0.1",
        "SERVER_PORT": "8000",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(body),
        "wsgi.errors": io.StringIO(),
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
    }
    if host is not None:
        environ["HTTP_HOST"] = host
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    for key, value in (extra_environ or {}).items():
        if value is None:
            environ.pop(key, None)
        else:
            environ[key] = value
    captured: dict = {}

    def start_response(status, response_headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = list(response_headers)

    data = b"".join(app(environ, start_response))
    return int(captured["status"].split(" ", 1)[0]), captured["headers"], data


def call(app, method, path, **kwargs):
    """Call the WSGI app once. Return (status_int, headers_dict, body_bytes)."""
    status, pairs, data = call_pairs(app, method, path, **kwargs)
    return status, dict(pairs), data


def error_code(body: bytes) -> str:
    """Return the error code of a JSON error body."""
    return json.loads(body.decode("utf-8"))["error"]["code"]


class SpyInput(io.BytesIO):
    """A request body stream that fails the test if anything reads it."""

    def read(self, size=-1):
        raise AssertionError("request body was read")


def forbid_resolve():
    """Patch Path.resolve so that any call fails the test."""
    return mock.patch.object(
        Path, "resolve", autospec=True,
        side_effect=AssertionError("Path.resolve was reached"),
    )


def patched_route(pattern: str, **changes):
    """Patch the route table so the route with this pattern uses the given fields."""
    table = tuple(
        dataclasses.replace(route, **changes) if route.pattern.pattern == pattern else route
        for route in routes.ROUTES
    )
    return mock.patch.object(routes, "ROUTES", table)


class AppTestCase(unittest.TestCase):
    """Creates a temp directory and a database path for each test."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vsched-wsgi-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db_path = str(Path(self.tmp) / "wsgi.db")

    def make_app(self, now: str = helpers.FIXED_NOW, **kwargs):
        """Create a seeded app with a fixed clock."""
        return create_app(self.db_path, clock=helpers.fixed_clock(now), **kwargs)

    def signup(self, app, vid: str, shift_id: str):
        """Sign a volunteer up as that volunteer. Return (status, parsed_json)."""
        body = json.dumps({"volunteer_id": vid, "shift_id": shift_id}).encode("utf-8")
        status, _, data = call(app, "POST", "/api/signups", headers=as_volunteer(vid), body=body)
        return status, json.loads(data.decode("utf-8"))


class IdentitiesTests(AppTestCase):
    def test_identities_is_public_and_lists_thirty_volunteers(self) -> None:
        status, _, body = call(self.make_app(), "GET", "/api/identities")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(len(data["volunteers"]), 30)
        self.assertEqual(data["roles"], ["volunteer", "captain"])

    def test_identities_reports_demo_mode_false_by_default(self) -> None:
        _, _, body = call(self.make_app(), "GET", "/api/identities")
        self.assertIs(json.loads(body)["demo_mode"], False)

    def test_identities_reports_demo_mode_true_when_configured(self) -> None:
        _, _, body = call(self.make_app(demo_mode=True), "GET", "/api/identities")
        self.assertIs(json.loads(body)["demo_mode"], True)

    def test_identities_keeps_existing_keys_and_adds_only_demo_mode(self) -> None:
        _, _, body = call(self.make_app(), "GET", "/api/identities")
        data = json.loads(body)
        self.assertEqual(set(data), {"volunteers", "roles", "demo_mode"})
        self.assertEqual(set(data["volunteers"][0]), {"id", "name", "team"})


class AuthTests(AppTestCase):
    def test_protected_routes_without_identity_are_401(self) -> None:
        app = self.make_app()
        for path in ("/api/shifts", "/api/my/signups", "/api/captain/overview"):
            with self.subTest(path=path):
                status, _, body = call(app, "GET", path)
                self.assertEqual(status, 401)
                self.assertEqual(error_code(body), "UNAUTHENTICATED")

    def test_unknown_role_is_401(self) -> None:
        status, _, body = call(self.make_app(), "GET", "/api/captain/overview", headers={"X-Role": "admin"})
        self.assertEqual((status, error_code(body)), (401, "UNAUTHENTICATED"))

    def test_volunteer_on_each_captain_route_is_403(self) -> None:
        app = self.make_app()
        for method, path in CAPTAIN_ROUTES:
            with self.subTest(method=method, path=path):
                status, _, body = call(app, method, path, headers=as_volunteer("V001"))
                self.assertEqual(status, 403)
                self.assertEqual(error_code(body), "FORBIDDEN")

    def test_captain_on_volunteer_route_is_403(self) -> None:
        status, _, body = call(self.make_app(), "GET", "/api/my/signups", headers=CAPTAIN)
        self.assertEqual((status, error_code(body)), (403, "FORBIDDEN"))

    def test_volunteer_id_missing_or_unknown_is_401(self) -> None:
        app = self.make_app()
        for headers in ({"X-Role": "volunteer"}, {"X-Role": "volunteer", "X-Volunteer-Id": "V999"}):
            with self.subTest(headers=headers):
                status, _, body = call(app, "GET", "/api/shifts", headers=headers)
                self.assertEqual((status, error_code(body)), (401, "UNAUTHENTICATED"))

    def test_role_is_trimmed_but_case_sensitive(self) -> None:
        app = self.make_app()
        status, _, _ = call(app, "GET", "/api/captain/overview", headers={"X-Role": "  captain  "})
        self.assertEqual(status, 200)
        status, _, _ = call(app, "GET", "/api/captain/overview", headers={"X-Role": "Captain"})
        self.assertEqual(status, 401)


class HostTests(AppTestCase):
    def test_loopback_names_are_accepted(self) -> None:
        app = self.make_app()
        hosts = (
            "localhost", "localhost:8000", "LOCALHOST:8000", "localhost.",
            "127.0.0.1", "127.0.0.1:8000", "[::1]", "[::1]:8000",
        )
        for host in hosts:
            with self.subTest(host=host):
                self.assertEqual(call(app, "GET", "/api/identities", host=host)[0], 200)

    def test_other_hosts_are_403_bad_host_without_connection_header(self) -> None:
        app = self.make_app()
        hosts = (
            "evil.example", "evil.example:8000", "127.0.0.1.evil.example",
            "localhost.evil.example", "[::1",
        )
        for host in hosts:
            with self.subTest(host=host):
                status, headers, body = call(app, "GET", "/api/identities", host=host)
                self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))
                self.assertNotIn("Connection", headers)
                self.assertIn("localhost", json.loads(body)["error"]["message"])

    def test_missing_or_empty_host_is_403(self) -> None:
        app = self.make_app()
        for host in (None, ""):
            with self.subTest(host=host):
                status, _, body = call(app, "GET", "/api/identities", host=host)
                self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))

    def test_duplicate_host_joined_by_comma_is_403_even_when_both_are_allowed(self) -> None:
        app = self.make_app()
        for host in ("127.0.0.1:8000,127.0.0.1:8000", "localhost,127.0.0.1", "localhost,"):
            with self.subTest(host=host):
                status, _, body = call(app, "GET", "/api/identities", host=host)
                self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))

    def test_extra_allowed_host_matches_case_insensitively_and_ignores_port(self) -> None:
        app = self.make_app(allowed_hosts=("my-site.vercel.app",))
        for host in ("my-site.vercel.app", "MY-SITE.vercel.app:443", "my-site.vercel.app."):
            with self.subTest(host=host):
                self.assertEqual(call(app, "GET", "/api/identities", host=host)[0], 200)

    def test_extra_allowed_host_has_no_wildcard_or_suffix_match(self) -> None:
        app = self.make_app(allowed_hosts=("my-site.vercel.app",))
        for host in ("other.vercel.app", "x.my-site.vercel.app", "my-site.vercel.app.evil.example"):
            with self.subTest(host=host):
                self.assertEqual(call(app, "GET", "/api/identities", host=host)[0], 403)

    def test_host_is_checked_before_auth_and_before_the_database_opens(self) -> None:
        app = self.make_app()
        with mock.patch("vsched.db.connect", side_effect=AssertionError("DB opened")) as connect:
            status, _, body = call(app, "GET", "/api/captain/overview", host="evil.example:8000")
        connect.assert_not_called()
        self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))


class BodyTests(AppTestCase):
    def test_declared_length_over_the_limit_is_413_and_the_body_is_not_read(self) -> None:
        app = self.make_app()
        status, headers, body = call(
            app, "POST", "/api/signups", headers=CAPTAIN,
            extra_environ={"CONTENT_LENGTH": str(MAX_BODY + 1), "wsgi.input": SpyInput(b"")},
        )
        self.assertEqual((status, error_code(body)), (413, "PAYLOAD_TOO_LARGE"))
        self.assertNotIn("Connection", headers)

    def test_body_exactly_at_the_limit_passes_the_length_check(self) -> None:
        # All spaces: the JSON check fails, so the answer is 400 and not 413.
        status, _, body = call(self.make_app(), "POST", "/api/signups", headers=CAPTAIN, body=b" " * MAX_BODY)
        self.assertEqual((status, error_code(body)), (400, "BAD_REQUEST"))
        self.assertEqual(json.loads(body)["error"]["message"], "請提供 JSON 內容")

    def test_negative_or_non_numeric_content_length_is_400(self) -> None:
        app = self.make_app()
        for raw in ("-1", "abc", "+5", "1e3", " "):
            with self.subTest(raw=raw):
                status, headers, body = call(
                    app, "POST", "/api/signups", headers=CAPTAIN, extra_environ={"CONTENT_LENGTH": raw}
                )
                self.assertEqual((status, error_code(body)), (400, "BAD_REQUEST"))
                self.assertNotIn("Connection", headers)

    def test_missing_content_length_means_no_body(self) -> None:
        status, _, _ = call(self.make_app(), "GET", "/api/identities", extra_environ={"CONTENT_LENGTH": None})
        self.assertEqual(status, 200)

    def test_transfer_encoding_is_400_and_the_body_is_not_read(self) -> None:
        status, headers, body = call(
            self.make_app(), "POST", "/api/signups", headers=CAPTAIN,
            extra_environ={"HTTP_TRANSFER_ENCODING": "chunked", "wsgi.input": SpyInput(b"")},
        )
        self.assertEqual((status, error_code(body)), (400, "BAD_REQUEST"))
        self.assertNotIn("Connection", headers)

    def test_short_body_is_400_incomplete(self) -> None:
        status, headers, body = call(
            self.make_app(), "POST", "/api/signups", headers=CAPTAIN,
            body=b"abcd", extra_environ={"CONTENT_LENGTH": "50"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["message"], "請求內容不完整")
        self.assertNotIn("Connection", headers)

    def test_malformed_json_is_400(self) -> None:
        app = self.make_app()
        cases = ((b"{", "JSON 格式錯誤"), (b"[1]", "JSON 內容須為物件"), (b"\xff", "JSON 格式錯誤"))
        for raw, message in cases:
            with self.subTest(raw=raw):
                status, headers, body = call(app, "POST", "/api/signups", headers=CAPTAIN, body=raw)
                self.assertEqual((status, error_code(body)), (400, "BAD_REQUEST"))
                self.assertEqual(json.loads(body)["error"]["message"], message)
                self.assertNotIn("Connection", headers)

    def test_signup_missing_ids_is_400(self) -> None:
        status, _, body = call(
            self.make_app(), "POST", "/api/signups", headers=CAPTAIN, body=b'{"shift_id": "S002"}'
        )
        self.assertEqual((status, error_code(body)), (400, "BAD_REQUEST"))


class RoutingTests(AppTestCase):
    def test_unknown_path_is_404(self) -> None:
        app = self.make_app()
        for path in ("/nope", "/api/identities/", "/api", "/static"):
            with self.subTest(path=path):
                status, headers, body = call(app, "GET", path)
                self.assertEqual((status, error_code(body)), (404, "NOT_FOUND"))
                self.assertNotIn("Connection", headers)

    def test_wrong_method_on_known_path_is_405(self) -> None:
        app = self.make_app()
        for method, path in (("POST", "/api/identities"), ("GET", "/api/signups"), ("DELETE", "/")):
            with self.subTest(method=method, path=path):
                status, _, body = call(app, method, path)
                self.assertEqual((status, error_code(body)), (405, "METHOD_NOT_ALLOWED"))

    def test_options_is_405_on_known_and_unknown_paths(self) -> None:
        app = self.make_app()
        for path in ("/api/identities", "/nope"):
            with self.subTest(path=path):
                status, _, body = call(app, "OPTIONS", path)
                self.assertEqual((status, error_code(body)), (405, "METHOD_NOT_ALLOWED"))

    def test_head_on_known_path_is_405_with_length_and_no_body(self) -> None:
        status, headers, body = call(self.make_app(), "HEAD", "/api/identities")
        self.assertEqual(status, 405)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers["Content-Length"]), 0)

    def test_head_on_unknown_path_is_404_as_before(self) -> None:
        status, _, body = call(self.make_app(), "HEAD", "/nope")
        self.assertEqual((status, body), (404, b""))

class RootPathTests(AppTestCase):
    """An empty or missing PATH_INFO is the application root, so the index page is served.

    Vercel's Python adapter may send an empty PATH_INFO for GET /. If that root were 404, the
    site would fail on every real visit. The accepted difference: a request with an empty
    target (`GET ?x`) gets the index page, where the old server gave 404 (review C1).
    """

    def assert_index_page(self, status, headers, body) -> None:
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertIn(b"<!DOCTYPE html>", body)

    def test_empty_path_info_with_empty_script_name_is_the_index_page(self) -> None:
        status, headers, body = call(
            self.make_app(), "GET", "", extra_environ={"SCRIPT_NAME": ""}
        )
        self.assert_index_page(status, headers, body)

    def test_empty_path_info_under_a_script_name_is_the_index_page(self) -> None:
        status, headers, body = call(
            self.make_app(), "GET", "", extra_environ={"SCRIPT_NAME": "/app"}
        )
        self.assert_index_page(status, headers, body)

    def test_missing_path_info_key_is_the_index_page(self) -> None:
        status, headers, body = call(
            self.make_app(), "GET", "/", extra_environ={"PATH_INFO": None}
        )
        self.assert_index_page(status, headers, body)

    def test_root_path_info_is_the_index_page(self) -> None:
        status, headers, body = call(self.make_app(), "GET", "/")
        self.assert_index_page(status, headers, body)

    def test_empty_path_info_with_post_is_405_not_another_route(self) -> None:
        status, _, body = call(self.make_app(), "POST", "")
        self.assertEqual((status, error_code(body)), (405, "METHOD_NOT_ALLOWED"))

    def test_empty_path_info_still_fails_the_host_check_first(self) -> None:
        app = self.make_app()
        with mock.patch("vsched.db.connect", side_effect=AssertionError("DB opened")) as connect:
            status, _, body = call(app, "GET", "", host="evil.example:8000")
        connect.assert_not_called()
        self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))


class FlowTests(AppTestCase):
    def test_signup_waitlist_then_cancel_promotes_the_first_waitlisted(self) -> None:
        app = self.make_app()
        signup_ids = {}
        for vid in ("V001", "V002", "V003"):
            status, data = self.signup(app, vid, "S002")  # S002: capacity 3
            self.assertEqual((status, data["status"]), (201, "confirmed"))
            signup_ids[vid] = data["id"]
        status, fourth = self.signup(app, "V004", "S002")
        self.assertEqual((status, fourth["status"], fourth["position"]), (201, "waitlist", 1))

        status, _, body = call(app, "POST", f"/api/signups/{signup_ids['V001']}/cancel", headers=as_volunteer("V001"))
        cancelled = json.loads(body)
        self.assertEqual(status, 200)
        # A volunteer caller gets the minimal promoted object; V004's identity is covered in tests/test_privacy.py.
        self.assertEqual(cancelled["promoted"], {"shift_id": "S002", "status": "confirmed"})

        _, _, body = call(app, "GET", "/api/my/signups", headers=as_volunteer("V004"))
        mine = json.loads(body)["signups"]
        self.assertEqual([(s["shift"]["id"], s["status"]) for s in mine], [("S002", "confirmed")])

    def test_volunteer_cannot_sign_up_another_volunteer(self) -> None:
        app = self.make_app()
        body = json.dumps({"volunteer_id": "V002", "shift_id": "S002"}).encode("utf-8")
        status, _, data = call(app, "POST", "/api/signups", headers=as_volunteer("V001"), body=body)
        self.assertEqual((status, error_code(data)), (403, "FORBIDDEN"))


class ImportExportTests(AppTestCase):
    def test_paper_sample_import_counts(self) -> None:
        status, _, body = call(self.make_app(), "POST", "/api/captain/import/paper/sample", headers=CAPTAIN)
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(
            (data["total"], data["accepted"], data["confirmed"], data["waitlist"]), (32, 28, 24, 4)
        )
        self.assertEqual([row["row"] for row in data["rejected"]], [11, 18, 19, 20])

    def test_paper_upload_must_be_utf8(self) -> None:
        status, _, body = call(self.make_app(), "POST", "/api/captain/import/paper", headers=CAPTAIN, body=b"\xff\xfe")
        self.assertEqual((status, error_code(body)), (400, "BAD_CSV"))

    def test_csv_exports_start_with_bom_and_are_attachments(self) -> None:
        app = self.make_app()
        for name in ("overview", "signups", "hours"):
            with self.subTest(name=name):
                status, headers, body = call(app, "GET", f"/api/captain/export/{name}.csv", headers=CAPTAIN)
                self.assertEqual(status, 200)
                self.assertTrue(body.startswith(UTF8_BOM))
                self.assertEqual(headers["Content-Disposition"], f'attachment; filename="{name}.csv"')
                self.assertEqual(headers["Cache-Control"], "no-store")
                headers["Content-Disposition"].encode("latin-1")

    def test_volunteer_cannot_export(self) -> None:
        status, _, body = call(self.make_app(), "GET", "/api/captain/export/hours.csv", headers=as_volunteer("V001"))
        self.assertEqual((status, error_code(body)), (403, "FORBIDDEN"))


class StartTimeTests(AppTestCase):
    """Spec D1 over WSGI: the 上午 shift (S001, 08:30) has started at 09:00 on 2026-12-14."""

    def test_volunteer_signup_on_a_started_shift_is_409(self) -> None:
        status, data = self.signup(self.make_app(now=START_NOW), "V001", "S001")
        self.assertEqual(status, 409)
        self.assertEqual((data["error"]["code"], data["error"]["message"]), ("SHIFT_STARTED", "班別已開始，無法報名"))

    def test_captain_signup_on_a_started_shift_is_allowed(self) -> None:
        body = json.dumps({"volunteer_id": "V001", "shift_id": "S001"}).encode("utf-8")
        status, _, _ = call(self.make_app(now=START_NOW), "POST", "/api/signups", headers=CAPTAIN, body=body)
        self.assertEqual(status, 201)

    def test_default_clock_is_db_now_str_and_a_normal_error_logs_nothing(self) -> None:
        with mock.patch("vsched.db.now_str", return_value=START_NOW):
            app = create_app(self.db_path)
        errors = io.StringIO()
        body = json.dumps({"volunteer_id": "V001", "shift_id": "S001"}).encode("utf-8")
        status, _, data = call(
            app, "POST", "/api/signups", headers=as_volunteer("V001"), body=body,
            extra_environ={"wsgi.errors": errors},
        )
        self.assertEqual((status, error_code(data)), (409, "SHIFT_STARTED"))
        self.assertEqual(errors.getvalue(), "")


class ResponseTests(AppTestCase):
    def test_every_response_has_matching_content_length_and_str_headers(self) -> None:
        app = self.make_app()
        requests = (
            ("GET", "/api/identities", {}),
            ("GET", "/", {}),
            ("GET", "/static/style.css", {}),
            ("GET", "/nope", {}),
            ("GET", "/api/captain/export/overview.csv", CAPTAIN),
            ("GET", "/api/shifts", {}),
            ("GET", "/api/shifts", {"X-Role": "volunteer", "X-Volunteer-Id": "V001"}),
        )
        for method, path, headers in requests:
            with self.subTest(method=method, path=path):
                status, pairs, body = call_pairs(app, method, path, headers=headers)
                declared = dict(pairs)["Content-Length"]
                self.assertEqual(int(declared), len(body))
                for name, value in pairs:
                    self.assertIsInstance(name, str)
                    self.assertIsInstance(value, str)
                    value.encode("latin-1")
                self.assertIn(status, (200, 401, 404))

    def test_head_responses_keep_headers_but_send_no_body(self) -> None:
        status, headers, body = call(self.make_app(), "HEAD", "/static/app.js")
        self.assertEqual(status, 405)
        self.assertEqual(body, b"")
        self.assertIn("Content-Length", headers)


if __name__ == "__main__":
    unittest.main()
