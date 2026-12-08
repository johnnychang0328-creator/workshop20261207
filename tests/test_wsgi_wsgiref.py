"""Tests that run the WSGI application through the real `wsgiref` request handler.

`wsgiref.handlers.SimpleHandler` is the handler behind `wsgiref.simple_server`, which is the
local server. The tests drive it in memory: stdin, stdout and stderr are `io` objects, and no
socket or thread is created. A response that breaks PEP 3333 (for example a `Connection`
header) becomes a 500 in this handler, so these tests catch what the direct-call tests in
tests/test_wsgi.py cannot see. The last class checks the guard in `vsched.wsgi._respond`.
"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from wsgiref.handlers import SimpleHandler
from wsgiref.util import is_hop_by_hop, setup_testing_defaults

from tests import helpers
from tests.test_wsgi import CAPTAIN, MAX_BODY, as_volunteer, call_pairs
from vsched import routes, wsgi
from vsched.wsgi import create_app

UTF8_BOM = b"\xef\xbb\xbf"
HOP_BY_HOP = (
    "Connection", "Keep-Alive", "Proxy-Authenticate", "Proxy-Authorization",
    "TE", "Trailers", "Transfer-Encoding", "Upgrade",
)
BODY_SIGNUP = b'{"volunteer_id": "V001", "shift_id": "S002"}'
REPRESENTATIVE_REQUESTS = (
    dict(method="GET", path="/api/identities"),
    dict(method="GET", path="/"),
    dict(method="GET", path="/static/style.css"),
    dict(method="GET", path="/static/app.js"),
    dict(method="GET", path="/static/missing.js"),
    dict(method="GET", path="/static/../app.js"),
    dict(method="GET", path="/api/shifts"),
    dict(method="GET", path="/api/captain/overview", headers=CAPTAIN),
    dict(method="GET", path="/api/captain/export/overview.csv", headers=CAPTAIN),
    dict(method="GET", path="/api/captain/export/hours.csv", headers=CAPTAIN),
    dict(method="HEAD", path="/api/identities"),
    dict(method="OPTIONS", path="/"),
    dict(method="GET", path="/nope"),
    dict(method="POST", path="/api/signups", host="evil.example:8000"),
    dict(method="POST", path="/api/signups", headers=CAPTAIN,
         extra_environ={"CONTENT_LENGTH": str(MAX_BODY + 1)}),
    dict(method="POST", path="/api/signups", headers=CAPTAIN,
         extra_environ={"HTTP_TRANSFER_ENCODING": "chunked"}),
    dict(method="POST", path="/api/signups", headers=CAPTAIN, body=b"{"),
    dict(method="POST", path="/api/signups", headers=as_volunteer("V001"), body=BODY_SIGNUP),
    dict(method="POST", path="/api/captain/import/paper/sample", headers=CAPTAIN),
)


def run_wsgiref(app, method, path, *, host="127.0.0.1:8000", headers=None, body=b"",
                content_length=None, query=""):
    """Run one request through wsgiref's SimpleHandler, in memory.

    Returns:
        (status_line, headers, body, stderr_text). `headers` is a list of (name, value)
        pairs as written on the wire, including any header that wsgiref adds itself.
    """
    environ: dict = {}
    setup_testing_defaults(environ)
    environ.update({
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "SERVER_PROTOCOL": "HTTP/1.0",
        "CONTENT_LENGTH": str(len(body)) if content_length is None else content_length,
    })
    if host is not None:
        environ["HTTP_HOST"] = host
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    stdout, stderr = io.BytesIO(), io.StringIO()
    handler = SimpleHandler(io.BytesIO(body), stdout, stderr, environ,
                            multithread=False, multiprocess=False)
    handler.run(app)
    head, _, payload = stdout.getvalue().partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    pairs = [tuple(part.strip() for part in line.split(":", 1)) for line in lines[1:] if line]
    return lines[0], pairs, payload, stderr.getvalue()


class WsgirefRequestTests(unittest.TestCase):
    """Each request goes through SimpleHandler. None may become a 500."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vsched-wsgiref-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = create_app(str(Path(self.tmp) / "wsgiref.db"), clock=helpers.fixed_clock())

    def request(self, method, path, **kwargs):
        """Run one request and return (status_int, headers, body). Fails on any stderr output."""
        status_line, headers, body, errors = run_wsgiref(self.app, method, path, **kwargs)
        self.assertEqual(errors, "", "wsgiref or the app wrote to stderr")
        for name, _ in headers:
            self.assertFalse(is_hop_by_hop(name), f"hop-by-hop header on the wire: {name}")
        return int(status_line.split()[1]), dict(headers), body

    def test_bad_host_is_403_bad_host_not_500(self) -> None:
        status, _, body = self.request("GET", "/api/identities", host="evil.example:8000")
        self.assertEqual((status, json.loads(body)["error"]["code"]), (403, "BAD_HOST"))

    def test_declared_length_over_the_limit_is_413_not_500(self) -> None:
        status, _, body = self.request(
            "POST", "/api/signups", headers=CAPTAIN, content_length=str(MAX_BODY + 1)
        )
        self.assertEqual((status, json.loads(body)["error"]["code"]), (413, "PAYLOAD_TOO_LARGE"))

    def test_transfer_encoding_is_400_not_500(self) -> None:
        status, _, body = self.request(
            "POST", "/api/signups", headers={**CAPTAIN, "Transfer-Encoding": "chunked"}
        )
        self.assertEqual((status, json.loads(body)["error"]["code"]), (400, "BAD_REQUEST"))

    def test_identities_is_200_with_json_body(self) -> None:
        status, headers, body = self.request("GET", "/api/identities")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertIs(json.loads(body)["demo_mode"], False)

    def test_request_body_is_read_through_wsgiref_input(self) -> None:
        status, _, body = self.request(
            "POST", "/api/signups", headers=as_volunteer("V001"), body=BODY_SIGNUP
        )
        self.assertEqual((status, json.loads(body)["status"]), (201, "confirmed"))

    def test_unknown_path_is_404_not_500(self) -> None:
        status, _, body = self.request("GET", "/nope")
        self.assertEqual((status, json.loads(body)["error"]["code"]), (404, "NOT_FOUND"))

    def test_csv_export_is_200_with_bom_and_attachment_header(self) -> None:
        status, headers, body = self.request("GET", "/api/captain/export/hours.csv", headers=CAPTAIN)
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(UTF8_BOM))
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="hours.csv"')
        self.assertEqual(int(headers["Content-Length"]), len(body))

    def test_static_file_is_200_with_its_exact_bytes(self) -> None:
        status, headers, body = self.request("GET", "/static/style.css")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/css"))
        self.assertEqual(body, (routes.STATIC_ROOT / "style.css").read_bytes())

    def test_head_request_sends_headers_and_no_body(self) -> None:
        status, headers, body = self.request("HEAD", "/api/identities")
        self.assertEqual((status, body), (405, b""))
        self.assertGreater(int(headers["Content-Length"]), 0)


class HopByHopScanTests(unittest.TestCase):
    """No response from a representative set of requests carries a hop-by-hop header."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vsched-hopscan-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = create_app(str(Path(self.tmp) / "scan.db"), clock=helpers.fixed_clock())

    def test_no_response_carries_a_hop_by_hop_header(self) -> None:
        statuses = set()
        for request in REPRESENTATIVE_REQUESTS:
            with self.subTest(**request):
                status, pairs, _ = call_pairs(self.app, **request)
                statuses.add(status)
                for name, _value in pairs:
                    self.assertFalse(is_hop_by_hop(name), f"hop-by-hop header: {name}")
                    self.assertNotIn(name.lower(), [h.lower() for h in HOP_BY_HOP])
        self.assertTrue({200, 201, 400, 401, 403, 404, 405, 413} <= statuses, statuses)


class HopByHopGuardTests(unittest.TestCase):
    """`_respond` refuses a header list that a strict server would reject, before start_response."""

    def respond(self, payload):
        started: list = []
        body = wsgi._respond(lambda *args: started.append(args), "GET", 200, payload)
        return body, started

    def test_every_hop_by_hop_header_is_refused_in_any_case(self) -> None:
        for name in HOP_BY_HOP + ("connection", "KEEP-ALIVE"):
            with self.subTest(name=name):
                payload = routes._Raw("text/plain; charset=utf-8", b"x", {name: "close"})
                with self.assertRaises(RuntimeError) as ctx:
                    self.respond(payload)
                self.assertIn(name, str(ctx.exception))

    def test_refused_response_never_reaches_start_response(self) -> None:
        started: list = []
        payload = routes._Raw("text/plain; charset=utf-8", b"x", {"Connection": "close"})
        with self.assertRaises(RuntimeError):
            wsgi._respond(lambda *args: started.append(args), "GET", 200, payload)
        self.assertEqual(started, [])

    def test_non_str_header_name_or_value_is_refused(self) -> None:
        for headers in ({"X-Bytes": b"1"}, {b"X-Name": "1"}):
            with self.subTest(headers=headers):
                payload = routes._Raw("text/plain; charset=utf-8", b"x", headers)
                with self.assertRaises(TypeError):
                    self.respond(payload)

    def test_normal_json_and_raw_responses_pass_the_guard(self) -> None:
        body, started = self.respond({"ok": True})
        self.assertEqual(body, [b'{"ok": true}'])
        self.assertEqual(
            [name for name, _ in started[0][1]],
            ["Content-Type", "Content-Length", "X-Content-Type-Options", "Cache-Control"],
        )
        body, started = self.respond(routes._Raw("text/css", b"a{}", {"Cache-Control": "no-cache"}))
        self.assertEqual(body, [b"a{}"])
        self.assertEqual(started[0][0], "200 OK")


if __name__ == "__main__":
    unittest.main()
