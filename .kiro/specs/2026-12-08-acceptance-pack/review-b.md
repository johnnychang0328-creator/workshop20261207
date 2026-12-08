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

## Cycle 2 — 2026-12-08
Reviewing: Part B (US-3 to US-6) after the Cycle 1 fixes. Part A is not covered here.

### Critical
None. The two Cycle 1 Critical items are resolved (see the record below).

### Warning
None. The two Cycle 1 Warning items are resolved (see the record below).

### Suggestion
- [acceptance/content/us-4.html:28] 「匯入前，頁面只有檔案欄與兩個按鈕」 conflicts with the same paragraph, which reports 4 資料異常紀錄 on that page, and with `us4-import-form` (caption 圖 1). Write 「匯入區塊只有檔案欄與兩個按鈕」.
- [acceptance/content/us-4.html:41] 「因為傳入 enforce_start=False」: `vsched/importer.py:96-103` does not pass this argument. The default of `signups.sign_up` is False, so the behaviour is right but the stated cause is not. Write 「沿用 sign_up 的預設值 enforce_start=False」. Cycle 1 Suggestion still open.
- [acceptance/content/us-4.html:18, AC-13] 「截圖 us4-demoted」 uses the file name instead of the figure number (圖 3). The same pattern is in us-3.html:11 (AC-6, 「圖 us3-roster」). Cycle 1 Suggestions still open.
- [acceptance/content/us-5.html:15, AC-5-8] The evidence cell still lists `PaperAfterLiftTests.test_lifted_v011_is_accepted_into_s003` next to the fill test. The first test shows paper-import acceptance after a lift, not the waitlist fill. Label it as an extra or remove it. Cycle 1 Suggestion still open.
- Layout (pdftotext, Part B PDFs): the US-3 CSV `<pre>` excerpt runs from page 5 to page 6 (`US-3-隊長總覽與匯出.pdf`). In the slices, the US-3 code listing of `static/app.js` 315–362 wraps the line `'row-short' : null },` onto a second line, and the US-4 importer listing wraps the message string of `vsched/importer.py` 234–235 across two lines. In the US-5 slice, the 「資料異常紀錄」 label sits at the bottom of a page while its table starts on the next page. All are cosmetic.
- Preview coverage: `acceptance/preview/` has only US-3 p01–p08 (of 11 pages), US-4 p01–p08 (of 13), US-5 p01–p10 (of 14), and US-6 p01–p07 (of 10). Pages beyond those have no preview PNG. The text layer for those pages was checked with `pdftotext` only.

### Verification record (Part B, Cycle 2)

**Suite:** `python -m unittest discover -s tests -t .` gave `Ran 292 tests … OK`, run twice in the foreground. `acceptance/facts.json` `tests_by_module` sums to 292 (53 + 34 + 15 + 39 + 25 + 11 + 24 + 15 + 26 + 50).

**Critical 1 (18/5/3 cause), resolved.** `us-3.html:70` says the screenshot flow first fills S007 with V002–V005 (US-1 demo), so S007 is 額滿 (4/4). The cancel and promotion keep it at 4 confirmed. The fresh import test has no S007 sign-ups, which gives 19/5/2. Evidence:
- `tools/acceptance/capture.mjs:61-62` defines `FULL_SHIFT = 'S007'` and `FULL_HELPERS = ['V002'…'V005']`, and line 302 posts those sign-ups.
- `acceptance/shots/us3-overview.csv.txt`: S007 row `…,4,2,4,0,0,0,額滿`. The S001 and S003 rows are also 額滿, and 18 rows are 人手不足.
- `data/paper_signups.csv` has no S007 row (`Select-String S007` is empty).
- The overview PNG shows 人手不足 18, 正常 5, 額滿 3, and 10 rows, which matches the caption.
- `capture.mjs:352-355` still has the online V003 sign-up for S003 before the import. The paragraph does not cite it as a cause, so the claim is correct.

**Critical 2 (stale 263), resolved.** `facts.json`: `tests_total` 292, `tests_ok` 292, `commit` c031013, `generated_at` 2026-12-08 15:08. `tools/acceptance/facts_guard.py` exists and `tests/test_facts_guard.py` (15 tests) runs in the suite. The `pdftotext -layout -enc UTF-8` output of all seven PDFs (checked in `%TEMP%`) contains no stale total:
- 292 as suite total: US-3 (1), US-4 (1). The US-6 hit is code line 292 (`reports.py` `return {`).
- 263 and 277 in PDF text: US-1 (263 and 277), US-5 (263 ×2), US-6 (263, 277 ×3). Each is a code line number inside a listing (`reports.py`, `server.py` 263, 276–277, `app.js`, and US-1 `static/app.js`).
- No `https?://`, `TODO`, `FIXME` or U+FFFD in any PDF text.
- `us-5.html:107` and `us-6.html:74` use `data-fact` spans for module counts. The rendered values are test_rules 15, test_seed 26, test_http_e2e 39 (US-5), and test_reports 24, test_http_e2e 39 (US-6). These match `facts.json`.

**Warning 3 (「3 項」), resolved.** `us-3.html:65` now reads 「4 項，含公式注入與標題列」. Source: `ToCsvTests` has 3 methods (`test_reports.py:268, 277, 284`) and `HoursCsvRowsTests` has 1 (`test_reports.py:252`). The US-3 PDF §5 table prints 4 項 on the `ToCsvTests`、`HoursCsvRowsTests` row.

**Warning 4 (us6-month figure), resolved.** Read `acceptance/shots/us6-month.png` (974×442). It shows the label 「月份（留空為全部）」, the month field set to 2026年11月 (the browser's display of `2026-11`), and the 查詢 button above the table. The table shows the header, V001–V003, 合計 97 / 7 / 339.5, the 「以下志工編號不在名冊中，請確認」 row, and V031 (0 / 1 / 0). The file hash differs from `us6-hours.png` (SHA256 B54651… vs 167765…). `manifest.json` caption for `us6-month` matches the picture. `us-6.html` §2 says 「在月份欄位選擇 2026-11 後查詢，結果與留空時相同」, which matches the figures and `HoursReportTests.test_month_2026_11_matches_unfiltered_report`.

**US-6 screenshots and text (re-verified after the table order change).** `us6-hours.png` shows roster rows V001–V003, then 合計, then the note row, then V031, in that order. This matches `us-6.html` §2 and the caption in the manifest. The totals in the text (97, 7, 339.5) match the image and `data/attendance_nov.json` (recomputed in Cycle 1).

**US-5 captions against screenshots.** The `us5-volunteers` figure shows V010 缺席 1 with 正常 and V011 停權中 with two absence dates and 解除停權. The `us5-lift-empty` and `us5-lift-done` figures show the 解除原因 error and the 已解除停權 result. The `us5-data-issues` caption (4 items: unknown V031 and duplicates A105–A107) matches the PDF slice.

**Preview slices read (12):** US-3 p02, p06, p07, p08; US-4 p05, p06, p08; US-5 p04, p09, p10; US-6 p01, p04, p05. They cover the overview chip figure and table (10 rows, matching the caption), the `app.js` and `server.py` listings, the US-3 §5 test table, the US-4 §6 limitations table and the importer and signups listings, the US-5 lift figures, the lift form listing, the data-issues heading, the US-5 test table, the US-6 title and AC table, and the `reports.py` listing with the hours-report code. No tofu, no cropped figure, and no overflowing code block were seen in these slices. The only layout points are the Suggestions above.

**Figures, code blocks, tables per PDF (HTML counts; each PDF has a 運作說明 or explanation section):**

| Doc | Figures | Code blocks (`pre data-src`) | Tables | Text-capture `pre` |
|---|---|---|---|---|
| US-3 | 4 | 6 | 3 | 2 |
| US-4 | 4 | 6 | 3 | 0 |
| US-5 | 5 | 6 | 4 | 0 |
| US-6 | 2 | 6 | 2 | 1 |

**Not checked this cycle:** the Cycle 1 Part A items (not in scope), and the exact wording of the US-4 「本次匯入的列」 Suggestion (the text was not re-read).

### Tests
- [x] All tests passing (292 OK, twice)
- [x] Test counts in US-3 to US-6 match `facts.json` (292 total; module counts 15, 26, 39, 24)
- [x] No `https?://`, `TODO` or `FIXME` in the four HTML fragments or the PDF text
- [x] Cited figures and captions match the screenshots re-read this cycle

### Dependencies & Skills
- [x] No dependency change in Part B
- [x] No external resources in the content fragments

### Verdict: PASS
