"""Route table, handlers, and shared helpers for the volunteer scheduling API.

Routes, auth headers, and error bodies follow the "HTTP API" table in
`.kiro/specs/2026-12-07-volunteer-scheduling/spec.md`.

This module imports no `http.server` or socket code. `vsched.server` calls into it.
"""

from __future__ import annotations

import ipaddress
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from vsched import db, reports, rules, signups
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
    demo_mode: bool = False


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


def _host_is_local(values: list, *, allowed_hosts: Iterable[str] = ()) -> bool:
    """Accept exactly one Host header that names localhost or an IP literal.

    DNS rebinding: a page on an attacker's domain can point that domain at 127.0.0.1 and
    then call this API as if it were same-origin. Its browser still sends the attacker's
    name in the Host header, so rejecting every other name blocks the attack. The app
    trusts the X-Role header and sets no cookies, so this check is what keeps the
    loopback-only default safe.

    `allowed_hosts` adds exact host names (for example a deployed site name) to the
    accepted set. Each entry is compared after the same lowercasing and trailing-dot
    removal applied to the request host. Entries are bare names: a port or a wildcard
    never matches. An empty collection keeps the loopback-only behaviour.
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
    extra = {entry.rstrip(".").lower() for entry in allowed_hosts} - {""}
    if host in extra:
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
    return 200, {"volunteers": volunteers, "roles": list(ROLES), "demo_mode": req.demo_mode}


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


def _volunteer_view_of_cancel(result: dict) -> dict:
    """Return the cancel reply a volunteer may see: `promoted` loses the promoted volunteer's identity.

    A non-null `promoted` becomes {"shift_id", "status"}. It keeps the truthiness the UI
    tests for, but it carries no name, volunteer id, or signup id. Every other key, and a
    null `promoted`, pass through unchanged.
    """
    promoted = result.get("promoted")
    if promoted is None:
        return result
    return {
        **result,
        "promoted": {"shift_id": promoted["shift_id"], "status": promoted["status"]},
    }


def _cancel_signup(req: _Request):
    raw_id = req.params["id"]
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
    if req.role == "volunteer":
        result = _volunteer_view_of_cancel(result)
    return 200, result


def _my_signups(req: _Request):
    return 200, {"signups": signups.list_for_volunteer(req.conn, req.vid, clock=req.clock)}


def _captain_overview(req: _Request):
    only_short = req.query.get("only_short", [""])[0] in ("1", "true")
    return 200, reports.overview(req.conn, only_short=only_short)


def _captain_roster(req: _Request):
    shift_id = _path_id(req.params["id"])
    return 200, reports.roster(req.conn, shift_id)


def _captain_volunteers(req: _Request):
    return 200, {"volunteers": rules.list_volunteers_with_status(req.conn)}


def _lift_suspension(req: _Request):
    # Imported through the module at call time: the promotion helper may still be in flight.
    vid = _path_id(req.params["vid"])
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
    # PATH_INFO arrives decoded from the WSGI server (see vsched.wsgi), so no unquote here.
    return _static_response(req, req.params["rel"])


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
