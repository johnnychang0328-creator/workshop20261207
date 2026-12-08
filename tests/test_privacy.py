"""Privacy tests: a volunteer caller must not learn other volunteers' identities.

Accepted exposure, asserted by `test_identities_is_the_only_route_listing_other_names`:
`GET /api/identities` is public by design. Each entry has exactly the keys `id`, `name`,
and `team`, so anyone who can reach the app can read every volunteer's name and id.

Inventory of volunteer-reachable routes checked here:
- GET /api/shifts: seat counts only. `my` holds the caller's own sign-up.
- GET /api/my/signups: the caller's own rows only.
- POST /api/signups: the reply is the caller's own sign-up. Errors name the caller or a shift.
- POST /api/signups/{id}/cancel: `cancelled` is the caller's own row. `promoted` is reduced
  to {"shift_id", "status"} for a volunteer caller. The captain still gets the full record.
- /api/captain/*: 403 with a generic message, with no data.

Each test uses a fresh temp database seeded from the real `data/` files, with a fixed clock.
Scenario: S002 has capacity 1. V001 is confirmed, V002 and V003 are waitlisted. V004 and V005
are confirmed on S001. Every other volunteer in the roster is checked for absence too.
"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tests import helpers
from vsched import db, signups
from vsched.wsgi import create_app

CAPTAIN = {"X-Role": "captain"}
TIGHT = "S002"  # capacity 1 in this scenario
AM = "S001"  # capacity 4, used for V004 and V005
SCENARIO = (("V001", TIGHT), ("V002", TIGHT), ("V003", TIGHT), ("V004", AM), ("V005", AM))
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


def call(app, method: str, path: str, headers: dict | None = None, body: bytes = b""):
    """Call the WSGI app once without a socket. Return (status_int, body_bytes)."""
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "SERVER_NAME": "127.0.0.1",
        "SERVER_PORT": "8000",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(body),
        "wsgi.errors": io.StringIO(),
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "HTTP_HOST": "127.0.0.1:8000",
    }
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    captured: dict = {}

    def start_response(status, response_headers, exc_info=None):
        captured["status"] = status

    data = b"".join(app(environ, start_response))
    return int(captured["status"].split(" ", 1)[0]), data


class PrivacyTestCase(unittest.TestCase):
    """Shared scenario: see the module docstring."""

    def setUp(self) -> None:
        tmp = tempfile.mkdtemp(prefix="vsched-privacy-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.db_path = str(Path(tmp) / "privacy.db")
        self.app = create_app(self.db_path, clock=helpers.fixed_clock())  # seeds the real roster
        self.conn = db.connect(self.db_path)
        self.addCleanup(self.conn.close)
        self.conn.execute("UPDATE shifts SET capacity = 1 WHERE id = ?", (TIGHT,))
        helpers.add_shift(self.conn, "S900", "2026-12-14", helpers.SLOT_AM, "測試崗位", 2)
        self.names = {row["id"]: row["name"] for row in self.conn.execute("SELECT id, name FROM volunteers")}
        self.signup_ids: dict[str, int] = {}
        for vid, shift_id in SCENARIO:
            status, data = self.sign_up(vid, shift_id)
            self.assertEqual(status, 201, data)
            self.signup_ids[vid] = data["id"]

    def sign_up(self, vid: str, shift_id: str):
        """Sign a volunteer up as that volunteer. Return (status, parsed_json)."""
        body = json.dumps({"volunteer_id": vid, "shift_id": shift_id}).encode("utf-8")
        status, data = call(self.app, "POST", "/api/signups", headers=as_volunteer(vid), body=body)
        return status, json.loads(data.decode("utf-8"))

    def cancel(self, headers: dict, signup_id: int):
        """Cancel a sign-up with the given identity. Return (status, raw_text)."""
        status, data = call(self.app, "POST", f"/api/signups/{signup_id}/cancel", headers=headers)
        return status, data.decode("utf-8")

    def assert_no_identity_of_others(self, text: str, caller: str) -> None:
        """Assert that no other volunteer's name or id occurs in `text`."""
        for vid, name in self.names.items():
            if vid == caller:
                continue
            self.assertNotIn(name, text, f"name of {vid} is visible to {caller}")
            self.assertNotIn(vid, text, f"id {vid} is visible to {caller}")


class VolunteerCancelReplyTests(PrivacyTestCase):
    def test_volunteer_cancel_promoted_has_only_shift_id_and_status(self) -> None:
        status, text = self.cancel(as_volunteer("V001"), self.signup_ids["V001"])
        data = json.loads(text)
        self.assertEqual(status, 200)
        self.assertIsNotNone(data["promoted"])
        self.assertEqual(data["promoted"], {"shift_id": TIGHT, "status": "confirmed"})

    def test_volunteer_cancel_body_contains_no_other_volunteer_identity(self) -> None:
        status, text = self.cancel(as_volunteer("V001"), self.signup_ids["V001"])
        self.assertEqual(status, 200)
        self.assert_no_identity_of_others(text, "V001")  # includes V002, the promoted volunteer

    def test_volunteer_cancel_keeps_every_other_key(self) -> None:
        _, text = self.cancel(as_volunteer("V001"), self.signup_ids["V001"])
        data = json.loads(text)
        self.assertEqual(set(data), {"cancelled", "promoted"})
        self.assertEqual(
            set(data["cancelled"]),
            {"id", "volunteer_id", "shift_id", "status", "cancelled_at", "cancelled_by"},
        )
        self.assertEqual(data["cancelled"]["volunteer_id"], "V001")
        self.assertEqual(data["cancelled"]["cancelled_by"], "volunteer:V001")

    def test_waitlisted_volunteer_cancel_keeps_promoted_null(self) -> None:
        status, text = self.cancel(as_volunteer("V002"), self.signup_ids["V002"])
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(text)["promoted"])
        self.assertIn('"promoted": null', text)

    def test_confirmed_cancel_with_empty_waitlist_keeps_promoted_null(self) -> None:
        status, text = self.cancel(as_volunteer("V004"), self.signup_ids["V004"])
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(text)["promoted"])

    def test_captain_cancel_still_names_the_promoted_volunteer(self) -> None:
        status, text = self.cancel(CAPTAIN, self.signup_ids["V001"])
        promoted = json.loads(text)["promoted"]
        self.assertEqual(status, 200)
        self.assertEqual(promoted["volunteer_id"], "V002")
        self.assertEqual(promoted["name"], self.names["V002"])
        self.assertEqual(
            set(promoted),
            {"id", "volunteer_id", "name", "shift_id", "status", "promoted_at"},
        )

    def test_domain_cancel_still_returns_the_full_promoted_record(self) -> None:
        outcome = signups.cancel(
            self.conn,
            self.signup_ids["V001"],
            actor_role="volunteer",
            actor_id="V001",
            enforce_start=True,
            clock=helpers.fixed_clock(),
        )
        self.assertEqual(outcome["promoted"]["volunteer_id"], "V002")
        self.assertEqual(outcome["promoted"]["name"], self.names["V002"])


class VolunteerRouteLeakTests(PrivacyTestCase):
    def test_shifts_as_volunteer_contain_no_other_volunteer_identity(self) -> None:
        status, data = call(self.app, "GET", "/api/shifts", headers=as_volunteer("V001"))
        self.assertEqual(status, 200)
        self.assert_no_identity_of_others(data.decode("utf-8"), "V001")

    def test_my_signups_as_volunteer_contain_no_other_volunteer_identity(self) -> None:
        status, data = call(self.app, "GET", "/api/my/signups", headers=as_volunteer("V002"))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["signups"][0]["status"], "waitlist")
        self.assert_no_identity_of_others(data.decode("utf-8"), "V002")

    def test_sign_up_reply_as_volunteer_contains_no_other_volunteer_identity(self) -> None:
        body = json.dumps({"volunteer_id": "V006", "shift_id": TIGHT}).encode("utf-8")
        status, data = call(self.app, "POST", "/api/signups", headers=as_volunteer("V006"), body=body)
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(data)["position"], 3)
        self.assert_no_identity_of_others(data.decode("utf-8"), "V006")

    def test_cancel_error_bodies_name_no_other_volunteer(self) -> None:
        status, text = self.cancel(as_volunteer("V006"), self.signup_ids["V001"])  # not the owner
        self.assertEqual(status, 403)
        self.assert_no_identity_of_others(text, "V006")

        status, text = self.cancel(as_volunteer("V001"), 999999)
        self.assertEqual(status, 404)
        self.assert_no_identity_of_others(text, "V001")

        self.assertEqual(self.cancel(as_volunteer("V001"), self.signup_ids["V001"])[0], 200)
        status, text = self.cancel(as_volunteer("V001"), self.signup_ids["V001"])  # already cancelled
        self.assertEqual(status, 409)
        self.assert_no_identity_of_others(text, "V001")

    def test_duplicate_and_slot_conflict_errors_name_only_the_caller(self) -> None:
        status, data = self.sign_up("V001", TIGHT)  # duplicate of V001's own sign-up
        self.assertEqual((status, data["error"]["code"]), (409, "DUPLICATE_SIGNUP"))
        self.assert_no_identity_of_others(json.dumps(data, ensure_ascii=False), "V001")

        status, data = self.sign_up("V004", "S900")  # V004 already holds S001 in the same slot
        self.assertEqual((status, data["error"]["code"]), (409, "SLOT_CONFLICT"))
        self.assert_no_identity_of_others(json.dumps(data, ensure_ascii=False), "V004")

    def test_suspended_error_names_only_the_caller_and_own_absences(self) -> None:
        status, data = self.sign_up("V011", AM)  # V011 is suspended in the seeded roster
        self.assertEqual((status, data["error"]["code"]), (403, "SUSPENDED"))
        text = json.dumps(data, ensure_ascii=False)
        self.assertIn(self.names["V011"], text)
        self.assert_no_identity_of_others(text, "V011")

    def test_captain_only_routes_refuse_a_volunteer_and_return_no_names(self) -> None:
        for method, path in CAPTAIN_ROUTES:
            with self.subTest(path=path):
                status, data = call(self.app, method, path, headers=as_volunteer("V006"))
                self.assertEqual(status, 403)
                self.assertEqual(json.loads(data)["error"]["code"], "FORBIDDEN")
                self.assert_no_identity_of_others(data.decode("utf-8"), "V006")


class IdentitiesExceptionTests(PrivacyTestCase):
    def test_identities_is_the_only_route_listing_other_names(self) -> None:
        """Accepted exposure: the public identities list. Its entries have exactly id, name, team."""
        status, data = call(self.app, "GET", "/api/identities", headers=as_volunteer("V006"))
        payload = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(set(payload), {"volunteers", "roles", "demo_mode"})
        self.assertEqual(len(payload["volunteers"]), len(self.names))
        for entry in payload["volunteers"]:
            self.assertEqual(set(entry), {"id", "name", "team"})
        self.assertIn(self.names["V002"], data.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
