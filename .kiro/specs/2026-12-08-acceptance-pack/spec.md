# 驗收資料包 (Acceptance pack)

Source of requirements: `產出驗收文件.txt` (user, 2026-12-08):

> 針對六個US產出說明文件，需要一個整體的說明，每個小題PDF文件需要包含截圖、說明與程式碼
> US-1｜班表與報名　US-2｜取消與候補　US-3｜隊長總覽與匯出　US-4｜紙本報名匯入　US-5｜出勤與停權　US-6｜服務時數報表

The six user stories are the six core functions of the PM spec (`需求文檔.txt`, "PM規格" items 1-6). The system is implemented, reviewed and committed (`c031013`). This spec only produces documentation; **no product code changes**.

## Deliverables (folder `acceptance/`)
| File | Content |
|---|---|
| `00-整體說明.pdf` | Overall description: purpose, how to start, architecture, data model, the six US at a glance with a traceability table (US → feature → screen → API → code → tests), test evidence, PM decisions and open items, known limitations, security notes, file list. |
| `US-1-班表與報名.pdf` | Screenshots + explanation + code for US-1. |
| `US-2-取消與候補.pdf` | same for US-2 |
| `US-3-隊長總覽與匯出.pdf` | same for US-3 |
| `US-4-紙本報名匯入.pdf` | same for US-4 (including the re-ranking rule of 2026-12-08) |
| `US-5-出勤與停權.pdf` | same for US-5 |
| `US-6-服務時數報表.pdf` | same for US-6 |

Every US PDF has the same sections: 1 使用者故事與驗收條件, 2 操作流程與截圖 (numbered figures with captions), 3 運作說明 (business rules, in plain Traditional Chinese), 4 程式碼 (the relevant functions, with file path and line numbers), 5 測試證據 (test class and test names, counts), 6 已知限制與待 PM 確認事項. Language: Traditional Chinese. Page: A4, readable code (monospace, line numbers), screenshots not split across pages.

## Decision: generation pipeline (no new product dependency)
- Everything lives under `tools/acceptance/` (generator) and `acceptance/` (content and output). The product (`vsched/`, `static/`, `app.py`) is untouched and still dependency-free.
- **Screenshots**: a Python launcher starts the real server in-process (`make_server("127.0.0.1", 0, temp_db, clock=...)` in a thread, same technique as `tests/ui_smoke/run_ui_smoke.py`) on a fresh seeded temp database and runs a Node + Playwright script (`tools/acceptance/capture.mjs`) as a foreground child. Playwright 1.64.1 (pinned, installed under git-ignored `.tmp-verify/`, bundled headless Chromium revision 1248, no installed Chrome/Edge). Output: PNGs in `acceptance/shots/` and `acceptance/shots/manifest.json` (name, caption, file, US).
- **Content**: hand-written HTML fragments `acceptance/content/00-overview.html`, `us-1.html` … `us-6.html` (body only). Fragments use placeholders that the builder resolves:
  - `<figure data-shot="us1-list"></figure>` → `<figure><img ...><figcaption>圖 N：caption from manifest</figcaption></figure>` with automatic figure numbering per document;
  - `<pre data-src="vsched/signups.py" data-symbol="sign_up"></pre>` → code block with a header `vsched/signups.py（第 a–b 行）` and line numbers; `data-symbol` resolves a function/class by `ast` for `.py` and by `function name(` / brace matching for `.js`; `data-lines="10-40"` is the fallback; source text is HTML-escaped; only files inside the project root and not under `var/`, `.tmp-verify/`, `.git/` may be included (path traversal guard);
  - `<pre data-text="shots/us3-signups.csv.txt"></pre>` → verbatim text file (for CSV exports captured by the script);
  - `<span data-fact="test-count"></span>` → facts computed by the builder from the repository (total test count from `def test_` counting is NOT used; the builder runs nothing: facts come from `acceptance/facts.json` written by the capture/launcher run, which executes `python -X utf8 -m unittest discover -s tests -t .` once and records the total, the per-module counts and the git commit hash).
- **Build**: `tools/acceptance/build_pdfs.py` (stdlib) assembles one self-contained HTML per document (CSS inlined, images referenced by relative path) into `acceptance/html/`, then `tools/acceptance/print.mjs` (Node + Playwright, bundled Chromium, `page.pdf({format: "A4", printBackground: true, margin...})`) prints PDFs into `acceptance/`. The builder also writes full-page preview PNGs to `acceptance/preview/` (git-ignored) so the result can be checked visually.
- **Facts come from the repository**: code listings are extracted at build time from the real files (so they cannot drift from the code); screenshots come from the real UI on the real server; the test evidence is produced by one real test run. Hand-written text must be checked against the code by the reviewer.

## Scenario for screenshots
Fresh seeded database; fixed server clock `2026-12-10 10:00:00` for most screens (all shifts open), and a second in-process server on the SAME database file with clock `2026-12-14 09:00:00` for the 已結束 screenshot (S001, 2026-12-14 上午, has started). Identity changes through the real dropdown. Data setup (filling a shift, a waitlister) may use direct API calls from the script with the proper `X-Role`/`X-Volunteer-Id` headers, but each screenshot must show a real UI state. Screenshots at 1024 px wide (desktop); the overview document also has one 375 px mobile screenshot. Shots needed (name: content), minimum:
- US-1: `us1-list` (volunteer V001 shift list, 已報 x/容量), `us1-signup` (after sign-up: 已報名), `us1-full` (a full shift: 額滿 and 排候補), `us1-ended` (S001 已結束 under the second server, no buttons).
- US-2: `us2-waitlist` (候補第N位 chip), `us2-cancel` (cancel confirmation state / chip removed), `us2-promote-notice` (captain proxy cancel with the 已遞補 notice), `us2-roster-after` (captain roster after promotion).
- US-3: `us3-overview` (總覽 with 缺 N 人 highlights and summary chips), `us3-only-short` (only short shifts), `us3-roster` (shift roster), `us3-export` (匯出 tab), text captures `us3-overview.csv.txt`, `us3-signups.csv.txt` (first lines of the real export responses, after the BOM, as text).
- US-4: `us4-import-form` (匯入 tab before), `us4-import-result` (sample import result: 28/24/4 + rejected table), `us4-demoted` (result with the 被擠到候補的志工 table after an online volunteer signed up before the import), `us4-history`.
- US-5: `us5-volunteers` (志工與停權 tab: V011 suspended with dates, V010 not suspended), `us5-suspended-msg` (V011 tries to sign up: message with both dates), `us5-lift-empty` (lift without reason: validation message), `us5-lift-done` (after lift with reason, record shown), `us5-data-issues` (data issues list: duplicates and unknown V031).
- US-6: `us6-hours` (時數報表 with totals and 未知志工 rows), `us6-month` (month filter if the UI has one; otherwise skip and document), text capture `us6-hours.csv.txt`.
- Overview: `ov-home-volunteer` (1024 px), `ov-home-captain` (1024 px), `ov-mobile` (375 px volunteer view).
If the UI lacks a control that a shot assumes, the capture script reports it and the content says what the UI offers instead; never fake a screenshot.

## Constraints
- Cortex XDR rules (alert on 2026-12-07): foreground commands only; no hidden/background/detached processes; no `Start-Process`, `cmd /c`; servers only in-process inside the Python launcher (the Node script is a foreground child with list args); Playwright's bundled headless Chromium only (no `channel`, no `executablePath`, no installed Chrome/Edge, never `npx playwright install`); one browser session per run; never kill processes by name. The user approved Playwright for this project (smoke test) and for this pack (answer to the escalation of 2026-12-08).
- Never open, modify or delete `var/volunteer.db`; the build uses temp databases and the data files in `data/` read-only. Screenshots show fictional data only (the sample volunteers are labelled 虛構).
- Dependencies: none added to the product; Playwright 1.64.1 stays pinned in `.tmp-verify/package.json` (verification tooling, git-ignored); no root `package.json`.
- Generated HTML must not load external resources (no CDN, no web fonts, no http(s) URLs); fonts are system CJK fonts (e.g. Microsoft JhengHei, Noto Sans CJK) with generic fallbacks.
- Max 3 review cycles per group.

## Risks
- CJK fonts in headless Chromium PDF: verify visually through preview PNGs and by checking that the PDF text layer contains Chinese (the PDF is searchable).
- UI state timing in the capture script: use Playwright auto-waiting and explicit `expect`-like waits on visible text; no fixed sleeps longer than 0.2 s.
- Text claims drifting from code: the content must name the real function names and numbers; the reviewer checks them.
- File size: the PNGs and PDFs may reach a few MB; PDFs are printed from PNG screenshots at 1x scale (use `deviceScaleFactor` 1.5 at most).
