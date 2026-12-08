# Resolution: Review cycle 1 warnings on seed, UI labels, status chips, and `app.py`

Spec: `2026-12-07-volunteer-scheduling` (Fix F2.1, F2.2, F2.3, F3.1)

## Root Cause
- The seed did not parse shift slots, as the spec requires.
- `SOURCE_TEXT` used keys the server never sends.
- The shift card did not show the 額滿 or 時段衝突不可報 states.
- `app.py` had no docstring on `main()` and no tests.
- Stream reconfiguration ran without a guard.

## Fix Applied
- F2.1 `vsched/seed.py` (lines 47-51): parses each slot with `reports.parse_slot_hours`. A bad slot is skipped and logged as `unparseable_slot` in `data_issues`.
- F2.3 `static/app.js` line 13: `SOURCE_TEXT` maps `web`, `captain`, and `paper` to Chinese labels, with a raw-value fallback. Used at line 408.
- F2.3 `static/app.js` lines 317-323 (`shiftCard`): adds the 額滿 chip, the 時段衝突不可報 chip, and a disabled 報名 button with the reason. Styles in `static/style.css` lines 130-133 and 169-170.
- F2.2 `app.py` lines 92-112: `main()` docstring with parameters, return value, and exit codes. New `tests/test_app.py`.
- F3.1 `vsched/server.py` lines 524-537 (`reconfigure_stdio`): skips `None` streams and streams without a callable `reconfigure`. `app.py` lines 50-59 delegates to it.

## Prevention
- Seed: `UnparseableSlotSeedTests` in `tests/test_seed.py` (line 95).
- `app.py`: `MainArgumentTests`, `ResetTests`, `ServerErrorTests`, and `IsAddressInUseTests` in `tests/test_app.py` (lines 75, 129, 349, 395).
- Stream handling: `ReconfigureStdioTests` in `tests/test_app.py` (line 415).
- Gap: no automated test covers the frontend labels or status chips. The only guard is the grep check for forbidden DOM APIs. The browser smoke test (task 4.2) is on hold, so these states are not checked in a browser.

## Status
RESOLVED
