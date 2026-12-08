// Browser smoke test for the volunteer scheduling UI (task 4.2).
//
// Started by tests/ui_smoke/run_ui_smoke.py, which runs the app server and passes its
// base URL and an output directory:
//   node tests/ui_smoke/run.mjs <baseUrl> <outDir>
//
// Browser: Playwright's bundled Chromium, headless, no `channel`, no `executablePath`.
// Output: one PASS, FAIL or SKIP line per check, sorted by check id. Exit code 1 if any
// check fails. Seed data is read from data/ so the expected values follow the data.

import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
// Playwright lives in .tmp-verify/node_modules (verification-only, not a product dependency).
const requireFromVerify = createRequire(path.join(projectRoot, '.tmp-verify', 'package.json'));
const { chromium } = requireFromVerify('playwright');

const TIMEOUT_MS = 10000;
const WIDTHS = [1024, 375];
const SHOT_NAMES = ['volunteer-1024', 'volunteer-375', 'captain-1024', 'captain-375'];

const [baseArg, outArg] = process.argv.slice(2);
if (!baseArg || !outArg) {
  console.error('usage: node tests/ui_smoke/run.mjs <baseUrl> <outDir>');
  process.exit(2);
}
const base = new URL(baseArg);
if (base.hostname !== '127.0.0.1') {
  console.error(`baseUrl must use 127.0.0.1, got ${base.hostname}`);
  process.exit(2);
}
const origin = base.origin;
const outDir = path.resolve(outArg);
mkdirSync(outDir, { recursive: true });

// ---------- Seed data ----------
const readData = (name) => readFileSync(path.join(projectRoot, 'data', name), 'utf8');
const shifts = JSON.parse(readData('shifts.json'));
const volunteers = JSON.parse(readData('volunteers.json'));
const paperLines = readData('paper_signups.csv')
  .replace(/^\uFEFF/, '')
  .split(/\r?\n/)
  .filter((line) => line.trim() !== '');
const paperHeader = paperLines[0].split(',').map((cell) => cell.trim());
const paperRows = paperLines.slice(1).map((line) => line.split(',').map((cell) => cell.trim()));
const paperCol = (name) => paperHeader.indexOf(name);

const S001 = shifts.find((s) => s.id === 'S001');
if (!S001) throw new Error('S001 is not in data/shifts.json');
// Card title as rendered by static/app.js: slot, U+3000 ideographic space, post.
const cardTitle = (s) => `${s.slot}\u3000${s.post}`;

// A volunteer with no S001 row in the paper CSV. After the sample import, S001 is full
// without this volunteer, so the 額滿 state is visible to them.
const s001Col = paperCol('班別編號');
const volCol = paperCol('志工編號');
const onS001 = new Set(paperRows.filter((r) => r[s001Col] === 'S001').map((r) => r[volCol]));
const notOnS001 = volunteers.find((v) => v.id !== 'V001' && v.id !== 'V011' && !onS001.has(v.id));

// Two shifts with the same date and slot, if the data has any (needed for the clash check).
const samePair = shifts
  .flatMap((a, i) => shifts.slice(i + 1).filter((b) => b.date === a.date && b.slot === a.slot).map((b) => [a, b]))[0];

// ---------- Result bookkeeping ----------
const records = [];
let failures = 0;
const firstLine = (err) => String((err && err.message) || err).split('\n')[0].slice(0, 300);
function record(key, status, text) {
  records.push({ key, status, text });
  if (status === 'FAIL') failures += 1;
}
async function check(key, text, fn) {
  try {
    const detail = await fn();
    record(key, 'PASS', detail ? `${text} (${detail})` : text);
  } catch (err) {
    record(key, 'FAIL', `${text} - ${firstLine(err)}`);
  }
}
function printRecords() {
  const sorted = [...records].sort((a, b) => a.key.localeCompare(b.key, 'en', { numeric: true }));
  for (const r of sorted) console.log(`${r.status} ${r.key}: ${r.text}`);
}

// ---------- Whole-run observers (check 4) ----------
const observed = {
  external: [], // URLs of requests that leave localhost
  httpErrors: [], // "METHOD /path STATUS" for every local response with status >= 400
  statusLines: [], // status codes from Chromium's "Failed to load resource" console lines
  consoleErrors: [], // every other console error
  pageErrors: [],
};
// Check 2 makes one deliberate request that the server refuses: POST /api/signups by the
// suspended V011 returns 403. Nothing else in the run may return an error status.
const EXPECTED_HTTP_ERRORS = ['POST /api/signups 403'];
const EXPECTED_STATUS_LINES = ['403'];
const STATUS_LOG = /^Failed to load resource: the server responded with a status of (\d{3})\b/;
const isLocal = (url) => url.startsWith(`${origin}/`) || url.startsWith('data:') || url.startsWith('blob:');
const sameList = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

function observe(page) {
  page.on('request', (req) => {
    if (!isLocal(req.url())) observed.external.push(req.url());
  });
  page.on('response', (res) => {
    const url = res.url();
    if (res.status() >= 400 && isLocal(url)) {
      observed.httpErrors.push(`${res.request().method()} ${new URL(url).pathname} ${res.status()}`);
    }
  });
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return;
    // Chromium logs each non-2xx fetch as one console error with the status code.
    const match = STATUS_LOG.exec(msg.text());
    if (match) observed.statusLines.push(match[1]);
    else observed.consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => observed.pageErrors.push(String(err)));
}

// ---------- Browser helpers ----------
async function openAs(browser, identityValue) {
  const context = await browser.newContext({ viewport: { width: 1024, height: 768 }, locale: 'zh-TW' });
  context.setDefaultTimeout(TIMEOUT_MS);
  const page = await context.newPage();
  page.setDefaultTimeout(TIMEOUT_MS);
  observe(page);
  await page.goto(base.href);
  const identity = page.getByRole('combobox', { name: '目前身分' });
  // Options 0 and 1 are fixed; the volunteers are added after GET /api/identities.
  await identity.locator('option').nth(2).waitFor({ state: 'attached' });
  if (identityValue) await identity.selectOption(identityValue);
  return { context, page };
}

function shiftCard(page, s) {
  const dateGroup = page
    .locator('.date-group')
    .filter({ has: page.getByRole('heading', { level: 3, name: new RegExp(`^${s.date}`) }) });
  return dateGroup
    .getByRole('article')
    .filter({ has: page.getByRole('heading', { level: 4, name: cardTitle(s), exact: true }) });
}

const overflow = [];
async function captureView(page, view, width) {
  await page.setViewportSize({ width, height: 900 });
  // body has overflow-x: hidden, which can hide overflow from scrollWidth, so three
  // measures are taken. Each .table-wrap element is measured by its own right edge, so a
  // wrapper wider than the viewport is caught. Only elements inside a .table-wrap are
  // skipped: those tables scroll inside their wrapper by design (style.css .table-wrap).
  const m = await page.evaluate(() => {
    let right = 0;
    let worst = '';
    for (const e of document.querySelectorAll('body *')) {
      const wrapper = e.parentElement && e.parentElement.closest('.table-wrap');
      if (wrapper) continue;
      const r = e.getBoundingClientRect().right;
      if (r > right) {
        right = r;
        worst = e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? `.${e.className.trim().split(/\s+/).join('.')}` : '');
      }
    }
    return {
      iw: window.innerWidth,
      sw: document.documentElement.scrollWidth,
      bw: document.body.scrollWidth,
      right: Math.round(right),
      worst,
    };
  });
  overflow.push({ view, width, ...m });
  const file = path.join(outDir, `${view}-${width}.png`);
  await page.screenshot({ path: file, fullPage: true });
  return file;
}

// ---------- Checks ----------
async function runChecks(browser) {
  // Check 1: volunteer V001 signs up for S001, then cancels.
  await check('1', '志工 V001 報名 S001 後顯示已報名，取消後狀態標籤消失，報名鈕恢復', async () => {
    const { context, page } = await openAs(browser, 'vol:V001');
    try {
      const card = shiftCard(page, S001);
      await card.getByRole('button', { name: '報名', exact: true }).click();
      await card.getByText('✔ 已報名', { exact: true }).waitFor();
      await card.getByRole('button', { name: '取消', exact: true }).click();
      await page.getByRole('status').filter({ hasText: '已取消報名' }).waitFor();
      await card.getByText('✔ 已報名', { exact: true }).waitFor({ state: 'detached' });
      await card.getByRole('button', { name: '報名', exact: true }).waitFor();
      return 'no 可報名 chip exists in app.js; the state is no status chip and a 報名 button';
    } finally {
      await context.close();
    }
  });

  // Check 2: suspended volunteer V011 gets the suspension message on 報名.
  await check('2', '停權的志工 V011 報名時，警示區列出兩個缺席日期 2026-11-04 與 2026-11-06', async () => {
    const { context, page } = await openAs(browser, 'vol:V011');
    try {
      await shiftCard(page, S001).getByRole('button', { name: '報名', exact: true }).click();
      const alert = page.getByRole('alert').filter({ hasText: '2026-11-04' });
      await alert.waitFor();
      const text = (await alert.textContent()).trim();
      for (const date of ['2026-11-04', '2026-11-06']) {
        if (!text.includes(date)) throw new Error(`suspension alert lacks ${date}: ${text.slice(0, 120)}`);
      }
      return text.slice(0, 120);
    } finally {
      await context.close();
    }
  });

  // Checks 3, 6, 5, 4 share the captain session and one volunteer session.
  const cap = await openAs(browser, 'role:captain');
  let vol = null;
  try {
    // Check 3: captain overview highlights, sample import, and lift validation.
    await check('3', '隊長：總覽缺額列、示範匯入 28 筆且 4 筆拒絕、解除停權需填原因', async () => {
      const page = cap.page;
      const overviewRows = page.getByRole('region', { name: '班別明細', exact: true }).locator('tbody tr');
      await overviewRows.first().waitFor();
      // Before any sign-up exists, all 26 shifts are below their minimum of 2 people.
      const beforeTotal = await overviewRows.count();
      const beforeShort = await overviewRows.filter({ hasText: /缺 \d+ 人/ }).count();
      const beforeHighlight = await page.getByRole('region', { name: '班別明細', exact: true }).locator('tbody tr.row-short').count();
      if (beforeTotal !== 26 || beforeShort !== 26 || beforeHighlight !== 26) {
        throw new Error(`before import: ${beforeTotal} rows, ${beforeShort} with 缺 N 人, ${beforeHighlight} highlighted; expected 26/26/26`);
      }

      await page.getByRole('tab', { name: '紙本匯入' }).click();
      await page.getByRole('button', { name: '匯入示範資料', exact: true }).click();
      await page.getByRole('status').filter({ hasText: '成功 28 筆' }).waitFor();
      const accepted = (await page.locator('.count').filter({ hasText: '成功' }).locator('dd').textContent()).trim();
      if (accepted !== '28') throw new Error(`accepted shows ${accepted}, expected 28`);
      const rejected = await page.getByRole('region', { name: '拒絕的列' }).locator('tbody tr').count();
      if (rejected !== 4) throw new Error(`rejected table has ${rejected} rows, expected 4`);

      // After the import: summary chips and table rows must match the seed-based numbers.
      await page.getByRole('tab', { name: '總覽' }).click();
      const summary = page.getByRole('list', { name: '班別狀態摘要' });
      const chip = async (label) => {
        const text = (await summary.locator('li').filter({ hasText: label }).textContent()).trim();
        const m = text.match(new RegExp(`${label} (\\d+) 班$`));
        if (!m) throw new Error(`summary chip "${text}" does not read "${label} N 班"`);
        return Number(m[1]);
      };
      const shortChip = await chip('人手不足');
      const okChip = await chip('正常');
      const fullChip = await chip('額滿');
      if (shortChip !== 19 || okChip !== 5 || fullChip !== 2) {
        throw new Error(`summary chips read 人手不足 ${shortChip}, 正常 ${okChip}, 額滿 ${fullChip}; expected 19, 5, 2`);
      }
      const afterShort = await overviewRows.filter({ hasText: /缺 \d+ 人/ }).count();
      if (afterShort !== 19) throw new Error(`after import: ${afterShort} rows with 缺 N 人, expected 19`);

      await page.getByRole('tab', { name: '志工與停權' }).click();
      const row = page.getByRole('row').filter({ hasText: 'V011' });
      await row.getByRole('button', { name: '解除停權', exact: true }).click();
      await row.getByRole('button', { name: '確認解除', exact: true }).click();
      await page.getByRole('alert').filter({ hasText: '請填寫解除原因' }).waitFor();
      await row.getByLabel('解除原因（必填）').fill('冒煙測試：確認解除流程');
      await row.getByRole('button', { name: '確認解除', exact: true }).click();
      await page.getByRole('status').filter({ hasText: '已解除停權' }).waitFor();
      await row.getByText('✔ 已解除停權', { exact: true }).waitFor();
      if ((await row.getByText('⚠ 停權中', { exact: true }).count()) !== 0) {
        throw new Error('V011 still shows 停權中 after the lift');
      }
      return `before import 26 rows all 缺 N 人; import 28 accepted, 4 rejected; chips 人手不足 19 / 正常 5 / 額滿 2; V011 lifted with a reason`;
    });

    // Check 6: a full shift shows 額滿 for a volunteer who is not on it, and the clash rule.
    if (!notOnS001) {
      record('6a', 'SKIP', '額滿 chip - no volunteer outside S001 exists in data/paper_signups.csv');
      record('6b', 'SKIP', '時段衝突 chip - no volunteer outside S001 exists in data/paper_signups.csv');
    } else {
      // Opened after the import in check 3, so S001 is already full on the server.
      vol = await openAs(browser, `vol:${notOnS001.id}`);
      await check('6a', 'S001 額滿：顯示 ● 額滿，報名鈕改為排候補', async () => {
        const card = shiftCard(vol.page, S001);
        await card.getByText('● 額滿', { exact: true }).waitFor();
        await card.getByRole('button', { name: '排候補', exact: true }).waitFor();
        return `volunteer ${notOnS001.id}`;
      });

      if (!samePair) {
        record('6b', 'SKIP', '時段衝突不可報 chip - data/shifts.json has no two shifts with the same date and slot');
      } else {
        await check('6b', '同日同時段的第二個班別，報名鈕停用並顯示時段衝突不可報', async () => {
          const [first, second] = samePair;
          const firstCard = shiftCard(vol.page, first);
          const secondCard = shiftCard(vol.page, second);
          await firstCard.getByRole('button', { name: /^(報名|排候補)$/ }).click();
          await firstCard.getByText(/^✔ 已報名$|^⏳ 候補第\d+位$/).waitFor();
          await secondCard.getByText('✖ 時段衝突不可報', { exact: true }).waitFor();
          const blocked = secondCard.getByRole('button', { name: /^(報名|排候補)$/ });
          if (!(await blocked.isDisabled())) throw new Error(`報名 on ${second.id} is enabled`);
          return `${first.id} signed up; ${second.id} disabled`;
        });
      }
    }

    // Check 5: screenshots of the volunteer view and the captain overview at 1024 and 375 px.
    await check('5', '四張截圖已寫入輸出資料夾（志工與隊長、1024 與 375 px）', async () => {
      if (!vol) throw new Error('no volunteer session to capture');
      await cap.page.getByRole('tab', { name: '總覽' }).click();
      await cap.page.getByRole('region', { name: '班別總覽', exact: true }).waitFor();
      for (const width of WIDTHS) await captureView(cap.page, 'captain', width);
      await vol.page.getByRole('article').first().waitFor();
      for (const width of WIDTHS) await captureView(vol.page, 'volunteer', width);
      for (const name of SHOT_NAMES) {
        if (statSync(path.join(outDir, `${name}.png`)).size === 0) throw new Error(`${name}.png is empty`);
      }
      return SHOT_NAMES.map((n) => `${n}.png`).join(', ');
    });

    // Check 4: whole-run observers and horizontal scroll.
    await check('4', '無非本機請求、無 console 錯誤、375 與 1024 px 無水平捲軸', async () => {
      const problems = [];
      // Regression guard for F6.1: at 375 px the overview's first date cell stays on one
      // line, and the table scrolls inside its .table-wrap region (focusable, named).
      await cap.page.setViewportSize({ width: 375, height: 900 });
      const overviewWrap = cap.page.getByRole('region', { name: '班別明細', exact: true });
      const firstDate = overviewWrap.locator('tbody tr').first().locator('td').first();
      const dateLines = await firstDate.evaluate((el) => {
        const range = document.createRange();
        range.selectNodeContents(el);
        return new Set(Array.from(range.getClientRects()).map((r) => Math.round(r.top))).size;
      });
      const wrap = await overviewWrap.evaluate((el) => {
        const table = el.querySelector('table');
        const date = el.querySelector('tbody td');
        return {
          sw: el.scrollWidth, cw: el.clientWidth, tabindex: el.getAttribute('tabindex'), name: el.getAttribute('aria-label'),
          tableMin: getComputedStyle(table).minWidth, tableW: Math.round(table.getBoundingClientRect().width),
          dateW: Math.round(date.getBoundingClientRect().width), dateText: date.textContent,
        };
      });
      const diag = `wrap ${wrap.cw}px, scrollWidth ${wrap.sw}px, table min-width ${wrap.tableMin} width ${wrap.tableW}px, date cell ${wrap.dateW}px "${wrap.dateText}"`;
      if (dateLines !== 1) problems.push(`overview date cell wraps onto ${dateLines} lines at 375 px (${diag})`);
      if (!(wrap.sw > wrap.cw)) problems.push(`overview .table-wrap does not scroll inside its region (${diag})`);
      if (wrap.tabindex !== '0' || !wrap.name) problems.push('overview .table-wrap is not keyboard-focusable with an accessible name');
      if (observed.external.length) problems.push(`non-local requests: ${observed.external.slice(0, 3).join(', ')}`);
      if (observed.consoleErrors.length) problems.push(`console errors: ${observed.consoleErrors.slice(0, 3).join(' | ')}`);
      if (observed.pageErrors.length) problems.push(`page errors: ${observed.pageErrors.slice(0, 3).join(' | ')}`);
      if (!sameList(observed.httpErrors, EXPECTED_HTTP_ERRORS)) {
        problems.push(`HTTP error responses [${observed.httpErrors.join(', ')}], expected exactly [${EXPECTED_HTTP_ERRORS.join(', ')}]`);
      }
      if (!sameList(observed.statusLines, EXPECTED_STATUS_LINES)) {
        problems.push(`Chromium status console lines [${observed.statusLines.join(', ')}], expected exactly [${EXPECTED_STATUS_LINES.join(', ')}]`);
      }
      if (overflow.length !== 4) problems.push(`horizontal scroll measured for ${overflow.length} of 4 views`);
      for (const o of overflow) {
        if (o.sw > o.iw || o.bw > o.iw || o.right > o.iw) {
          problems.push(`horizontal overflow in ${o.view} at ${o.width} px (innerWidth ${o.iw}, html scrollWidth ${o.sw}, body scrollWidth ${o.bw}, widest right edge ${o.right} by ${o.worst})`);
        }
      }
      if (problems.length) throw new Error(problems.join('; '));
      const widest = overflow.map((o) => `${o.view}-${o.width}: ${o.right}/${o.iw}`).join(', ');
      return `0 non-local requests, 0 other console errors, 0 page errors; HTTP error responses: ${observed.httpErrors.join(', ')}; Chromium status lines: ${observed.statusLines.join(', ')}; widest right edge ${widest}`;
    });
  } finally {
    await cap.context.close();
    if (vol) await vol.context.close();
  }
}

// ---------- Entry point ----------
let browser = null;
try {
  browser = await chromium.launch({ headless: true });
  await runChecks(browser);
} catch (err) {
  record('0', 'FAIL', `browser session - ${firstLine(err)}`);
} finally {
  if (browser) await browser.close();
  printRecords();
  const passed = records.filter((r) => r.status === 'PASS').length;
  const skipped = records.filter((r) => r.status === 'SKIP').length;
  console.log(`RESULT: ${passed} PASS, ${failures} FAIL, ${skipped} SKIP`);
  process.exitCode = failures === 0 ? 0 : 1;
}
