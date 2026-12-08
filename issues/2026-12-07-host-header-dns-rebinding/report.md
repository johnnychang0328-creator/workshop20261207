# Issue: No Host header check allows DNS rebinding

Spec: `2026-12-07-volunteer-scheduling`

## Summary
The server did not check the `Host` header. Identity is header-only (`X-Role`, `X-Volunteer-Id`), so a rebound DNS name could act as captain.

## Impact
- Security, found by security review cycle 1 (W2).
- A web page open in the captain's browser could reach `127.0.0.1:8000` after DNS rebinding. It could then read the roster, export CSVs, lift suspensions, and cancel signups.
- Severity: high for personal data. Exploitability depends on the browser, so it is medium overall.

## Reproduction
- Not executed. This task forbids network requests.
- Code reading: `Select-String` found no `Host` or `Origin` check in `vsched/*.py`.

## Investigation
- Identity comes only from request headers (`vsched/server.py`, `_authenticate`). The server trusts the headers and the loopback bind.
- The loopback bind alone does not stop a rebound browser request, because the browser sends the attacker's name in `Host`.
