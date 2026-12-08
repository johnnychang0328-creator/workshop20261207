// Layout audit that runs inside a rendered acceptance document. Imported by print.mjs and by
// audit_selftest.mjs. Playwright serialises the function with page.evaluate(runAudit), so runAudit must
// stay self-contained: it may not refer to anything outside its own body.
//
// Finding kinds. Kinds in FAILING_KINDS make print.mjs exit non-zero:
//   overflow        an element (not inside <pre>) is wider than its box
//   narrow-cell     a td/th narrower than 48 px that holds more than 4 non-space characters
//   cjk-single-line a td/th with more than 3 lines that each hold one CJK character
//   image-overflow  an image wider than the content box
//   external-url    an http:// or https:// string in the document

export const FAILING_KINDS = new Set(['overflow', 'narrow-cell', 'cjk-single-line']);

// Returns [{ kind, detail }].
export function runAudit() {
  const findings = [];
  const cjk = /\p{Script=Han}/u;
  const label = (el) => {
    const tag = el.tagName.toLowerCase();
    const text = el.textContent.replace(/\s+/g, ' ').trim();
    return `${tag} "${text.slice(0, 24)}"`;
  };
  const inPre = (el) => el.closest('pre') !== null;

  for (const el of document.querySelectorAll('body *')) {
    if (inPre(el) || el.tagName === 'PRE' || el.clientWidth === 0) continue;
    if (el.scrollWidth > el.clientWidth + 1) {
      findings.push({ kind: 'overflow', detail: `${label(el)} scrollWidth ${el.scrollWidth} > clientWidth ${el.clientWidth}` });
    }
  }

  for (const cell of document.querySelectorAll('td, th')) {
    const width = cell.getBoundingClientRect().width;
    const chars = cell.textContent.replace(/\s+/g, '').length;
    if (width < 48 && chars > 4) {
      findings.push({ kind: 'narrow-cell', detail: `${label(cell)} is ${width.toFixed(0)} px wide with ${chars} characters` });
    }
    // Group the rendered glyph boxes of the cell into visual lines.
    const lines = [];
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (let i = 0; i < node.data.length; i += 1) {
        if (/\s/.test(node.data[i])) continue;
        const range = document.createRange();
        range.setStart(node, i);
        range.setEnd(node, i + 1);
        const rect = range.getBoundingClientRect();
        if (rect.width === 0 && rect.height === 0) continue;
        const mid = (rect.top + rect.bottom) / 2;
        let line = lines.find((l) => Math.abs(l.mid - mid) < rect.height / 2 + 1);
        if (!line) {
          line = { mid, chars: [] };
          lines.push(line);
        }
        line.chars.push(node.data[i]);
      }
    }
    const singles = lines.filter((l) => l.chars.length === 1 && cjk.test(l.chars[0])).length;
    if (singles > 3) {
      findings.push({ kind: 'cjk-single-line', detail: `${label(cell)} has ${singles} lines holding one CJK character` });
    }
  }

  const content = document.querySelector('main');
  const limit = content ? content.getBoundingClientRect().width : document.documentElement.clientWidth;
  for (const img of document.querySelectorAll('img')) {
    const width = img.getBoundingClientRect().width;
    if (width > limit + 1) {
      findings.push({ kind: 'image-overflow', detail: `img ${width.toFixed(0)} px > content box ${limit.toFixed(0)} px` });
    }
  }

  if (/https?:\/\//i.test(document.documentElement.outerHTML)) {
    findings.push({ kind: 'external-url', detail: 'http:// or https:// found in the document' });
  }
  return findings;
}
