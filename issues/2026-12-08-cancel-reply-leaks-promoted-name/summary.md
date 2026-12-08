# Resolution: A volunteer's cancel reply named the volunteer who was promoted from the waitlist

Spec: `2026-12-08-vercel-wsgi` (security review S5 follow-up, task F2.1)

## Root Cause
The cancel handler returned the domain result unchanged to every role. `signups.cancel` correctly returns the full promoted record for the captain. The HTTP layer did not reduce it for volunteers.

## Fix Applied
- `vsched/routes.py` `_volunteer_view_of_cancel` (line 233): for a volunteer, a non-null `promoted` becomes `{"shift_id": ..., "status": ...}`. The other keys and a null `promoted` are unchanged.
- `vsched/routes.py` `_cancel_signup` (line 262) calls it only when `req.role == "volunteer"`. The captain reply is unchanged.
- `vsched/signups.py` is unchanged, so the domain return value and its other callers are unchanged.
- Behaviour change for volunteers: the reply still says whether a promotion happened (`promoted` is non-null) but no longer names the person. The volunteer UI never used the name.

## Prevention
- `tests/test_privacy.py` `VolunteerCancelReplyTests` asserts that a volunteer's reply contains no name, volunteer id or signup id of the promoted volunteer, that the other keys are kept, and that the captain's reply still names the promoted volunteer.
- `VolunteerRouteLeakTests` searches the bodies of every volunteer-reachable route (shifts, my signups, sign-up, cancel and its error bodies) for another volunteer's name and id.
- `IdentitiesExceptionTests` records that `/api/identities` is the only route that lists other names, by design.

## Status
RESOLVED

## Lessons Learned
- **Pattern**: A domain function returns data for its internal caller. The HTTP layer passes the whole result to every role, so a field meant for one role leaks to another. Here the leak was a promoted person's identity in a reply to a volunteer.
- **Detection**: For each route that a low-privilege role can reach, search the whole response body for other people's identifiers, not only the fields the UI reads.
- **Best Practice**: Filter role-specific fields in the HTTP handler, keep the domain return value unchanged, and test the reply of every route per role.

## Knowledge Base Updates
- [ ] Update steering doc: `.kiro/steering/spec-workflow.md`, the security review checklist: audit each response a low-privilege role can reach for other people's identity.
