# Review: 驗收資料包 Part B（US-3 至 US-6）

## Cycle 1 — 2026-12-08
Reviewing: Group 3 review of `acceptance/content/us-3.html` … `us-6.html`, the four PDFs, the screenshots `us3-*` … `us6-*`, and the text captures. Part A (tooling, overview, US-1, US-2) is in `review-a.md` and is not covered here.

### Critical
- [acceptance/content/us-3.html, §5 closing paragraph (「截圖中的摘要數字（人手不足 18、正常 5、額滿 3）…該流程先讓 V003 線上報名 S003…」)] Wrong cause for the 18/5/3 counts. The V003 online sign-up does not change the counts: S003 is full with or without it (4 paper confirmed, V003 waitlisted). The screenshot flow differs from the import-only test (19/5/2) because the US-1 step fills S007 with helpers V002–V005 before the overview shots (`tools/acceptance/capture.mjs:61-62, 300-302`). `acceptance/shots/us3-overview.csv.txt` and the screenshot both show S007 at 4/4 額滿. The 19/5/2 explanation is correct (`tests/test_http_e2e.py` `PaperImportAndOverviewTests.test_overview_after_import_marks_full_and_short_shifts`, lines 245–271). Fix: state that the screenshot flow also fills S007 (full), giving 18/5/3, and remove the V003 causal claim.
- [acceptance/facts.json `tests_total` = 263; `tests_by_module` `tests.test_acceptance_builder` = 39; rendered in US-3 §5 and US-4 §5 as 「完整測試套件共 263 項」] Stale. The suite now runs 277 tests (`python -X utf8 -m unittest discover -s tests -t .` gave `Ran 277 tests … OK` on both foreground runs). `tests/test_acceptance_builder.py` now has 53 test methods, not 39. The PDF (`US-3-隊長總覽與匯出.pdf`, `US-4-紙本報名匯入.pdf`) states a number the code does not match. Fix: regenerate `acceptance/facts.json` from a fresh run, then rebuild and reprint US-3 and US-4 (the builder and printer are the owners of this step, not this review).

### Warning
- [acceptance/content/us-3.html, §5 table, row 「tests/test_reports.py ToCsvTests、HoursCsvRowsTests」] Says 「3 項」. `ToCsvTests` has 3 test methods and `HoursCsvRowsTests` has 1, so the row covers 4 tests. Verified with an AST count of `tests/test_reports.py`. The rendered PDF text places 「3 項，含公式注入與標題列」 beside `ExportTests`, which does not match the source fragment either. Check the row after the fix; it is a number that does not match the code.
- [acceptance/shots/us6-month.png, figure 2 of US-6 (caption: 「時數報表月份篩選設為 2026-11 的節錄」)] The image does not show the month field, so it cannot show the filter setting. The file is not identical to `us6-hours.png` (SHA256 differs, both 36,523 bytes), and the two crops look the same. The caption's claim about the filter cannot be confirmed from the picture. Fix: recapture with the 月份 input in view (`tools/acceptance/capture.mjs:512, 525`), or change the caption to say only that the result equals the unfiltered total.

### Suggestion
- [acceptance/content/us-4.html §2, first paragraph] 「匯入前，頁面只有檔案欄與兩個按鈕」. The screenshot `us4-import-form.png` also shows 資料異常紀錄 and 匯入歷史. Say 「匯入區塊只有…」.
- [acceptance/content/us-4.html §3 「逐列套用」] 「因為傳入 enforce_start=False」. `importer.import_paper` does not pass this argument (`vsched/importer.py:96-103`). The default in `signups.sign_up` (`vsched/signups.py`, signature) is False, so the behaviour is correct. Write 「沿用 sign_up 的預設值 enforce_start=False」.
- [acceptance/content/us-4.html §3 「報告」] 「confirmed 與 waitlist 是重新排序後的最終狀態」. The two counts are for this import's accepted rows only (`importer.py:133-141`), not for the whole shift. Add 「本次匯入的列」.
- [acceptance/content/us-5.html §1 AC-5-8] Evidence 「PaperAfterLiftTests.test_lifted_v011_is_accepted_into_s003」 tests paper-import acceptance after a lift, not the waitlist fill after a lift. The fill-after-lift evidence is `FillOpenSeatsTests.test_lifted_suspended_waitlister_is_promoted_by_fill_after_lift`, which is already in the same row. Keep only the fill test or label the second one as an extra.
- [acceptance/content/us-3.html §1 AC-6] 「圖 <code>us3-roster</code>」 uses the file name where the figure number belongs. Use 「圖 2」 (figure order in the document). The same pattern appears in US-4 AC-13 (「截圖 us4-demoted」).
- Layout (PDF text layer): the US-3 CSV `<pre>` excerpt breaks across pages 5 and 6 (`US-3-隊長總覽與匯出.pdf`). The US-6 CSV excerpt also splits mid-line on page 4. Long test names break mid-word in tables (US-4 page 2: `test_reimport_rejects_ev|erything`; page 2/3: `test_volunteer_cannot_tri|gger_an_import`). Section 5 heading and intro sit at the bottom of US-4 page 11 with the table on page 12. All are cosmetic.
- [acceptance/content/us-6.html §2] The month-filter paragraph says the result equals the unfiltered report; the test `HoursReportTests.test_month_2026_11_matches_unfiltered_report` (`tests/test_reports.py:121`) supports this. Keep, once the figure is fixed.

### Verification record (Part B)

**Data-derived numbers (recomputed read-only from `data/*.json`, no database touched)**
- Attendance: 108 rows, 99 出席, 9 缺席. Matches US-5 AC-5-1.
- Duplicates: A105 (V010, = A005), A106 (V023, = A041), A107 (V001, = A078). Unknown: A108 (V031, 缺席). Matches US-5 §3 table.
- After de-duplication: 104 roster rows, 97 出席, 7 缺席, 97 × 3.5 = 339.5 h. Matches US-6 totals. Without de-duplication: 99 出席, 346.5 h. Matches US-6 §3.
- V006: 7 出席, 0 缺席, 24.5 h. The seven record IDs and dates in US-6 §3 match `data/attendance_nov.json`.
- V010: 1 缺席 after dedup. V011: 2 缺席 (A012 2026-11-04 下午, A020 2026-11-06 下午), so V011 is the only suspended volunteer. Matches US-5.
- Paper import: 32 rows. Rejected rows 11 (SUSPENDED), 18 (DUPLICATE_SIGNUP), 19 (UNKNOWN_VOLUNTEER), 20 (UNKNOWN_SHIFT). Matches US-4 and `acceptance/facts.json` `sample_import`. Expected 28/24/4 confirmed by `test_sample_import_numbers` (`tests/test_http_e2e.py:237-243`).
- Fresh import overview: 19 short, 5 ok, 2 full (S001, S003), matches `test_overview_after_import_marks_full_and_short_shifts`.
- Per-volunteer hours CSV V001–V007 (`acceptance/shots/us6-hours.csv.txt`) recomputed: 4/0/14, 2/0/7, 3/0/10.5, 3/1/10.5, 4/0/14, 7/0/24.5, 4/1/14. All match.
- Demotion example: V003 on S003 position 1 in `import-response.json` (signup 8, confirmed → waitlist). The test `PaperReorderHttpTests.test_online_volunteer_is_demoted_by_sample_import_and_roster_shows_it` uses V001 (not V003); the screenshot uses V003. Both are described correctly in the document.

**Overview chip counts:** 19/5/2 (import only) and 18/5/3 (screenshot flow). Both numbers correct; the cause given for 18/5/3 is wrong (see Critical 1).

**CSV headers and order:** Overview `班別編號,日期,時段,崗位,名額,最低人數,已確認,候補,剩餘名額,缺額,狀態`. Signups `報名編號,班別編號,日期,時段,崗位,志工編號,姓名,隊別,狀態,候補順位,來源,報名時間`. Hours `編號,姓名,隊伍,出席次數,缺席次數,服務時數` (rows: roster, 合計, unknown). All match `vsched/reports.py` constants and the text captures.

**Error codes and HTTP statuses:** SUSPENDED 403, DUPLICATE_SIGNUP 409, SLOT_CONFLICT 409, NOT_SUSPENDED 409, BAD_REQUEST 400, BAD_CSV 400, FORBIDDEN 403, UNAUTHENTICATED 401, PAYLOAD_TOO_LARGE 413 all match the code and README.

**Test names:** All 79 cited test names exist (`def` lookup in `tests/`). All cited class names exist. Read 14 bodies (`tests/test_reports.py`, `tests/test_http_e2e.py`, `tests/test_importer.py`): the assertions match the rows they support.
- Not a claim-to-test gap: `tests/test_http_e2e.py` `ExportTests` includes `test_hours_json_lists_unknown_volunteer_separately`, so the JSON claim in US-6 §5 is supported.
- Honest gaps confirmed: no 5,000-row test (`grep 5000|5,000` in `tests/` is empty; US-4 AC-4 says so); no malformed-month test (US-6 AC-6-8 says so; the month calls in `tests/test_reports.py:121-248` use only valid months).

**Code listings:** 24 headers in the PDFs match the current source line ranges (for example `reports.py` 85–106, 135–197; `importer.py` 92–130, 177–191, 241–249; `signups.py` 99–104, 306–337; `rules.py` 13–43; `seed.py` 73–100; `server.py` 249–251, 169–188, 422–426; `app.js` 364–387, 560–577; `ui.js` 68–89). The US-6 `buildHours` listing already has the post-1.3 `summary-rows` tbody and no `tfoot`.

**Screenshots:** All 15 PNGs in scope were read (`us3-overview`, `us3-only-short`, `us3-roster`, `us3-export`, `us4-import-form`, `us4-import-result`, `us4-demoted`, `us4-history`, `us5-volunteers`, `us5-suspended-msg`, `us5-lift-empty`, `us5-lift-done`, `us5-data-issues`, `us6-hours`, `us6-month`). Each caption matches its picture, except the month-filter caption on `us6-month` (Warning) and the 18/5/3 cause (Critical). Captions also match the manifest counts (10 rows, 8 rows, 4 rows).

**Preview slices:** Four slices read (`US-3-…-p02`, `US-4-…-p03`, `US-5-…-p04`, `US-6-…-p01`), not eight. The other page checks used the `pdftotext -layout` output for all pages of the four PDFs.

**PDF requirements (pdftotext + `/Type /Page` count)**

| Doc | Pages | Figures | Captions `圖 N：` | CJK chars | Code blocks | Explanation |
|---|---|---|---|---|---|---|
| US-3 | 11 | 4 | 4 | 2206 | not counted | yes |
| US-4 | 13 | 4 | 4 | 2422 | not counted | yes |
| US-5 | 14 | 5 | 5 | 2588 | not counted | yes |
| US-6 | 10 | 2 | 2 | 1946 | not counted | yes |

Each PDF starts with `%PDF`, has a Chinese text layer, and the section headings 1–6 appear in the text. No orphan headings beyond the minor US-4 p.11 case. Not checked: U+FFFD replacement characters in the PDF text, and an external-URL grep on the HTML (both are open items for the reviewer of Part A, who has the same build).

**Suite:** `python -X utf8 -m unittest discover -s tests -t . 2>&1 | Select-Object -Last 4`: `Ran 277 tests … OK`, run twice in the foreground. The stale facts file (Critical 2) is the only inconsistency with this count.

**Not run:** builder, `print.mjs`, `run_capture.py`, node, browser. `var/volunteer.db` not touched. No git state changes. Only this file was written.

### Tests
- [x] All tests passing (277 OK, twice)
- [ ] Test count in documents matches the suite (263 stated, 277 actual): see Critical 2
- [x] Every cited test name exists
- [x] Edge cases and negative cases for the claims checked (no 5,000-row test and no malformed-month test, both disclosed by the document)

### Dependencies & Skills
- [x] No dependency change in Part B
- [x] No external resources in the content fragments

### Verdict: FAIL

Two Critical factual errors (the 18/5/3 cause in US-3 §5, and the stale 263 test count in US-3 and US-4) and two Warnings (the 「3 項」 count in the US-3 table, and the month-filter figure in US-6). Fix these, regenerate `acceptance/facts.json`, rebuild and reprint US-3 and US-4 and US-6, then re-review.
