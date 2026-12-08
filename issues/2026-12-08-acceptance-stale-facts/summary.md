# Resolution: Stale test statistics reached the acceptance PDFs

Spec: `2026-12-08-acceptance-pack`

## Root Cause
- `acceptance/facts.json` was written once, before the last tests were added. The builder (`tools/acceptance/build_pdfs.py`) read the file and printed its values. Nothing compared the file with the current test suite.
- The capture launcher also wrote `facts.json` when the suite failed (review A, cycle 1, Warning). A failing run could therefore leave a file that looked current.

## Fix Applied
- `tools/acceptance/facts_guard.py`: `check()` counts the tests by unittest discovery (no test bodies run) and compares the total and each module count with `facts.json`. It also reports a failing `suite_status`, a missing file, and a stale total. `build_pdfs.py --check` and a normal build both stop on these findings.
- `tools/acceptance/build_pdfs.py` (`main`): the only bypass is the keyword-only Python argument `allow_stale_facts`, which unit tests use. The argparse CLI has no flag for it. `tests/test_acceptance_builder.py` checks that `--allow-stale-facts` is rejected and absent from `--help`.
- `tools/acceptance/run_capture.py`: writes `acceptance/facts.json` only after the full suite reports OK and the discovered count equals the run count. On any other result it deletes the old file and exits 1.
- Regenerated `acceptance/facts.json` (296 tests, module counts as discovered). Rebuilt and reprinted six of the seven documents. Their covers show commit `09e31d7` and 15:19, and the text layers of `00-整體說明.pdf`, `US-3-隊長總覽與匯出.pdf` and `US-4-紙本報名匯入.pdf` print 296 (review A cycle 3, review B cycle 2).
- Not done: `US-1-班表與報名.pdf` was not reprinted. Its cover still shows commit `c031013` and 15:08. It prints no suite total, so no count in it is wrong. Reprint it: `python -X utf8 tools/acceptance/build_pdfs.py`, then `node tools/acceptance/print.mjs acceptance/html acceptance acceptance/preview` (see README section 12).

## Prevention
- `tests/test_facts_guard.py` (17 tests: `FactsGuardTests`, `RunCaptureFactsTests`). It covers a stale total, a stale module count, a failing status, a missing file, a tree without `tests/`, the CLI rejecting the bypass, and the failed run leaving no file.
- The guard compares counts only. It does not detect other drift, such as a changed code listing or a changed commit. The residual risk is recorded in `.kiro/specs/2026-12-08-acceptance-pack/security-review.md` (item 5) and in README section 12.

## Lessons Learned
- **Pattern**: A generated document copies a number from a file that a separate step wrote earlier. When the source changes after that step, the document keeps the old number and looks correct.
- **Detection**: The build must check the source against a value it can recompute. Here, a discovery count of the tests is cheap and runs no test. Review cycles caught this error only after it reached the PDFs.
- **Best Practice**: Generated documents must take their numbers from a source that the build verifies as fresh, or fail. Writing the source file must also be conditional on the check that produced it (here: only after the suite passed).

## Knowledge Base Updates
- [ ] Update steering doc: `.kiro/steering/documentation.md`, add "numbers in generated documents come from a source the build verifies as fresh"
- [ ] Update steering doc: `.kiro/steering/test-automation.md`, add "a test-count fact file is written only after the suite passes"

## Status
MITIGATED. The stale counts are corrected in six of seven documents, and the guard now blocks the same error. The US-1 PDF still has an outdated cover until it is reprinted. The guard covers counts only (see Prevention).
