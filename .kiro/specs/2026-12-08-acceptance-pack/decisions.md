# Decisions: 驗收資料包 (acceptance pack)

## 2026-12-08 — Generation pipeline (no product dependency)
**Context**: The user asked for one PDF per US plus an overview, each with screenshots, explanation and code (`產出驗收文件.txt`). The product must stay unchanged and dependency-free.
**Decision**: Hand-written HTML fragments (`acceptance/content/`) are resolved by a stdlib builder (`tools/acceptance/build_pdfs.py`) into self-contained HTML in `acceptance/html/`. `tools/acceptance/print.mjs` prints them with the bundled headless Chromium of Playwright 1.64.1 (pinned in the git-ignored `.tmp-verify/`). Screenshots and CSV text come from one in-process capture run (`run_capture.py` starts the real server on a temp database and runs `capture.mjs` as a foreground child).
**Rationale**: Code listings and test counts are read from files at build time, so they cannot drift silently. The product needs no new package. Playwright is limited to verification tooling, as in the smoke test.
**Alternatives rejected**: Writing the PDFs by hand (numbers would drift). A new Python PDF library (a new dependency). Screenshots from a fake UI (the task requires real states).

## 2026-12-08 — Placeholder syntax
**Context**: The fragments need to show code, screenshots, text captures and facts without copying them.
**Decision** (as implemented by `build_pdfs.py` and `source_symbols.py`):
- `<figure data-shot="NAME"></figure>`: numbered `圖 N：caption` per document, caption from `shots/manifest.json`. A missing shot becomes a visible note and is counted.
- `<pre data-src="PATH" data-symbol="NAME">` or `data-lines="a-b"`: code listing with header `PATH（第 a–b 行）` and line numbers. `.py` symbols come from `ast`; `.js` symbols from `function`/`const` declarations with brace matching.
- `<pre data-text="shots/FILE.txt">`: a captured CSV excerpt. The target must be a `.txt` inside `acceptance/shots/`.
- `<span data-fact="KEY">`: `tests_total`, `commit`, `generated_at`, `tests_module:<module>`, read from `acceptance/facts.json`.
- Path guard: project-relative only; `..`, absolute paths, backslashes, drive letters, NUL, `var/`, `.tmp-verify/`, `.git/`, `node_modules/`, `__pycache__/` and files over 300 KB are rejected. Every value is HTML-escaped.
**Rationale**: A small, checkable syntax. The builder fails on unknown placeholders, missing shots or symbols, and bad paths (`--check`).

## 2026-12-08 — Facts mechanism and deviation from task 1.1
**Context**: The overview and US-1 to US-6 printed a stale total (263 when the suite ran 277 tests). The cause is recorded in `issues/2026-12-08-acceptance-stale-facts/`.
**Decision**:
- `run_capture.py` runs the full suite once and writes `facts.json` only if the suite reports OK and the discovered test count equals the run count. Otherwise it deletes the old file and exits 1.
- `facts_guard.py` compares `facts.json` with a discovery count at build time (no test bodies run). A mismatch stops the build. The bypass is the keyword-only Python argument `allow_stale_facts` of `build_pdfs.main`, used by unit tests. There is no CLI flag.
- Per-module counts come from unittest discovery, not from counting `... ok` lines in a `-v` run as task 1.1 text describes. Discovery is exact and needs no second run. The total is still checked against the real run.
**Rationale**: Discovery is equal to the run count in this suite, and the check catches any test that fails to import.

## 2026-12-08 — Product exception (task 1.3): hours table order
**Context**: `buildHours` rendered 未知志工 rows above 合計 because the total was a `tfoot`. Task 1.3 allows this one product change.
**Decision**: `static/app.js` `buildHours` now puts 合計, the note row and the unknown rows in one `tbody`. `tests/ui_smoke/run.mjs` check 8 asserts DOM order. No other product file changed. `git status` for `vsched/`, `static/`, `app.py` and `tests/ui_smoke/` is clean at HEAD `09e31d7`.
**Rationale**: The screen had to match the CSV, the README and the spec. Details in `issues/2026-12-08-hours-table-order/`.

## 2026-12-08 — Issue records for review findings (task 5.2)
**Context**: Groups 3 and 4 produced Critical and Warning findings. Task 5.2 asks for an issue record when a finding needed a code or tool fix.
**Decision**:
- Written: `issues/2026-12-08-acceptance-stale-facts/` (tool fix in `facts_guard.py` and `run_capture.py`) and `issues/2026-12-08-hours-table-order/` (product fix in `static/app.js`).
- Not written, content-only fixes in the documents:
  - US-3 §5 gave a wrong cause for the 18/5/3 counts (the V003 online sign-up does not change them). Fixed in `us-3.html`: the screenshot flow fills S007, which is 額滿.
  - US-3 table said 「3 項」 for `ToCsvTests` and `HoursCsvRowsTests`. The count is 4. Fixed in `us-3.html`.
  - US-6 month caption claimed the filter was shown when the picture did not show it. The capture script now writes the filter-shown sentence only when the field is visible. This is a caption condition in `capture.mjs`, not a product defect. The architect may decide that this deserves an issue record too.

## 2026-12-08 — Review and security gate outcome
- Group 3 (`review-a.md`): FAIL, FAIL, PASS (cycle 3). Group 3 (`review-b.md`): FAIL, PASS (cycle 2). Security (`security-review.md`): PASS in cycle 1.
- All Critical and Warning findings of the final cycles were resolved. The open items below are Suggestions.

## 2026-12-08 — Open suggestions not implemented
These are not blockers. The README section 12 states the security ones.

Security (`security-review.md`, Suggestions 1–7):
1. The external-resource check is `http(s)://` only. `//host`, `file:`, `data:`, `javascript:`, `<script>`, `<link>`, `<iframe>`, `<meta>`, `@import`, `url(` and `on*=` are not rejected, and `print.mjs` does not block requests. Not fixed. The current fragments contain none of these (checked in the review). Suggested fix: widen the builder check with one test per pattern, make `external-url` a failing audit kind, and abort non-`file:` requests in `print.mjs` with `page.route`.
2. `--root` imports the `tests/` of the tree it points at. Documented in README section 12.
3. The include guard is a deny-list plus an extension allow-list, not a secret filter. Suggested: a top-level folder allow-list. Not done; review A (cycle 1) raised the same point for `ALLOWED_SUFFIXES`.
4. Missing guard tests: upper-case protected names, junctions inside the root, UNC input, each external-resource pattern. Not added.
5. `.tmp-verify/` is git-ignored with its lock file. README gives the exact pinned install command.
6. `node` and `git` are found on `PATH`. Suggested: resolve them once with `shutil.which`. Not done.
7. `PDFTOTEXT` environment variable selects the executable run by `pdf_check.py`. Developer tool, awareness only.

Review A (cycles 1–3), still open:
- `ov-mobile` horizontal overflow at 375 px is only a console log in `capture.mjs`; the smoke test covers the page-level check.
- Tests in `test_acceptance_builder.py` that check CSS and JS source text are drift guards, not rendering checks. The real layout check is `print.mjs` audit, which `audit_selftest.mjs` covers outside `unittest`.
- Facts do not record a dirty working tree. The cover shows the commit but not uncommitted changes.
- US-6 prints no suite total. No requirement asks for one.
- Long identifiers break mid-word in narrow columns (`attendance_unknown`, `test_reports.py`, `ensure_unknown_attendance`). Readability only.
- `layout.py` `_split` can exceed `MAX_PCT` by rounding. No output affected.

Review B (cycle 2), still open:
- `us-4.html` §2 says 「匯入前，頁面只有檔案欄與兩個按鈕」 while the page also shows 資料異常紀錄 and 匯入歷史. Suggested wording: 「匯入區塊只有檔案欄與兩個按鈕」.
- `us-4.html` §3 gives `enforce_start=False` as the cause for the start-time rule. `importer.py` does not pass it; the default of `sign_up` applies.
- `us-4.html` AC-13 and `us-3.html` AC-6 use file names where the figure number belongs.
- `us-5.html` AC-5-8 lists `PaperAfterLiftTests.test_lifted_v011_is_accepted_into_s003` as evidence for the waitlist fill after lift. It tests paper import, not the fill.
- Layout: the US-3 CSV excerpt breaks across pages; some long test names break mid-word in tables.

## 2026-12-08 — Open items for the architect and the user
- **US-1 PDF is not reprinted.** `US-1-班表與報名.pdf` (written 15:09) still shows commit `c031013` and 15:08 on its cover. The other six PDFs show `09e31d7` and 15:19 (checked). US-1 prints no suite total, so no count in it is wrong. Reprint: `python -X utf8 tools/acceptance/build_pdfs.py`, then `node tools/acceptance/print.mjs acceptance/html acceptance acceptance/preview`. Printing was not run in this task.
- **`需求文檔.txt` is missing from the working tree.** `spec.md` cites it as the requirements source. Review A saw it deleted (` D` in `git status`). This task did not change it. Confirm whether the deletion is intended.
- **Unverified in this task**: the screenshots and PDFs were checked by the reviews, not by this task. No node, browser, builder or capture command ran here, as instructed. The suite was run once: `Ran 296 tests … OK`.

## 2026-12-08 — Hand-off: US-1 PDF could not be overwritten
**Context**: when the last print ran, `acceptance/US-1-班表與報名.pdf` was open in the user's PDF viewer (PDF-XChange Viewer) and Windows refused to overwrite it (EBUSY). The architect did not close the viewer or bypass the lock.
**State**: the other six PDFs are current (suite total 296, facts commit `09e31d7`, generated 2026-12-08 15:19, layout audit 0 findings, 0 orphan headings). `US-1-班表與報名.pdf` in `acceptance/` is the previous print (cover: commit `c031013`, 15:08). It contains no test total and its content is unchanged; only the cover line differs. A current print of US-1 (12 pages, 4 figures, audit 0 findings, no `http(s)://`) was produced into the git-ignored folder `.tmp-verify/us1-pdf/` and verified.
**Action for the user**: close the viewer window, then run `python -X utf8 tools/acceptance/build_pdfs.py` and `node tools/acceptance/print.mjs acceptance/html acceptance acceptance/preview` (or copy `.tmp-verify/us1-pdf/US-1-班表與報名.pdf` over the file).
