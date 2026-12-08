// Self-test of the layout audit: proves that it can fail.
//
// Command (foreground; needs the pinned Playwright under .tmp-verify and the bundled headless Chromium):
//   node tools/acceptance/audit_selftest.mjs
//
// Writes two fixtures to a new folder under the OS temp directory (not the repository):
//   broken.html  a table whose first column is 6 px wide with Chinese text, and a block 1200 px wide
//                inside a 741 px content box. Expected: overflow, narrow-cell and cjk-single-line findings.
//   clean.html   a short paragraph and a small table. Expected: no findings.
// Then runs print.mjs on that folder (one browser session for both documents) and asserts:
//   - print.mjs exits 1 (a failing finding exists),
//   - broken.pdf reports the three failing kinds,
//   - clean.pdf reports no findings.
// The folder is deleted at the end. Not part of the unittest suite, because it needs a browser.

import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const printScript = path.join(here, 'print.mjs');

const BROKEN = `<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>broken fixture</title>
<style>
@page { size: A4; margin: 16mm 14mm; }
body { font-family: "Microsoft JhengHei", sans-serif; font-size: 10.5pt; }
table { width: 100%; table-layout: fixed; border-collapse: collapse; }
td, th { border: 1px solid #000; padding: 1px; }
</style></head>
<body><main>
<p>故意壞掉的版面：第一欄只有 6 px，內容是中文。</p>
<table>
<colgroup><col style="width: 6px"><col></colgroup>
<tr><th>編號</th><th>結果</th></tr>
<tr><td>志工編號與班別名稱</td><td>通過</td></tr>
</table>
<div style="width: 1200px">這個區塊寬度 1200 px，超出內容框。</div>
</main></body></html>
`;

const CLEAN = `<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>clean fixture</title>
<style>
@page { size: A4; margin: 16mm 14mm; }
body { font-family: "Microsoft JhengHei", sans-serif; font-size: 10.5pt; }
table { width: 100%; border-collapse: collapse; }
td, th { border: 1px solid #000; padding: 2px; }
</style></head>
<body><main>
<p>正常的段落。</p>
<table>
<tr><th>編號</th><th>說明</th></tr>
<tr><td>V001</td><td>一般說明文字，寬度足夠，不會換成單字一行。</td></tr>
</table>
</main></body></html>
`;

const REQUIRED_BROKEN_KINDS = ['overflow', 'narrow-cell', 'cjk-single-line'];

function documentSections(stdout) {
  // print.mjs prints "<doc>.pdf ..." followed by "  [kind] detail" lines for each finding.
  const sections = new Map();
  let current = null;
  for (const line of stdout.split(/\r?\n/)) {
    const head = line.match(/^(\S+)\.pdf\s/);
    if (head) {
      current = head[1];
      sections.set(current, []);
      continue;
    }
    const finding = line.match(/^\s+\[([a-z-]+)\]/);
    if (finding && current) sections.get(current).push(finding[1]);
  }
  return sections;
}

const dir = mkdtempSync(path.join(os.tmpdir(), 'audit-selftest-'));
const htmlDir = path.join(dir, 'html');
const pdfDir = path.join(dir, 'pdf');
const previewDir = path.join(dir, 'preview');
let exitCode = 1;
try {
  mkdirSync(htmlDir);
  writeFileSync(path.join(htmlDir, 'broken.html'), BROKEN, 'utf8');
  writeFileSync(path.join(htmlDir, 'clean.html'), CLEAN, 'utf8');

  const run = spawnSync(process.execPath, [printScript, htmlDir, pdfDir, previewDir], {
    encoding: 'utf8',
    timeout: 300000,
    maxBuffer: 16 * 1024 * 1024,
  });
  const stdout = run.stdout || '';
  process.stdout.write(stdout);
  if (run.stderr) process.stderr.write(run.stderr);

  const sections = documentSections(stdout);
  const failures = [];
  if (run.status !== 1) failures.push(`print.mjs exit code is ${run.status}, expected 1`);
  const broken = sections.get('broken') || [];
  for (const kind of REQUIRED_BROKEN_KINDS) {
    if (!broken.includes(kind)) failures.push(`broken fixture: no [${kind}] finding`);
  }
  const clean = sections.get('clean');
  if (clean === undefined) failures.push('clean fixture was not printed');
  else if (clean.length > 0) failures.push(`clean fixture has findings: ${clean.join(', ')}`);

  if (failures.length === 0) {
    console.log(`SELFTEST PASS: broken fixture reports ${REQUIRED_BROKEN_KINDS.join(', ')}; ` +
      `print.mjs exits 1; clean fixture reports nothing.`);
    exitCode = 0;
  } else {
    console.log(`SELFTEST FAIL:\n  ${failures.join('\n  ')}`);
  }
} finally {
  rmSync(dir, { recursive: true, force: true });
}
process.exit(exitCode);
