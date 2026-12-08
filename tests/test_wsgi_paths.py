"""WSGI tests for static files and path decoding.

Split from tests/test_wsgi.py to keep each file under the line limit. The WSGI callable is
called directly with hand-built environ dicts (no sockets, no threads). The last class runs
the same paths through the real local server.

Decoding. A WSGI server decodes the request target once and puts the result in PATH_INFO.
The app does not decode it again. The tests below set PATH_INFO the way wsgiref does
(`unquote(raw, "iso-8859-1")`) and check that each handler sees the value that the old
handler produced from the raw URL.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from tests import test_http_e2e as e2e  # module import only: its test classes are not collected twice
from tests.test_wsgi import AppTestCase, CAPTAIN, as_volunteer, call, error_code, forbid_resolve
from vsched import rules, routes
from vsched.wsgi import _path_text

_ORIGINAL_RESOLVE = Path.resolve


def wsgiref_path_info(raw_target: str) -> str:
    """Return PATH_INFO as wsgiref sets it for a raw request target (path part only)."""
    return unquote(raw_target, "iso-8859-1")


class StaticTests(AppTestCase):
    def test_valid_static_files_have_types_and_headers(self) -> None:
        app = self.make_app()
        cases = (
            ("/", "index.html", "text/html; charset=utf-8"),
            ("/static/index.html", "index.html", "text/html; charset=utf-8"),
            ("/static/app.js", "app.js", "text/javascript; charset=utf-8"),
            ("/static/ui.js", "ui.js", "text/javascript; charset=utf-8"),
            ("/static/style.css", "style.css", "text/css; charset=utf-8"),
        )
        for path, filename, content_type in cases:
            with self.subTest(path=path):
                status, headers, body = call(app, "GET", path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], content_type)
                self.assertEqual(body, (routes.STATIC_ROOT / filename).read_bytes())
                self.assertEqual(headers["Cache-Control"], "no-cache")
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_html_responses_carry_csp_and_referrer_policy(self) -> None:
        _, headers, _ = call(self.make_app(), "GET", "/")
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        _, js_headers, _ = call(self.make_app(), "GET", "/static/app.js")
        self.assertNotIn("Content-Security-Policy", js_headers)

    def test_every_rejected_static_path_is_404_and_never_reaches_resolve(self) -> None:
        app = self.make_app()
        for raw in e2e.StaticPathTests.REJECTED:
            for path in (raw, unquote(raw)):  # literal form and the form a server would decode to
                with self.subTest(path=path):
                    with forbid_resolve():
                        status, _, body = call(app, "GET", path)
                    self.assertEqual((status, error_code(body)), (404, "NOT_FOUND"))

    def test_positive_control_valid_static_path_does_reach_resolve(self) -> None:
        app = self.make_app()
        with mock.patch.object(
            Path, "resolve", autospec=True,
            side_effect=lambda self, *a, **k: _ORIGINAL_RESOLVE(self, *a, **k),
        ) as resolve:
            status, _, _ = call(app, "GET", "/static/app.js")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(resolve.call_count, 1)

    def test_missing_file_and_unlisted_suffix_are_404(self) -> None:
        app = self.make_app()
        for path in ("/static/nope.js", "/static/index.py"):
            with self.subTest(path=path):
                self.assertEqual(call(app, "GET", path)[0], 404)


class PathDecodingTests(AppTestCase):
    """PATH_INFO is decoded by the server once. The app and its handlers must not decode it again."""

    def test_path_text_decodes_the_latin1_bytes_as_utf8_and_nothing_more(self) -> None:
        self.assertEqual(_path_text({"PATH_INFO": "/a%2e"}), "/a%2e")  # no second percent-decode
        self.assertEqual(_path_text({"PATH_INFO": "中".encode("utf-8").decode("latin-1")}), "中")

    def test_empty_path_info_is_the_root_path(self) -> None:
        # Vercel may send an empty PATH_INFO for GET /. It is always the root (decision C1).
        self.assertEqual(_path_text({"PATH_INFO": ""}), "/")
        self.assertEqual(_path_text({"PATH_INFO": "", "SCRIPT_NAME": ""}), "/")
        self.assertEqual(_path_text({"PATH_INFO": "", "SCRIPT_NAME": "/app"}), "/")
        self.assertEqual(_path_text({}), "/")

    def test_non_empty_path_info_is_unchanged_by_script_name(self) -> None:
        self.assertEqual(_path_text({"PATH_INFO": "/x", "SCRIPT_NAME": "/app"}), "/x")
        self.assertEqual(_path_text({"PATH_INFO": "/", "SCRIPT_NAME": ""}), "/")

    def test_empty_target_is_the_index_page_with_or_without_script_name(self) -> None:
        app = self.make_app()
        for extra in ({"SCRIPT_NAME": ""}, {"SCRIPT_NAME": "/app"}):
            with self.subTest(extra=extra):
                status, headers, body = call(app, "GET", "", extra_environ=extra)
                self.assertEqual(status, 200)
                self.assertTrue(headers["Content-Type"].startswith("text/html"))
                self.assertIn(b"<!DOCTYPE html>", body)

    def test_path_text_gives_the_same_text_as_one_unquote_of_the_raw_target(self) -> None:
        # Bytes that are not valid UTF-8 become U+FFFD, as unquote's default replace does.
        for raw in ("/static/%E4%B8%AD.css", "/api/%FF/x", "/a%E4%B8%AD%E6%96%87", "/x%2F%2e"):
            with self.subTest(raw=raw):
                self.assertEqual(_path_text({"PATH_INFO": wsgiref_path_info(raw)}), unquote(raw))

    def test_path_text_passes_text_that_is_not_latin1_through_unchanged(self) -> None:
        self.assertEqual(_path_text({"PATH_INFO": "/中/x"}), "/中/x")

    def test_literal_percent_encoded_dots_in_path_info_are_rejected(self) -> None:
        app = self.make_app()
        for path in ("/static/%2e%2e/app.py", "/static/%2E%2E/app.py", "/static/%252e%252e/app.py"):
            with self.subTest(path=path):
                self.assertEqual(call(app, "GET", path)[0], 404)
        status, _, body = call(app, "POST", "/api/signups/%2e%2e/cancel", headers=as_volunteer("V001"))
        self.assertEqual((status, error_code(body)), (404, "NOT_FOUND"))

    def test_decoded_traversal_forms_end_in_404(self) -> None:
        app = self.make_app()
        for path in ("/api/../", "/static/../app.py", "/static//host/share/x", "/static/a/../../app.py"):
            with self.subTest(path=path):
                self.assertEqual(call(app, "GET", path)[0], 404)
        status, _, body = call(app, "POST", "/api/signups/../cancel", headers=as_volunteer("V001"))
        self.assertEqual((status, error_code(body)), (404, "NOT_FOUND"))

    def test_decoded_slash_adds_a_segment_and_matches_no_route(self) -> None:
        # The raw form /api/captain/suspensions/V0%2F1/lift decodes to this PATH_INFO.
        path = wsgiref_path_info("/api/captain/suspensions/V0%2F1/lift")
        status, _, _ = call(self.make_app(), "POST", path, headers=CAPTAIN)
        self.assertEqual(status, 404)

    def test_handler_sees_the_value_the_old_handler_gave_for_the_same_raw_url(self) -> None:
        # The old handler unquoted the raw segment once. wsgiref does that decode now, and the
        # handler must receive the same text without a second decode.
        app = self.make_app()
        for raw_segment in ("V0%2511", "V0%252511"):
            with self.subTest(raw_segment=raw_segment):
                path_info = wsgiref_path_info(f"/api/captain/suspensions/{raw_segment}/lift")
                with mock.patch("vsched.rules.lift_suspension", side_effect=rules.lift_suspension) as spy:
                    status, _, _ = call(app, "POST", path_info, headers=CAPTAIN)
                self.assertNotEqual(status, 500)
                self.assertEqual(spy.call_args.args[1], unquote(raw_segment))

    def test_percent_already_in_path_info_is_not_decoded_again(self) -> None:
        # PATH_INFO "V0%2511" must reach the handler as "V0%2511", not "V0%11".
        with mock.patch("vsched.rules.lift_suspension", side_effect=rules.lift_suspension) as spy:
            status, _, _ = call(self.make_app(), "POST", "/api/captain/suspensions/V0%2511/lift", headers=CAPTAIN)
        self.assertNotEqual(status, 500)
        self.assertEqual(spy.call_args.args[1], "V0%2511")

    def test_normal_ids_work_through_the_decoding_path(self) -> None:
        app = self.make_app()
        status, _, body = call(
            app, "POST", "/api/captain/suspensions/V011/lift", headers=CAPTAIN,
            body=json.dumps({"reason": "測試解除"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["lift"]["reason"], "測試解除")
        self.assertEqual(call(app, "GET", "/api/captain/shifts/S001/roster", headers=CAPTAIN)[0], 200)

    def test_non_ascii_path_info_is_decoded_from_latin1_bytes(self) -> None:
        # PEP 3333 hands over UTF-8 bytes as latin-1 text. The handler must see "中".
        app = self.make_app()
        path = "/api/captain/suspensions/" + "中".encode("utf-8").decode("latin-1") + "/lift"
        with mock.patch("vsched.rules.lift_suspension", side_effect=rules.lift_suspension) as spy:
            status, _, _ = call(app, "POST", path, headers=CAPTAIN)
        self.assertNotEqual(status, 500)
        self.assertEqual(spy.call_args.args[1], "中")

    def test_invalid_utf8_in_path_info_is_not_a_server_error(self) -> None:
        app = self.make_app()
        status, _, _ = call(app, "POST", "/api/captain/suspensions/" + "\xff" + "/lift", headers=CAPTAIN)
        self.assertNotEqual(status, 500)
        self.assertEqual(call(app, "GET", "/static/" + "\xff" + ".css")[0], 404)

    def test_literal_percent_static_name_is_rejected_not_decoded(self) -> None:
        self.assertEqual(call(self.make_app(), "GET", "/static/app%2Ejs")[0], 404)

    def test_chinese_static_name_is_404_not_500(self) -> None:
        app = self.make_app()
        for path in ("/static/中.css", "/static/" + "中".encode("utf-8").decode("latin-1") + ".css"):
            with self.subTest(path=path):
                status, _, body = call(app, "GET", path)
                self.assertEqual((status, error_code(body)), (404, "NOT_FOUND"))


class RealServerPathTests(e2e.ServerTestCase):
    """The same paths through the in-process wsgiref server, where the decoding really happens."""

    def test_encoded_dot_dot_static_paths_are_404_through_the_server(self) -> None:
        for path in ("/static/%2e%2e/app.py", "/static/%2E%2E/app.py", "/static/%252e%252e/app.py",
                     "/static/%2e%2e%2fapp.py"):
            with self.subTest(path=path):
                reply = self.get(path)
                self.assertEqual((reply.status, reply.error_code), (404, "NOT_FOUND"))

    def test_double_encoded_dots_in_an_id_are_404_through_the_server(self) -> None:
        reply = self.post("/api/signups/%252e%252e/cancel", headers=as_volunteer("V001"))
        self.assertEqual((reply.status, reply.error_code), (404, "NOT_FOUND"))

    def test_encoded_slash_in_an_id_matches_no_route_through_the_server(self) -> None:
        self.assertEqual(self.post("/api/captain/suspensions/V0%2F1/lift", {"reason": "x"}, CAPTAIN).status, 404)
        self.assertEqual(self.get("/api/captain/shifts/S001%2Fx/roster", CAPTAIN).status, 404)

    def test_normal_and_percent_encoded_ids_give_the_same_reply(self) -> None:
        plain = self.post("/api/signups/1/cancel", headers=as_volunteer("V001"))
        encoded = self.post("/api/signups/%31/cancel", headers=as_volunteer("V001"))
        self.assertEqual((plain.status, plain.error_code), (encoded.status, encoded.error_code))
        self.assertEqual(self.get("/api/captain/shifts/%53001/roster", CAPTAIN).status, 200)
        self.assertEqual(self.get("/api/captain/shifts/S001/roster", CAPTAIN).status, 200)

    def test_encoded_normal_volunteer_id_reaches_the_handler_once_decoded(self) -> None:
        reply = self.post(
            "/api/captain/suspensions/%56011/lift", {"reason": "經由編碼路徑解除"}, CAPTAIN
        )
        self.assertEqual(reply.status, 200)
        self.assertEqual(reply.json()["lift"]["reason"], "經由編碼路徑解除")

    def test_chinese_static_name_is_404_through_the_server(self) -> None:
        reply = self.get("/static/%E4%B8%AD%E6%96%87.css")
        self.assertEqual((reply.status, reply.error_code), (404, "NOT_FOUND"))
