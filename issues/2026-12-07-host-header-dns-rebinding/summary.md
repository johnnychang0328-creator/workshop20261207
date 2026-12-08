# Resolution: No Host header check allows DNS rebinding

Spec: `2026-12-07-volunteer-scheduling` (Fix F4.1)

## Root Cause
- No check on the `Host` header, while identity relies only on request headers.

## Fix Applied
- `vsched/server.py` `_host_is_local` (around line 133): accepts `localhost`, `[::1]`, and IP literals, each with an optional port. Rejects missing, empty, or duplicate `Host` values.
- `vsched/server.py` `_process` (around line 470): returns 403 `BAD_HOST` before routing, auth, body read, and any database open. The response closes the connection.
- Residual effect: a named host such as `mypc.local` or a LAN machine name now gets 403. `README.md` does not exist yet. The README must say this (security review cycle 2, requirement 4).

## Prevention
- `HostHeaderTests` in `tests/test_http_e2e.py` (line 459):
  - `test_localhost_and_ip_literals_with_optional_port_are_accepted` (line 478)
  - `test_foreign_host_is_403_bad_host_on_api_static_and_index` (line 493)
  - `test_missing_or_empty_or_duplicate_host_is_403` (line 510)
  - `test_bad_host_is_checked_before_auth_and_before_database_opens` (line 517)
  - `test_host_check_applies_to_post_routes_too` (line 525)
- Open, not blocking (`review.md`, Fix Group 4 cycle 2): the port number is not range-checked, and any IP literal is accepted.

## Status
RESOLVED
