'use strict';

// Shared helpers for app.js: DOM builders, date and status text, and file reading.
// index.html loads this file before app.js. Classic scripts share one global scope.

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];
const STATUS_TEXT = { confirmed: '已確認', waitlist: '候補' };
const SOURCE_TEXT = { web: '線上', captain: '隊長代報', paper: '紙本匯入' };

const $ = (id) => document.getElementById(id);

// Creates an element. Text goes in through text nodes only.
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs || {})) {
    if (val === null || val === undefined || val === false) continue;
    if (key === 'class') el.className = val;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), val);
    else if (key === 'value' || key === 'checked') el[key] = val;
    else el.setAttribute(key, val === true ? '' : String(val));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

const tr = (...cells) => h('tr', null, cells.map((c) => h('td', null, c)));

// Builds a region with one table. `foot` (tfoot) and `extra` (more tbody elements)
// are appended after the main tbody, in that order.
function table(label, headers, rows, foot, extra) {
  const body = rows.length ? rows : [h('tr', null, h('td', { colspan: headers.length }, '沒有資料'))];
  return h('div', { class: 'table-wrap', role: 'region', tabindex: '0', 'aria-label': label },
    h('table', null,
      h('thead', null, h('tr', null, headers.map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', null, body),
      foot || null,
      extra || null));
}

// Parses the date string directly so the weekday does not shift by timezone.
function weekday(dateStr) {
  const [y, m, d] = dateStr.split('-').map(Number);
  return `週${WEEKDAYS[new Date(y, m - 1, d).getDay()]}`;
}

function shiftLabel(s) {
  if (!s || !s.date) return (s && s.id) || '';
  return `${s.date}（${weekday(s.date)}）${s.slot} ${s.post}`;
}

function statusChip(status, position) {
  const ok = status === 'confirmed';
  return h('span', { class: ok ? 'chip chip-ok' : 'chip chip-wait' },
    ok ? '✔ 已報名' : `⏳ 候補第${position}位`);
}

// Shown on a shift that has started. The symbol and text carry the meaning, not the colour.
function endedChip() {
  return h('span', { class: 'chip chip-ended' }, '■ 已結束');
}

function readText(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('無法讀取檔案'));
    reader.readAsText(file, 'utf-8');
  });
}
