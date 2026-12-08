# Review A: 驗收資料包 (acceptance pack), tooling, overview, US-1, US-2

Scope: `tools/acceptance/` (build_pdfs.py, layout.py, pdf_check.py, print.mjs, audit.mjs, audit_selftest.mjs, style.css, run_capture.py, capture.mjs), `tests/test_acceptance_builder.py`, `acceptance/content/00-overview.html`, `us-1.html`, `us-2.html`, their PDFs, and the product diff. US-3 to US-6 are in `review-b.md`.

## Cycle 1 — 2026-12-08
Reviewing: Group 1 (tooling, task 1.1 to 1.3), Group 2 (content 2.1, 2.4, PDFs 2.5 and 2.6 for the overview, US-1, US-2)

### Critical
- [acceptance/content/00-overview.html §5 (paragraph "測試數由執行紀錄產生…") and §5.1 table; acceptance/facts.json:4 and :10] The printed test total is stale. The overview PDF text layer says `完整測試套件共 263 項` (pdftotext of 00-整體說明.pdf, line 213). The suite now runs 277 tests and passes: `python -X utf8 -m unittest discover -s tests -t .` gave `Ran 277 tests … OK` in two foreground runs. Discovery counts 53 tests in `tests.test_acceptance_builder`, but facts.json and the §5.1 table print 39. `facts.json` was written at 02:21, before `tools/acceptance/layout.py` (02:30) and the ColumnLayoutTests (14 tests, 2.6) were added. The 263 vs 277 gap is exactly those 14 tests. The US-1 PDF text also contains `263` and `277` (one hit each, not traced to a fragment). Fix: regenerate facts with `run_capture.py` (after the 2.6 changes), rebuild, reprint, and re-check the three PDFs for the new total and per-module counts. A rebuild with the stale facts file is what produced the wrong figures.

### Warning
- [acceptance/content/00-overview.html §5.3, row "2026-12-08-paper-import-reorder" review.md; `.kiro/specs/2026-12-08-paper-import-reorder/review.md:328-329`] The row says the other Cycle 3 defects "已逐一更正" (were corrected one by one). Cycle 4 still records one open Warning in that spec's decisions.md entry "Review W3 withdrawn" (review.md:304-308, the +1 line explanation in the 731 vs 730 figure). The row's last sentence and the final verdict line (`review.md` still FAIL) should say the decision-log figures are not all settled.
- [tools/acceptance/run_capture.py:main, tools/acceptance/build_pdfs.py:load_facts] No freshness check. The builder prints whatever `facts.json` contains, and nothing compares its `tests_total` with the suite or its `commit`/`generated_at` with the latest test-file change. That is how the Critical above reached the PDFs. Suggested guard: in `--check`, fail (or warn) when `facts.json` is older than the newest file in `tests/` or `vsched/`, or when `tests_total` differs from a discovery count (the discovery count is cheap and runs no tests).
- [tools/acceptance/run_capture.py:main] On a failing suite the script still writes `facts.json` (with `suite_status: FAILED`) and returns 1. The builder then prints a failing status into the documents without stopping. Suggest writing facts only when the suite is OK, or keeping the previous file.

### Suggestion
- [acceptance/content/00-overview.html §5.1] The `tests/test_acceptance_builder.py` row omits `ColumnLayoutTests` (14 tests, added in 2.6). Add it with the other classes once facts are regenerated.
- [tools/acceptance/run_capture.py:_count_discovered] Per-module counts come from discovery, not from a `-v` run as spec.md "Accept" describes. Discovery is fine; the spec text should be updated, or the code should follow the spec.
- [tests/test_acceptance_builder.py, classes ColumnLayoutTests and the style/print tests named `test_stylesheet_uses_fixed_tables_and_no_blanket_rules`, `test_print_script_has_print_media_slices_and_audit_kinds`] Several tests assert substrings of the CSS and JS source. They are meaningful as drift guards, but they do not check rendering. The real layout check is the print audit, which the self-test covers only in the browser (not in unittest). Say so in decisions.md.
- [tools/acceptance/build_pdfs.py:ALLOWED_SUFFIXES] `.md`, `.txt`, `.json`, `.csv` are includable from anywhere under the root (not only from `acceptance/`). The guard holds (no traversal, no protected folder, no symlink escape), but any future text file with real personal data could be embedded. Consider an allow-list of folders (`data/`, `vsched/`, `static/`, `tests/`, `acceptance/`).
- [tools/acceptance/capture.mjs, ov-mobile] Horizontal overflow at 375 px is only a `console.log` warning; the shot is taken anyway. Acceptable for a screenshot, but the smoke test already covers that check.
- Workspace (outside this review's verdict): `git status --short` shows ` D "需求文檔.txt"`, a tracked PM requirements file deleted in the working tree. The spec cites it as the requirements source (spec.md, first paragraph). It was not in the session-start snapshot either. Confirm with the user whether the deletion is intended. This review did not change it.

## Verified (evidence)

**Product diff (`git diff --stat -- vsched static app.py tests/ui_smoke`)**: `static/app.js` 21 lines (buildHours only: the tfoot removed, the 合計, note and unknown rows put in one tbody with classes `summary-rows`/`unknown-rows`, `table(…, null, summary)`); `tests/ui_smoke/run.mjs` +8 lines (the DOM-order assertion for check 8 only). `vsched/`, `app.py`, `static/ui.js` unchanged. The forbidden-pattern and file-size checks for `static/` were not run in this review.

**Suite**: two foreground runs, each `Ran 277 tests … OK`.

**Overview claims checked against code**:
- Routes (server.py:407-436): every route in §4 is in ROUTES, including `/api/captain/data-issues` and the export regex `(?P<name>overview|signups|hours)\.csv`. `{id}`/`{vid}` map to `(?P<id>[^/]+)` / `(?P<vid>[^/]+)`.
- Handler and module functions in §3.1 and §4 exist: `_shifts`, `_create_signup`, `_cancel_signup`, `_my_signups`, `_captain_roster`, `_captain_overview`, `_export_csv`, `_lift_suspension`, `_data_issues`, `_captain_hours`; `sign_up`, `_is_ended`, `cancel`, `fill_open_seats`, `_waitlist_rank`, `rebalance_shift`; `overview`, `_state`, `roster`, `to_csv`, `_cell`, `parse_slot_hours`, `hours_report`, `hours_csv_rows`; `import_paper`, `_normalise`; `absences`, `suspension_status`, `lift_suspension`, `suspension_message`, `seed_if_empty`, `ensure_unknown_attendance`; `shiftCard`, `signUp`, `cancelSignup`, `buildRoster`, `buildOverview`, `buildImport`, `importResult`, `buildHours`, `demotedSection` (ui.js:68).
- Schema (db.py:13-86): all tables and columns in §3.2 match, including `ux_signups_active` (partial unique index, `WHERE status != 'cancelled'`), `attendance` and `attendance_unknown` UNIQUE(date, slot, volunteer_id), `suspension_lifts` CHECK length(trim(reason))>0, `meta`.
- `connect()` (db.py): foreign_keys ON, WAL, `busy_timeout=5000`. `SUSPEND_THRESHOLD = 2` (rules.py:10). `MAX_BODY_BYTES = 1_048_576`, `MAX_DATA_ROWS = 5000`. `app.py` options `--host --port --db --open --reset`. `make_server` prints `http://{host}:{port}/` (server.py:764). Host check returns 403 `BAD_HOST` (server.py:500). No `timeout` in server.py (no socket timeout, as §7.1 says). `lifted_by` is passed as `"captain"` (server.py `_lift_suspension`).
- Test classes in §5.1 all exist (grep of `^class`). Test function names cited in us-1.html and us-2.html all exist (scripted check: no missing `test_*` or `*Tests` name; the only "missing" tokens were file names).
- Review and security-review history (§5.3): every verdict and cycle number in the table matches the files (volunteer-scheduling review.md: Cycle 1 FAIL line 83, Cycle 2 FAIL 142, Cycle 3 PASS 205, Fix Group 4 FAIL 247 / PASS 311, Task 4.2 FAIL 358, FAIL 404, PASS 429; security-review.md Cycle 1 FAIL, Cycle 2 PASS, Cycle 3 FAIL, addendum PASS 229; paper-import-reorder review.md Cycles 1-4 FAIL, security PASS; pm-feedback-round1 review Cycle 1 FAIL, Cycle 2 PASS, security PASS). The Cycle 2 W2 line of paper-import review (review.md:148) supports the "W2 仍待修正" text.
- Issues (§5.4): the seven status lines match `issues/*/summary.md` (cortex MITIGATED; the other six RESOLVED).
- Smoke numbers (§5.2): `.tmp-verify/ui-smoke/report.txt` gives `RESULT: 9 PASS, 0 FAIL, 1 SKIP`; checks 2, 3 (chips 19/5/2, 28 accepted, 4 rejected), 4, 5, 6a, 7 (409 SHIFT_STARTED), 8 (V031 row), 9 (V003 第1位) match the text. The 6b SKIP reason matches.
- PM answers (§6.1) match `pm回覆.txt`; question numbers match `pm-open-questions.md` (Q1-Q22; Q2-f, Q5, Q6, Q9, Q11, Q12, Q14, Q16 used with the right topics).
- README section numbers cited (4 規則, 8 安全與部署, 9 測試, 10 未驗證項目, 11 模組對照) exist.
- Data: 30 volunteers in `data/volunteers.json`; V001 志工01（虛構）, V003, V004, V011, V029 志工29（虛構）, V030 志工30（虛構）, as used in captions.
- Python 3.14.6 (`python --version`) matches §8.1. Playwright pin 1.64.1 in `.tmp-verify/package.json`; `chromium-1248` and `chromium_headless_shell-1248` exist in `%LOCALAPPDATA%\ms-playwright`.

**US-1 claims checked**:
- Validation order (signups.py:63-172): UNKNOWN_VOLUNTEER 404, UNKNOWN_SHIFT 404, SHIFT_STARTED 409 (only when enforce_start), SUSPENDED 403 (message from rules.suspension_message), DUPLICATE_SIGNUP 409, SLOT_CONFLICT 409, then capacity. Matches the §3.2 table.
- Identity and self-sign-up (server.py:169-192, 205-224): 401 for missing or unknown identity, 403 `此功能僅供隊長使用` for volunteer on captain routes, 403 `志工只能替自己報名`, 400 `BAD_REQUEST`, 201 on success. Matches §3.2 rows 0, 0.5, 7 and the 400 sentence.
- BUSY 503 (server.py:543-546) on OperationalError with "locked"/"busy", busy_timeout 5 s. Matches §3.4.
- `_is_ended` (signups.py:16-36): `now >= start`, so exactly at 08:30 is ended; unparseable slot → not ended. Matches AC-8 and §3.3.
- UI: `shiftCard` (app.js:258-284) shows `已額滿，可排候補` or `剩餘 N 席`, no action button when `s.ended`. `guard()` reloads on SHIFT_STARTED (app.js guard), matching §3.3.
- Test claims: `test_twenty_parallel_sign_ups_fill_capacity_three_exactly` (test_signups.py:272) and `test_twelve_concurrent_signups_fill_exactly_three_seats` (test_http_e2e.py:658) exist. The AC-14 "no automated test" claim is accurate: no test checks a volunteer signing up for another id (grep for FORBIDDEN in http tests shows only the captain-route and host cases).
- Listings: `_create_signup`, `sign_up`, `_is_ended`, `tx`, `shiftCard`, `db.py` 104-106 (`init_schema`), `server.py` 137-166 (`_host_is_local`), `server.py` 684-730 (`make_server`): all match the source line ranges (see below).

**US-2 claims checked**:
- Cancel order (signups.py:368-443): NOT_FOUND 404, ALREADY_CANCELLED 409, FORBIDDEN 403, SHIFT_STARTED 409. Matches §3.1. Path with non-digit id returns 404 before `cancel` (server.py `_cancel_signup`, `_SIGNUP_ID_RE`).
- Promotion: only a previously confirmed row triggers `fill_open_seats`; `promoted` returns only the first (`promoted_rows[0]`). Matches §3.2.
- `_waitlist_rank` (signups.py:51-60) has no suspension filter; `fill_open_seats` skips suspended candidates and keeps their waitlist row. Matches §3.3.
- AC-11 "與解除同一交易": server.py `_lift_suspension` runs `rules.lift_suspension` and `signups.fill_open_seats_for_volunteer` inside one `db.tx`; the nested `db.tx` joins the outer transaction (db.py:110-127). Matches.
- A2 note (captain cancel after start): `test_captain_cancel_is_not_restricted_after_start` (test_signups.py) asserts only the cancelled status, as §5 states.
- cancelSignup (app.js:303-311) shows `已遞補：` only when the role is captain and `promoted` is set; otherwise `已取消報名`. Roster buttons `取消報名` / `取消候補` (app.js:368, 371). Matches §4.3 and §2.2.
- AC-3 (NOT_FOUND for cancel) and cancelled_at/cancelled_by assertions: no test covers them (the only NOT_FOUND tests are static-path tests; `cancelled_by` appears only in seed SQL). Claim accurate.
- Images: us2-promote-notice shows `已遞補：志工29（虛構）`, the single-row excerpt, and the 人手不足 chip; us2-roster-after shows 4 confirmed (V003, V005, V030, V029) and an empty waitlist; us2-waitlist shows `⏳ 候補第1位` with 候補 1 人 on the 12-17 上午 card. All match the captions.

**Listings (15 of 15 match)**: script compared each `<div class="code">` in `acceptance/html/` for 00-整體說明, US-1, US-2 with the source lines in the header range: line numbers and text identical. Ranges: `vsched/db.py` 104-106, 109-126 (twice), 38-39; `vsched/server.py` 137-166, 205-224, 230-242, 684-730; `vsched/signups.py` 16-36, 51-60, 63-172, 175-228, 368-443; `static/app.js` 258-284, 303-311.

**Figures (read 11 PNGs in `acceptance/shots/`)**: ov-home-volunteer (1024, V001 list, 報名/取消 buttons), ov-home-captain (tabs 總覽/志工與停權/紙本匯入/時數報表/匯出, 人手不足 18 班, 名單 open), ov-mobile (375 px, single column), us1-list (12-14 to 12-16 groups, 已報 x/容量), us1-signup, us1-full (額滿 with 排候補), us1-ended (已結束 + 已報名, no button, S002 報名 still shown), us2-waitlist, us2-cancel, us2-promote-notice, us2-roster-after. Captions in manifest match the images as far as read. Not read: the ov-home-captain caption mentions only tabs and the default 總覽; matches.

**Text layer and pages (pdf_check.py, read-only)**: 00-整體說明.pdf 19 pages, 0 orphan headings, 0 heading-bottom; US-1 12 pages, 0 orphan; US-2 12 pages, 0 orphan. Figure captions in the text layer: overview 3 (`圖 1-3`), US-1 4, US-2 4. Chinese text layer present (han counts 4574, 2873, 2817). U+FFFD (tofu) count 0 in all three.

## Not completed (evidence gaps, not passes)
- Page slices: the spec asks for at least 6 `acceptance/preview/*-pNN.png` slices from the three PDFs. I did not read any slice in this cycle; the layout statements above come from pdf_check (text layer), not from the rendered pages. Needed before the layout can be called checked.
- Text-layer hits not traced: the overview text has one case-insensitive hit for `placeholder` or `TODO` (my grep matched both patterns together, so I did not identify which); the US-1 text has one `277` hit. Check both.
- `http://` / `https://` in the PDFs: not grepped directly (only the case-insensitive `http` pattern, whose hits are the word HTTP). The builder refuses such URLs (`build_document`), and the audit checks the rendered page.
- I did not run the builder, print.mjs, run_capture, node or a browser (as instructed), so the facts-regeneration fix is not verified here.

## Tests
- [x] Suite runs: 277 tests OK in two foreground runs.
- [x] No tests in the unit suite are skipped (suite summary `OK`, no skips). `test_acceptance_builder` discovery count is 53; the brief says 52. The 277 total matches the brief.
- [ ] Printed test counts match the suite: FAILED (Critical).
- [x] Path guard: reviewed in code (`Builder.guard_path`): rejects `\`, drive colon, NUL, `..`, forbidden folder names (`var`, `.tmp-verify`, `.git`, `node_modules`, `__pycache__`), absolute paths, out-of-root resolve (symlink/junction via `resolve()`), suffixes outside the allow-list, files over 300 KB. `test_symlink_escaping_root_is_rejected` and `test_protected_locations_are_rejected` exist.
- [x] HTML escaping: `esc()` on code, captions, fact values, text blocks, src/alt.
- [x] Output determinism: `test_build_writes_identical_bytes_twice` exists; builder sorts documents by DOCUMENTS order; no timestamps except facts.
- [ ] Test quality: several tests are source-substring checks (Suggestion above); the rest assert behaviour.
- [x] `.gitignore` covers `acceptance/html/`, `acceptance/preview/`, `.tmp-verify/`, `var/`, `__pycache__/`.
- [x] Leftovers: `tools/acceptance/__pycache__/` (ignored); `acceptance/shots/import-response.json` is a run artifact in shots (acceptable, not in manifest); `signups.csv` at repo root already present at session start (not created by this spec).

## Dependencies & Skills
- [x] No new product dependency (`git diff` on vsched/app.py empty; no requirements change).
- [x] Playwright pinned 1.64.1 in `.tmp-verify/package.json`.
- [x] No external resources in the generated HTML by builder check.

### Verdict: FAIL

Reason: Critical finding above (overview and US-1 PDFs print 263 tests; suite is 277; test_acceptance_builder is 53 not 39). Fix by regenerating facts after the 2.6 changes, rebuilding and reprinting, then re-checking the three PDFs. The Warnings do not block on their own, but the Verdict rule treats any factual error in a document as FAIL.

## Cycle 2 — 2026-12-08
Reviewing: Group 1 (tooling tasks 1.1 to 1.3, facts guard), Group 2 (content 2.1, 2.4; PDFs 2.5 and 2.6 for the overview, US-1, US-2; the Cycle 1 corrections in all documents)

### Critical
None.

### Warning
- [acceptance/content/00-overview.html:124-136, §5.1 table] The module table has no row for `tests/test_facts_guard.py` (15 tests: `FactsGuardTests`, `RunCaptureFactsTests`). The `tests/test_acceptance_builder.py` row omits `ColumnLayoutTests` (14 tests, class at tests/test_acceptance_builder.py). The Cycle 1 Suggestion asked for this row to be completed, and it was not done. The counts in the table come from `data-fact` and are correct, but the table does not describe the suite, and the PDF text layer (00-整體說明.pdf, §5.1) confirms the list ends at `RepositoryDriftGuardTests`. Fix: add a `test_facts_guard` row and name `ColumnLayoutTests` in the builder row; rebuild and reprint 00-整體說明.
- [tools/acceptance/build_pdfs.py:main, `--allow-stale-facts`; tools/acceptance/facts_guard.py:check] The freshness bypass is not limited to tests. The help text says "tests only", but the flag is accepted for any `--root`, and a normal (non-`--check`) run then writes every document from a stale `facts.json`. The only trace is one warning line on stderr; the PDFs print the stale total, and the cover shows the old `commit` and `generated_at` as if they were current. The unit test `test_allow_stale_bypasses_every_check` covers the flag, but no test covers the write path under the flag. Fix: remove the CLI flag and pass `allow_stale` only from the test code, or refuse to write when the flag is set.

### Suggestion
- [tools/acceptance/run_capture.py:main, docstring step 7] The docstring says that any result other than a passing suite deletes the old `facts.json`. The capture-failure branch (`capture_code != 0`) returns 1 and keeps the old file. The message says "facts.json not written", which is accurate, and the guard still checks the counts, so this is documentation drift only.
- [tools/acceptance/facts_guard.py, module docstring] "loading only; no test runs" is true for test bodies, but importing `tests/` executes the top-level code of each test module. Say so.
- [.kiro/specs/2026-12-08-paper-import-reorder/decisions.md, entry "Review W3 withdrawn"] "`git diff HEAD` shows exactly one added empty line" was true when HEAD was 19320a5. The current HEAD is 09e31d7, and `git show` now gives 730 lines at 19320a5 and 731 lines at HEAD (verified this cycle). Name the commit next to the `git diff` command.
- [acceptance/content/00-overview.html §5.1 and §3 traceability table; acceptance/preview/00-整體說明-p06.png] Long identifiers break mid-word in the narrow 主要測試 column: `tests/test_reports.py` wraps as `test_reports.p` / `y`, and `test_lifted_volunteer_can_sign_up` wraps inside the identifier in the US-1 AC table (`US-1-班表與報名-p01.png`). Readability only; allow breaks at `_` or `.`, or widen that column.
- [tools/acceptance/build_pdfs.py:ALLOWED_SUFFIXES] Carried from Cycle 1: `.md`, `.txt`, `.json`, `.csv` are still includable from anywhere under the root. The guard holds, but a folder allow-list is still not in place.
- [tools/acceptance/layout.py:_split] When every column is clamped to a band, the rounding residue goes to the widest column and can exceed `MAX_PCT`. Cosmetic; no output in the three PDFs is affected.

## Verified (evidence)

**Suite**: two foreground runs, each `Ran 292 tests … OK`.

**PDF text layers** (`pdftotext -layout -enc UTF-8`, written to `%TEMP%\revA-c2`), all seven PDFs:
- `https?://`: 0 hits in every PDF. `TODO`, `FIXME`: 0 hits.
- `PLACEHOLDER`/`placeholder`: 1 hit, in 00-整體說明.pdf line 247 (`PlaceholderTests`, a real test class name). Not a document placeholder.
- `292`: printed in 00-整體說明 (line 213: "完整測試套件共 292 項"), US-3 (line 385), US-4 (line 454), US-6 (line 281 is a code line number; the total itself is not printed in US-6). US-1 and US-2 do not print the total.
- `263`/`277`: the remaining hits are code line numbers inside listings. 00 has none in prose. US-1 line 571 (`263 // An ended shift…`) and line 603 (`277 h('div', …`); US-5 lines 411 and 409-411 (`263 def _lift_suspension`); US-6 lines 223, 251, 358 (`263 rows = []`, `277 "volunteer_id"`, `277 return 200…`). The totals 263 and 277 are not printed anywhere.
- U+FFFD: 0 in all PDFs.

**pdf_check.py** (read-only): 0 orphan-intro, 0 orphan-heading, 0 code-head-bottom, 0 heading-bottom in all seven PDFs (19, 12, 12, 11, 13, 14, 10 pages).

**§5.1 counts**: the rendered table (`00-整體說明-p05.png`) shows 26 (seed), 15 (rules), 50 (signups), 11 (rebalance), 24 (reports), 25 (importer), 34 (app), 39 (http_e2e). These match `facts.json` `tests_by_module`.

**§5.3 row (paper-import-reorder)**: checked against the spec files.
- `review.md` Cycle 1 FAIL (W1, W2), Cycle 2 FAIL (W2 still open), Cycle 3 FAIL (W3 and a wrong figure, 217 instead of 213 lines), Cycle 4 user-authorized FAIL. The row matches all four.
- `decisions.md` "Review W3 withdrawn" now says the `+1` line is a blank line; 730 lines at 19320a5, 731 now. The row's "該句之後已更正" is supported.
- `decisions.md` "Review gate closed by user decision (option A)": `review.md` is not edited and its last verdict line stays FAIL (review.md lines 328-330). The row's sentence matches.
- `issues/2026-12-08-demoted-list-dropped-paper-rows/` exists; the `W1 … 已解決` status is the issue status, checked against its summary.

**Other §5.3 rows**: not re-checked this cycle (Cycle 1 checked every verdict and cycle number, and no file in those rows changed).

**Tooling checks**:
- `guard_path` (build_pdfs.py) still rejects backslash, drive colon, `..`, NUL, protected segments (`var`, `.tmp-verify`, `.git`, `node_modules`, `__pycache__`), out-of-root resolve (symlink or junction via `resolve()`), suffixes outside the allow-list and files over 300 KB. `source_symbols.py` has no path code; its inputs come from `symbol_lines`, which calls `source_text`, which calls `guard_path`.
- `facts_guard.count_repository_tests`: compares per-module counts keyed by `"tests.<module>"`, the same key format as `tests_by_module`. Discovery failures become `RuntimeError` and are reported as findings. Stale-total, per-module, failing-status and missing-file cases are each tested (tests/test_facts_guard.py).
- `run_capture.main`: failing suite deletes `facts.json` and exits 1; a discovery/run count mismatch exits 1 without writing; facts are written only after both pass (RunCaptureFactsTests, 3 tests).
- Import graph: `facts_guard`, `layout`, `source_symbols`, `pdf_check` import the standard library only. `build_pdfs` imports the three modules above. `run_capture` imports `facts_guard` and `vsched.server`. Nothing imports `build_pdfs` or `run_capture` back: no cycle.
- `pdf_check.py`: `subprocess.run` with a list (no shell), output to `tempfile.TemporaryDirectory`, reads `acceptance/*.pdf`, writes nothing into the repository.
- `audit.mjs` `runAudit`: self-contained (no outer references), as its comment requires.
- `audit_selftest.mjs`: fixtures and outputs go to `mkdtempSync(os.tmpdir())`; the folder is removed in `finally`. Not in the unit suite, so not run here.
- `print.mjs`: `chromium.launch({ headless: true })`, no channel; reads its output directories from arguments.
- `http(s)://` in `tools/acceptance/`: only `audit.mjs` (comment and the external-url check string) and `run_capture.py` lines 104-105 (`127.0.0.1` loopback).

**Preview slices read** (6): `00-整體說明-p05.png` (§5.1 table), `00-整體說明-p06.png` (overview traceability table), `US-1-班表與報名-p01.png` (US-1 AC table), `US-1-班表與報名-p04.png` (calendar figure, §3.2 table), `US-2-取消與候補-p01.png` (US-2 AC table), `US-2-取消與候補-p04.png` (cancel-order table, the promotion-result figure with the 已遞補 caption and the 名單 figure). The schema table page and the US-1 first code page were not among the six slices I opened. Layout results are in the Suggestion above; no page break or overflow problem was seen in the six slices.

**Product diff**: `git diff --stat -- vsched static app.py tests/ui_smoke` is empty (working tree equals HEAD). Task 1.3 (`static/app.js` buildHours, `tests/ui_smoke/run.mjs`) is in committed history; I did not check which commit holds it.

## Not completed (evidence gaps, not passes)
- Moved parser byte-for-byte: not compared. No pre-move copy of the function exists in a commit I could diff against. `python_symbol_range` and `js_symbol_range` are exercised by tests/test_acceptance_builder.py lines 155-205, and those tests pass.
- Schema table page and US-1 first code page: not among the six slices opened.
- The preview slices are cuts of one continuous screenshot, not PDF pages. Mapping them to the PDF pages named in the task was not possible, so the layout statements apply to the slices.
- Not run, as instructed: builder, print, capture, node, browser.

## Tests
- [x] Suite: 292 OK in two foreground runs.
- [x] Printed total 292 in 00, US-3, US-4, US-6 (text layers).
- [x] Per-module counts in §5.1 match `facts.json` (rendered values checked).
- [ ] Module list in §5.1 complete: FAILED (Warning above).
- [x] No `http(s)://`, `TODO`, `FIXME` in the seven text layers.
- [x] Page breaks: `pdf_check.py`, 0 orphans in all seven PDFs.
- [x] Path guard intact (code review and the named tests).
- [x] `facts_guard` and `run_capture` failure paths behave as written; escape hatch is not limited (Warning above).
- [ ] Moved parser identical to the pre-move code: not verified.
- [x] `tools/acceptance/` has no external URL except loopback strings and audit checks.

## Dependencies & Skills
- [x] No new product dependency (Python standard library in the new modules; Playwright pinned in `.tmp-verify/package.json` as in Cycle 1).
- [x] `git diff --stat -- vsched static app.py tests/ui_smoke` empty.

### Verdict: FAIL
Reason: The §5.1 module table omits `tests/test_facts_guard.py` and `ColumnLayoutTests` (a factual omission in the printed overview), and the `--allow-stale-facts` flag can write documents from stale facts. Fix both, rebuild and reprint 00-整體說明 (and the other documents if the guard changes), then re-check the counts and the text layers.

## Cycle 3 — 2026-12-08
Reviewing: Cycle 2 Warnings (§5.1 module table; `--allow-stale-facts` bypass), the regenerated `facts.json` and rebuilt documents (US-1 PDF excluded as instructed), product diff scope. Last allowed cycle.

### Critical
None.

### Warning
None. Both Cycle 2 Warnings are resolved (see Verified).

### Suggestion
- [acceptance/content/us-6.html, §5 test evidence paragraph (line 74)] US-6 prints no suite total. The text layer has no prose `296` or `292`; the hits are code line numbers (lines 281, 289, 358 of the US-6 text). The brief expects 296 in US-6, but neither spec.md nor tasks.md requires a total in every document. US-3 (line 385) and US-4 (line 454) print one. Add a sentence in US-6 only if the total is wanted.
- [acceptance/facts.json:2; 00-整體說明 cover, text line 5 and line 212] The brief says facts were regenerated at commit c031013. The file and the cover record `commit` 09e31d7, which is `git rev-parse --short HEAD`. The cover is accurate for HEAD. The working tree still holds uncommitted changes, so the cover does not show which code the figures came from. Consider recording a dirty-tree flag in facts.json.
- [acceptance/content/00-整體說明 §3.2 schema table and §4 traceability table; shown in 00-整體說明-p06.png] Identifiers break mid-word in narrow columns: `attendance_unknown` splits into `attendance_unkno` / `wn` (text layer, schema page 6); `ensure_unknown_attendance` and `/api/captain/suspensions/{vid}/lift` wrap inside a token (visible in the traceability table of the slice). Readability only. Allow breaks at `_`, `/` and `.`, or widen the column. Carries the Cycle 2 Suggestion.

## Verified (evidence)

**Suite**: two foreground runs, logs in `%TEMP%\revA-c3-run1.log` and `run2.log`: `Ran 296 tests in 27.375s` / `OK` and `Ran 296 tests in 27.226s` / `OK`.

**Live count vs facts**: `facts_guard.count_repository_tests` (discovery only, no test bodies run): total 296; per-module dict equal to `facts.json` `tests_by_module` (`True`). Per module: acceptance_builder 55, app 34, facts_guard 17, http_e2e 39, importer 25, rebalance 11, reports 24, rules 15, seed 26, signups 50. Sum 296. `facts.json` LastWriteTime 03:19:32; the newest file in `tests/`, `vsched/`, `tools/acceptance/` is 03:17:44 (`tests/test_facts_guard.py`). Facts are newer than all sources.

**Cycle 2 Warning 1 (§5.1 table)**: `acceptance/content/00-overview.html` lines 123-150 list ten rows, one per `tests/test_*.py` file (seed, rules, signups, rebalance, reports, importer, app, http_e2e, acceptance_builder, facts_guard). Every class name in each row exists as a top-level `^class` in its file. The `test_acceptance_builder` row names `ColumnLayoutTests`; the `test_facts_guard` row names `FactsGuardTests` and `RunCaptureFactsTests`. Base helper classes (`_ReportTestCase`, `Shop`, etc.) are correctly left out. Counts are `data-fact`s; the sentence "上表各模組的測試數加總，即為上方所列的完整測試套件總數" is present and the rows sum to 296. Rendered 00-p06 slice shows counts 26, 15, 50, 11, 24, 25, 34, 39, matching facts.

**Cycle 2 Warning 2 (`--allow-stale-facts`)**:
- `tools/acceptance/build_pdfs.py:418` `main(argv=None, *, allow_stale_facts=False)`; the docstring says the flag is not a command-line option.
- Parser options (lines 423-426): `--check`, `--only`, `--root` only.
- Line 431 passes `allow_stale=allow_stale_facts` to `facts_guard.check`; the `__main__` entry (line 452) calls `main()` with no keyword, so the CLI always runs the guard with `allow_stale=False`.
- `tools/acceptance/facts_guard.py:65-71`: the bypass returns early only when `allow_stale` is True; a root without `tests/` returns an error (line 70-71), so the second bypass is closed.
- Tests: `tests/test_acceptance_builder.py:466` (`--help` exits 0), 471 (argparse rejects `--allow-stale-facts`), 480 (help text does not mention the bypass); `tests/test_facts_guard.py:93` (bypass covers every check, Python API only), 112 (tree without `tests/` is an error), 143 and 153 (CLI check and build with stale facts fail and write nothing), 164 (Python API still builds), 174 (CLI passes with fresh facts). Not run `--help` (builder not run).

**Rebuilt documents**: all seven HTML files have mtime 03:19:33 (after facts). US-1 HTML has no suite total and no `data-fact` (count 0), so it cannot show a stale figure. The US-1 PDF (03:09:13, cover `commit：c031013`, `15:08`) is the stale print the brief excludes; not raised as a finding.

**PDF text layers** (`pdftotext -layout -enc UTF-8`, `%TEMP%\revA-c3\*.txt`), all seven:
- Prose suite total 296: 00 (line 213, "完整測試套件共 296 項"), US-3 (line 385), US-4 (line 454). US-6 has none (Suggestion).
- Other 263 / 277 / 292 / 296 hits are code line numbers: US-1 lines 571, 603; US-5 lines 409, 411; US-6 lines 223, 251, 281, 289, 358. No prose 263, 277 or 292 in any PDF.
- `https?://`: 0 in all seven. `TODO`: 0. `FIXME`: 0. U+FFFD: 0.

**Product diff**: `git diff --stat -- vsched static app.py tests/ui_smoke` is empty (working tree equals HEAD for those paths). I did not check which commit holds task 1.3.

**Preview slices read this cycle**:
- `acceptance/preview/00-整體說明-p06.png`: §5 and the §5.1 table, not the schema table. The slice names do not map one-to-one to PDF pages, so the schema table page (text-layer page 6) has no slice I could verify.
- `acceptance/preview/US-1-班表與報名-p03.png`: calendar cards with captions and the 報名 / 已報名 / 取消 states. Layout clean in the visible area: no overflow, no clipped button.

## Not completed (evidence gaps, not passes)
- Schema table slice: not located visually (Suggestion above covers the wrapping seen in the text layer).
- US-1 first code page: not located visually; the first code block is not confirmed in a slice.
- Task 1.3 commit: not traced.
- Not run, as instructed: builder, print, capture, node, browser. `--help` not executed.
- `var/volunteer.db`: not touched. No state-changing git commands.

## Tests
- [x] Suite: 296 OK in two foreground runs.
- [x] Printed total 296 in 00, US-3, US-4. US-6 prints no total (not a stated requirement).
- [x] §5.1 module list complete and class names exact.
- [x] Live discovery counts equal facts.json.
- [x] Freshness: facts newer than all test and tool sources.
- [x] CLI bypass closed; tests cover CLI and API paths.
- [x] No `https?://`, `TODO`, `FIXME`, U+FFFD in the seven text layers.

## Dependencies & Skills
- [x] No new dependency in this cycle's changes (standard library in `facts_guard.py`).

### Verdict: PASS
Reason: No Critical or Warning findings. Both Cycle 2 Warnings are resolved, the suite and facts agree at 296, and the printed totals match. The US-6 total and commit label are Suggestions because no spec requirement covers them. Two preview pages could not be located and are listed as evidence gaps, not failures.
