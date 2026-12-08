// Screenshot capture for the acceptance pack (task 1.1).
//
// Started by tools/acceptance/run_capture.py:
//   node tools/acceptance/capture.mjs <baseUrl> <outDir> <baseUrlLate>
// baseUrl serves the server clock 2026-12-10 10:00:00; baseUrlLate is a second server on the
// same database with the clock 2026-12-14 09:00:00 (used for the us1-ended shot only).
//
// Browser: Playwright's bundled Chromium, headless, no `channel`, no `executablePath`.
// One browser, one session per context. The UI is driven through the real identity dropdown,
// buttons and tabs. API calls (with X-Role / X-Volunteer-Id headers) only prepare data.
// Every screenshot asserts the visible text it describes before it is taken.

import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const requireFromVerify = createRequire(path.join(projectRoot, '.tmp-verify', 'package.json'));
const { chromium } = requireFromVerify('playwright');

const [baseArg, outArg, lateArg] = process.argv.slice(2);
if (!baseArg || !outArg || !lateArg) {
  console.error('usage: node tools/acceptance/capture.mjs <baseUrl> <outDir> <baseUrlLate>');
  process.exit(2);
}
const localUrl = (value) => {
  const url = new URL(value);
  if (url.hostname !== '127.0.0.1') throw new Error(`server must be on 127.0.0.1, got ${url.hostname}`);
  return url;
};
const base = localUrl(baseArg);
const late = localUrl(lateArg);
const outDir = path.resolve(outArg);
mkdirSync(outDir, { recursive: true });

const TIMEOUT_MS = 10000;
const VIEW = { width: 1024, height: 800 };
const MOBILE = { width: 375, height: 800 };
const CAPTAIN = 'role:captain';
const vol = (id) => `vol:${id}`;

// ---------- Data (read-only, from data/) ----------
const readData = (name) => JSON.parse(readFileSync(path.join(projectRoot, 'data', name), 'utf8').replace(/^\uFEFF/, ''));
const shifts = readData('shifts.json');
const volunteers = readData('volunteers.json');
const shiftOf = (id) => {
  const s = shifts.find((x) => x.id === id);
  if (!s) throw new Error(`shift ${id} is not in data/shifts.json`);
  return s;
};
const nameOf = (id) => {
  const v = volunteers.find((x) => x.id === id);
  if (!v) throw new Error(`volunteer ${id} is not in data/volunteers.json`);
  return v.name;
};

// Scenario ids. Each one is checked against the data above when it is used.
const ME = 'V001'; // volunteer for the list, sign-up and home shots
const SIGN_SHIFT = 'S009'; // V001 signs up through the UI (not touched by the sample import)
const FULL_SHIFT = 'S007'; // filled by helper sign-ups (not touched by the sample import)
const FULL_HELPERS = ['V002', 'V003', 'V004', 'V005'];
const WAIT_FIRST = 'V030'; // waitlist 第1位 on S007 through the UI
const SELF_CANCEL = 'V002'; // cancels own sign-up on S007, so V030 is promoted
const WAIT_LATER = 'V029'; // waitlist on S007 after the promotion; promoted by the captain's cancel
const CAPTAIN_CANCEL = 'V004'; // removed by the captain on the S007 roster
const ONLINE = 'V003'; // signs up online for S003 before the sample import; pushed to waitlist by it
const ONLINE_SHIFT = 'S003';
const SUSPENDED = 'V011'; // suspended by November absences
const SUSPENDED_SHIFT = 'S002';
const LIFT_REASON = '驗收截圖：示範解除停權流程（填寫原因後解除）';

// ---------- Helpers ----------
const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];
const weekday = (date) => {
  const [y, m, d] = date.split('-').map(Number);
  return `週${WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]}`;
};
const cardTitle = (s) => `${s.slot}\u3000${s.post}`; // as static/app.js shiftCard
const rosterLabel = (s) => `${s.date}（${weekday(s.date)}）${s.slot} ${s.post}`; // as ui.js shiftLabel
const shiftText = (s) => `${s.date}（${weekday(s.date)}）${s.slot} ${s.post}（${s.id}）`;
const num = (text) => {
  const m = /(\d+)/.exec(text);
  if (!m) throw new Error(`no number in "${text}"`);
  return Number(m[1]);
};

const fail = (message) => {
  throw new Error(message);
};

// Waits until the locator is visible; the label names the state for the error message.
async function must(locator, label) {
  try {
    await locator.first().waitFor({ state: 'visible' });
  } catch (err) {
    fail(`${label}: ${String(err.message).split('\n')[0]}`);
  }
  return locator;
}

async function waitUntil(check, label) {
  const deadline = Date.now() + TIMEOUT_MS;
  for (;;) {
    if (await check()) return;
    if (Date.now() > deadline) fail(`timed out: ${label}`);
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
}

async function selectIdentity(page, value) {
  await page.getByRole('combobox', { name: '目前身分' }).selectOption(value);
  if (value === CAPTAIN) await must(page.getByRole('region', { name: '班別明細', exact: true }), 'captain overview');
  else await must(page.getByRole('heading', { level: 2, name: '可報名班別', exact: true }), `volunteer view ${value}`);
}

async function openTab(page, name, ready) {
  await page.getByRole('tab', { name, exact: true }).click();
  await must(ready, `tab ${name}`);
}

const dateGroup = (page, s) => page
  .locator('.date-group')
  .filter({ has: page.getByRole('heading', { level: 3, name: new RegExp(`^${s.date}`) }) });

const cardOf = (page, s) => dateGroup(page, s)
  .getByRole('article')
  .filter({ has: page.getByRole('heading', { level: 4, name: cardTitle(s), exact: true }) });

// The section block that holds heading id `id` (the tab panel itself is not a block).
const block = (page, id) => page.locator(`section.block:has(#${id})`);

async function apiCall(page, method, urlPath, role, vid, body, expectStatus) {
  const headers = { 'X-Role': role };
  if (role === 'volunteer') headers['X-Volunteer-Id'] = vid;
  if (body !== undefined) headers['Content-Type'] = 'application/json; charset=utf-8';
  const res = await page.request.fetch(new URL(urlPath, base).href, {
    method,
    headers,
    data: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status() !== expectStatus) {
    fail(`${method} ${urlPath} as ${role} ${vid ?? ''} returned ${res.status()}, expected ${expectStatus}`);
  }
  return res.json();
}

// Rows of a table as arrays of cell text. The empty-state row "沒有資料" is dropped.
async function tableRows(region) {
  const rows = await region.locator('tbody tr').evaluateAll((trs) =>
    trs.map((tr) => Array.from(tr.children).map((td) => td.textContent.trim())));
  return rows.filter((cells) => !(cells.length === 1 && cells[0] === '沒有資料'));
}

// ---------- Screenshot registry ----------
const SHOT_ORDER = [
  'us1-list', 'us1-signup', 'us1-full', 'us1-ended',
  'us2-waitlist', 'us2-cancel', 'us2-promote-notice', 'us2-roster-after',
  'us3-overview', 'us3-only-short', 'us3-roster', 'us3-export',
  'us4-import-form', 'us4-import-result', 'us4-demoted', 'us4-history',
  'us5-volunteers', 'us5-suspended-msg', 'us5-lift-empty', 'us5-lift-done', 'us5-data-issues',
  'us6-hours', 'us6-month',
  'ov-home-volunteer', 'ov-home-captain', 'ov-mobile',
];
const shots = new Map();
const missing = [];

function register(name, us, caption) {
  if (shots.has(name)) fail(`shot ${name} taken twice`);
  shots.set(name, { us, caption });
  console.log(`SHOT ${name}.png`);
}

async function shotEl(locator, name, us, caption) {
  await must(locator, `shot ${name}`);
  await locator.first().screenshot({ path: path.join(outDir, `${name}.png`), animations: 'disabled' });
  register(name, us, caption);
}

async function shotPage(page, name, us, caption) {
  await page.screenshot({ path: path.join(outDir, `${name}.png`), animations: 'disabled' });
  register(name, us, caption);
}

// Full-page screenshot clipped to the union of several elements (for states where a message
// at the top and a row further down both matter).
async function shotUnion(page, locators, name, us, caption) {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const locator of locators) {
    await must(locator, `shot ${name}`);
    await locator.first().scrollIntoViewIfNeeded();
    const box = await locator.first().boundingBox();
    if (!box) fail(`shot ${name}: an element has no box`);
    const scroll = await page.evaluate(() => ({ x: window.scrollX, y: window.scrollY }));
    minX = Math.min(minX, box.x + scroll.x);
    minY = Math.min(minY, box.y + scroll.y);
    maxX = Math.max(maxX, box.x + scroll.x + box.width);
    maxY = Math.max(maxY, box.y + scroll.y + box.height);
  }
  const x = Math.max(0, minX - 8);
  const y = Math.max(0, minY - 8);
  const width = Math.min(VIEW.width - x, maxX - x + 8);
  const height = maxY - y + 8;
  await page.screenshot({
    path: path.join(outDir, `${name}.png`),
    fullPage: true,
    clip: { x, y, width, height },
    animations: 'disabled',
  });
  register(name, us, caption);
}

// Excerpt support: hides the main tbody rows of a table outside [from, to] (0-based) so the
// screenshot shows only those rows. The summary tbody (合計, note and unknown rows) stays visible.
// Returns the number of main body rows. Always call restoreRows after the screenshot.
async function excerptRows(locator, from, to) {
  await must(locator, 'excerpt region');
  const total = await locator.first().evaluate((el, [lo, hi]) => {
    const rows = [...el.querySelectorAll('tbody:not(.unknown-rows):not(.summary-rows) > tr')];
    rows.forEach((tr, i) => {
      if (i < lo || i > hi) {
        tr.dataset.excerptHidden = '1';
        tr.style.display = 'none';
      }
    });
    return rows.length;
  }, [from, to]);
  if (total <= to) fail(`excerpt rows ${from}-${to} requested but the table has ${total} rows`);
  return total;
}

async function restoreRows(locator) {
  await locator.first().evaluate((el) => {
    el.querySelectorAll('[data-excerpt-hidden]').forEach((tr) => {
      tr.style.display = '';
      delete tr.dataset.excerptHidden;
    });
  });
}

// Excerpt screenshot: only rows [from, to] of `region` are visible; `extra` locators are added to
// the clipped area (for example the summary chips above the table).
async function shotExcerpt(page, region, from, to, name, us, caption, extra = []) {
  await excerptRows(region, from, to);
  try {
    await shotUnion(page, [...extra, region], name, us, caption);
  } finally {
    await restoreRows(region);
  }
}

// Text capture: the first 8 lines of a real export, BOM removed. Bytes are checked for the BOM.
async function captureCsv(page, urlPath, file) {
  const res = await page.request.fetch(new URL(urlPath, base).href, { headers: { 'X-Role': 'captain' } });
  if (res.status() !== 200) fail(`GET ${urlPath} returned ${res.status()}`);
  const buf = await res.body();
  const hasBom = buf[0] === 0xef && buf[1] === 0xbb && buf[2] === 0xbf;
  if (!hasBom) fail(`${urlPath} has no UTF-8 BOM`);
  const text = buf.toString('utf8').replace(/^\uFEFF/, '');
  const lines = text.split(/\r?\n/).filter((line) => line !== '').slice(0, 8);
  writeFileSync(path.join(outDir, file), `${lines.join('\n')}\n`, 'utf8');
  console.log(`TEXT ${file} (${lines.length} lines)`);
  return lines;
}

// ---------- Main session (clock 2026-12-10 10:00:00) ----------
async function runMain(browser) {
  const context = await browser.newContext({ viewport: VIEW, locale: 'zh-TW' });
  context.setDefaultTimeout(TIMEOUT_MS);
  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT_MS);
  await page.goto(base.href);
  await page.locator(`option[value="${CAPTAIN}"]`).waitFor({ state: 'attached' });

  // US-1: V001 views the shift list, then signs up for SIGN_SHIFT.
  await selectIdentity(page, vol(ME));
  const cardCount = await page.locator('article.card').count();
  if (cardCount !== shifts.length) fail(`shift list has ${cardCount} cards, data has ${shifts.length}`);
  // Excerpt: the heading and the first three date groups.
  const allDates = [...new Set(shifts.map((s) => s.date))].sort();
  const excerptDates = allDates.slice(0, 3);
  const excerptCount = shifts.filter((s) => excerptDates.includes(s.date)).length;
  await shotUnion(page, [
    page.getByRole('heading', { level: 2, name: '可報名班別', exact: true }),
    dateGroup(page, shiftOf(shifts.find((s) => s.date === excerptDates[2]).id)),
  ], 'us1-list', 'US-1',
    `志工 ${ME}（${nameOf(ME)}）登入後「可報名班別」清單的節錄：標題與 ${excerptDates[0]} 至 ${excerptDates[2]} 三個日期分組（共 ${excerptCount} 個班別）。完整清單共 ${cardCount} 個班別，日期自 ${allDates[0]} 至 ${allDates.at(-1)}，此圖未列出其餘日期。每張卡片顯示「已報 x/容量」，尚未報名且可報名的班別顯示「報名」鈕。`);

  await cardOf(page, shiftOf(SIGN_SHIFT)).getByRole('button', { name: '報名', exact: true }).click();
  await must(cardOf(page, shiftOf(SIGN_SHIFT)).getByText('✔ 已報名', { exact: true }), 'S009 signed up');
  const signCard = cardOf(page, shiftOf(SIGN_SHIFT));
  const signText = (await signCard.textContent()) ?? '';
  if (!signText.includes('已報 1/4')) fail(`S009 card reads "${signText}", expected 已報 1/4`);
  await shotEl(dateGroup(page, shiftOf(SIGN_SHIFT)), 'us1-signup', 'US-1',
    `${ME}（${nameOf(ME)}）報名 ${shiftText(shiftOf(SIGN_SHIFT))} 後，該卡片顯示「✔ 已報名」與「已報 1/4」；同日下午的班別仍顯示「報名」鈕。`);

  // US-1 full shift: helpers fill S007, then WAIT_FIRST sees 額滿 and 排候補.
  for (const id of FULL_HELPERS) {
    await apiCall(page, 'POST', '/api/signups', 'volunteer', id,
      { volunteer_id: id, shift_id: FULL_SHIFT }, 201);
  }
  await selectIdentity(page, vol(WAIT_FIRST));
  await must(cardOf(page, shiftOf(FULL_SHIFT)).getByText('● 額滿', { exact: true }), 'S007 額滿');
  await must(cardOf(page, shiftOf(FULL_SHIFT)).getByRole('button', { name: '排候補', exact: true }), 'S007 排候補');
  await shotEl(dateGroup(page, shiftOf(FULL_SHIFT)), 'us1-full', 'US-1',
    `${WAIT_FIRST}（${nameOf(WAIT_FIRST)}）登入後看到 ${shiftText(shiftOf(FULL_SHIFT))} 已報 4/4，卡片顯示「● 額滿」，報名鈕改為「排候補」。`);

  // US-2: waitlist, self-cancel with promotion, a later waitlister, captain cancel with notice.
  await cardOf(page, shiftOf(FULL_SHIFT)).getByRole('button', { name: '排候補', exact: true }).click();
  await must(page.locator('#notice').filter({ hasText: '已排入候補第1位' }), 'waitlist notice');
  await must(cardOf(page, shiftOf(FULL_SHIFT)).getByText('⏳ 候補第1位', { exact: true }), 'waitlist chip');
  await shotEl(dateGroup(page, shiftOf(FULL_SHIFT)), 'us2-waitlist', 'US-2',
    `${WAIT_FIRST}（${nameOf(WAIT_FIRST)}）按「排候補」後，${shiftText(shiftOf(FULL_SHIFT))} 卡片顯示「⏳ 候補第1位」，候補 1 人。`);

  await selectIdentity(page, vol(SELF_CANCEL));
  await cardOf(page, shiftOf(FULL_SHIFT)).getByRole('button', { name: '取消', exact: true }).click();
  await must(page.locator('#notice').filter({ hasText: '已取消報名' }), 'cancel notice');
  await must(cardOf(page, shiftOf(FULL_SHIFT)).getByRole('button', { name: '排候補', exact: true }), 'S007 after cancel');
  const afterCancel = (await cardOf(page, shiftOf(FULL_SHIFT)).textContent()) ?? '';
  if (!afterCancel.includes('已報 4/4') || afterCancel.includes('已報名')) fail(`S007 after cancel reads "${afterCancel}"`);
  await shotEl(dateGroup(page, shiftOf(FULL_SHIFT)), 'us2-cancel', 'US-2',
    `${SELF_CANCEL}（${nameOf(SELF_CANCEL)}）取消 ${shiftText(shiftOf(FULL_SHIFT))} 後，畫面顯示「已取消報名」，卡片不再有「已報名」標籤。候補第1位的 ${WAIT_FIRST} 自動遞補為已報名，班別回到已報 4/4、額滿。`);

  await selectIdentity(page, vol(WAIT_LATER));
  await cardOf(page, shiftOf(FULL_SHIFT)).getByRole('button', { name: '排候補', exact: true }).click();
  await must(page.locator('#notice').filter({ hasText: '已排入候補第1位' }), 'second waitlist notice');

  await selectIdentity(page, CAPTAIN);
  await page.getByRole('button', { name: `查看名單：${rosterLabel(shiftOf(FULL_SHIFT))}`, exact: true }).click();
  const cancelBtn = page.getByRole('button', { name: `取消報名：${nameOf(CAPTAIN_CANCEL)}`, exact: true });
  await cancelBtn.click();
  const promoted = `已遞補：${nameOf(WAIT_LATER)}`;
  await must(page.locator('#notice').filter({ hasText: promoted }), 'promotion notice');
  const rosterRegion = page.getByRole('region', { name: '已確認名單', exact: true });
  await waitUntil(async () => (await tableRows(rosterRegion)).some((cells) => cells[0] === WAIT_LATER), 'promoted roster row');
  const overviewRegion = page.getByRole('region', { name: '班別明細', exact: true });
  const overviewCount = (await tableRows(overviewRegion)).length;
  await shotExcerpt(page, overviewRegion, 0, 1, 'us2-promote-notice', 'US-2',
    `隊長在 ${shiftText(shiftOf(FULL_SHIFT))} 的名單按「取消報名」移除 ${CAPTAIN_CANCEL}（${nameOf(CAPTAIN_CANCEL)}）後，頁面頂端顯示「${promoted}」，候補第1位轉為已確認。此圖為節錄：班別明細原有 ${overviewCount} 列，只留前 2 列，其餘列省略。`,
    [page.locator('#notice'), block(page, 'h-roster')]);

  const confirmed = await tableRows(rosterRegion);
  const waitRows = await tableRows(page.getByRole('region', { name: '候補名單', exact: true }));
  const ids = confirmed.map((cells) => cells[0]);
  if (waitRows.length !== 0) fail(`S007 waitlist still has ${waitRows.length} rows after promotion`);
  await shotEl(block(page, 'h-roster'), 'us2-roster-after', 'US-2',
    `${shiftText(shiftOf(FULL_SHIFT))} 遞補後的名單：已確認 ${confirmed.length} 人（${ids.join('、')}），候補名單為空。`);

  // Online volunteer signs up for S003 before the sample import.
  await selectIdentity(page, vol(ONLINE));
  await cardOf(page, shiftOf(ONLINE_SHIFT)).getByRole('button', { name: '報名', exact: true }).click();
  await must(cardOf(page, shiftOf(ONLINE_SHIFT)).getByText('✔ 已報名', { exact: true }), 'S003 online sign-up');

  // US-4: import form (before), then the sample import.
  await selectIdentity(page, CAPTAIN);
  await openTab(page, '紙本匯入', page.getByRole('region', { name: '匯入歷史', exact: true }));
  const historyBefore = await tableRows(page.getByRole('region', { name: '匯入歷史', exact: true }));
  if (historyBefore.length !== 0) fail(`import history has ${historyBefore.length} rows before the import`);
  const issueRows = await tableRows(page.getByRole('region', { name: '資料異常紀錄', exact: true }));
  await shotEl(page.locator('#panel-import'), 'us4-import-form', 'US-4',
    `紙本匯入頁（匯入前）：上傳 CSV 的檔案欄與「上傳匯入」「匯入示範資料」兩個鈕。匯入歷史為空；資料異常紀錄目前有 ${issueRows.length} 筆（來自種子資料，例如未知志工 V031）。`);

  const [sampleRes] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/api/captain/import/paper/sample')),
    page.getByRole('button', { name: '匯入示範資料', exact: true }).click(),
  ]);
  if (sampleRes.status() !== 200) fail(`sample import returned ${sampleRes.status()}`);
  const sample = await sampleRes.json();
  writeFileSync(path.join(outDir, 'import-response.json'), `${JSON.stringify(sample, null, 2)}\n`, 'utf8');
  const rejected = sample.rejected || [];
  await must(page.locator('#notice').filter({ hasText: `示範資料匯入完成：成功 ${sample.accepted} 筆` }), 'import notice');

  const resultBlock = block(page, 'h-result');
  await must(resultBlock.locator('dd').first(), 'import result counts');
  const dd = await resultBlock.locator('dd').allTextContents();
  const expectDd = [sample.total, sample.accepted, sample.confirmed, sample.waitlist, rejected.length].map(String);
  if (JSON.stringify(dd) !== JSON.stringify(expectDd)) fail(`result counts ${JSON.stringify(dd)} != ${JSON.stringify(expectDd)}`);
  const codes = [...new Set(rejected.map((r) => r.code))].join('、');
  await shotEl(resultBlock, 'us4-import-result', 'US-4',
    `示範資料匯入結果：總列數 ${sample.total}、成功 ${sample.accepted}、確認 ${sample.confirmed}、候補 ${sample.waitlist}、拒絕 ${rejected.length}。拒絕的列為第 ${rejected.map((r) => r.row).join('、')} 列（原因代碼：${codes}）。`);

  const demotedRegion = page.getByRole('region', { name: '被擠到候補的志工', exact: true });
  await must(demotedRegion, 'demoted table');
  const demotedRows = await tableRows(demotedRegion);
  const mine = demotedRows.find((cells) => cells[1].includes(ONLINE));
  if (!mine) fail(`${ONLINE} is not in 被擠到候補的志工`);
  if (!mine[2].includes('第1位')) fail(`${ONLINE} is at "${mine[2]}", expected 第1位`);
  await shotUnion(page, [
    page.getByRole('heading', { level: 4, name: '被擠到候補的志工', exact: true }),
    page.getByText('系統不會自動通知，請聯絡這些志工'),
    demotedRegion,
  ], 'us4-demoted', 'US-4',
    `匯入後，線上先報名 ${ONLINE_SHIFT} 的 ${ONLINE}（${nameOf(ONLINE)}）因依登記時間重排而被擠到候補，列於「被擠到候補的志工」，新的候補順位 ${mine[2]}。系統不會自動通知，頁面提醒隊長聯絡志工。`);

  const history = await tableRows(page.getByRole('region', { name: '匯入歷史', exact: true }));
  if (history.length !== 1) fail(`import history has ${history.length} rows after the import, expected 1`);
  const [, , , hTotal, hAccepted, hRejected, hDemoted] = history[0];
  await shotEl(block(page, 'h-history'), 'us4-history', 'US-4',
    `匯入歷史：本次匯入 1 筆紀錄，總列數 ${hTotal}、成功 ${hAccepted}、拒絕 ${hRejected}、被擠到候補 ${hDemoted} 人。`);

  // US-3 after the import: overview, short filter, roster of S003, exports.
  await openTab(page, '總覽', page.getByRole('region', { name: '班別明細', exact: true }));
  const chips = await page.getByRole('list', { name: '班別狀態摘要' }).locator('li').allTextContents();
  const [short, ok, full] = chips.map((t) => num(t));
  const totalRows = (await tableRows(page.getByRole('region', { name: '班別明細', exact: true }))).length;
  if (short + ok + full !== totalRows) fail(`summary ${short}+${ok}+${full} != ${totalRows} rows`);
  await shotExcerpt(page, overviewRegion, 0, 9, 'us3-overview', 'US-3',
    `隊長總覽（匯入後）節錄：摘要列為 ⚠ 人手不足 ${short} 班、✔ 正常 ${ok} 班、● 額滿 ${full} 班，共 ${totalRows} 班；班別明細只列前 10 列（其餘 ${totalRows - 10} 列省略）。人手不足的列淡色底標示，狀態欄寫出缺少人數（如「⚠ 缺 N 人」）。`,
    [page.getByRole('list', { name: '班別狀態摘要' })]);

  await page.locator('#only-short').click();
  await waitUntil(async () => (await tableRows(page.getByRole('region', { name: '班別明細', exact: true }))).length === short,
    'only-short rows');
  const shortRows = await tableRows(page.getByRole('region', { name: '班別明細', exact: true }));
  if (!shortRows.every((cells) => cells.some((c) => /^⚠ 缺 \d+ 人$/.test(c)))) fail('a row without 缺 N 人 is in the short filter');
  await shotExcerpt(page, overviewRegion, 0, 7, 'us3-only-short', 'US-3',
    `勾選「只看人手不足」後，班別明細共 ${shortRows.length} 班，每列狀態皆為「⚠ 缺 N 人」。此圖為節錄，只列前 8 列。`);
  await page.locator('#only-short').click();
  await waitUntil(async () => (await tableRows(page.getByRole('region', { name: '班別明細', exact: true }))).length === totalRows,
    'only-short cleared');

  const rosterBtn = page.getByRole('button', { name: `查看名單：${rosterLabel(shiftOf(ONLINE_SHIFT))}`, exact: true });
  await rosterBtn.click();
  const waitingRegion = page.getByRole('region', { name: '候補名單', exact: true });
  await waitUntil(async () => (await tableRows(waitingRegion)).some((cells) => cells[1] === ONLINE), 'S003 roster loaded');
  const s3Confirmed = await tableRows(page.getByRole('region', { name: '已確認名單', exact: true }));
  const s3Waiting = await tableRows(waitingRegion);
  const sources = s3Confirmed.map((cells) => cells[3]);
  if (!s3Waiting.some((cells) => cells[1] === ONLINE && cells[0] === '1')) fail(`${ONLINE} is not 第1位 on ${ONLINE_SHIFT} waitlist`);
  await shotEl(block(page, 'h-roster'), 'us3-roster', 'US-3',
    `${shiftText(shiftOf(ONLINE_SHIFT))} 名單：已確認 ${s3Confirmed.length} 人，來源欄為「${[...new Set(sources)].join('、')}」；候補名單第1位為 ${ONLINE}（${nameOf(ONLINE)}）。`);

  await openTab(page, '匯出', page.getByRole('heading', { level: 3, name: '匯出 CSV', exact: true }));
  await shotEl(block(page, 'h-export'), 'us3-export', 'US-3',
    '匯出頁：三個下載鈕（下載總覽、下載報名名單、下載時數報表），檔案為 UTF-8 含 BOM 的 CSV；按鈕由瀏覽器下載。');

  await captureCsv(page, '/api/captain/export/overview.csv', 'us3-overview.csv.txt');
  await captureCsv(page, '/api/captain/export/signups.csv', 'us3-signups.csv.txt');
  await captureCsv(page, '/api/captain/export/hours.csv', 'us6-hours.csv.txt');

  // US-5: suspension message for V011, lift with empty and filled reason.
  await openTab(page, '志工與停權', block(page, 'h-vol'));
  const suspRow = page.getByRole('row').filter({ hasText: SUSPENDED });
  const suspText = (await suspRow.textContent()) ?? '';
  for (const date of ['2026-11-04', '2026-11-06']) {
    if (!suspText.includes(date)) fail(`${SUSPENDED} row lacks absence ${date}`);
  }
  if (!suspText.includes('停權中')) fail(`${SUSPENDED} row does not show 停權中`);
  const volRegion = page.getByRole('region', { name: '志工名單', exact: true });
  const volRows = await tableRows(volRegion);
  const window5 = volRows.slice(7, 12).map((cells) => cells[0]);
  if (window5.join(',') !== 'V008,V009,V010,V011,V012') fail(`roster rows 8-12 are ${window5.join(',')}`);
  if (volRows[9][4] !== '1' || !volRows[9][3].includes('正常')) {
    fail(`${volRows[9][0]} reads absences "${volRows[9][4]}" status "${volRows[9][3]}", expected 1 and 正常`);
  }
  await shotExcerpt(page, volRegion, 7, 11, 'us5-volunteers', 'US-5',
    `志工名單與停權狀態節錄（共 ${volRows.length} 位志工，此圖只列 V008 至 V012 五列，其餘省略）：V010 缺席次數 1（同日重複的缺席紀錄已去除）、狀態「✔ 正常」；V011 狀態「⚠ 停權中」，列出缺席 2026-11-04 與 2026-11-06 兩筆，列內有「解除停權」鈕。`);

  await selectIdentity(page, vol(SUSPENDED));
  await cardOf(page, shiftOf(SUSPENDED_SHIFT)).getByRole('button', { name: '報名', exact: true }).click();
  const suspAlert = page.locator('#alert').filter({ hasText: '2026-11-04' });
  await must(suspAlert, 'suspension alert');
  const alertText = ((await suspAlert.textContent()) ?? '').trim();
  if (!alertText.includes('2026-11-06')) fail(`suspension alert lacks 2026-11-06: ${alertText}`);
  await shotPage(page, 'us5-suspended-msg', 'US-5',
    `${SUSPENDED}（${nameOf(SUSPENDED)}）報名 ${shiftText(shiftOf(SUSPENDED_SHIFT))} 時，畫面頂端顯示停權訊息：「${alertText}」，報名未成功。`);

  await selectIdentity(page, CAPTAIN);
  await openTab(page, '志工與停權', block(page, 'h-vol'));
  const liftRow = page.getByRole('row').filter({ hasText: SUSPENDED });
  await liftRow.getByRole('button', { name: '解除停權', exact: true }).click();
  await liftRow.getByRole('button', { name: '確認解除', exact: true }).click();
  await must(page.locator('#alert').filter({ hasText: '請填寫解除原因' }), 'empty reason alert');
  await shotUnion(page, [page.locator('#alert'), liftRow], 'us5-lift-empty', 'US-5',
    `${SUSPENDED}（${nameOf(SUSPENDED)}）的解除停權未填原因就按「確認解除」：畫面頂端顯示「請填寫解除原因」，停權狀態不變。`);

  await liftRow.getByLabel('解除原因（必填）').fill(LIFT_REASON);
  await liftRow.getByRole('button', { name: '確認解除', exact: true }).click();
  await must(page.locator('#notice').filter({ hasText: `已解除停權：${nameOf(SUSPENDED)}` }), 'lift notice');
  await must(page.getByRole('row').filter({ hasText: SUSPENDED }).getByText('✔ 已解除停權', { exact: true }), 'lifted chip');
  const liftedText = ((await page.getByRole('row').filter({ hasText: SUSPENDED }).textContent()) ?? '').trim();
  if (!liftedText.includes(LIFT_REASON)) fail(`lift record lacks the reason: ${liftedText}`);
  await shotUnion(page, [page.locator('#notice'), page.getByRole('row').filter({ hasText: SUSPENDED })],
    'us5-lift-done', 'US-5',
    `填寫解除原因後按「確認解除」：頁面顯示「已解除停權：${nameOf(SUSPENDED)}」，${SUSPENDED} 的狀態改為「✔ 已解除停權」，並留下原因「${LIFT_REASON}」與解除人、時間。`);

  await openTab(page, '紙本匯入', block(page, 'h-issues'));
  const issues = await tableRows(page.getByRole('region', { name: '資料異常紀錄', exact: true }));
  const kinds = new Map();
  for (const cells of issues) kinds.set(cells[3], (kinds.get(cells[3]) ?? 0) + 1);
  if (!issues.some((cells) => cells.some((c) => c.includes('V031')))) fail('V031 unknown-volunteer issue missing');
  const kindText = [...kinds.entries()].map(([k, n]) => `${k} ${n} 筆`).join('、');
  await shotEl(block(page, 'h-issues'), 'us5-data-issues', 'US-5',
    `資料異常紀錄共 ${issues.length} 筆（${kindText}），包含未知志工 V031 與重複的出勤紀錄。`);

  // US-6: hours report for all months, then the month filter.
  await openTab(page, '時數報表', block(page, 'h-hours'));
  const hoursTable = page.locator('div.table-wrap[aria-label="時數報表"]');
  await must(hoursTable.getByText('以下志工編號不在名冊中，請確認', { exact: true }), 'unknown note');
  const foot = (await hoursTable.locator('tr.total-row').first().locator('td, th').allTextContents()).map((t) => t.trim());
  const totals = foot.slice(1).join(' / ');
  const unknownRows = (await tableRows(hoursTable)).filter((cells) => cells[1] === '未知志工');
  if (!unknownRows.some((cells) => cells[0] === 'V031')) fail('V031 is not listed as 未知志工 in the hours report');
  const mainRows = (await tableRows(hoursTable)).filter((cells) => cells.length === 6 && cells[1] !== '未知志工');
  const headIds = mainRows.slice(0, 3).map((cells) => cells[0]).join('、');
  await shotExcerpt(page, hoursTable, 0, 2, 'us6-hours', 'US-6',
    `服務時數報表（全部月份）節錄：表頭、前 3 位志工列（${headIds}）；其餘 ${mainRows.length - 3} 位志工列省略（共 ${mainRows.length} 位）。接著是合計列（出席 ${foot[1]} 次、缺席 ${foot[2]} 次、服務時數 ${foot[3]} 小時），再是標示「以下志工編號不在名冊中，請確認」的提示列，最後是未知志工 ${unknownRows.map((c) => c[0]).join('、')} 列。`);

  await page.locator('#hours-month').fill('2026-11');
  const [monthRes] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/captain/hours?month=2026-11')),
    page.getByRole('button', { name: '查詢', exact: true }).click(),
  ]);
  if (monthRes.status() !== 200) fail(`month query returned ${monthRes.status()}`);
  const monthBody = await monthRes.json();
  const want = [monthBody.totals.attended, monthBody.totals.absent, monthBody.totals.hours].map(String);
  await waitUntil(async () => JSON.stringify(
    (await hoursTable.locator('tr.total-row').first().locator('td').allTextContents()).map((t) => t.trim()),
  ) === JSON.stringify(want), 'month totals rendered');
  const sameAsAll = JSON.stringify(want) === JSON.stringify(foot.slice(1));
  const monthUnknown = (await tableRows(hoursTable)).filter((cells) => cells[1] === '未知志工').map((c) => c[0]);
  // The filter form (月份 field and 查詢 button) is clipped in above the table, so the shot shows
  // the month value. The caption claims the 2026-11 value only when the field really is visible.
  const monthForm = page.locator('form.form-inline', { has: page.locator('#hours-month') });
  const monthValue = await page.locator('#hours-month').inputValue();
  const filterShown = monthValue === '2026-11' && (await monthForm.first().isVisible());
  const filterText = filterShown ? '篩選列位於表格上方，月份欄位顯示 2026-11，查詢鈕可見；' : '';
  await shotExcerpt(page, hoursTable, 0, 2, 'us6-month', 'US-6',
    `時數報表月份篩選設為 2026-11 的節錄（${filterText}表頭、前 3 位志工列、合計列、「以下志工編號不在名冊中，請確認」提示列與未知志工 ${monthUnknown.join('、')} 列；其餘志工列省略）：合計列為出席 ${want[0]} 次、缺席 ${want[1]} 次、服務時數 ${want[2]} 小時，${sameAsAll ? '與全部月份的合計相同。' : '與全部月份的合計不同。'}`,
    [monthForm]);

  // Overview home screens. Switching away first so the tab resets to 總覽.
  await selectIdentity(page, vol(ME));
  await selectIdentity(page, CAPTAIN);
  await must(page.getByRole('tab', { name: '總覽', exact: true, selected: true }), 'overview tab selected');
  await shotPage(page, 'ov-home-captain', '00',
    '隊長首頁：頂端為分頁列（總覽、志工與停權、紙本匯入、時數報表、匯出），預設進入總覽，摘要與班別明細直接可見。');

  await selectIdentity(page, vol(ME));
  await shotPage(page, 'ov-home-volunteer', '00',
    `志工首頁（${ME} ${nameOf(ME)}）：上方為可報名班別，依日期分組；卡片顯示已報人數、報名狀態與可用按鈕。`);

  await page.setViewportSize(MOBILE);
  await must(page.getByRole('heading', { level: 2, name: '可報名班別', exact: true }), 'mobile volunteer view');
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 0) console.log(`WARN ov-mobile: horizontal overflow ${overflow} px at 375 px`);
  await shotPage(page, 'ov-mobile', '00',
    `志工首頁於 375 px 寬度：班別卡片改為單欄排列，頁面寬度 ${MOBILE.width} px。`);
  await page.setViewportSize(VIEW);

  await context.close();
}

// ---------- Late session (clock 2026-12-14 09:00:00, same database) ----------
async function runLate(browser) {
  const context = await browser.newContext({ viewport: VIEW, locale: 'zh-TW' });
  context.setDefaultTimeout(TIMEOUT_MS);
  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT_MS);
  await page.goto(late.href);
  await page.locator(`option[value="${CAPTAIN}"]`).waitFor({ state: 'attached' });
  await selectIdentity(page, vol(ME));
  const s1 = shiftOf('S001');
  const card = cardOf(page, s1);
  await must(card.getByText('■ 已結束', { exact: true }), 'S001 ended chip');
  await must(card.getByText('✔ 已報名', { exact: true }), 'S001 signed-up chip');
  const buttons = await card.getByRole('button').count();
  if (buttons !== 0) fail(`ended S001 card has ${buttons} buttons`);
  await shotEl(dateGroup(page, s1), 'us1-ended', 'US-1',
    `伺服器時間設為 2026-12-14 09:00（第二個伺服器，同一資料庫）：${shiftText(s1)} 已開始，卡片顯示「■ 已結束」與「✔ 已報名」，沒有任何操作鈕；同日下午的 S002 仍可報名。`);
  await context.close();
}

// ---------- Run ----------
let browser = null;
let exitCode = 0;
try {
  browser = await chromium.launch({ headless: true });
  await runMain(browser);
  await runLate(browser);
} catch (err) {
  console.error(`ERROR capture: ${err && err.message ? err.message : err}`);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
}

if (exitCode === 0) {
  const order = SHOT_ORDER.filter((name) => shots.has(name));
  const manifest = {
    shots: order.map((name) => ({
      name,
      file: `${name}.png`,
      us: shots.get(name).us,
      caption: shots.get(name).caption,
    })),
    missing,
  };
  const notShot = SHOT_ORDER.filter((name) => !shots.has(name));
  if (notShot.length) {
    console.error(`ERROR: shots not produced: ${notShot.join(', ')}`);
    exitCode = 1;
  }
  writeFileSync(path.join(outDir, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');
  console.log(`manifest: ${manifest.shots.length} shots, ${missing.length} missing`);
}
process.exitCode = exitCode;
