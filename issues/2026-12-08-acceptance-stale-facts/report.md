# Issue: Stale test statistics reached the acceptance PDFs

Spec: `2026-12-08-acceptance-pack` (found by review cycles of tasks 3.1 and 2.6 work)

## Summary
The acceptance PDFs printed a suite total of 263 tests. The suite ran 277 tests at that time, and the module count for `tests.test_acceptance_builder` was 39 where the code had 53.

## Impact
- Documentation only. No product behaviour is affected.
- A reader of the delivery pack would see a wrong test count in `00-整體說明.pdf` (§5), `US-3-隊長總覽與匯出.pdf` and `US-4-紙本報名匯入.pdf` (§5). The §5.1 module table in the overview had the same wrong count for that module.
- The cover showed the old `commit` and `generated_at` as if they were current, so the error looked verified.

## Reproduction
1. `acceptance/facts.json` was written at 02:21 with `tests_total` 263.
2. Tests were added afterwards (`ColumnLayoutTests`, 14 tests, task 2.6; `tests/test_facts_guard.py`).
3. `python -X utf8 tools/acceptance/build_pdfs.py` built the documents from the old file without any error or warning.
4. Discovery (`python -X utf8 -m unittest discover -s tests -t . -v`) reported 277 tests, all OK.

## Investigation
- Review A, cycle 1 (Critical): the overview text layer printed 263; the suite ran 277 in two foreground runs.
- Review B, cycle 1 (Critical): US-3 and US-4 printed 263; `tests.test_acceptance_builder` was 39 in the facts file and 53 in the code.
- Checked: the difference of 14 equals the new `ColumnLayoutTests`. No other module count was wrong at that time.
- Ruled out: a rendering or caching problem. The overview §5.1 counts are `data-fact` spans, and the printed values matched `facts.json` at the time, so the stale value came from the facts file.
- Not verified: the `suite_status` value stored in the old facts file. The file was overwritten by the regeneration.
