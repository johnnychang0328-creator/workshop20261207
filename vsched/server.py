"""HTTP server for the volunteer scheduling app (standard library only).

Routes, auth headers, and error bodies follow the "HTTP API" table in
`.kiro/specs/2026-12-07-volunteer-scheduling/spec.md`.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import sqlite3
import sys
import traceback
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, unquote, urlsplit

from vsched import db, reports, rules, seed, signups
from vsched.errors import RuleError

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC_ROOT = REPO_ROOT / "static"
DEFAULT_DATA_DIR = REPO_ROOT / "data"

MAX_BODY_BYTES = 1_048_576
MAX_ID_LEN = 32
ROLES = ("volunteer", "captain")
JSON_TYPE = "application/json; charset=utf-8"
BUSY_MESSAGE = "系統忙碌中，請稍後再試一次。"
INTERNAL_MESSAGE = "系統發生錯誤"

_STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}
_HTML_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
}


@dataclass
class _Raw:
    """A non-JSON response body with its content type and extra headers."""

    content_type: str
    body: bytes
    headers: dict = field(default_factory=dict)


@dataclass
class _Request:
    role: Optional[str]
    vid: Optional[str]
    conn: Optional[sqlite3.Connection]
    body: bytes
    query: dict
    params: dict
    data_dir: Path
    static_root: Path
    clock: Callable[[], str]


@dataclass(frozen=True)
class _Route:
    method: str
    pattern: "re.Pattern[str]"
    fn: Callable[[_Request], tuple]
    auth: str  # "none" | "any" | "volunteer" | "captain"
    needs_db: bool


def _error_body(code: str, message: str, detail: Optional[dict] = None) -> dict:
    return {"error": {"code": code, "message": message, "detail": detail or {}}}


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _json_object(raw: bytes, allow_empty: bool = False) -> dict:
    """Parse a request body that must be a JSON object."""
    if not raw.strip():
        if allow_empty:
            return {}
        raise RuleError("BAD_REQUEST", "請提供 JSON 內容", 400)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise RuleError("BAD_REQUEST", "JSON 格式錯誤", 400)
    if not isinstance(data, dict):
        raise RuleError("BAD_REQUEST", "JSON 內容須為物件", 400)
    return data


def _path_id(value: str) -> str:
    """Return a path id, or raise 404 when it is too long or contains a slash."""
    if not value or len(value) > MAX_ID_LEN or "/" in value:
        raise RuleError("NOT_FOUND", "找不到此資料", 404)
    return value


def _month_param(query: dict) -> Optional[str]:
    values = query.get("month")
    if not values:
        return None
    return values[0] or None


def _content_length(raw: Optional[str]) -> Optional[int]:
    """Return the declared body length (0 when absent), or None when malformed."""
    if raw is None:
        return 0
    raw = raw.strip()
    if re.fullmatch(r"[0-9]+", raw) is None:
        return None
    return int(raw)


_PORT_SUFFIX_RE = re.compile(r":[0-9]{1,5}")


def _host_is_local(values: list) -> bool:
    """Accept exactly one Host header that names localhost or an IP literal.

    DNS rebinding: a page on an attacker's domain can point that domain at 127.0.0.1 and
    then call this API as if it were same-origin. Its browser still sends the attacker's
    name in the Host header, so rejecting every other name blocks the attack. The app
    trusts the X-Role header and sets no cookies, so this check is what keeps the
    loopback-only default safe.
    """
    if len(values) != 1:
        return False
    value = values[0].strip()
    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return False
        host, suffix = value[1:end], value[end + 1 :]
    else:
        host, sep, port = value.partition(":")
        suffix = sep + port
    if suffix and _PORT_SUFFIX_RE.fullmatch(suffix) is None:
        return False
    host = host.rstrip(".").lower()
    if host == "localhost":
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _authenticate(headers, auth: str, conn: Optional[sqlite3.Connection]):
    """Resolve (role, volunteer_id) from headers and enforce the route's role rule."""
    if auth == "none":
        return None, None
    role = (headers.get("X-Role") or "").strip()
    if role not in ROLES:
        raise RuleError("UNAUTHENTICATED", "請先選擇身分", 401)
    vid: Optional[str] = None
    if role == "volunteer":
        vid = (headers.get("X-Volunteer-Id") or "").strip()
        if not _non_empty_str(vid) or len(vid) > MAX_ID_LEN or conn is None:
            raise RuleError("UNAUTHENTICATED", "身分無效，請重新選擇志工身分", 401)
        exists = conn.execute("SELECT 1 FROM volunteers WHERE id = ?", (vid,)).fetchone()
        if exists is None:
            raise RuleError("UNAUTHENTICATED", "身分無效，請重新選擇志工身分", 401)
    if auth == "volunteer" and role != "volunteer":
        raise RuleError("FORBIDDEN", "此功能僅供志工使用", 403)
    if auth == "captain" and role != "captain":
        raise RuleError("FORBIDDEN", "此功能僅供隊長使用", 403)
    return role, vid


# ---------------------------------------------------------------- handlers


def _identities(req: _Request):
    rows = req.conn.execute("SELECT id, name, team FROM volunteers ORDER BY id").fetchall()
    volunteers = [{"id": r["id"], "name": r["name"], "team": r["team"]} for r in rows]
    return 200, {"volunteers": volunteers, "roles": list(ROLES)}


def _shifts(req: _Request):
    vid = req.vid if req.role == "volunteer" else None
    return 200, {"shifts": signups.list_shifts_for_volunteer(req.conn, vid, clock=req.clock)}


def _create_signup(req: _Request):
    body = _json_object(req.body)
    volunteer_id = body.get("volunteer_id")
    shift_id = body.get("shift_id")
    if not _non_empty_str(volunteer_id) or not _non_empty_str(shift_id):
        raise RuleError("BAD_REQUEST", "請提供志工與班別編號", 400)
    if req.role == "volunteer":
        if volunteer_id != req.vid:
            raise RuleError("FORBIDDEN", "志工只能替自己報名", 403)
        source = "web"
    else:
        source = "captain"
    return 201, signups.sign_up(
        req.conn,
        volunteer_id,
        shift_id,
        source=source,
        enforce_start=(req.role == "volunteer"),
        clock=req.clock,
    )


_SIGNUP_ID_RE = re.compile(r"[0-9]{1,18}")


def _cancel_signup(req: _Request):
    raw_id = unquote(req.params["id"])
    if _SIGNUP_ID_RE.fullmatch(raw_id) is None:
        raise RuleError("NOT_FOUND", "找不到此報名", 404)
    result = signups.cancel(
        req.conn,
        int(raw_id),
        actor_role=req.role,
        actor_id=req.vid or "captain",
        enforce_start=(req.role == "volunteer"),
        clock=req.clock,
    )
    return 200, result


def _my_signups(req: _Request):
    return 200, {"signups": signups.list_for_volunteer(req.conn, req.vid, clock=req.clock)}


def _captain_overview(req: _Request):
    only_short = req.query.get("only_short", [""])[0] in ("1", "true")
    return 200, reports.overview(req.conn, only_short=only_short)


def _captain_roster(req: _Request):
    shift_id = _path_id(unquote(req.params["id"]))
    return 200, reports.roster(req.conn, shift_id)


def _captain_volunteers(req: _Request):
    return 200, {"volunteers": rules.list_volunteers_with_status(req.conn)}


def _lift_suspension(req: _Request):
    # Imported through the module at call time: the promotion helper may still be in flight.
    vid = _path_id(unquote(req.params["vid"]))
    body = _json_object(req.body, allow_empty=True)
    reason = body.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise RuleError("BAD_REQUEST", "解除停權原因須為文字", 400)
    with db.tx(req.conn):
        lift = rules.lift_suspension(req.conn, vid, reason, "captain")
        promoted = signups.fill_open_seats_for_volunteer(req.conn, vid)
    return 200, {"lift": lift, "promoted": promoted}


def _captain_hours(req: _Request):
    return 200, reports.hours_report(req.conn, _month_param(req.query))


def _import_paper(req: _Request):
    try:
        text = req.body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise RuleError("BAD_CSV", "檔案編碼須為 UTF-8", 400)
    from vsched import importer  # lazy: the importer module may still be in flight

    return 200, importer.import_paper(req.conn, text, imported_by="captain", clock=req.clock)


def _import_sample(req: _Request):
    from vsched import importer  # lazy: the importer module may still be in flight

    text = importer.load_sample(req.data_dir)
    return 200, importer.import_paper(req.conn, text, imported_by="captain", clock=req.clock)


def _stored_demoted_count(report_json: str) -> int:
    """Return `demoted_count` from a stored import report, or 0 when the report predates that key."""
    try:
        report = json.loads(report_json)
    except (TypeError, ValueError):
        return 0
    if not isinstance(report, dict):
        return 0
    value = report.get("demoted_count", 0)
    return value if isinstance(value, int) else 0


def _import_history(req: _Request):
    """List paper imports, newest first. Each item carries `demoted_count` read from the stored report."""
    rows = req.conn.execute(
        "SELECT id, imported_at, imported_by, total, accepted, rejected, report_json "
        "FROM paper_imports ORDER BY id DESC"
    ).fetchall()
    imports = []
    for row in rows:
        item = {key: row[key] for key in ("id", "imported_at", "imported_by", "total", "accepted", "rejected")}
        item["demoted_count"] = _stored_demoted_count(row["report_json"])
        imports.append(item)
    return 200, {"imports": imports}


def _data_issues(req: _Request):
    rows = req.conn.execute(
        "SELECT id, source, ref, kind, detail, created_at FROM data_issues ORDER BY id DESC"
    ).fetchall()
    return 200, {"issues": [dict(row) for row in rows]}


def _export_csv(req: _Request):
    name = req.params["name"]
    if name == "overview":
        text = reports.to_csv(reports.overview_csv_rows(req.conn), reports.OVERVIEW_COLUMNS)
    elif name == "signups":
        text = reports.to_csv(reports.signups_csv_rows(req.conn), reports.SIGNUP_COLUMNS)
    else:
        report = reports.hours_report(req.conn, _month_param(req.query))
        text = reports.to_csv(reports.hours_csv_rows(report), reports.HOURS_COLUMNS)
    body = ("\ufeff" + text).encode("utf-8")
    headers = {
        "Content-Disposition": f'attachment; filename="{name}.csv"',
        "Cache-Control": "no-store",
    }
    return 200, _Raw("text/csv; charset=utf-8", body, headers)


# A static path is one or more segments joined by single "/". A segment is 1+ characters
# from [A-Za-z0-9._-]. Its first character must be an ASCII letter or digit. That rule
# rejects hidden and dot-prefixed names (".env", ".git", "...", "."), and it rejects "..".
# Windows also gives special meaning to device names (NUL, CON, COM1, ...) even when they
# carry an extension ("nul.js"). A request for one of them can open a device instead of a
# file, so _WINDOWS_RESERVED_NAMES is checked on the text before the first "." of each
# segment. This check runs on the raw string, before any Path call.
_STATIC_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_STATIC_REL_RE = re.compile(rf"{_STATIC_SEGMENT}(?:/{_STATIC_SEGMENT})*")
_STATIC_REL_MAX_LEN = 200
_WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(10)}
    | {f"LPT{i}" for i in range(10)}
)


def _static_rel_is_allowed(rel: str) -> bool:
    """Return True when ``rel`` is a safe static path. Makes no filesystem call."""
    if len(rel) > _STATIC_REL_MAX_LEN or _STATIC_REL_RE.fullmatch(rel) is None:
        return False
    return not any(
        segment.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES
        for segment in rel.split("/")
    )


def _static_response(req: _Request, rel: str):
    not_found = lambda: RuleError("NOT_FOUND", "找不到此頁面", 404)  # noqa: E731
    # Validate the raw string before any Path call, so rejected input never reaches resolve().
    if not _static_rel_is_allowed(rel):
        raise not_found()
    root = req.static_root.resolve()
    try:
        target = (root / rel).resolve()
    except (OSError, ValueError):
        raise not_found()
    if target == root or not target.is_relative_to(root) or not target.is_file():
        raise not_found()
    content_type = _STATIC_TYPES.get(target.suffix.lower())
    if content_type is None:
        raise not_found()
    headers = {"Cache-Control": "no-cache"}
    if content_type.startswith("text/html"):
        headers.update(_HTML_HEADERS)
    return 200, _Raw(content_type, target.read_bytes(), headers)


def _index(req: _Request):
    return _static_response(req, "index.html")


def _static(req: _Request):
    return _static_response(req, unquote(req.params["rel"]))


def _route(method, pattern, fn, auth, needs_db=True) -> _Route:
    return _Route(method, re.compile(pattern), fn, auth, needs_db)


ROUTES: tuple = (
    _route("GET", r"/api/identities", _identities, "none"),
    _route("GET", r"/api/shifts", _shifts, "any"),
    _route("POST", r"/api/signups", _create_signup, "any"),
    _route("POST", r"/api/signups/(?P<id>[^/]+)/cancel", _cancel_signup, "any"),
    _route("GET", r"/api/my/signups", _my_signups, "volunteer"),
    _route("GET", r"/api/captain/overview", _captain_overview, "captain"),
    _route("GET", r"/api/captain/shifts/(?P<id>[^/]+)/roster", _captain_roster, "captain"),
    _route("GET", r"/api/captain/volunteers", _captain_volunteers, "captain"),
    _route("POST", r"/api/captain/suspensions/(?P<vid>[^/]+)/lift", _lift_suspension, "captain"),
    _route("GET", r"/api/captain/hours", _captain_hours, "captain"),
    _route("POST", r"/api/captain/import/paper", _import_paper, "captain"),
    _route("POST", r"/api/captain/import/paper/sample", _import_sample, "captain"),
    _route("GET", r"/api/captain/import/history", _import_history, "captain"),
    _route("GET", r"/api/captain/data-issues", _data_issues, "captain"),
    _route(
        "GET",
        r"/api/captain/export/(?P<name>overview|signups|hours)\.csv",
        _export_csv,
        "captain",
    ),
    _route("GET", r"/", _index, "none", needs_db=False),
    _route("GET", r"/static/(?P<rel>.*)", _static, "none", needs_db=False),
)


def _find_route(method: str, path: str):
    """Return (route, match, method_mismatch) for the request line."""
    mismatch = False
    for route in ROUTES:
        match = route.pattern.fullmatch(path)
        if match is None:
            continue
        if route.method == method:
            return route, match, False
        mismatch = True
    return None, None, mismatch


# ---------------------------------------------------------------- HTTP layer


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "vsched"
    sys_version = ""
    _log_path = "-"

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PUT(self) -> None:
        self._handle("PUT")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    def do_PATCH(self) -> None:
        self._handle("PATCH")

    def do_HEAD(self) -> None:
        self._handle("HEAD")

    def do_OPTIONS(self) -> None:
        self._handle("OPTIONS")

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Silence the default access log; `_handle` writes one line per request."""

    def _handle(self, method: str) -> None:
        status = 500
        try:
            status = self._process(method)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        finally:
            try:
                sys.stderr.write(f"{method} {self._log_path} {status}\n")
                sys.stderr.flush()
            except (OSError, ValueError):
                pass

    def _process(self, method: str) -> int:
        parts = urlsplit(self.path)
        path = parts.path
        self._log_path = path

        # Runs first, for every route, before auth and before the DB opens (see _host_is_local).
        # The body is not read, so the connection is closed after the reply.
        if not _host_is_local(self.headers.get_all("Host") or []):
            return self._reject(403, "BAD_HOST", "請使用 localhost 或 IP 位址開啟本系統", close=True)

        if "Transfer-Encoding" in self.headers:
            return self._reject(400, "BAD_REQUEST", "不支援 Transfer-Encoding", close=True)
        length = _content_length(self.headers.get("Content-Length"))
        if length is None:
            return self._reject(400, "BAD_REQUEST", "Content-Length 格式錯誤", close=True)
        if length > MAX_BODY_BYTES:
            # Refuse before reading the body; the rest of the stream is not reusable.
            return self._reject(413, "PAYLOAD_TOO_LARGE", "請求內容超過 1 MB 上限", close=True)
        body = self.rfile.read(length) if length else b""
        if len(body) != length:
            return self._reject(400, "BAD_REQUEST", "請求內容不完整", close=True)

        if method == "OPTIONS":
            return self._reject(405, "METHOD_NOT_ALLOWED", "不支援此方法")
        route, match, mismatch = _find_route(method, path)
        if route is None:
            if mismatch:
                return self._reject(405, "METHOD_NOT_ALLOWED", "不支援此方法")
            return self._reject(404, "NOT_FOUND", "找不到此頁面")
        return self._run_route(route, match, body, parts.query)

    def _run_route(self, route: _Route, match, body: bytes, query_string: str) -> int:
        conn: Optional[sqlite3.Connection] = None
        try:
            if route.needs_db:
                conn = db.connect(self.server.db_path)
            role, vid = _authenticate(self.headers, route.auth, conn)
            req = _Request(
                role=role,
                vid=vid,
                conn=conn,
                body=body,
                query=parse_qs(query_string, keep_blank_values=True),
                params=match.groupdict(),
                data_dir=self.server.data_dir,
                static_root=self.server.static_root,
                clock=self.server.clock,
            )
            status, payload = route.fn(req)
        except RuleError as exc:
            status, payload = exc.status, exc.to_dict()
        except sqlite3.OperationalError as exc:
            message = str(exc).lower()
            if "locked" in message or "busy" in message:
                status, payload = 503, _error_body("BUSY", BUSY_MESSAGE)
            else:
                traceback.print_exc()
                status, payload = 500, _error_body("INTERNAL", INTERNAL_MESSAGE)
        except Exception:
            traceback.print_exc()
            status, payload = 500, _error_body("INTERNAL", INTERNAL_MESSAGE)
        finally:
            if conn is not None:
                conn.close()
        return self._send_payload(status, payload)

    def _reject(self, status: int, code: str, message: str, close: bool = False) -> int:
        if close:
            self.close_connection = True
        return self._send_payload(status, _error_body(code, message))

    def _send_payload(self, status: int, payload: Any) -> int:
        if isinstance(payload, _Raw):
            self._write(status, payload.content_type, payload.body, payload.headers)
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._write(status, JSON_TYPE, body, {"Cache-Control": "no-store"})
        return status

    def _write(self, status: int, content_type: str, body: bytes, extra: dict) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in extra.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)


class VSchedServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying the database path, data directory and static root."""

    daemon_threads = True
    # On Windows, SO_REUSEADDR lets a second process bind a port that is already in use.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, client_address) -> None:
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


_SQLITE_HEADER = b"SQLite format 3\x00"
_SIBLING_SUFFIXES = ("", "-wal", "-shm")


class ResetRefused(Exception):
    """Raised by ``--reset`` before the database is changed. The message is shown to the user."""


def _check_reset_target(db_file: Path) -> None:
    """Refuse to reset a target that exists but is not a regular SQLite database file.

    A missing path passes. An existing path that is not a regular file (a directory,
    a device, and so on) is refused. A zero-byte regular file passes. Any other
    regular file must start with the SQLite header. Only the main file is checked.

    Raises:
        ResetRefused: the target is not a regular file, or it has content and is not SQLite.
    """
    if not db_file.exists():
        return
    if not db_file.is_file():
        raise ResetRefused(
            f"--reset 已停止：{db_file} 不是一般檔案（可能是資料夾或裝置），為避免誤刪，未做任何變更。"
            "請確認 --db 路徑是否正確。"
        )
    if db_file.stat().st_size == 0:
        return
    with db_file.open("rb") as fh:
        header = fh.read(len(_SQLITE_HEADER))
    if header != _SQLITE_HEADER:
        raise ResetRefused(
            f"--reset 已停止：{db_file} 不是 SQLite 資料庫檔案，為避免誤刪，未做任何變更。"
            "請確認 --db 路徑是否正確。"
        )


def _backup_database(db_file: Path) -> None:
    """Rename the database and its -wal/-shm siblings to ``<name>.bak-<timestamp>``.

    Each sibling keeps its suffix on the new base name, so the WAL of
    ``x.db.bak-T`` is ``x.db.bak-T-wal``. SQLite finds it there and recovers any
    committed data that was not checkpointed. Nothing is deleted. If a rename fails,
    the renames already made are reversed before ``ResetRefused`` is raised.

    Raises:
        ResetRefused: a rename failed, for example because another program has the file open.
    """
    sources = [
        (suffix, Path(str(db_file) + suffix))
        for suffix in _SIBLING_SUFFIXES
        if Path(str(db_file) + suffix).exists()
    ]
    if not sources:
        print("--reset：找不到既有資料庫，將建立新的資料庫。", flush=True)
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    attempt = 0
    while True:
        tag = stamp if attempt == 0 else f"{stamp}-{attempt}"
        base = f"{db_file.name}.bak-{tag}"
        moves = [(src, db_file.with_name(base + suffix)) for suffix, src in sources]
        if not any(dst.exists() for _, dst in moves):
            break
        attempt += 1

    done: list[tuple[Path, Path]] = []
    try:
        for src, dst in moves:
            os.replace(src, dst)
            done.append((src, dst))
    except OSError as exc:
        unrestored = []
        for src, dst in reversed(done):
            try:
                os.replace(dst, src)
            except OSError:
                unrestored.append(dst.name)
        message = f"無法備份資料庫（可能正被其他程式使用）：{exc.strerror or exc}"
        if unrestored:
            message += f"；以下檔案無法還原，請手動處理：{', '.join(unrestored)}"
        raise ResetRefused(message) from exc
    names = ", ".join(dst.name for _, dst in moves)
    print(f"--reset：已將舊資料庫改名備份為 {names}，未刪除任何檔案。", flush=True)


def make_server(
    host: str,
    port: int,
    db_path: str | Path,
    data_dir: str | Path | None = None,
    reset: bool = False,
    clock: Callable[[], str] | None = None,
) -> ThreadingHTTPServer:
    """Bind the port, then create the schema and seed, and return a bound (not yet serving) server.

    The port is bound first, so a busy port raises ``OSError`` before any file is touched.
    With ``reset=True``, the existing database is checked, renamed to a ``.bak-`` backup,
    and a fresh one is created and seeded. If anything fails after the bind, the socket is
    closed and the exception is re-raised.

    `port=0` picks a free port; read it from `server.server_address[1]`.

    `clock` is a zero-argument callable returning "YYYY-MM-DD HH:MM:SS", used for the
    volunteer start-time rule and for timestamps. None means the real local clock
    (db.now_str). Tests pass a fixed clock; production never does.

    Raises:
        OSError: the address or port cannot be bound, for example because it is in use.
        ResetRefused: ``reset=True`` and the file is not SQLite, or the backup failed.
    """
    data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    server = VSchedServer((host, port), _Handler)
    try:
        if reset:
            db_file = Path(db_path)
            _check_reset_target(db_file)
            _backup_database(db_file)
        conn = db.connect(db_path)
        try:
            db.init_schema(conn)
            seed.seed_if_empty(conn, data_dir)
        finally:
            conn.close()
    except BaseException:
        server.server_close()
        raise

    server.db_path = db_path
    server.data_dir = data_dir
    server.static_root = STATIC_ROOT
    server.clock = clock if clock is not None else db.now_str
    return server


def reconfigure_stdio() -> None:
    """Switch stdout and stderr to UTF-8 with replacement on encoding errors.

    Each stream is handled on its own. A stream that is ``None`` (under
    ``pythonw.exe``) or has no callable ``reconfigure`` (for example an
    ``io.StringIO``) is skipped without an error. Takes no parameters and
    returns nothing.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def run(
    host: str,
    port: int,
    db_path,
    open_browser: bool = False,
    reset: bool = False,
) -> None:
    """Serve until Ctrl+C. Opens the browser only when `open_browser` is true.

    With ``reset=True`` the existing database is renamed to a ``.bak-`` backup first
    (see ``make_server``). Raises ``ResetRefused`` or ``OSError`` before serving starts.
    """
    reconfigure_stdio()

    server = make_server(host, port, db_path, reset=reset)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"志工排班系統已啟動：{url}", flush=True)
    print("按 Ctrl+C 結束", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已停止", flush=True)
    finally:
        server.server_close()
