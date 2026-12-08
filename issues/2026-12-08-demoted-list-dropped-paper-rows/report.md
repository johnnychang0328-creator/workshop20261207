# Issue: Import report omitted paper rows that the rebalance demoted

Spec: `2026-12-08-paper-import-reorder` (found by review Cycle 1, finding W1)

## Summary
`import_paper` filtered the `demoted` list down to signups that existed before the import. A paper row that `sign_up` confirmed and the rebalance then moved to the waitlist was missing from `demoted`, so the captain's report did not show that volunteer.

## Impact
- The captain's result table 「被擠到候補的志工」 and the stored `paper_imports.report_json` both omitted the volunteer. The captain would not know whom to contact.
- The database was correct: the volunteer was on the waitlist. Only the report was wrong.
- Severity: medium. Found in code review before the spec was committed.

## Reproduction
- Reviewer reproduction on a temporary database: shift with capacity 1. V002 (08:00) was waitlisted behind V001 (09:00), and V001 was then cancelled with SQL, which left a free seat and V002 still on the waitlist. Paper row V003 at 08:30 was imported.
- Result: V003 ended on the waitlist and the report showed `demoted []`.
- Expected: `demoted` lists V003 with shift S910, from `confirmed` to `waitlist`, position 1.
- Test that encodes the reproduction: `tests/test_importer.py`, `test_paper_row_confirmed_then_demoted_by_rebalance_is_listed_in_demoted`.

## Investigation
- The defect is in `vsched/importer.py` `import_paper`. Task 1.2 asked that `moved_up` list only pre-existing signups. The implementation applied the same filter to `demoted`.
- `rebalance_shift` returned the correct `demoted` list. The filter then dropped the paper row.
- Ruled out: the database state (the sign-up statuses were right), and `rebalance_shift` itself (its output for this case was right).
- Scope of the trigger: the reproduction needs a free seat with a waitlister ahead of a later paper row. The test creates that state with SQL, because the in-app cancel promotes the waitlister. I did not find an in-app path to that state. The defect still breaks the report contract whenever a paper row is confirmed and then demoted within one import.
