# Issue: Configuration error text, including operator values, was sent to anonymous visitors

Spec: `2026-12-08-vercel-wsgi` (found by review Cycle 1, finding C5; fixed in Fix Group 1, task F1.1)

## Summary
When the server refused its configuration, the HTTP 500 `CONFIG` body contained the full `ConfigError` text. That text echoed operator-set values such as the entries of `VSCHED_ALLOWED_HOSTS`.

## Impact
- Any anonymous visitor who reached a misconfigured Vercel deployment could read the operator's values.
- A mistyped secret placed in `VSCHED_ALLOWED_HOSTS` would be published in the response.
- Severity: critical under the review rules (information leak to an unauthenticated client). The defect was not deployed.

## Reproduction
- Set `VSCHED_ALLOWED_HOSTS=https://secret.example/*` (or `VSCHED_TZ=Secret/Zone`, `VSCHED_DEMO_MODE=sekrit`, `DATABASE_URL=postgres://u:p@h/db`) and send any request to the WSGI app.
- Before the fix, the response body contained the `ConfigError` message, which quoted the value.
- Test that encodes the reproduction: `tests/test_app_entry.py`, `ConfigErrorLeakTests` (around line 218). It sends each bad value and asserts that the value appears in neither the body nor the headers.

## Investigation
- `vsched/config.py` `_invalid_entry` put the raw entry into the message, `{entry.strip()!r}`. The time-zone and demo-mode messages named or quoted operator text as well.
- `app.py` `_LazyApp` sent `str(exc)` as the body detail.
- Ruled out: `DATABASE_URL` was never echoed (its message is a constant). The CLI path (`python app.py`) prints the message to the operator's own stderr, which is acceptable.
