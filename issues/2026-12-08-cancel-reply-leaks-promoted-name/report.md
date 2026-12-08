# Issue: A volunteer's cancel reply named the volunteer who was promoted from the waitlist

Spec: `2026-12-08-vercel-wsgi` (found by the architect while triaging security review S5; fixed in Fix Group 2, task F2.1)

## Summary
`POST /api/signups/{id}/cancel` returned the whole promoted record for any caller. A volunteer who cancelled their own sign-up therefore learned the name and volunteer id of the waitlisted volunteer who took the seat.

## Impact
- Any volunteer (or anyone who sends `X-Volunteer-Id` for a volunteer) could learn who moved from the waitlist into a confirmed seat.
- The UI hid the notice from volunteers (`static/app.js` shows it for the captain only), so the leak was only visible in the raw HTTP reply.
- Severity: medium. The defect existed before this spec. The base volunteer-scheduling security review had accepted it as S5. The Vercel work moves the endpoint to a public URL, so the acceptance no longer holds.

## Reproduction
- As a confirmed volunteer, cancel the sign-up for a shift that has a waitlisted volunteer.
- Before the fix, the reply JSON contained `promoted: {id, volunteer_id, name, shift_id, status, promoted_at}`, copied from `vsched/signups.py` (`fill_open_seats`, line 217).
- Test that encodes it: `tests/test_privacy.py`, `VolunteerCancelReplyTests` (line 122), and `test_volunteer_cancel_body_contains_no_other_volunteer_identity` (line 130).

## Investigation
- `signups.cancel` returns the full `promoted` dict (`vsched/signups.py` around lines 428-442). That return value is used by other code and tests, so the filter belongs in the HTTP handler.
- Ruled out: `GET /api/shifts`, `GET /api/my/signups`, the sign-up reply and the error bodies. The inventory in `tests/test_privacy.py` (`VolunteerRouteLeakTests`, line 181) checks each volunteer-reachable route for another volunteer's name or id.
