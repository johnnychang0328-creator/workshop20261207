# Resolution: Hours table showed 未知志工 rows above the 合計 row

Spec: `2026-12-08-acceptance-pack` (task 1.3)

## Root Cause
- `static/app.js` `buildHours` passed the 合計 row as the `foot` argument of `table()` in `static/ui.js`, which renders a `<tfoot>`. The 未知志工 rows were in a separate `<tbody>` placed after it.
- Browsers render `<tfoot>` after all `<tbody>` content, whatever its DOM position. The unknown rows therefore appeared above 合計. The HTML itself was also non-conforming (a `tbody` after a `tfoot`).

## Fix Applied
- `static/app.js` `buildHours` (lines 597–607): no `foot`. One `<tbody class="summary-rows">` (plus `unknown-rows` when unknown volunteers exist) holds, in order: the 合計 row, then the note row 「以下志工編號不在名冊中，請確認」 (only when unknown rows exist), then the 未知志工 rows.
- `static/ui.js` `table()` signature unchanged; the other tables keep their behaviour.
- `tests/ui_smoke/run.mjs` check 8 (lines 419–425): asserts DOM order 合計 < note < V031. The other assertions are unchanged.
- `tools/acceptance/capture.mjs`: the `us6-hours` and `us6-month` captions describe the order on screen (roster excerpt, 合計, note, unknown rows).
- Verification: smoke run `RESULT: 9 PASS, 0 FAIL, 1 SKIP` (`.tmp-verify/ui-smoke/report.txt`, check 8 PASS). `acceptance/shots/us6-hours.png` and `us6-month.png` show the new order (review B, cycle 2). The CSV order was not changed.
- This product change is the one exception allowed by task 1.3. It is recorded in `.kiro/specs/2026-12-08-acceptance-pack/decisions.md`.

## Prevention
- Smoke check 8 asserts DOM order, so a later change that moves 合計 below the unknown rows fails the check.
- The `buildHours` comment explains why `tfoot` is not used.

## Lessons Learned
- **Pattern**: A `tfoot` renders at the bottom of a table in every browser, whatever its DOM position. Using it for a row that is not the last row in the markup gives a different visual order from the markup and from exports.
- **Detection**: Assert the DOM order of rows in UI tests when the visual order matters. Read the markup order and the screen order together when a table is designed to match a CSV.
- **Best Practice**: Use `tfoot` only for a true footer that must come last. For any other summary row, put it in a `tbody` in the position it should appear.

## Status
RESOLVED
