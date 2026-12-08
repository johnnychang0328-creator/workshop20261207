# Issue: Review cycle 1 warnings on seed, UI labels, status chips, and `app.py`

Spec: `2026-12-07-volunteer-scheduling`

## Summary
The general review (cycles 1 and 2) raised five Warnings. Cycle 2 raised one more, on `reconfigure()`. All were fixed in Fix Groups 2 and 3.

## Impact
- Seed: an unparseable shift slot was inserted without a check. The spec requires it to be rejected and logged.
- Roster: showed raw source values (`web`, `captain`). The spec requires Chinese labels, and the CSV export already used them.
- Volunteer view: no 額滿 chip, and no 時段衝突不可報 state.
- `app.py`: no docstring on `main()`, and no tests. In the trace run, 0 of 74 executable lines ran.
- `app.py` and `server.py`: `reconfigure()` ran unguarded, so `main()` could raise AttributeError when a stream has no `reconfigure` (for example under `pythonw.exe`).
- Severity: Warning for each item.

## Reproduction
- Found by reading the code in review cycles 1 and 2. The `app.py` coverage gap came from a stdlib `trace` run.

## Investigation
- `vsched/seed.py:42-44` (cycle 1): no `parse_slot_hours` call.
- `static/app.js:13` and `:403` (cycle 1): `SOURCE_TEXT` used keys `online` and `paper`. The server sends `web`, `captain`, and `paper`.
- `static/app.js:299-313` `shiftCard` (cycle 1): full shifts showed plain text, and no conflict state.
- `app.py:65` (cycle 1): `main()` had no docstring.
- `app.py:8-104` (cycle 1): untested.
- `app.py:57-58` (cycle 2): unguarded `reconfigure`.
