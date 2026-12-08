# Resolution: Configuration error text, including operator values, was sent to anonymous visitors

Spec: `2026-12-08-vercel-wsgi` (review Cycle 1, finding C5)

## Root Cause
The WSGI error path treated every `ConfigError` the same way: it sent `str(exc)` to the client. The message is for the operator, and it can contain operator-supplied values. No stable code existed that could describe the error class without quoting the value.

## Fix Applied
- `vsched/config.py`: `ConfigError` has a `reason` attribute. Its values are the constants `REASON_INVALID`, `REASON_DATABASE_URL`, `REASON_TIMEZONE`, `REASON_ALLOWED_HOSTS` and `REASON_DEMO_MODE` (lines 33-37). Each raise site passes a constant reason.
- `app.py` `_LazyApp.__call__`: for a `ConfigError`, the HTTP response is the fixed `CONFIG_MESSAGE` (「伺服器設定錯誤，請檢查環境變數設定」) with `detail = {"reason": exc.reason}` only. The full exception text goes to `wsgi.errors` (`print(f"CONFIG [{exc.reason}]: {exc}", ...)`).
- The CLI path (`python app.py`) still prints the detailed message, to the operator's own stderr.

## Prevention
- `tests/test_app_entry.py` `ConfigErrorLeakTests`: for each of the four variables it asserts that the bad value appears in neither the response body nor the headers. It also asserts that the detail appears in the error stream.
- `tests/test_config.py` `ReasonCodeTests`: each raise site carries its stable reason code.
- Review rule for later changes: an HTTP response may carry only fixed text and reason codes, never `str(exc)`.

## Status
RESOLVED
