# Issue: Hours table showed 未知志工 rows above the 合計 row

Spec: `2026-12-08-acceptance-pack` (task 1.3, found while writing US-6)

## Summary
On the captain's 時數報表 page, the 未知志工 rows (V031) appeared above the 合計 row. The CSV export, the README and the spec all put 合計 before the unknown rows.

## Impact
- Captain view only (`static/app.js` `buildHours`). The CSV `hours.csv` was already in the correct order.
- The screen and the export disagreed about the order of the totals and the unknown rows.
- The US-6 screenshots and text would have shown the wrong order.
- No data or totals were wrong. Only the position of the rows.

## Reproduction
- Found by reading `buildHours` while writing the US-6 content. The 合計 row was the `foot` argument of `table()`, which renders as `<tfoot>`. The unknown rows were in a later `<tbody>`.
- Browsers always render `tfoot` after all `tbody` content. So the unknown rows appeared above 合計 even though the HTML had 合計 first.
- The pre-fix screen was not captured as evidence. The after-fix order is verified by a screenshot (see summary).

## Investigation
- Ruled out: a data problem. The API response (`/api/captain/hours`) had the rows in the right order; the problem was in the DOM layout.
- Ruled out: the CSV. `vsched/reports.py` `hours_csv_rows` emits roster rows, 合計, then unknown rows.
