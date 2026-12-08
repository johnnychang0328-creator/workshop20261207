"""WSGI application for the volunteer scheduling API (standard library only).

`create_app` returns a WSGI callable with the same checks, routes and responses that the
`http.server` handler had before this module existed. The route table and handlers live in
`vsched.routes`, and `vsched.server` serves this callable locally.

Request pipeline, in the order the old handler used:
1. Host check (`_host_is_local`). It runs first, for every request. WSGI joins repeated
   Host headers with a comma, so a comma counts as a duplicate and is rejected.
2. `Transfer-Encoding` is refused (400). `CONTENT_LENGTH` is parsed by `_content_length`.
   PEP 3333 lets it be empty or absent, and wsgiref sets it to "" when the request had no
   such header, so an empty value counts as 0. A declared length over `MAX_BODY_BYTES` gives
   413 before the body is read. The body is read only up to the declared length, and a
   short read gives 400.
3. OPTIONS gives 405. Otherwise the route is looked up: a known path with another method
   gives 405 and an unknown path gives 404. HEAD follows the same lookup.
4. The route runs with its own database connection, closed in `finally`. Errors map to
   responses the same way. Unexpected errors give a generic 500, and the traceback goes
   to `wsgi.errors` only.

Connections. The app sets no connection header. PEP 3333 forbids hop-by-hop headers
(`Connection`, `Keep-Alive`, `Transfer-Encoding`, and so on) because the server owns
connection management. The local `wsgiref` server answers HTTP/1.0 style and closes after
each reply, so an unread request body cannot affect a later request. Vercel's runtime
decides its own connection handling. `_check_headers` refuses any response that would carry
a hop-by-hop header or a non-str header, so a regression fails loudly instead of as a 500.

Path handling. A WSGI server decodes the request target once and puts the result in
`PATH_INFO` (PEP 3333). This module does not decode it again: routing and the route
handlers use that value as it is. Because the server gives latin-1 text, the bytes are
decoded as UTF-8 here (`_path_text`), with the same `replace` error handling that
`urllib.parse.unquote` uses. A decoded `/` starts a new path segment, so `%2F` in the raw
URL can no longer match a one-segment route. A literal `%2e%2e` in `PATH_INFO` stays
`%2e%2e`, and the static allow-list rejects its `%`.

Response bodies are JSON (`Cache-Control: no-store`) or `_Raw` payloads with their own
headers. Every response has `Content-Length` and `X-Content-Type-Options: nosniff`. HEAD
responses keep the headers and send no body. Request bodies and headers are never logged.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import traceback
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Union
from urllib.parse import parse_qs
from wsgiref.util import is_hop_by_hop

from vsched import db, seed
from vsched.errors import RuleError
from vsched.routes import (
    BUSY_MESSAGE,
    DEFAULT_DATA_DIR,
    INTERNAL_MESSAGE,
    JSON_TYPE,
    MAX_BODY_BYTES,
    STATIC_ROOT,
    _authenticate,
    _content_length,
    _error_body,
    _find_route,
    _host_is_local,
    _Raw,
    _Request,
    _Route,
)

Response = tuple[int, Any]  # (status, payload)
StartResponse = Callable[..., Any]


class _Headers:
    """Read-only, case-insensitive view of the `HTTP_*` entries of a WSGI environ."""

    def __init__(self, environ: Mapping[str, Any]) -> None:
        self._environ = environ

    def get(self, name: str, default: Any = None) -> Any:
        """Return the value of the request header `name` (for example "X-Role"), or `default`."""
        key = "HTTP_" + name.upper().replace("-", "_")
        return self._environ.get(key, default)


def _path_text(environ: Mapping[str, Any]) -> str:
    """Return `PATH_INFO` as text. The value is already percent-decoded (see the module docstring).

    An empty or missing `PATH_INFO` is always the application root `/`, whatever `SCRIPT_NAME`
    holds. PEP 3333 allows an empty `PATH_INFO` for the application root, and Vercel's Python
    adapter may send one for `GET /`; mapping it to `/` keeps the site root working. A request
    with an empty target such as `GET ?x` therefore gets the index page, which exposes nothing
    more than `GET /` does.

    The WSGI server gives the decoded bytes as latin-1 text, so they are re-encoded to
    bytes and decoded as UTF-8. Invalid UTF-8 becomes U+FFFD, as `unquote` does. Text that
    cannot be encoded as latin-1 (a caller that already has text) is returned unchanged.
    """
    raw = environ.get("PATH_INFO") or "/"
    try:
        return raw.encode("latin-1").decode("utf-8", errors="replace")
    except UnicodeEncodeError:
        return raw


def _reject(status: int, code: str, message: str) -> Response:
    """Build the response for a request refused by the pipeline."""
    return status, _error_body(code, message)


def _check_headers(headers: list[tuple[str, str]]) -> None:
    """Refuse a header list that a strict WSGI server would reject.

    PEP 3333 requires str names and values, and it forbids hop-by-hop headers because the
    server owns connection management. wsgiref's SimpleHandler turns a violation into a 500.
    This check raises before `start_response` is called, so a regression shows up in the
    tests, not as a silent 500.

    Raises:
        TypeError: a header name or value is not a str.
        RuntimeError: a hop-by-hop header (Connection, Keep-Alive, Transfer-Encoding, ...).
    """
    for name, value in headers:
        if not isinstance(name, str) or not isinstance(value, str):
            raise TypeError(f"WSGI response header must be str: {name!r}")
        if is_hop_by_hop(name):
            raise RuntimeError(f"hop-by-hop header is not allowed in a WSGI response: {name}")


def _respond(
    start_response: StartResponse, method: str, status: int, payload: Any
) -> list[bytes]:
    """Send the status line and headers, and return the body chunks for the server."""
    if isinstance(payload, _Raw):
        content_type, body, extra = payload.content_type, payload.body, dict(payload.headers)
    else:
        content_type = JSON_TYPE
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        extra = {"Cache-Control": "no-store"}
    headers = [
        ("Content-Type", content_type),
        ("Content-Length", str(len(body))),
        ("X-Content-Type-Options", "nosniff"),
        *extra.items(),
    ]
    _check_headers(headers)
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [] if method == "HEAD" else [body]


def error_response(
    start_response: StartResponse,
    method: str,
    status: int,
    code: str,
    message: str,
    detail: Optional[dict] = None,
) -> list[bytes]:
    """Send a JSON error body with the same headers as every other API response.

    Used for errors raised before the application exists (for example a configuration
    error in `app.py`). `message` and `detail` are sent to the client, so they must not
    contain secrets or operator-supplied values.

    Returns:
        The body chunks to return from the WSGI callable.
    """
    return _respond(start_response, method, status, _error_body(code, message, detail))


def _log_exception(environ: Mapping[str, Any]) -> None:
    """Write the active traceback to the WSGI error stream. It never reaches the response."""
    stream = environ.get("wsgi.errors")
    traceback.print_exc(file=sys.stderr if stream is None else stream)


class VSchedApp:
    """WSGI callable bound to one database file. Build it with `create_app`."""

    def __init__(
        self,
        db_path: Union[str, Path],
        data_dir: Path,
        clock: Callable[[], str],
        allowed_hosts: tuple[str, ...],
        demo_mode: bool,
    ) -> None:
        self._db_path = db_path
        self._data_dir = data_dir
        self._clock = clock
        self._allowed_hosts = tuple(allowed_hosts)
        self._demo_mode = bool(demo_mode)
        self._ready = False
        self._init_lock = threading.Lock()

    def __call__(self, environ: dict, start_response: StartResponse) -> list[bytes]:
        """Serve one request. Implements the WSGI application interface (PEP 3333)."""
        method = environ.get("REQUEST_METHOD", "GET")
        status, payload = self._dispatch(environ, method)
        return _respond(start_response, method, status, payload)

    def initialise(self) -> None:
        """Create the schema and seed the data once. Safe to call from many threads.

        Concurrent callers wait on one lock, so seeding runs once. A failure raises and
        leaves the app uninitialised, so the next call tries again.

        Raises:
            sqlite3.Error: the database cannot be opened, created or seeded.
            OSError: the database directory cannot be created.
        """
        if self._ready:
            return
        with self._init_lock:
            if self._ready:
                return
            conn = db.connect(self._db_path)
            try:
                db.init_schema(conn)
                seed.seed_if_empty(conn, self._data_dir)
            finally:
                conn.close()
            self._ready = True

    def _dispatch(self, environ: Mapping[str, Any], method: str) -> Response:
        """Run the request checks in pipeline order, then the route."""
        host = environ.get("HTTP_HOST")
        values = [] if host is None else host.split(",")
        if not _host_is_local(values, allowed_hosts=self._allowed_hosts):
            return _reject(403, "BAD_HOST", "請使用 localhost 或 IP 位址開啟本系統")

        if "HTTP_TRANSFER_ENCODING" in environ:
            return _reject(400, "BAD_REQUEST", "不支援 Transfer-Encoding")
        length = _content_length(environ.get("CONTENT_LENGTH") or None)
        if length is None:
            return _reject(400, "BAD_REQUEST", "Content-Length 格式錯誤")
        if length > MAX_BODY_BYTES:
            # Refused before the body is read.
            return _reject(413, "PAYLOAD_TOO_LARGE", "請求內容超過 1 MB 上限")
        body = environ["wsgi.input"].read(length) if length else b""
        if len(body) != length:
            return _reject(400, "BAD_REQUEST", "請求內容不完整")

        if method == "OPTIONS":
            return _reject(405, "METHOD_NOT_ALLOWED", "不支援此方法")
        route, match, mismatch = _find_route(method, _path_text(environ))
        if route is None:
            if mismatch:
                return _reject(405, "METHOD_NOT_ALLOWED", "不支援此方法")
            return _reject(404, "NOT_FOUND", "找不到此頁面")
        return self._run_route(environ, route, match, body)

    def _run_route(
        self, environ: Mapping[str, Any], route: _Route, match: Any, body: bytes
    ) -> Response:
        """Authenticate, call the handler, and map its errors to responses."""
        conn: Optional[sqlite3.Connection] = None
        try:
            self.initialise()
            if route.needs_db:
                conn = db.connect(self._db_path)
            role, vid = _authenticate(_Headers(environ), route.auth, conn)
            req = _Request(
                role=role,
                vid=vid,
                conn=conn,
                body=body,
                query=parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True),
                params=match.groupdict(),
                data_dir=self._data_dir,
                static_root=STATIC_ROOT,
                clock=self._clock,
                demo_mode=self._demo_mode,
            )
            status, payload = route.fn(req)
        except RuleError as exc:
            status, payload = exc.status, exc.to_dict()
        except sqlite3.OperationalError as exc:
            message = str(exc).lower()
            if "locked" in message or "busy" in message:
                status, payload = 503, _error_body("BUSY", BUSY_MESSAGE)
            else:
                _log_exception(environ)
                status, payload = 500, _error_body("INTERNAL", INTERNAL_MESSAGE)
        except Exception:
            _log_exception(environ)
            status, payload = 500, _error_body("INTERNAL", INTERNAL_MESSAGE)
        finally:
            if conn is not None:
                conn.close()
        return status, payload


def create_app(
    db_path: Union[str, Path],
    data_dir: Optional[Union[str, Path]] = None,
    clock: Optional[Callable[[], str]] = None,
    allowed_hosts: tuple[str, ...] = (),
    demo_mode: bool = False,
    init: bool = True,
) -> VSchedApp:
    """Build the WSGI application for one database file.

    Args:
        db_path: SQLite file path. Its parent directory is created on first use.
        data_dir: Directory with the seed JSON and CSV files. None means the repository `data/`.
        clock: Zero-argument callable returning "YYYY-MM-DD HH:MM:SS". None means `db.now_str`.
        allowed_hosts: Extra exact host names accepted in the Host header (no wildcards).
        demo_mode: Value reported by `GET /api/identities` as `demo_mode`.
        init: True creates and seeds the database now, so errors raise here. False does it
            on the first request, under a lock, and a failure there gives a 500 response.

    Returns:
        A `VSchedApp`, which is a WSGI callable: `app(environ, start_response)`.

    Raises:
        sqlite3.Error: when `init` is true and the database cannot be created or seeded.
        OSError: when `init` is true and the directory cannot be created.
    """
    app = VSchedApp(
        db_path=db_path,
        data_dir=DEFAULT_DATA_DIR if data_dir is None else Path(data_dir),
        clock=db.now_str if clock is None else clock,
        allowed_hosts=allowed_hosts,
        demo_mode=demo_mode,
    )
    if init:
        app.initialise()
    return app
