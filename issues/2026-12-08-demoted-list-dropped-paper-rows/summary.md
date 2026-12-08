# Resolution: Import report omitted paper rows that the rebalance demoted

Spec: `2026-12-08-paper-import-reorder` (review Cycle 1, findings W1 and W2)

## Root Cause
Task 1.2 defined the rule "`moved_up` lists only pre-existing signups". The implementation applied that same filter to `demoted`. A paper row that `sign_up` confirmed and the rebalance then demoted was removed from `demoted`, while the database kept it on the waitlist.

## Fix Applied
- `vsched/importer.py` `import_paper`: `demoted` now takes every entry that `signups.rebalance_shift` returns, with no filter. `moved_up` keeps the filter (`e["signup_id"] not in paper_ids`). The docstring states both rules.
- `vsched/signups.py` `rebalance_shift` docstring (W2): it said `import_paper` filters both lists. It now says `demoted` is unfiltered and only `moved_up` is filtered.
- `tests/test_importer.py`: added `test_paper_row_confirmed_then_demoted_by_rebalance_is_listed_in_demoted` (line 375) for the `demoted` side. Renamed the `moved_up` test to `test_paper_row_moved_up_by_rebalance_is_not_listed_in_moved_up` (line 354).
- `static/ui.js` and `static/app.js`: no change. The table renders whatever `demoted` contains.

## Prevention
- `test_paper_row_confirmed_then_demoted_by_rebalance_is_listed_in_demoted` fails if a demoted paper row is dropped from `demoted` again.
- `test_paper_row_moved_up_by_rebalance_is_not_listed_in_moved_up` guards the other side: a paper row promoted within the same import must not appear in `moved_up`.
- Each list has its own test, with one row that must appear and one that must not.

## Status
RESOLVED

## Lessons Learned
- **Pattern**: A report has two related lists with different inclusion rules. The implementation copies one list's filter to the other, and one list silently loses rows. Here, `moved_up` (pre-existing signups only) and `demoted` (every demotion) were filtered the same way.
- **Detection**: Write each list's inclusion rule in the spec as one sentence before coding. Test each list separately, with a case that must be listed and a case that must not.
- **Best Practice**: The architect's review prompts must say which limits apply to which paths. In this spec, a 700-line limit applies only to `static/`, but the review prompt applied it to the whole change. That produced a review finding (W3) that was later withdrawn.

## Knowledge Base Updates
- [ ] Update steering doc: `.kiro/steering/spec-workflow.md`, Task Rules: a spec that defines a report with two related lists states each list's inclusion rule.
- [ ] Update steering doc: `.kiro/steering/architect-workflow-enforcement.md`, review prompts: name the limits that apply to each path, with the file scope of each limit.
