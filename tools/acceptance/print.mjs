// Prints the acceptance-pack HTML documents to PDF, writes a full-page preview PNG per document,
// cuts that preview into readable slices and audits the rendered layout (audit.mjs).
//
// Usage: node tools/acceptance/print.mjs <html_dir> <pdf_dir> [<preview_dir>]
//   preview_dir defaults to acceptance/preview (relative to the project root).
//
// Outputs per document: <doc>.pdf in pdf_dir; <doc>.png (full page) and <doc>-pNN.png
// (794 x 1123 px slices, numbered from 01; the last one may be shorter) in preview_dir.
// Old slices of a document are deleted before its new slices are written.
//
// Audit findings are printed one line each, and the process exits 1 when any finding of a
// failing kind exists (see audit.mjs). Self-test of the audit: tools/acceptance/audit_selftest.mjs.
//
// Browser: Playwright's bundled Chromium, headless, launched once for all documents.
// Playwright is loaded from .tmp-verify (verification tooling, not a product dependency),
// the same way tests/ui_smoke/run.mjs does it.

import { createRequire } from 'node:module';
import { mkdirSync, readdirSync, statSync, unlinkSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { FAILING_KINDS, runAudit } from './audit.mjs';

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const requireFromVerify = createRequire(path.join(projectRoot, '.tmp-verify', 'package.json'));
const { chromium } = requireFromVerify('playwright');

const PREVIEW_WIDTH = 794; // A4 width at 96 dpi
const SLICE_HEIGHT = 1123; // A4 height at 96 dpi
const SIDE_PADDING = '14mm'; // same as the left and right @page margin, so preview lines match the PDF

const [htmlArg, pdfArg, previewArg] = process.argv.slice(2);
if (!htmlArg || !pdfArg) {
  console.error('usage: node tools/acceptance/print.mjs <html_dir> <pdf_dir> [<preview_dir>]');
  process.exit(2);
}
const htmlDir = path.resolve(htmlArg);
const pdfDir = path.resolve(pdfArg);
const previewDir = path.resolve(previewArg ?? path.join(projectRoot, 'acceptance', 'preview'));

const files = readdirSync(htmlDir).filter((f) => f.endsWith('.html')).sort();
if (files.length === 0) {
  console.error(`no .html files in ${htmlDir}`);
  process.exit(2);
}
mkdirSync(pdfDir, { recursive: true });
mkdirSync(previewDir, { recursive: true });

function removeOldSlices(base) {
  const slice = new RegExp(`^${base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}-p\\d{2}\\.png$`);
  for (const name of readdirSync(previewDir)) {
    if (slice.test(name)) unlinkSync(path.join(previewDir, name));
  }
}

let browser;
let failures = 0;
try {
  browser = await chromium.launch({ headless: true });
  for (const file of files) {
    const base = path.basename(file, '.html');
    const pdfPath = path.join(pdfDir, `${base}.pdf`);
    const previewPath = path.join(previewDir, `${base}.png`);
    const page = await browser.newPage({ viewport: { width: PREVIEW_WIDTH, height: SLICE_HEIGHT } });
    try {
      await page.goto(pathToFileURL(path.join(htmlDir, file)).href, { waitUntil: 'load' });
      await page.waitForLoadState('load');
      await page.evaluate(() => document.fonts.ready);
      await page.pdf({ path: pdfPath, format: 'A4', printBackground: true, preferCSSPageSize: true });

      // Preview and audit use the print layout at the PDF's line width.
      await page.emulateMedia({ media: 'print' });
      await page.addStyleTag({ content: `@media print { body { padding: 0 ${SIDE_PADDING}; } }` });
      await page.evaluate(() => document.fonts.ready);

      const findings = await page.evaluate(runAudit);
      const height = await page.evaluate(() => document.documentElement.scrollHeight);
      await page.screenshot({ path: previewPath, fullPage: true });
      removeOldSlices(base);
      let slices = 0;
      for (let y = 0; y < height; y += SLICE_HEIGHT) {
        slices += 1;
        const name = `${base}-p${String(slices).padStart(2, '0')}.png`;
        await page.screenshot({
          path: path.join(previewDir, name),
          fullPage: true,
          clip: { x: 0, y, width: PREVIEW_WIDTH, height: Math.min(SLICE_HEIGHT, height - y) },
        });
      }

      const failing = findings.filter((f) => FAILING_KINDS.has(f.kind));
      failures += failing.length;
      console.log(`${base}.pdf  ${statSync(pdfPath).size} bytes  preview ${path.relative(projectRoot, previewPath)}  ` +
        `slices ${slices}  audit: ${findings.length} finding(s), ${failing.length} failing`);
      for (const f of findings) console.log(`  [${f.kind}] ${f.detail}`);
    } catch (err) {
      failures += 1;
      console.error(`FAILED ${file}: ${err && err.message ? err.message : err}`);
    } finally {
      await page.close();
    }
  }
} catch (err) {
  failures += 1;
  console.error(`browser error: ${err && err.message ? err.message : err}`);
} finally {
  if (browser) await browser.close();
}
process.exit(failures > 0 ? 1 : 0);
