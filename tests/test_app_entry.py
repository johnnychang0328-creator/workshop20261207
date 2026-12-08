"""Tests for the WSGI entry point (``app.app``) and the local server's access log.

Covers: importing ``app.py`` has no side effects; the lazy application builds on the first
request, caches its result and retries after a failed build; Vercel-style configuration is
injected through ``app._load_config`` (``os.environ`` is never changed); early rejections
arrive as the right status through a real ``wsgiref`` server; the access line holds no query
string or body.

No test touches ``var/volunteer.db`` or ``/tmp``. Databases are in temp directories and
servers run in this process on 127.0.0.1 port 0.
"""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import app
from tests import helpers
from tests.test_wsgi import call, error_code
from vsched import config
from vsched import server as vsched_server

VERCEL_HOST = "my-site.vercel.app"
PROBE_SOURCE = Path(app.__file__).read_text(encoding="utf-8")


def _patch_env(env: dict):
    """Make ``app`` read ``env`` instead of ``os.environ``. The real environment is not changed."""
    return mock.patch.object(
        app, "_load_config", side_effect=lambda: config.config_from_environ(env, root=app.ROOT)
    )


class _TempDbCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db_file = self.tmp / "volunteer.db"

    def env(self, **extra: str) -> dict:
        """Return an environment mapping that points the database at the temp file."""
        return {"VSCHED_DB": str(self.db_file), **extra}


class ImportSideEffectTests(unittest.TestCase):
    def test_executing_app_py_performs_no_file_system_or_database_call(self) -> None:
        # The source is read before the guards are installed: reading it is not part of the import.
        code = compile(PROBE_SOURCE, app.__file__, "exec")
        guards = {
            "builtins.open": mock.patch("builtins.open", side_effect=AssertionError("open")),
            "os.makedirs": mock.patch("os.makedirs", side_effect=AssertionError("makedirs")),
            "os.mkdir": mock.patch("os.mkdir", side_effect=AssertionError("mkdir")),
            "os.replace": mock.patch("os.replace", side_effect=AssertionError("replace")),
            "pathlib.Path.mkdir": mock.patch("pathlib.Path.mkdir", side_effect=AssertionError("Path.mkdir")),
            "sqlite3.connect": mock.patch("sqlite3.connect", side_effect=AssertionError("connect")),
        }
        namespace: dict = {"__name__": "app_import_probe", "__file__": app.__file__}
        with contextlib.ExitStack() as stack:
            mocks = {name: stack.enter_context(patch) for name, patch in guards.items()}
            exec(code, namespace)
        for name, guard in mocks.items():
            with self.subTest(guard=name):
                guard.assert_not_called()
        self.assertTrue(callable(namespace["app"]))

    def test_app_and_application_are_the_same_callable(self) -> None:
        self.assertTrue(callable(app.app))
        self.assertIs(app.app, app.application)


class LazyBuildTests(_TempDbCase):
    def test_first_request_builds_the_app_and_serves_identities_locally(self) -> None:
        lazy = app._LazyApp()
        with _patch_env(self.env()):
            status, _, body = call(lazy, "GET", "/api/identities")

        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(len(data["volunteers"]), 30)
        self.assertIs(data["demo_mode"], False)
        self.assertTrue(self.db_file.exists())

    def test_second_request_reuses_the_cached_application(self) -> None:
        lazy = app._LazyApp()
        with _patch_env(self.env()), mock.patch.object(
            app.wsgi, "create_app", wraps=app.wsgi.create_app
        ) as spy:
            for _ in range(2):
                self.assertEqual(call(lazy, "GET", "/api/identities")[0], 200)

        self.assertEqual(spy.call_count, 1)

    def test_concurrent_first_requests_build_the_application_once(self) -> None:
        lazy = app._LazyApp()
        statuses: list[int] = []

        def worker() -> None:
            statuses.append(call(lazy, "GET", "/api/identities")[0])

        with _patch_env(self.env()), mock.patch.object(
            app.wsgi, "create_app", wraps=app.wsgi.create_app
        ) as spy:
            threads = [threading.Thread(target=worker) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
            self.assertFalse(any(thread.is_alive() for thread in threads), "a worker hung")

        self.assertEqual(statuses, [200] * 8)
        self.assertEqual(spy.call_count, 1)

    def test_relative_vsched_db_resolves_under_the_repository_root(self) -> None:
        with _patch_env({"VSCHED_DB": "rel-dir/x.db"}), mock.patch.object(app.wsgi, "create_app") as create:
            app._build_app()

        self.assertEqual(create.call_args.args[0], app.ROOT / "rel-dir" / "x.db")

    def test_vercel_without_vsched_db_resolves_to_tmp_and_build_is_stubbed(self) -> None:
        env = {"VERCEL": "1"}
        self.assertEqual(config.config_from_environ(env, root=app.ROOT).db_path, "/tmp/volunteer.db")

        with _patch_env(env), mock.patch.object(app.wsgi, "create_app") as create:
            app._build_app()

        self.assertEqual(create.call_args.args[0], Path("/tmp/volunteer.db"))
        self.assertEqual(create.call_args.args[3], ())  # no extra hosts without VERCEL_URL
        self.assertIs(create.call_args.args[4], True)  # demo mode on Vercel without DATABASE_URL

    def test_vercel_host_is_refused_until_vercel_url_is_set_then_accepted(self) -> None:
        base = self.env(VERCEL="1")
        refused = app._LazyApp()
        with _patch_env(base):
            status, _, body = call(refused, "GET", "/api/identities", host=VERCEL_HOST)
        self.assertEqual((status, error_code(body)), (403, "BAD_HOST"))

        accepted = app._LazyApp()
        with _patch_env({**base, "VERCEL_URL": VERCEL_HOST}):
            status, _, body = call(accepted, "GET", "/api/identities", host=VERCEL_HOST)
            self.assertEqual(status, 200)
            self.assertIs(json.loads(body)["demo_mode"], True)
            self.assertEqual(call(accepted, "GET", "/api/identities", host="localhost:8000")[0], 200)
            self.assertEqual(call(accepted, "GET", "/api/identities", host="other.example")[0], 403)

    def test_database_url_gives_500_config_and_never_echoes_the_url(self) -> None:
        lazy = app._LazyApp()
        errors = io.StringIO()
        with _patch_env(self.env(DATABASE_URL="postgres://u:p@h/db")):
            status, _, body = call(lazy, "GET", "/api/identities", extra_environ={"wsgi.errors": errors})

        self.assertEqual((status, error_code(body)), (500, "CONFIG"))
        text = body.decode("utf-8")
        error = json.loads(text)["error"]
        self.assertEqual(error["message"], app.CONFIG_MESSAGE)
        self.assertEqual(error["detail"], {"reason": "database_url_unsupported"})
        for secret in ("postgres", "u:p", "h/db"):
            self.assertNotIn(secret, text)
        self.assertIn("DATABASE_URL", errors.getvalue())
        self.assertFalse(self.db_file.exists())
        self.assertIsNone(lazy._inner)

    def test_unknown_time_zone_gives_500_config_naming_the_zone_only_in_the_log(self) -> None:
        lazy = app._LazyApp()
        errors = io.StringIO()
        with _patch_env(self.env(VSCHED_TZ="Mars/Phobos")):
            status, _, body = call(lazy, "GET", "/api/identities", extra_environ={"wsgi.errors": errors})

        self.assertEqual((status, error_code(body)), (500, "CONFIG"))
        self.assertEqual(json.loads(body)["error"]["detail"], {"reason": "invalid_timezone"})
        self.assertNotIn("Mars/Phobos", body.decode("utf-8"))
        self.assertIn("Mars/Phobos", errors.getvalue())

    def test_invalid_allowed_hosts_gives_500_config(self) -> None:
        lazy = app._LazyApp()
        with _patch_env(self.env(VSCHED_ALLOWED_HOSTS="*")):
            status, _, body = call(lazy, "GET", "/api/identities")

        self.assertEqual((status, error_code(body)), (500, "CONFIG"))
        self.assertEqual(json.loads(body)["error"]["detail"], {"reason": "invalid_allowed_hosts"})

    def test_failed_build_is_not_cached_and_the_next_request_succeeds(self) -> None:
        lazy = app._LazyApp()
        with _patch_env(self.env(DATABASE_URL="postgres://x")):
            self.assertEqual(call(lazy, "GET", "/api/identities")[0], 500)
        self.assertIsNone(lazy._inner)

        with _patch_env(self.env()):
            status, _, body = call(lazy, "GET", "/api/identities")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["volunteers"]), 30)

    def test_unexpected_build_error_is_generic_500_and_traceback_goes_to_wsgi_errors(self) -> None:
        def broken() -> None:
            raise RuntimeError("secret detail /private/path")

        lazy = app._LazyApp(builder=broken)
        errors = io.StringIO()
        status, _, body = call(lazy, "GET", "/api/identities", extra_environ={"wsgi.errors": errors})

        self.assertEqual((status, error_code(body)), (500, "INTERNAL"))
        self.assertNotIn("secret detail", body.decode("utf-8"))
        self.assertIn("RuntimeError", errors.getvalue())
        self.assertIsNone(lazy._inner)


class ConfigErrorLeakTests(_TempDbCase):
    """A configuration error must not put an operator-supplied value in the HTTP reply (C5).

    Each bad setting is tried on its own. The body and every header must lack the value, and
    the server log (``wsgi.errors``) must name the variable so the operator can fix it.
    """

    CASES = (
        ("VSCHED_ALLOWED_HOSTS", "https://secret.example/*", ("secret.example", "*"),
         "invalid_allowed_hosts", "VSCHED_ALLOWED_HOSTS"),
        ("VSCHED_TZ", "Secret/Zone", ("Secret/Zone",), "invalid_timezone", "Secret/Zone"),
        ("VSCHED_DEMO_MODE", "sekrit", ("sekrit",), "invalid_demo_mode", "VSCHED_DEMO_MODE"),
        ("DATABASE_URL", "postgres://u:p@h/db", ("postgres", "u:p", "h/db"),
         "database_url_unsupported", "DATABASE_URL"),
    )

    def test_bad_setting_never_reaches_the_http_reply_but_is_logged(self) -> None:
        for name, value, secrets, reason, marker in self.CASES:
            with self.subTest(variable=name):
                lazy = app._LazyApp()
                errors = io.StringIO()
                with _patch_env(self.env(**{name: value})):
                    status, headers, body = call(
                        lazy, "GET", "/api/identities", extra_environ={"wsgi.errors": errors}
                    )

                self.assertEqual((status, error_code(body)), (500, "CONFIG"))
                self.assertEqual(
                    json.loads(body)["error"],
                    {"code": "CONFIG", "message": app.CONFIG_MESSAGE, "detail": {"reason": reason}},
                )
                text = body.decode("utf-8")
                header_text = " ".join(f"{k}: {v}" for k, v in headers.items())
                for secret in secrets:
                    self.assertNotIn(secret, text)
                    self.assertNotIn(secret, header_text)
                self.assertIn(marker, errors.getvalue())
                self.assertIsNone(lazy._inner)


class _LiveServerCase(unittest.TestCase):
    """Starts an in-process wsgiref server on port 0 and sends raw requests to it.

    While a server runs, ``sys.stderr`` is replaced by ``self.log``, so every access line the
    server writes is captured for the whole test.
    """

    def start(self, **kwargs) -> None:
        """Start the server with a temp database and capture stderr into ``self.log``."""
        self.log = io.StringIO()
        stderr_patch = mock.patch.object(sys, "stderr", self.log)
        stderr_patch.start()
        self.addCleanup(stderr_patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server = vsched_server.make_server(
            "127.0.0.1", 0, Path(tmp.name) / "live.db", data_dir=helpers.DATA_DIR,
            clock=helpers.fixed_clock(), **kwargs,
        )
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def send(self, method, path, *, host=None, headers=(), body=None, content_length=None):
        """Send one request on a new connection. Returns (status, body_bytes).

        Without ``host`` the client sends its own Host header. ``content_length`` overrides the
        declared length (for example a value that is too large, or not a number).
        """
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=host is not None)
            if host is not None:
                conn.putheader("Host", host)
            for name, value in headers:
                conn.putheader(name, value)
            if content_length is not None:
                conn.putheader("Content-Length", str(content_length))
            elif body is not None:
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(message_body=body)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def request(self, method: str, path: str) -> tuple[int, http.client.HTTPMessage, bytes]:
        """Send one request with a raw ``path`` (no body). Returns (status, headers, body)."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest(method, path)
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, resp.msg, resp.read()
        finally:
            conn.close()

    def raw_exchange(self, data: bytes) -> bytes:
        """Send raw bytes on a new connection and return everything the server sends back."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as sock:
            sock.sendall(data)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        return b"".join(chunks)

    def wait_for_log(self, marker: str, timeout: float = 5.0) -> str:
        """Wait until the access log contains ``marker`` (the line is written after the reply)."""
        deadline = time.monotonic() + timeout
        while marker not in self.log.getvalue() and time.monotonic() < deadline:
            time.sleep(0.02)
        return self.log.getvalue()


class EarlyRejectionServerTests(_LiveServerCase):
    def test_foreign_host_is_403_bad_host_through_the_real_server(self) -> None:
        self.start()
        status, body = self.send("GET", "/api/identities", host="evil.example:8000")

        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"]["code"], "BAD_HOST")

    def test_declared_length_over_the_limit_is_413_before_any_body(self) -> None:
        self.start()
        status, body = self.send(
            "POST", "/api/signups", headers=[("X-Role", "captain")],
            content_length=vsched_server.MAX_BODY_BYTES + 1,
        )

        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body)["error"]["code"], "PAYLOAD_TOO_LARGE")

    def test_transfer_encoding_is_400_through_the_real_server(self) -> None:
        self.start()
        status, body = self.send(
            "POST", "/api/signups", headers=[("X-Role", "captain"), ("Transfer-Encoding", "chunked")],
        )

        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "BAD_REQUEST")

    def test_non_numeric_content_length_is_400_through_the_real_server(self) -> None:
        self.start()
        status, body = self.send(
            "POST", "/api/signups", headers=[("X-Role", "captain")], content_length="abc",
        )

        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "BAD_REQUEST")

    def test_request_without_content_length_is_served_by_the_real_server(self) -> None:
        # wsgiref sets CONTENT_LENGTH to "" when the header is absent (PEP 3333 allows it).
        self.start()
        status, body = self.send("GET", "/api/identities")

        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["volunteers"]), 30)

    def test_access_line_has_method_path_and_status_but_no_query_or_body(self) -> None:
        self.start()
        status, _ = self.send(
            "POST", "/api/signups?token=QUERYSECRET", host="evil.example",
            headers=[("X-Role", "captain"), ("Content-Type", "application/json")],
            body=b'{"note": "BODYSECRET"}',
        )
        text = self.wait_for_log("POST /api/signups 403")

        self.assertEqual(status, 403)
        self.assertEqual(text.strip(), "POST /api/signups 403")
        for secret in ("QUERYSECRET", "BODYSECRET", "evil.example", "token"):
            self.assertNotIn(secret, text)


class RootAndServerHeaderTests(_LiveServerCase):
    """Root path, empty request target and the `Server` header through the real local server."""

    def test_get_root_is_the_index_through_the_real_server(self) -> None:
        # wsgiref sends PATH_INFO "/" for GET /, so the normal root request is unaffected (C1).
        self.start()
        status, headers, body = self.request("GET", "/")

        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn(b"<!DOCTYPE html>", body)

    def test_empty_request_target_is_the_index_through_the_real_server(self) -> None:
        # `GET ?x HTTP/1.1` has an empty path. wsgiref gives PATH_INFO "", which is the root
        # (decision C1). This is the accepted difference: the old server answered 404.
        self.start()
        status, headers, body = self.request("GET", "?x")

        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn(b"<!DOCTYPE html>", body)

    def test_server_header_is_vsched_on_app_responses(self) -> None:
        self.start()
        for path in ("/", "/api/identities", "/nope"):
            with self.subTest(path=path):
                _, headers, _ = self.request("GET", path)
                self.assertEqual(headers["Server"], "vsched")

    def test_server_header_is_vsched_on_errors_the_http_layer_writes(self) -> None:
        # More than 100 header lines make http.server write a 431 reply itself, with headers.
        # (An unsupported HTTP version is answered without headers, as HTTP/0.9.)
        self.start()
        too_many = b"".join(b"X-Filler-%d: 1\r\n" % i for i in range(101))
        reply = self.raw_exchange(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n" + too_many + b"\r\n")

        status_line, _, rest = reply.partition(b"\r\n")
        self.assertIn(b" 431 ", status_line)
        header_lines = rest.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
        server_values = [line.split(b":", 1)[1].strip() for line in header_lines if line.lower().startswith(b"server:")]
        self.assertEqual(server_values, [b"vsched"])

    def test_request_that_fails_before_its_target_is_parsed_still_gets_a_reply_and_a_log_line(self) -> None:
        # Regression: log_request read self.path, which is unset here, so the client got no reply.
        self.start()
        reply = self.raw_exchange(b"GET / HTTP/9.9\r\n\r\n")

        self.assertIn(b"<!DOCTYPE HTML>", reply)
        self.assertIn(" 505", self.wait_for_log(" 505"))

    def test_server_header_never_names_the_python_or_wsgiref_version(self) -> None:
        self.start()
        _, headers, _ = self.request("GET", "/api/identities")
        self.assertEqual(headers["Server"], "vsched")
        self.assertNotIn("Python", headers["Server"])
        self.assertNotIn("WSGIServer", headers["Server"])


class AccessLineTests(unittest.TestCase):
    def test_loggable_path_drops_the_query_and_control_characters(self) -> None:
        self.assertEqual(vsched_server._loggable_path("/a\x00b\x7fc?q=1"), "/abc")
        self.assertEqual(vsched_server._loggable_path("/static/%2e%2e/x.js?y"), "/static/%2e%2e/x.js")


class ServerObjectTests(_TempDbCase):
    def test_make_server_does_not_perform_a_reverse_dns_lookup(self) -> None:
        with mock.patch("socket.getfqdn", side_effect=AssertionError("reverse lookup")):
            server = vsched_server.make_server("127.0.0.1", 0, self.db_file, data_dir=helpers.DATA_DIR)
        self.addCleanup(server.server_close)

        self.assertEqual(server.server_name, "127.0.0.1")
        self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_server_exposes_db_data_dir_and_the_default_clock(self) -> None:
        from vsched import db

        server = vsched_server.make_server("127.0.0.1", 0, self.db_file, data_dir=helpers.DATA_DIR)
        self.addCleanup(server.server_close)

        self.assertEqual(server.db_path, self.db_file)
        self.assertEqual(server.data_dir, helpers.DATA_DIR)
        self.assertIs(server.clock, db.now_str)


if __name__ == "__main__":
    unittest.main()
