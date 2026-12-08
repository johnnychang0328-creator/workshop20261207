'use strict';

const STORAGE_KEY = 'vsched.identity';
const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];
const TABS = [
  ['overview', '總覽'],
  ['volunteers', '志工與停權'],
  ['import', '紙本匯入'],
  ['hours', '時數報表'],
  ['export', '匯出'],
];
const STATUS_TEXT = { confirmed: '已確認', waitlist: '候補' };
const SOURCE_TEXT = { web: '線上', captain: '隊長代報', paper: '紙本匯入' };
const EXPORTS = [
  ['下載總覽', '/api/captain/export/overview.csv', 'overview.csv'],
  ['下載報名名單', '/api/captain/export/signups.csv', 'signups.csv'],
  ['下載時數報表', '/api/captain/export/hours.csv', 'hours.csv'],
];
const PANELS = {
  overview: buildOverview,
  volunteers: buildVolunteers,
  import: buildImport,
  hours: buildHours,
  export: buildExport,
};

const state = {
  meta: null, // {volunteers, roles} from GET /api/identities
  identity: null, // {role, volunteerId?}
  tab: 'overview',
  onlyShort: false,
  hoursMonth: '',
  rosterShiftId: null,
};
let seq = 0; // Newest paint wins; older slow responses are discarded.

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

function table(label, headers, rows, foot) {
  const body = rows.length ? rows : [h('tr', null, h('td', { colspan: headers.length }, '沒有資料'))];
  return h('div', { class: 'table-wrap', role: 'region', tabindex: '0', 'aria-label': label },
    h('table', null,
      h('thead', null, h('tr', null, headers.map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', null, body),
      foot || null));
}

// ---------- Messages and request helpers ----------

function showError(msg) { $('alert').textContent = msg; }
function showNotice(msg) { $('notice').textContent = msg; }
function clearMessages() { showError(''); showNotice(''); }

async function api(method, path, body, opts = {}) {
  const headers = {};
  if (state.identity) {
    headers['X-Role'] = state.identity.role;
    if (state.identity.role === 'volunteer') headers['X-Volunteer-Id'] = state.identity.volunteerId;
  }
  let payload;
  if (opts.raw !== undefined) {
    headers['Content-Type'] = 'text/csv; charset=utf-8';
    payload = opts.raw;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json; charset=utf-8';
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body: payload });
  } catch (err) {
    throw new Error('無法連線到伺服器');
  }
  if (!res.ok) {
    let message = '';
    try { message = (await res.json()).error.message; } catch (err) { message = ''; }
    throw new Error(message || '系統發生錯誤');
  }
  if (opts.blob) return res.blob();
  try { return await res.json(); } catch (err) { throw new Error('系統發生錯誤'); }
}

// Runs fn and shows any error in the alert region.
async function guard(fn) {
  try {
    return await fn();
  } catch (err) {
    showError(err.message || '系統發生錯誤');
    return undefined;
  }
}

// User action: clears old messages, disables buttons while in flight.
async function run(fn) {
  clearMessages();
  const buttons = [...$('main').querySelectorAll('button:not([disabled])')];
  buttons.forEach((b) => { b.disabled = true; });
  try {
    return await guard(fn);
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
}

function loadingNode() { return h('p', { class: 'loading' }, '載入中…'); }

// Replaces container content with build() output unless a newer paint started.
async function paint(container, build) {
  const token = ++seq;
  container.replaceChildren(loadingNode());
  try {
    const nodes = [await build()].flat().filter(Boolean);
    if (token === seq) container.replaceChildren(...nodes);
  } catch (err) {
    if (token === seq) container.replaceChildren();
    throw err;
  }
}

function loadPanel(name, arg) {
  return guard(() => paint($(`panel-${name}`), () => PANELS[name](arg)));
}

function refreshCurrent() {
  if (state.identity.role === 'captain') return loadPanel(state.tab);
  return guard(() => paint($('main'), buildVolunteerView));
}

// ---------- Date and text helpers ----------

// Parses the date string directly so the weekday does not shift by timezone.
function weekday(dateStr) {
  const [y, m, d] = dateStr.split('-').map(Number);
  return `週${WEEKDAYS[new Date(y, m - 1, d).getDay()]}`;
}

function shiftLabel(s) {
  if (!s || !s.date) return (s && s.id) || '';
  return `${s.date}（${weekday(s.date)}）${s.slot} ${s.post}`;
}

function stateText(s) {
  if (s.state === 'short') return `⚠ 缺 ${s.shortage} 人`;
  if (s.state === 'full') return '● 額滿';
  return '✔ 正常';
}

function statusChip(status, position) {
  const ok = status === 'confirmed';
  return h('span', { class: ok ? 'chip chip-ok' : 'chip chip-wait' },
    ok ? '✔ 已報名' : `⏳ 候補第${position}位`);
}

// ---------- Identity ----------

function identityValue(identity) {
  if (!identity) return '';
  return identity.role === 'captain' ? 'role:captain' : `vol:${identity.volunteerId}`;
}

function parseIdentityValue(value) {
  if (value === 'role:captain') return { role: 'captain' };
  if (value.startsWith('vol:')) return { role: 'volunteer', volunteerId: value.slice(4) };
  return null;
}

function readSavedIdentity() {
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
  } catch (err) {
    saved = null;
  }
  if (!saved || typeof saved !== 'object') return null;
  if (saved.role === 'captain') return { role: 'captain' };
  if (saved.role === 'volunteer' && state.meta.volunteers.some((v) => v.id === saved.volunteerId)) {
    return { role: 'volunteer', volunteerId: saved.volunteerId };
  }
  return null;
}

function onIdentityChange(event) {
  state.identity = parseIdentityValue(event.target.value);
  state.tab = 'overview';
  state.rosterShiftId = null;
  try {
    if (state.identity) localStorage.setItem(STORAGE_KEY, JSON.stringify(state.identity));
    else localStorage.removeItem(STORAGE_KEY);
  } catch (err) {
    // Storage unavailable: the choice still applies for this page load.
  }
  clearMessages();
  render();
}

// ---------- Top-level rendering ----------

function render() {
  if (!state.identity) {
    $('main').replaceChildren(h('p', { class: 'prompt' }, '請先選擇身分'));
    return;
  }
  if (state.identity.role === 'captain') renderCaptainShell();
  else guard(() => paint($('main'), buildVolunteerView));
}

function renderCaptainShell() {
  const tabList = h('div', { class: 'tabs', role: 'tablist', 'aria-label': '隊長功能', onkeydown: onTabKey },
    TABS.map(([key, label]) => h('button', {
      type: 'button',
      role: 'tab',
      id: `tab-${key}`,
      class: 'tab',
      'aria-controls': `panel-${key}`,
      'aria-selected': String(key === state.tab),
      tabindex: key === state.tab ? '0' : '-1',
      onclick: () => selectTab(key),
    }, label)));
  const panels = TABS.map(([key]) => h('section', {
    role: 'tabpanel',
    id: `panel-${key}`,
    class: 'panel',
    'aria-labelledby': `tab-${key}`,
    hidden: key !== state.tab,
  }));
  $('main').replaceChildren(tabList, ...panels);
  loadPanel(state.tab);
}

function selectTab(key) {
  state.tab = key;
  for (const [k] of TABS) {
    const btn = $(`tab-${k}`);
    btn.setAttribute('aria-selected', String(k === key));
    btn.tabIndex = k === key ? 0 : -1;
    $(`panel-${k}`).hidden = k !== key;
  }
  loadPanel(key);
}

function onTabKey(event) {
  const keys = TABS.map(([k]) => k);
  const idx = keys.indexOf(state.tab);
  let next = null;
  if (event.key === 'ArrowRight') next = keys[(idx + 1) % keys.length];
  else if (event.key === 'ArrowLeft') next = keys[(idx - 1 + keys.length) % keys.length];
  if (!next) return;
  event.preventDefault();
  selectTab(next);
  $(`tab-${next}`).focus();
}

// ---------- Volunteer view ----------

async function buildVolunteerView() {
  const [shiftData, mineData] = await Promise.all([api('GET', '/api/shifts'), api('GET', '/api/my/signups')]);
  return [
    h('section', { class: 'block', 'aria-labelledby': 'h-shifts' },
      h('h2', { id: 'h-shifts' }, '可報名班別'),
      groupByDate(shiftData.shifts || [], mineData.signups || [])),
    h('section', { class: 'block', 'aria-labelledby': 'h-mine' },
      h('h2', { id: 'h-mine' }, '我的報名'),
      mineList(mineData.signups || [])),
  ];
}

function groupByDate(items, mine) {
  const groups = new Map();
  for (const item of items) {
    if (!groups.has(item.date)) groups.set(item.date, []);
    groups.get(item.date).push(item);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, list]) => h('div', { class: 'date-group' },
      h('h3', null, `${date}（${weekday(date)}）`),
      h('div', { class: 'cards' }, list.map((s) => shiftCard(s, mine)))));
}

// The volunteer's active signup for another shift on the same date and slot, if any.
function conflictFor(shift, mine) {
  return mine.find((x) => x.shift.id !== shift.id && x.shift.date === shift.date && x.shift.slot === shift.slot);
}

function shiftCard(s, mine) {
  const my = s.my;
  const full = s.confirmed >= s.capacity;
  const clash = my ? undefined : conflictFor(s, mine);
  const reason = clash && `同一時段已報名「${clash.shift.post}」，請先取消該班別`;
  const action = my
    ? h('button', { type: 'button', class: 'btn danger', onclick: () => run(() => cancelSignup(my.signup_id)) },
      my.status === 'confirmed' ? '取消' : '取消候補')
    : h('button', { type: 'button', class: 'btn primary', disabled: Boolean(clash), title: reason,
      onclick: () => run(() => signUp(s.id)) }, full ? '排候補' : '報名');
  return h('article', { class: 'card' },
    h('h4', null, `${s.slot}　${s.post}`),
    h('p', null, `已報 ${s.confirmed}/${s.capacity}`),
    h('p', null, full ? '已額滿，可排候補' : `剩餘 ${s.open_seats} 席`),
    h('p', { class: 'muted' }, `候補 ${s.waitlist} 人`),
    h('div', { class: 'chips' },
      my && statusChip(my.status, my.position),
      !my && full && h('span', { class: 'chip chip-full' }, '● 額滿'),
      clash && h('span', { class: 'chip chip-clash' }, '✖ 時段衝突不可報')),
    clash ? h('p', { class: 'conflict-note' }, reason) : null,
    action);
}

function mineList(list) {
  if (!list.length) return h('p', { class: 'muted' }, '目前沒有有效報名。');
  const sorted = [...list].sort((a, b) =>
    a.shift.date.localeCompare(b.shift.date) || a.shift.slot.localeCompare(b.shift.slot));
  return h('ul', { class: 'plain-list' }, sorted.map((x) =>
    h('li', null, `${shiftLabel(x.shift)}　`, statusChip(x.status, x.position))));
}

async function signUp(shiftId) {
  const res = await api('POST', '/api/signups', {
    volunteer_id: state.identity.volunteerId,
    shift_id: shiftId,
  });
  showNotice(res.status === 'confirmed' ? '報名成功' : `已排入候補第${res.position}位`);
  await refreshCurrent();
}

async function cancelSignup(signupId) {
  const res = await api('POST', `/api/signups/${encodeURIComponent(signupId)}/cancel`);
  if (state.identity.role === 'captain' && res.promoted) {
    showNotice(`已遞補：${res.promoted.name}`);
  } else {
    showNotice('已取消報名');
  }
  await refreshCurrent();
}

// ---------- Captain: overview ----------

async function buildOverview() {
  const query = state.onlyShort ? '?only_short=1' : '';
  const [ov, shiftData] = await Promise.all([
    api('GET', `/api/captain/overview${query}`),
    api('GET', '/api/shifts'),
  ]);
  const summary = ov.summary || {};
  const onlyShort = h('input', {
    type: 'checkbox',
    id: 'only-short',
    checked: state.onlyShort,
    onchange: (e) => {
      state.onlyShort = e.target.checked;
      loadPanel('overview');
    },
  });
  const rows = (ov.shifts || []).map((s) => h('tr', { class: s.state === 'short' ? 'row-short' : null },
    h('td', null, `${s.date}（${weekday(s.date)}）`),
    h('td', null, s.slot),
    h('td', null, s.post),
    h('td', null, `${s.confirmed}/${s.capacity}`),
    h('td', null, s.waitlist),
    h('td', null, stateText(s)),
    h('td', null, h('button', {
      type: 'button',
      class: 'btn',
      'aria-label': `查看名單：${shiftLabel(s)}`,
      onclick: () => {
        state.rosterShiftId = s.id;
        run(() => loadPanel('overview'));
      },
    }, '名單'))));
  return [
    h('section', { class: 'block', 'aria-labelledby': 'h-overview' },
      h('h3', { id: 'h-overview' }, '班別總覽'),
      h('ul', { class: 'summary', 'aria-label': '班別狀態摘要' },
        h('li', null, `⚠ 人手不足 ${summary.short ?? 0} 班`),
        h('li', null, `✔ 正常 ${summary.ok ?? 0} 班`),
        h('li', null, `● 額滿 ${summary.full ?? 0} 班`)),
      h('label', { class: 'check' }, onlyShort, ' 只看人手不足'),
      table('班別明細', ['日期', '班別', '崗位', '已確認/容量', '候補', '狀態', '操作'], rows)),
    state.rosterShiftId ? await buildRoster(state.rosterShiftId) : null,
    h('section', { class: 'block', 'aria-labelledby': 'h-suspended' },
      h('h3', { id: 'h-suspended' }, '停權者的有效報名'),
      suspendedList(ov.suspended_signups || [])),
    proxyForm(shiftData.shifts || []),
  ];
}

async function buildRoster(shiftId) {
  const r = await api('GET', `/api/captain/shifts/${encodeURIComponent(shiftId)}/roster`);
  const confirmed = (r.confirmed || []).map((e) => tr(
    e.volunteer_id, e.name, e.team, SOURCE_TEXT[e.source] || e.source, e.created_at,
    rosterCancel(e.signup_id, e.name, '取消報名')));
  const waitlist = (r.waitlist || []).map((e) => tr(
    e.position, e.volunteer_id, e.name, e.team, e.created_at,
    rosterCancel(e.signup_id, e.name, '取消候補')));
  return h('section', { class: 'block', 'aria-labelledby': 'h-roster' },
    h('div', { class: 'row-between' },
      h('h3', { id: 'h-roster' }, `名單：${shiftLabel(r.shift)}`),
      h('button', {
        type: 'button',
        class: 'btn',
        onclick: () => {
          state.rosterShiftId = null;
          run(() => loadPanel('overview'));
        },
      }, '關閉名單')),
    h('h4', null, '已確認'),
    table('已確認名單', ['志工編號', '姓名', '隊別', '來源', '報名時間', '操作'], confirmed),
    h('h4', null, '候補'),
    table('候補名單', ['順位', '志工編號', '姓名', '隊別', '報名時間', '操作'], waitlist));
}

function rosterCancel(signupId, name, label) {
  return h('button', {
    type: 'button',
    class: 'btn danger',
    'aria-label': `${label}：${name}`,
    onclick: () => run(() => cancelSignup(signupId)),
  }, label);
}

function suspendedList(items) {
  if (!items.length) return h('p', { class: 'muted' }, '目前沒有停權者的有效報名。');
  return h('ul', { class: 'plain-list' }, items.map((x) =>
    h('li', null,
      `${x.name}（${x.volunteer_id}）　班別編號 ${x.shift_id}　${STATUS_TEXT[x.status] || x.status}　`,
      h('span', { class: 'chip chip-warn' }, '⚠ 已停權'))));
}

function proxyForm(shifts) {
  const volSelect = h('select', { id: 'proxy-volunteer' },
    h('option', { value: '' }, '請選擇志工'),
    state.meta.volunteers.map((v) => h('option', { value: v.id }, `${v.name}（${v.id}）`)));
  const shiftSelect = h('select', { id: 'proxy-shift' },
    h('option', { value: '' }, '請選擇班別'),
    shifts.map((s) => h('option', { value: s.id },
      `${shiftLabel(s)}　${s.open_seats > 0 ? `剩餘 ${s.open_seats} 席` : '額滿，將排候補'}`)));
  return h('section', { class: 'block', 'aria-labelledby': 'h-proxy' },
    h('h3', { id: 'h-proxy' }, '代為報名'),
    h('form', {
      class: 'form',
      onsubmit: (e) => {
        e.preventDefault();
        run(() => proxySignUp(volSelect.value, shiftSelect.value));
      },
    },
      h('div', { class: 'field' }, h('label', { for: 'proxy-volunteer' }, '志工'), volSelect),
      h('div', { class: 'field' }, h('label', { for: 'proxy-shift' }, '班別'), shiftSelect),
      h('div', { class: 'btn-row' }, h('button', { type: 'submit', class: 'btn primary' }, '送出報名'))));
}

async function proxySignUp(volunteerId, shiftId) {
  if (!volunteerId || !shiftId) {
    showError('請選擇志工與班別');
    return;
  }
  const res = await api('POST', '/api/signups', { volunteer_id: volunteerId, shift_id: shiftId });
  showNotice(res.status === 'confirmed' ? '代為報名成功' : `已排入候補第${res.position}位`);
  await refreshCurrent();
}

// ---------- Captain: volunteers and suspensions ----------

async function buildVolunteers() {
  const r = await api('GET', '/api/captain/volunteers');
  const rows = (r.volunteers || []).map(volunteerRow);
  return h('section', { class: 'block', 'aria-labelledby': 'h-vol' },
    h('h3', { id: 'h-vol' }, '志工名單與停權狀態'),
    table('志工名單', ['編號', '姓名', '隊別', '狀態', '缺席次數', '操作'], rows));
}

function volunteerRow(v) {
  const suspended = Boolean(v.suspended);
  const status = suspended
    ? h('span', { class: 'chip chip-warn' }, '⚠ 停權中')
    : h('span', { class: 'chip chip-ok' }, v.lift ? '✔ 已解除停權' : '✔ 正常');
  const absences = suspended && (v.absences || []).length
    ? h('ul', { class: 'plain-list' }, v.absences.map((a) =>
      h('li', null, `缺席：${a.date}（${weekday(a.date)}）${a.slot}`)))
    : null;
  const lift = v.lift
    ? h('p', { class: 'muted' }, `最近解除：${v.lift.reason}（${v.lift.lifted_by}，${v.lift.lifted_at}）`)
    : null;
  return tr(
    v.id,
    v.name,
    v.team,
    h('div', null, status, absences, lift),
    v.absence_count,
    suspended ? liftControls(v) : null);
}

function liftControls(v) {
  const id = `lift-reason-${v.id}`;
  const textarea = h('textarea', { id, rows: 3 });
  const form = h('form', {
    class: 'lift-form',
    hidden: true,
    onsubmit: (e) => {
      e.preventDefault();
      const reason = textarea.value.trim();
      if (!reason) {
        showError('請填寫解除原因');
        return;
      }
      run(() => liftSuspension(v, reason));
    },
  },
    h('div', { class: 'field' }, h('label', { for: id }, '解除原因（必填）'), textarea),
    h('div', { class: 'btn-row' },
      h('button', { type: 'submit', class: 'btn primary' }, '確認解除'),
      h('button', {
        type: 'button',
        class: 'btn',
        onclick: () => {
          form.hidden = true;
          toggle.setAttribute('aria-expanded', 'false');
          toggle.focus();
        },
      }, '取消')));
  const toggle = h('button', {
    type: 'button',
    class: 'btn',
    'aria-expanded': 'false',
    onclick: () => {
      form.hidden = !form.hidden;
      toggle.setAttribute('aria-expanded', String(!form.hidden));
      if (!form.hidden) textarea.focus();
    },
  }, '解除停權');
  return h('div', null, toggle, form);
}

async function liftSuspension(v, reason) {
  await api('POST', `/api/captain/suspensions/${encodeURIComponent(v.id)}/lift`, { reason });
  showNotice(`已解除停權：${v.name}`);
  await refreshCurrent();
}

// ---------- Captain: paper import ----------

function readText(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('無法讀取檔案'));
    reader.readAsText(file, 'utf-8');
  });
}

async function importFile(input) {
  const file = input.files && input.files[0];
  if (!file) throw new Error('請先選擇 CSV 檔案');
  const text = (await readText(file)).replace(/^\uFEFF/, '');
  const res = await api('POST', '/api/captain/import/paper', undefined, { raw: text });
  showNotice(`匯入完成：成功 ${res.accepted} 筆，拒絕 ${(res.rejected || []).length} 筆`);
  await loadPanel('import', res);
}

async function importSample() {
  const res = await api('POST', '/api/captain/import/paper/sample');
  showNotice(`示範資料匯入完成：成功 ${res.accepted} 筆，拒絕 ${(res.rejected || []).length} 筆`);
  await loadPanel('import', res);
}

async function buildImport(result) {
  const [issues, history] = await Promise.all([
    api('GET', '/api/captain/data-issues'),
    api('GET', '/api/captain/import/history'),
  ]);
  const fileInput = h('input', { type: 'file', id: 'csv-file', accept: '.csv,text/csv' });
  return [
    h('section', { class: 'block', 'aria-labelledby': 'h-import' },
      h('h3', { id: 'h-import' }, '紙本報名匯入'),
      h('div', { class: 'field' }, h('label', { for: 'csv-file' }, '選擇 CSV 檔案（UTF-8）'), fileInput),
      h('div', { class: 'btn-row' },
        h('button', { type: 'button', class: 'btn primary', onclick: () => run(() => importFile(fileInput)) }, '上傳匯入'),
        h('button', { type: 'button', class: 'btn', onclick: () => run(importSample) }, '匯入示範資料'))),
    result ? importResult(result) : null,
    h('section', { class: 'block', 'aria-labelledby': 'h-issues' },
      h('h3', { id: 'h-issues' }, '資料異常紀錄'),
      table('資料異常紀錄', ['編號', '來源', '參照', '類型', '說明', '時間'],
        (issues.issues || []).map((x) => tr(x.id, x.source, x.ref, x.kind, x.detail, x.created_at)))),
    h('section', { class: 'block', 'aria-labelledby': 'h-history' },
      h('h3', { id: 'h-history' }, '匯入歷史'),
      table('匯入歷史', ['編號', '匯入時間', '匯入者', '總列數', '成功', '拒絕'],
        (history.imports || []).map((x) => tr(x.id, x.imported_at, x.imported_by, x.total, x.accepted, x.rejected)))),
  ];
}

function importResult(res) {
  const rejected = res.rejected || [];
  const counts = [
    ['總列數', res.total],
    ['成功', res.accepted],
    ['確認', res.confirmed],
    ['候補', res.waitlist],
    ['拒絕', rejected.length],
  ];
  return h('section', { class: 'block', 'aria-labelledby': 'h-result' },
    h('h3', { id: 'h-result' }, '匯入結果'),
    h('dl', { class: 'counts' }, counts.map(([label, value]) =>
      h('div', { class: 'count' }, h('dt', null, label), h('dd', null, String(value ?? 0))))),
    h('h4', null, '拒絕的列'),
    table('拒絕的列', ['列號', '志工編號', '班別編號', '原因代碼', '說明'],
      rejected.map((r) => tr(r.row, r.volunteer_id, r.shift_id, r.code, r.message))));
}

// ---------- Captain: hours ----------

async function buildHours() {
  const query = state.hoursMonth ? `?month=${encodeURIComponent(state.hoursMonth)}` : '';
  const r = await api('GET', `/api/captain/hours${query}`);
  const t = r.totals || {};
  const monthInput = h('input', { type: 'month', id: 'hours-month', value: state.hoursMonth });
  const form = h('form', {
    class: 'form-inline',
    onsubmit: (e) => {
      e.preventDefault();
      state.hoursMonth = monthInput.value;
      run(() => loadPanel('hours'));
    },
  },
    h('div', { class: 'field' }, h('label', { for: 'hours-month' }, '月份（留空為全部）'), monthInput),
    h('button', { type: 'submit', class: 'btn primary' }, '查詢'));
  const rows = (r.rows || []).map((x) => tr(x.volunteer_id, x.name, x.team, x.attended, x.absent, x.hours));
  const foot = h('tfoot', null, h('tr', null,
    h('th', { scope: 'row', colspan: 3 }, '合計'),
    h('td', null, t.attended ?? 0),
    h('td', null, t.absent ?? 0),
    h('td', null, t.hours ?? 0)));
  return h('section', { class: 'block', 'aria-labelledby': 'h-hours' },
    h('h3', { id: 'h-hours' }, '時數報表'),
    form,
    table('時數報表', ['志工編號', '姓名', '隊別', '出席次數', '缺席次數', '服務時數'], rows, foot));
}

// ---------- Captain: export ----------

function buildExport() {
  return h('section', { class: 'block', 'aria-labelledby': 'h-export' },
    h('h3', { id: 'h-export' }, '匯出 CSV'),
    h('p', { class: 'muted' }, '檔案會存到瀏覽器的下載位置。'),
    h('div', { class: 'btn-row' }, EXPORTS.map(([label, path, filename]) =>
      h('button', { type: 'button', class: 'btn', onclick: () => run(() => exportCsv(path, filename)) }, label))));
}

async function exportCsv(path, filename) {
  const blob = await api('GET', path, undefined, { blob: true });
  const url = URL.createObjectURL(blob);
  const link = h('a', { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showNotice(`已下載 ${filename}`);
}

// ---------- Volunteer and captain start-up ----------

async function init() {
  $('identity').addEventListener('change', onIdentityChange);
  try {
    state.meta = await api('GET', '/api/identities');
  } catch (err) {
    showError(err.message || '系統發生錯誤');
    render();
    return;
  }
  const options = [h('option', { value: '' }, '請選擇身分'), h('option', { value: 'role:captain' }, '隊長')];
  for (const v of state.meta.volunteers || []) {
    options.push(h('option', { value: `vol:${v.id}` }, `${v.name}（${v.id}）`));
  }
  const select = $('identity');
  select.replaceChildren(...options);
  state.identity = readSavedIdentity();
  select.value = identityValue(state.identity);
  render();
}

init();
