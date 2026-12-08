"""HTTP end-to-end tests.

The real server runs in-process (`vsched.server.make_server` on 127.0.0.1, port 0) in a
daemon thread. Assertions go through HTTP only. No subprocess is used, per the Cortex XDR
rule in tasks.md. Each test gets its own temporary database and server.
"""

from __future__ import annotations

import csv
import http.client
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests import helpers
from vsched import db
from vsched.server import MAX_BODY_BYTES, make_server

CAPTAIN = {"X-Role": "captain"}
ATTENDANCE_FILE = helpers.DATA_DIR / "attendance_nov.json"
UTF8_BOM = b"\xef\xbb\xbf"
RACE_VOLUNTEERS = [f"V{n:03d}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13)]


def as_volunteer(vid: str) -> dict:
    """Return the identity headers for a volunteer."""
    return {"X-Role": "volunteer", "X-Volunteer-Id": vid}


def absence_events(volunteer_id: str) -> list[tuple[str, str]]:
    """Return the distinct (date, slot) absence events for a volunteer in attendance_nov.json."""
    with ATTENDANCE_FILE.open(encoding="utf-8") as fh:
        records = json.load(fh)
    return sorted({
        (r["date"], r["slot"])
        for r in records
        if r["volunteer"] == volunteer_id and r["result"] == "缺席"
    })


class Reply:
    """A completed HTTP response with its body already read."""

    def __init__(self, status: int, headers: dict, body: bytes) -> None:
        self.status = status
        self.headers = headers
        self.body = body

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    @property
    def error_code(self) -> str:
        return self.json()["error"]["code"]


class ServerTestCase(unittest.TestCase):
    """Starts a fresh in-process server on a fresh temp database for each test.

    The server clock is fixed to `server_now` (default FIXED_NOW), so results do not depend
    on the wall clock. A subclass can override `server_now`.
    """

    server_now = helpers.FIXED_NOW

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db_file = str(Path(tmp.name) / "e2e.db")
        self.server = None
        self.thread = None
        self.addCleanup(self.stop_server)
        self.start_server()

    def start_server(self) -> None:
        self.server = make_server("127.0.0.1", 0, self.db_file, clock=helpers.fixed_clock(self.server_now))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop_server(self) -> None:
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.server = None
        self.thread = None

    def request(self, method: str, path: str, *, headers=None, body=None, raw=None) -> Reply:
        """Send one request on a new connection. `body` is JSON-encoded; `raw` is sent as-is."""
        send_headers = dict(headers or {})
        data = None
        if raw is not None:
            data = raw
            send_headers.setdefault("Content-Type", "text/csv; charset=utf-8")
        elif body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            send_headers.setdefault("Content-Type", "application/json; charset=utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=data, headers=send_headers)
            resp = conn.getresponse()
            payload = resp.read()
            return Reply(resp.status, {k.lower(): v for k, v in resp.getheaders()}, payload)
        finally:
            conn.close()

    def get(self, path: str, headers=None) -> Reply:
        return self.request("GET", path, headers=headers)

    def post(self, path: str, body=None, headers=None) -> Reply:
        return self.request("POST", path, headers=headers, body=body)

    def sign_up(self, vid: str, shift_id: str) -> Reply:
        """Sign a volunteer up for a shift as that volunteer."""
        return self.post(
            "/api/signups",
            {"volunteer_id": vid, "shift_id": shift_id},
            as_volunteer(vid),
        )


class IdentityAndAuthTests(ServerTestCase):
    def test_identities_lists_thirty_volunteers(self) -> None:
        reply = self.get("/api/identities")
        self.assertEqual(reply.status, 200)
        data = reply.json()
        self.assertEqual(len(data["volunteers"]), 30)
        self.assertEqual(data["roles"], ["volunteer", "captain"])

    def test_protected_routes_without_identity_are_401(self) -> None:
        for path in ("/api/shifts", "/api/captain/overview"):
            with self.subTest(path=path):
                reply = self.get(path)
                self.assertEqual(reply.status, 401)
                self.assertEqual(reply.error_code, "UNAUTHENTICATED")

    def test_unknown_role_header_is_401(self) -> None:
        reply = self.get("/api/captain/overview", headers={"X-Role": "admin"})
        self.assertEqual(reply.status, 401)
        self.assertEqual(reply.error_code, "UNAUTHENTICATED")

    def test_volunteer_on_captain_route_is_403(self) -> None:
        reply = self.get("/api/captain/overview", headers=as_volunteer("V001"))
        self.assertEqual(reply.status, 403)
        self.assertEqual(reply.error_code, "FORBIDDEN")


class SignupFlowTests(ServerTestCase):
    def test_fill_waitlist_then_cancel_promotes_first_waitlisted(self) -> None:
        shift = "S002"  # capacity 3, 2026-12-14 下午
        signup_ids = {}
        for vid in ("V001", "V002", "V003"):
            reply = self.sign_up(vid, shift)
            self.assertEqual(reply.status, 201)
            self.assertEqual(reply.json()["status"], "confirmed")
            signup_ids[vid] = reply.json()["id"]

        fourth = self.sign_up("V004", shift)
        self.assertEqual(fourth.status, 201)
        self.assertEqual(fourth.json()["status"], "waitlist")
        self.assertEqual(fourth.json()["position"], 1)

        cancel = self.post(
            f"/api/signups/{signup_ids['V001']}/cancel", headers=as_volunteer("V001")
        )
        self.assertEqual(cancel.status, 200)
        promoted = cancel.json()["promoted"]
        self.assertIsNotNone(promoted)
        self.assertEqual(promoted["volunteer_id"], "V004")
        self.assertEqual(promoted["status"], "confirmed")

        mine = self.get("/api/my/signups", headers=as_volunteer("V004")).json()["signups"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["shift"]["id"], shift)
        self.assertEqual(mine[0]["status"], "confirmed")


class SuspensionTests(ServerTestCase):
    def test_suspended_signup_lists_absence_dates(self) -> None:
        events = absence_events("V011")
        self.assertEqual(len(events), 2, "V011 must have two absence events in the data")

        reply = self.sign_up("V011", "S002")
        self.assertEqual(reply.status, 403)
        self.assertEqual(reply.error_code, "SUSPENDED")
        message = reply.json()["error"]["message"]
        for date, slot in events:
            self.assertIn(date, message)
            self.assertIn(slot, message)
        listed = [(a["date"], a["slot"]) for a in reply.json()["error"]["detail"]["absences"]]
        self.assertEqual(listed, events)

    def test_captain_lift_requires_reason_and_is_recorded_once(self) -> None:
        for blank in ("", "   "):
            with self.subTest(reason=blank):
                reply = self.post(
                    "/api/captain/suspensions/V011/lift", {"reason": blank}, CAPTAIN
                )
                self.assertEqual(reply.status, 400)
                self.assertEqual(reply.error_code, "BAD_REQUEST")

        reason = "已電話確認缺席原因，同意恢復報名"
        lifted = self.post("/api/captain/suspensions/V011/lift", {"reason": reason}, CAPTAIN)
        self.assertEqual(lifted.status, 200)
        self.assertEqual(lifted.json()["lift"]["reason"], reason)
        self.assertEqual(lifted.json()["lift"]["lifted_by"], "captain")

        after = self.sign_up("V011", "S002")
        self.assertEqual(after.status, 201)
        self.assertEqual(after.json()["status"], "confirmed")

        roster = self.get("/api/captain/volunteers", CAPTAIN).json()["volunteers"]
        v011 = next(v for v in roster if v["id"] == "V011")
        self.assertFalse(v011["suspended"])
        self.assertEqual(v011["lift"]["reason"], reason)
        self.assertEqual(v011["lift"]["lifted_by"], "captain")

        again = self.post("/api/captain/suspensions/V011/lift", {"reason": "再次解除"}, CAPTAIN)
        self.assertEqual(again.status, 409)
        self.assertEqual(again.error_code, "NOT_SUSPENDED")


class PaperImportAndOverviewTests(ServerTestCase):
    def import_sample(self) -> dict:
        reply = self.post("/api/captain/import/paper/sample", headers=CAPTAIN)
        self.assertEqual(reply.status, 200)
        return reply.json()

    def test_sample_import_numbers(self) -> None:
        data = self.import_sample()
        self.assertEqual(data["total"], 32)
        self.assertEqual(data["accepted"], 28)
        self.assertEqual(data["confirmed"], 24)
        self.assertEqual(data["waitlist"], 4)
        self.assertEqual([row["row"] for row in data["rejected"]], [11, 18, 19, 20])

    def test_overview_after_import_marks_full_and_short_shifts(self) -> None:
        self.import_sample()
        overview = self.get("/api/captain/overview", CAPTAIN).json()
        shifts = overview["shifts"]
        self.assertEqual(len(shifts), 26)

        s001 = next(s for s in shifts if s["id"] == "S001")
        self.assertEqual(s001["state"], "full")
        self.assertEqual(s001["waitlist"], 4)
        self.assertEqual(s001["confirmed"], 4)

        for shift in shifts:
            if shift["confirmed"] < shift["min_people"]:
                expected = "short"
            elif shift["confirmed"] >= shift["capacity"]:
                expected = "full"
            else:
                expected = "ok"
            self.assertEqual(shift["state"], expected, shift["id"])

        s002 = next(s for s in shifts if s["id"] == "S002")
        self.assertEqual(s002["state"], "short")
        self.assertEqual(overview["summary"], {"short": 19, "ok": 5, "full": 2})

        only_short = self.get("/api/captain/overview?only_short=1", CAPTAIN).json()["shifts"]
        self.assertEqual(len(only_short), 19)
        self.assertTrue(all(s["state"] == "short" for s in only_short))


class ExportTests(ServerTestCase):
    def export(self, name: str) -> Reply:
        reply = self.get(f"/api/captain/export/{name}.csv", CAPTAIN)
        self.assertEqual(reply.status, 200)
        self.assertTrue(reply.headers["content-type"].startswith("text/csv"))
        self.assertIn("attachment", reply.headers["content-disposition"])
        return reply

    @staticmethod
    def csv_rows(reply: Reply) -> list[list[str]]:
        """Return the CSV rows of a reply, after checking and stripping the UTF-8 BOM."""
        if not reply.body.startswith(UTF8_BOM):
            raise AssertionError(f"missing UTF-8 BOM, starts with {reply.body[:3]!r}")
        text = reply.body[len(UTF8_BOM):].decode("utf-8")
        return list(csv.reader(io.StringIO(text)))

    def test_overview_csv_has_bom_header_and_one_row_per_shift(self) -> None:
        rows = self.csv_rows(self.export("overview"))
        self.assertEqual(rows[0][0], "班別編號")
        self.assertEqual(len(rows) - 1, 26)

    def test_signups_csv_has_bom_and_active_signups(self) -> None:
        self.assertEqual(self.sign_up("V001", "S002").status, 201)
        rows = self.csv_rows(self.export("signups"))
        self.assertEqual(rows[0][0], "報名編號")
        self.assertEqual(len(rows) - 1, 1)
        self.assertIn("S002", rows[1])
        self.assertIn("已確認", rows[1])

    def test_hours_csv_has_thirty_rows_totals_and_v006_hours(self) -> None:
        rows = self.csv_rows(self.export("hours"))
        header, body = rows[0], rows[1:]
        self.assertEqual(header, ["編號", "姓名", "隊伍", "出席次數", "缺席次數", "服務時數"])
        self.assertEqual(len(body), 32)  # 30 roster rows, 合計, 1 unknown row
        volunteer_rows = body[:30]
        self.assertEqual([r[0] for r in volunteer_rows], [f"V{n:03d}" for n in range(1, 31)])
        self.assertEqual(body[30][0], "合計")
        v006 = next(r for r in volunteer_rows if r[0] == "V006")
        self.assertEqual(v006[3], "7")   # 出席次數
        self.assertEqual(v006[5], "24.5")  # 服務時數

    def test_hours_csv_lists_unknown_volunteer_after_totals(self) -> None:
        rows = self.csv_rows(self.export("hours"))
        self.assertEqual(rows[-1], ["V031", "未知志工（不在名冊）", "", "0", "1", "0.0"])

    def test_hours_json_lists_unknown_volunteer_separately(self) -> None:
        report = self.get("/api/captain/hours", CAPTAIN).json()
        self.assertEqual(
            report["unknown"],
            [{"volunteer_id": "V031", "name": "未知志工", "team": "", "attended": 0, "absent": 1, "hours": 0.0}],
        )
        self.assertNotIn("V031", [r["volunteer_id"] for r in report["rows"]])


class PersistenceTests(ServerTestCase):
    def test_signups_survive_restart_and_seed_does_not_repeat(self) -> None:
        self.assertEqual(self.sign_up("V001", "S002").status, 201)
        self.assertEqual(self.sign_up("V002", "S002").status, 201)

        self.stop_server()
        self.start_server()  # same database file

        mine = self.get("/api/my/signups", headers=as_volunteer("V001")).json()["signups"]
        self.assertEqual([s["shift"]["id"] for s in mine], ["S002"])
        self.assertEqual(mine[0]["status"], "confirmed")

        shifts = self.get("/api/shifts", headers=as_volunteer("V002")).json()["shifts"]
        s002 = next(s for s in shifts if s["id"] == "S002")
        self.assertEqual(s002["confirmed"], 2)
        self.assertEqual(s002["my"]["status"], "confirmed")

        self.assertEqual(len(self.get("/api/identities").json()["volunteers"]), 30)
        issues = self.get("/api/captain/data-issues", CAPTAIN).json()["issues"]
        self.assertEqual(len(issues), 4)
        totals = self.get("/api/captain/hours", CAPTAIN).json()["totals"]
        self.assertEqual(totals["attended"] + totals["absent"], 104)

    def test_restart_restores_unknown_attendance_row_without_reset(self) -> None:
        conn = sqlite3.connect(self.db_file)
        try:
            conn.execute("DELETE FROM attendance_unknown")
            conn.commit()
        finally:
            conn.close()

        self.stop_server()
        self.start_server()  # same database file, no --reset

        report = self.get("/api/captain/hours", CAPTAIN).json()
        self.assertEqual([u["volunteer_id"] for u in report["unknown"]], ["V031"])


class LimitsAndStaticTests(ServerTestCase):
    def test_body_one_byte_over_1mb_gets_413_when_response_is_readable(self) -> None:
        body = b"x" * (MAX_BODY_BYTES + 1)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        readable = None
        try:
            conn.putrequest("POST", "/api/signups")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("X-Role", "captain")
            conn.putheader("Content-Length", str(len(body)))
            conn.endheaders()
            try:
                conn.send(body)
            except OSError:
                pass  # the server closes after 413; a reset while sending is expected
            try:
                resp = conn.getresponse()
                readable = (resp.status, json.loads(resp.read().decode("utf-8")))
            except (OSError, http.client.HTTPException):
                readable = None
        finally:
            conn.close()

        if readable is not None:
            status, payload = readable
            self.assertEqual(status, 413)
            self.assertEqual(payload["error"]["code"], "PAYLOAD_TOO_LARGE")
        self.assertEqual(self.get("/api/identities").status, 200)

    def test_declared_body_over_1mb_is_413_before_body_is_read(self) -> None:
        # Only the headers are sent. The server must refuse from Content-Length alone.
        # Sending nothing after the headers avoids a TCP reset that could discard the response.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/api/signups")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("X-Role", "captain")
            conn.putheader("Content-Length", str(MAX_BODY_BYTES + 1))
            conn.endheaders()
            resp = conn.getresponse()
            self.assertEqual(resp.status, 413)
            payload = json.loads(resp.read().decode("utf-8"))
        finally:
            conn.close()
        self.assertEqual(payload["error"]["code"], "PAYLOAD_TOO_LARGE")

    def test_static_path_traversal_is_404(self) -> None:
        for path in ("/static/../app.py", "/static/%2e%2e/app.py"):
            with self.subTest(path=path):
                reply = self.request("GET", path)
                self.assertEqual(reply.status, 404)
                self.assertEqual(reply.error_code, "NOT_FOUND")

    def test_static_index_is_served_as_html(self) -> None:
        for path in ("/static/index.html", "/"):
            with self.subTest(path=path):
                reply = self.get(path)
                self.assertEqual(reply.status, 200)
                self.assertTrue(reply.headers["content-type"].startswith("text/html"))


class StaticPathTests(ServerTestCase):
    """Static paths are validated before Path.resolve; see _STATIC_REL_RE in vsched/server.py."""

    # Each of these must give 404 without any Path.resolve call (W1).
    REJECTED = (
        "/static///host/share/x",  # rel "//host/share/x": a UNC path on Windows
        "/static//host/share/x",  # rel "/host/share/x": leading slash
        "/static/%2f%2fhost/share/x",  # decoded to "//host/share/x"
        "/static/%2f%2fhost%2fshare%2fx",
        "/static/index.html::$DATA",  # alternate data stream
        "/static/a:b",
        "/static/%5c%5chost%5cshare",  # decoded to "\\host\share"
        "/static/../app.py",
        "/static/%2e%2e/app.py",
        "/static/%252e%252e/app.py",  # decoded once to "%2e%2e": "%" is not allowed
        "/static/./app.js",
        "/static/a//app.js",  # empty segment
        "/static/app.js/",  # trailing slash
        "/static/",  # empty rel
        "/static/%00index.html",
        "/static/index.html%00",
        "/static/" + "a" * 197 + ".css",  # 201 characters
        # Windows device names (F5.1). The base name before the first "." is checked, so an
        # extension does not help. Matching is case-insensitive.
        "/static/NUL",
        "/static/nul.js",
        "/static/CON.css",
        "/static/COM1",
        "/static/com0",
        "/static/LPT9.css",
        "/static/aux.txt",
        "/static/dir/NUL",
        "/static/a/PRN.b.c",
        # Hidden and dot-prefixed names (F5.1). The first character must be a letter or digit.
        "/static/.env",
        "/static/...",
        "/static/.hidden.js",
    )

    def test_rejected_static_paths_are_404_and_never_reach_path_resolve(self) -> None:
        for path in self.REJECTED:
            with self.subTest(path=path):
                with mock.patch.object(
                    Path, "resolve", side_effect=AssertionError("Path.resolve was reached")
                ) as resolve:
                    reply = self.get(path)
                self.assertEqual(reply.status, 404)
                self.assertEqual(reply.error_code, "NOT_FOUND")
                resolve.assert_not_called()

    def test_resolve_patch_is_effective(self) -> None:
        # Positive control: without this, the assert_not_called above could pass vacuously.
        with mock.patch.object(
            Path, "resolve", side_effect=AssertionError("Path.resolve was reached")
        ) as resolve:
            with self.assertRaises(AssertionError):
                Path(".").resolve()
        resolve.assert_called_once()

    def test_valid_static_paths_still_serve(self) -> None:
        for path in ("/", "/static/index.html", "/static/app.js", "/static/style.css"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path).status, 200)


class HostHeaderTests(ServerTestCase):
    """Host check (W2, DNS rebinding). Every request is checked before auth and the DB."""

    def send(self, method: str, path: str, hosts: list, headers=None) -> Reply:
        """Send one request with the given Host header values. An empty list sends no Host."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True)
            for value in hosts:
                conn.putheader("Host", value)
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            conn.endheaders()
            resp = conn.getresponse()
            payload = resp.read()
            return Reply(resp.status, {k.lower(): v for k, v in resp.getheaders()}, payload)
        finally:
            conn.close()

    def test_localhost_and_ip_literals_with_optional_port_are_accepted(self) -> None:
        port = self.port
        hosts = (
            f"localhost:{port}",
            f"127.0.0.1:{port}",
            f"[::1]:{port}",
            f"LOCALHOST:{port}",
            f"localhost.:{port}",
            "localhost",
            "127.0.0.1",
        )
        for host in hosts:
            with self.subTest(host=host):
                self.assertEqual(self.send("GET", "/api/identities", [host]).status, 200)

    def test_foreign_host_is_403_bad_host_on_api_static_and_index(self) -> None:
        port = self.port
        hosts = (
            "evil.example",
            f"evil.example:{port}",
            f"127.0.0.1.evil.example:{port}",
            "localhost.evil.example",
        )
        paths = ("/api/identities", "/", "/static/app.js")
        for host in hosts:
            for path in paths:
                with self.subTest(host=host, path=path):
                    reply = self.send("GET", path, [host])
                    self.assertEqual(reply.status, 403)
                    self.assertEqual(reply.error_code, "BAD_HOST")
                    self.assertIn("localhost", reply.json()["error"]["message"])

    def test_missing_or_empty_or_duplicate_host_is_403(self) -> None:
        for hosts in ([], [""], [f"localhost:{self.port}", f"localhost:{self.port}"]):
            with self.subTest(hosts=hosts):
                reply = self.send("GET", "/api/identities", hosts)
                self.assertEqual(reply.status, 403)
                self.assertEqual(reply.error_code, "BAD_HOST")

    def test_bad_host_is_checked_before_auth_and_before_database_opens(self) -> None:
        # No X-Role header, so auth would answer 401 if the Host check ran later.
        with mock.patch("vsched.db.connect", side_effect=AssertionError("DB opened")) as connect:
            reply = self.send("GET", "/api/captain/overview", [f"evil.example:{self.port}"])
        connect.assert_not_called()
        self.assertEqual(reply.status, 403)
        self.assertEqual(reply.error_code, "BAD_HOST")

    def test_host_check_applies_to_post_routes_too(self) -> None:
        reply = self.send(
            "POST",
            "/api/signups",
            ["evil.example"],
            {"X-Role": "captain", "Content-Length": "0"},
        )
        self.assertEqual(reply.status, 403)
        self.assertEqual(reply.error_code, "BAD_HOST")


class StartTimeHttpTests(ServerTestCase):
    """Start-time rule over HTTP (spec D1). The server clock is 2026-12-14 09:00, after the
    上午 shift (S001, 08:30) has started and before the 下午 shift (S002, 13:30) starts."""

    server_now = "2026-12-14 09:00:00"
    AM_SHIFT = "S001"
    PM_SHIFT = "S002"

    def assert_error(self, reply: Reply, status: int, code: str) -> dict:
        """Assert the status and error code, and return the error object."""
        self.assertEqual(reply.status, status)
        self.assertEqual(reply.error_code, code)
        return reply.json()["error"]

    def test_volunteer_sign_up_on_started_morning_shift_is_409(self):
        error = self.assert_error(self.sign_up("V001", self.AM_SHIFT), 409, "SHIFT_STARTED")

        self.assertEqual(error["message"], "班別已開始，無法報名")
        self.assertEqual(error["detail"], {})
        self.assertEqual(self.get("/api/my/signups", as_volunteer("V001")).json()["signups"], [])

    def test_same_day_afternoon_shift_is_still_open_for_volunteer(self):
        reply = self.sign_up("V001", self.PM_SHIFT)

        self.assertEqual(reply.status, 201)
        self.assertEqual(reply.json()["status"], "confirmed")

    def test_started_check_comes_before_suspension_over_http(self):
        self.assert_error(self.sign_up("V011", self.AM_SHIFT), 409, "SHIFT_STARTED")

    def test_volunteer_cancel_of_captain_signup_on_started_shift_is_409(self):
        proxy = self.post(
            "/api/signups", {"volunteer_id": "V002", "shift_id": self.AM_SHIFT}, CAPTAIN
        )
        self.assertEqual(proxy.status, 201)
        signup_id = proxy.json()["id"]

        error = self.assert_error(
            self.post(f"/api/signups/{signup_id}/cancel", headers=as_volunteer("V002")),
            409,
            "SHIFT_STARTED",
        )

        self.assertEqual(error["message"], "班別已開始，無法取消")
        roster = self.get(f"/api/captain/shifts/{self.AM_SHIFT}/roster", CAPTAIN).json()
        self.assertEqual([r["volunteer_id"] for r in roster["confirmed"]], ["V002"])

    def test_captain_proxy_sign_up_and_cancel_on_started_shift_succeed(self):
        proxy = self.post(
            "/api/signups", {"volunteer_id": "V003", "shift_id": self.AM_SHIFT}, CAPTAIN
        )
        self.assertEqual(proxy.status, 201)

        cancel = self.post(f"/api/signups/{proxy.json()['id']}/cancel", headers=CAPTAIN)

        self.assertEqual(cancel.status, 200)
        self.assertEqual(cancel.json()["cancelled"]["status"], "cancelled")

    def test_shifts_endpoint_marks_morning_ended_for_every_role(self):
        for headers in (as_volunteer("V003"), CAPTAIN):
            with self.subTest(role=headers["X-Role"]):
                shifts = {s["id"]: s for s in self.get("/api/shifts", headers).json()["shifts"]}
                self.assertIs(shifts[self.AM_SHIFT]["ended"], True)
                self.assertIs(shifts[self.PM_SHIFT]["ended"], False)

    def test_my_signups_carries_ended_flag(self):
        for shift_id in (self.AM_SHIFT, self.PM_SHIFT):
            proxy = self.post(
                "/api/signups", {"volunteer_id": "V004", "shift_id": shift_id}, CAPTAIN
            )
            self.assertEqual(proxy.status, 201)

        items = self.get("/api/my/signups", as_volunteer("V004")).json()["signups"]

        self.assertEqual(
            {item["shift"]["id"]: item["ended"] for item in items},
            {self.AM_SHIFT: True, self.PM_SHIFT: False},
        )

    def test_paper_import_sample_is_unaffected_by_started_shifts(self):
        reply = self.post("/api/captain/import/paper/sample", headers=CAPTAIN)

        self.assertEqual(reply.status, 200)
        data = reply.json()
        self.assertEqual((data["accepted"], data["confirmed"], data["waitlist"]), (28, 24, 4))
        self.assertEqual(len(data["rejected"]), 4)


class ConcurrencyTests(ServerTestCase):
    def test_twelve_concurrent_signups_fill_exactly_three_seats(self) -> None:
        conn = db.connect(self.db_file)
        try:
            helpers.add_shift(conn, "R001", "2026-12-30", helpers.SLOT_AM, "競賽測試崗", 3, 2)
        finally:
            conn.close()

        replies: list = [None] * len(RACE_VOLUNTEERS)
        errors: list[BaseException] = []
        barrier = threading.Barrier(len(RACE_VOLUNTEERS))

        def worker(index: int, vid: str) -> None:
            try:
                barrier.wait(timeout=10)
                replies[index] = self.sign_up(vid, "R001")
            except BaseException as exc:  # collected and asserted below
                errors.append(exc)

        threads = [
            threading.Thread(target=worker, args=(i, vid))
            for i, vid in enumerate(RACE_VOLUNTEERS)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        self.assertEqual(errors, [])
        self.assertTrue(all(r is not None for r in replies))
        self.assertEqual([r.status for r in replies], [201] * len(RACE_VOLUNTEERS))
        bodies = [r.json() for r in replies]
        confirmed = [b for b in bodies if b["status"] == "confirmed"]
        waitlisted = [b for b in bodies if b["status"] == "waitlist"]
        self.assertEqual(len(confirmed), 3)
        self.assertEqual(len(waitlisted), 9)
        self.assertEqual(sorted(b["position"] for b in waitlisted), list(range(1, 10)))

        roster = self.get("/api/captain/shifts/R001/roster", CAPTAIN).json()
        self.assertEqual(len(roster["confirmed"]), 3)
        roster_positions = {w["volunteer_id"]: w["position"] for w in roster["waitlist"]}
        response_positions = {b["volunteer_id"]: b["position"] for b in waitlisted}
        self.assertEqual(roster_positions, response_positions)


class PaperReorderHttpTests(ServerTestCase):
    """Spec R2/R3 over HTTP: the captain's sample import moves an earlier-online volunteer to the waitlist."""

    def test_online_volunteer_is_demoted_by_sample_import_and_roster_shows_it(self):
        signed = self.sign_up("V001", "S003")
        self.assertEqual(signed.status, 201)
        self.assertEqual(signed.json()["status"], "confirmed")

        imported = self.post("/api/captain/import/paper/sample", headers=CAPTAIN)

        self.assertEqual(imported.status, 200)
        data = imported.json()
        self.assertEqual((data["accepted"], data["confirmed"], data["waitlist"]), (28, 24, 4))
        self.assertEqual([row["row"] for row in data["rejected"]], [11, 18, 19, 20])
        self.assertEqual(data["demoted_count"], 1)
        self.assertEqual(
            [(e["volunteer_id"], e["shift_id"], e["position"]) for e in data["demoted"]],
            [("V001", "S003", 1)],
        )
        self.assertEqual(data["not_rebalanced"], [])

        mine = self.get("/api/my/signups", as_volunteer("V001")).json()["signups"]
        s003 = next(item for item in mine if item["shift"]["id"] == "S003")
        self.assertEqual((s003["status"], s003["position"]), ("waitlist", 1))

        roster = self.get("/api/captain/shifts/S003/roster", CAPTAIN).json()
        self.assertEqual(
            sorted(r["volunteer_id"] for r in roster["confirmed"]), ["V009", "V010", "V012", "V013"]
        )
        self.assertEqual([(w["volunteer_id"], w["position"]) for w in roster["waitlist"]], [("V001", 1)])

        history = self.get("/api/captain/import/history", CAPTAIN).json()["imports"]
        self.assertEqual(history[0]["demoted_count"], 1)

        again = self.post("/api/captain/import/paper/sample", headers=CAPTAIN).json()
        self.assertEqual((again["accepted"], again["demoted"], again["demoted_count"]), (0, [], 0))
        mine_again = self.get("/api/my/signups", as_volunteer("V001")).json()["signups"]
        s003_again = next(item for item in mine_again if item["shift"]["id"] == "S003")
        self.assertEqual((s003_again["status"], s003_again["position"]), ("waitlist", 1))
        history = self.get("/api/captain/import/history", CAPTAIN).json()["imports"]
        self.assertEqual([item["demoted_count"] for item in history], [0, 1])

    def test_volunteer_cannot_trigger_an_import(self):
        reply = self.post("/api/captain/import/paper/sample", headers=as_volunteer("V001"))

        self.assertEqual(reply.status, 403)
        self.assertEqual(reply.error_code, "FORBIDDEN")


if __name__ == "__main__":
    unittest.main()
