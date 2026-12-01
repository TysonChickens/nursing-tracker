const state = {
  tab: 'dashboard',
  programs: [],
  statuses: [],
  documents: [],
  catalog: [],
  catalogSel: null,
  dash: null,
  filters: { q: '', status: '', sort: 'deadline' },
  detailId: null,
  detailTab: 'overview',
  cal: null,
};

const REQ_STATUSES = ['Needed', 'In Progress', 'Completed', 'Waived', 'N/A'];
const LOR_STATUSES = ['Not Requested', 'Requested', 'Agreed', 'Submitted'];
const DOC_TYPES = ['Personal Statement', 'Essay', 'Resume/CV', 'Transcript', 'Test Scores', 'Certification', 'Immunization Records', 'Other'];
const DOC_STATUSES = ['Draft', 'In Progress', 'Ready', 'Submitted', 'Final', 'Current', 'Expired'];
const PROGRAM_TYPES = ['BSN', 'ABSN', 'MSN', 'DNP', 'ADN', 'Other'];
const REQ_CATEGORIES = ['Prerequisite', 'Entrance exam', 'Essay', 'LOR', 'Transcript', 'Certification', 'Immunization', 'Fee', 'Other'];
const DOC_ICONS = {
  'Personal Statement': '📝', 'Essay': '📝', 'Resume/CV': '📄', 'Transcript': '🎓',
  'Test Scores': '📊', 'Certification': '🪪', 'Immunization Records': '💉', 'Other': '📎',
};

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function daysUntil(dateStr) {
  if (!dateStr) return null;
  const a = new Date(dateStr + 'T00:00:00');
  const b = new Date(todayStr() + 'T00:00:00');
  return Math.round((a - b) / 86400000);
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const MONTHS_SHORT = MONTHS.map((m) => m.slice(0, 3));

function fmtDate(d) {
  if (!d) return '—';
  const [y, m, day] = d.split('-');
  return `${MONTHS_SHORT[+m - 1]} ${+day}, ${y}`;
}

function fmtTime(iso) {
  const d = new Date(iso);
  return `${MONTHS_SHORT[d.getMonth()]} ${d.getDate()}, ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

function urgency(dateStr) {
  const n = daysUntil(dateStr);
  if (n === null) return { cls: 'urg-none', label: 'No deadline' };
  if (n < 0) return { cls: 'urg-overdue', label: `Overdue ${-n}d` };
  if (n === 0) return { cls: 'urg-overdue', label: 'Due today' };
  if (n <= 3) return { cls: 'urg-critical', label: `${n}d left` };
  if (n <= 7) return { cls: 'urg-soon', label: `${n}d left` };
  if (n <= 30) return { cls: 'urg-month', label: `${n}d left` };
  return { cls: 'urg-later', label: `${n}d left` };
}

function statusClass(s) {
  const k = String(s || '').toLowerCase();
  if (k === 'accepted') return 'st-accepted';
  if (k === 'rejected') return 'st-rejected';
  if (k === 'waitlisted') return 'st-waitlist';
  if (k === 'interview') return 'st-interview';
  if (k === 'submitted') return 'st-submitted';
  if (k === 'under review') return 'st-review';
  if (k === 'in progress') return 'st-progress';
  if (k === 'requirements met') return 'st-reqmet';
  return 'st-default';
}

function stars(p) {
  return '★'.repeat(p) + '<span class="muted">' + '★'.repeat(3 - p) + '</span>';
}

async function api(path, opts = {}) {
  const { method = 'GET', body, raw, headers = {} } = opts;
  const init = { method, headers: { ...headers } };
  if (raw !== undefined) init.body = raw;
  else if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).error || msg; } catch { /* keep */ }
    throw new Error(msg);
  }
  const ct = res.headers.get('content-type') || '';
  return ct.includes('json') ? res.json() : res;
}

function toast(msg, isError = false) {
  const el = document.createElement('div');
  el.className = 'toast' + (isError ? ' error' : '');
  el.textContent = msg;
  $('#toast-root').appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function openModal(html) {
  $('#modal').innerHTML = html;
  $('#modal-root').classList.remove('hidden');
}
function closeModal() {
  $('#modal-root').classList.add('hidden');
  $('#modal').innerHTML = '';
  state.detailId = null;
}

async function loadPrograms() {
  state.programs = await api('/api/programs?sort=deadline');
}
async function loadStatuses() {
  const s = await api('/api/statuses');
  state.statuses = s.program;
}
async function loadDocuments() {
  state.documents = await api('/api/documents');
}
async function loadCatalog() {
  state.catalog = await api('/api/catalog?limit=500');
}
async function loadDashboard() {
  state.dash = await api('/api/dashboard');
}

async function reloadAll() {
  await Promise.all([loadPrograms(), loadStatuses(), loadDocuments(), loadDashboard(), loadCatalog()]);
}

function statusSelect(current, id, cls = '') {
  const opts = state.statuses.map((s) => `<option value="${esc(s)}" ${s === current ? 'selected' : ''}>${esc(s)}</option>`).join('');
  return `<select class="${cls}" data-status-select="${id}">${opts}</select>`;
}

function prioritySelect(current) {
  return `<select name="priority">
    <option value="1" ${current === 1 ? 'selected' : ''}>★★★ High</option>
    <option value="2" ${current === 2 ? 'selected' : ''}>★★☆ Medium</option>
    <option value="3" ${current === 3 ? 'selected' : ''}>★☆☆ Low</option>
  </select>`;
}

function programFormHtml(p = {}) {
  const statusOpts = state.statuses.map((s) => `<option value="${esc(s)}" ${s === (p.status || 'Not Started') ? 'selected' : ''}>${esc(s)}</option>`).join('');
  const typeOpts = PROGRAM_TYPES.map((t) => `<option value="${t}" ${t === p.program_type ? 'selected' : ''}>${t}</option>`).join('');
  return `
  <form id="program-form" class="form-grid">
    <div class="field full"><label>School / Program name *</label><input name="school" required value="${esc(p.school || '')}" placeholder="e.g. Seattle University"></div>
    <div class="field"><label>Program type</label><select name="program_type"><option value="">—</option>${typeOpts}</select></div>
    <div class="field"><label>Location</label><input name="location" value="${esc(p.location || '')}" placeholder="City, ST"></div>
    <div class="field"><label>Application URL</label><input name="url" type="url" value="${esc(p.url || '')}" placeholder="https://…"></div>
    <div class="field"><label>Deadline</label><input name="deadline" type="date" value="${esc(p.deadline || '')}"></div>
    <div class="field"><label>Status</label><select name="status">${statusOpts}</select></div>
    <div class="field"><label>Priority</label>${prioritySelect(p.priority || 2)}</div>
    <div class="field"><label>Cumulative GPA</label><input name="gpa" value="${esc(p.gpa || '')}" placeholder="3.8"></div>
    <div class="field"><label>Test score (TEAS/HESI)</label><input name="test_score" value="${esc(p.test_score || '')}" placeholder="TEAS 88"></div>
    <div class="field"><label>Date applied</label><input name="applied_date" type="date" value="${esc(p.applied_date || '')}"></div>
    <div class="field"><label>Decision date</label><input name="decision_date" type="date" value="${esc(p.decision_date || '')}"></div>
    <div class="field full"><label>Notes</label><textarea name="notes">${esc(p.notes || '')}</textarea></div>
  </form>`;
}

function collectProgramForm(form) {
  const fd = new FormData(form);
  const out = {};
  for (const [k, v] of fd.entries()) {
    if (k === 'priority') out[k] = Number(v);
    else out[k] = String(v).trim();
  }
  return out;
}

async function saveProgramForm(id) {
  const form = $('#program-form');
  const data = collectProgramForm(form);
  try {
    if (!id && state.catalogSel) {
      const mk = $('#make-checklist');
      await api('/api/programs/from-catalog', { method: 'POST', body: { catalog_id: state.catalogSel.id, ...data, make_checklist: mk ? mk.checked : true } });
    } else if (id) await api(`/api/programs/${id}`, { method: 'PATCH', body: data });
    else await api('/api/programs', { method: 'POST', body: data });
    toast(id ? 'Program saved' : 'Program added');
    closeModal();
    await reloadAll();
    render();
  } catch (e) {
    toast(e.message, true);
  }
}

function wireCatalogSearch() {
  const inp = $('#catalog-q');
  if (!inp) return;
  let timer = null;
  inp.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const qv = inp.value.trim();
      const box = $('#catalog-results');
      if (qv.length < 2) { box.innerHTML = ''; return; }
      try {
        const res = await api('/api/catalog?q=' + encodeURIComponent(qv));
        box.innerHTML = res.length
          ? res.map((r) => `<button type="button" class="btn small secondary" style="margin:2px;" data-cat="${r.id}">${esc(r.name)} <span class="muted">— ${esc(r.program_types)} · ${esc(r.location)}</span></button>`).join('')
          : '<div class="muted" style="font-size:12px;">No match in the directory — add it manually below, or add it to the directory from the Data tab.</div>';
        $$('#catalog-results [data-cat]').forEach((b) => b.addEventListener('click', () => selectCatalog(Number(b.dataset.cat))));
      } catch (e) { toast(e.message, true); }
    }, 250);
  });
}

async function selectCatalog(id) {
  try {
    const cat = await api('/api/catalog/' + id);
    state.catalogSel = cat;
    const form = $('#program-form');
    form.school.value = cat.name;
    const types = (cat.program_types || '').split('/').map((s) => s.trim()).filter(Boolean);
    if (types.length) {
      const sel = form.program_type;
      if (![...sel.options].some((o) => o.value === types[0])) {
        const o = document.createElement('option');
        o.value = types[0];
        o.textContent = types[0];
        sel.appendChild(o);
      }
      sel.value = types[0];
    }
    form.location.value = cat.location || '';
    form.url.value = cat.url || '';
    if (cat.app_closes && !form.deadline.value) form.deadline.value = cat.app_closes;
    const bits = [];
    if (cat.exam) bits.push('Entrance exam: ' + cat.exam);
    if (cat.lors_required) bits.push(cat.lors_required + ' letters of recommendation');
    if (cat.essay) bits.push('Essay / personal statement required');
    const windowBits = [];
    if (cat.app_opens) windowBits.push('opens ' + cat.app_opens);
    if (cat.app_closes) windowBits.push('closes ' + cat.app_closes);
    if (windowBits.length) bits.push('Application window: ' + windowBits.join(', '));
    if (cat.fee) bits.push('Application fee: ' + cat.fee);
    if (cat.notes) bits.push(cat.notes);
    bits.push('Auto-filled from directory — verify on the official portal.');
    form.notes.value = bits.join('\n');
    $('#catalog-chip').innerHTML = `<span class="st-pill st-progress">✓ Auto-filled from directory: ${esc(cat.name)}</span>`;
    $('#catalog-results').innerHTML = '';
    $('#catalog-q').value = '';
    toast('Directory entry applied — review before saving');
  } catch (e) { toast(e.message, true); }
}

function openNewProgramModal() {
  state.catalogSel = null;
  openModal(`
    <button class="modal-close" data-close>✕</button>
    <h3>Add nursing program</h3>
    <div class="field full" style="margin-bottom:14px;">
      <label>🔎 Auto-fill from school directory (offline, built-in)</label>
      <div class="flex">
        <input type="text" id="catalog-q" placeholder="Type a school name… e.g. OHSU, OSU, PCC" autocomplete="off" style="flex:1;">
        <button type="button" class="btn small secondary" id="cat-or">🎓 Oregon</button>
      </div>
      <div id="catalog-results" class="mt"></div>
      <div id="catalog-chip" class="mt"></div>
    </div>
    ${programFormHtml()}
    <div class="field full" style="margin-top:10px;">
      <label style="display:flex; gap:8px; align-items:center; font-size:13px; color:var(--text);">
        <input type="checkbox" id="make-checklist" checked style="width:auto;"> Pre-fill requirement checklist from directory entry
      </label>
    </div>
    <div class="form-actions">
      <button class="btn secondary" data-close>Cancel</button>
      <button class="btn" id="save-program">Add program</button>
    </div>
  `);
  wireCatalogSearch();
  const orBtn = $('#cat-or');
  if (orBtn) orBtn.addEventListener('click', () => {
    const inp = $('#catalog-q');
    inp.value = 'or';
    inp.dispatchEvent(new Event('input'));
    inp.focus();
  });
  $('#save-program').addEventListener('click', () => saveProgramForm(null));
}

async function openDetail(id) {
  state.detailId = id;
  state.detailTab = 'overview';
  await renderDetail();
}

async function renderDetail() {
  const p = await api(`/api/programs/${state.detailId}`);
  const tabs = [
    ['overview', `Overview`],
    ['requirements', `Requirements (${p.req_done}/${p.req_total})`],
    ['lors', `Letters of rec (${p.lor_done}/${p.lors.length})`],
    ['notes', `Notes & activity (${p.activity.length})`],
  ];
  const tabBtns = tabs.map(([key, label]) => `<button class="detail-tab ${state.detailTab === key ? 'active' : ''}" data-dtab="${key}">${esc(label)}</button>`).join('');
  const u = urgency(p.deadline);
  openModal(`
    <button class="modal-close" data-close>✕</button>
    <div class="flex" style="justify-content:space-between; align-items:flex-start; gap:10px;">
      <div>
        <h3 style="margin-bottom:2px;">${esc(p.school)}</h3>
        <div class="muted" style="font-size:13px;">${esc([p.program_type, p.location].filter(Boolean).join(' · ')) || '—'}
          ${p.url ? ` · <a href="${esc(p.url)}" target="_blank" rel="noopener">portal ↗</a>` : ''}</div>
      </div>
      <div class="flex" style="gap:8px;">
        <span class="st-pill ${statusClass(p.status)}">${esc(p.status)}</span>
        ${p.deadline ? `<span class="chip ${u.cls}">${esc(fmtDate(p.deadline))} · ${esc(u.label)}</span>` : ''}
        <span class="stars">${stars(p.priority)}</span>
      </div>
    </div>
    <div class="detail-tabs mt">${tabBtns}</div>
    <div id="detail-body"></div>
  `);
  $$('.detail-tab').forEach((b) => b.addEventListener('click', async () => {
    state.detailTab = b.dataset.dtab;
    await renderDetail();
  }));
  const body = $('#detail-body');
  if (state.detailTab === 'overview') body.innerHTML = renderOverviewTab(p);
  else if (state.detailTab === 'requirements') body.innerHTML = renderReqsTab(p);
  else if (state.detailTab === 'lors') body.innerHTML = renderLorsTab(p);
  else body.innerHTML = renderNotesTab(p);
  wireDetail(p);
}

function renderOverviewTab(p) {
  return `${programFormHtml(p)}
  <div class="form-actions">
    <button class="btn danger" id="delete-program">Delete</button>
    <button class="btn secondary" data-close>Close</button>
    <button class="btn" id="save-program">Save changes</button>
  </div>`;
}

function renderReqsTab(p) {
  const pct = p.req_total ? Math.round((p.req_done / p.req_total) * 100) : 0;
  const rows = p.requirements.map((r) => {
    const u = r.due_date ? urgency(r.due_date) : null;
    const reqOpts = REQ_STATUSES.map((s) => `<option ${s === r.status ? 'selected' : ''}>${s}</option>`).join('');
    return `<div class="req-row">
      <div class="grow">
        <strong>${esc(r.label)}</strong> <span class="badge">${esc(r.category)}</span><br>
        <span class="muted" style="font-size:12px;">${esc([r.grade && `Grade: ${r.grade}`, r.term, r.notes].filter(Boolean).join(' · ')) || ''}</span>
      </div>
      ${r.due_date ? `<span class="chip ${u.cls}">${esc(u.label)}</span>` : ''}
      <input type="date" value="${esc(r.due_date)}" data-req-due="${r.id}" title="Due date">
      <input type="text" value="${esc(r.grade)}" data-req-grade="${r.id}" placeholder="Grade" style="width:70px;">
      <select data-req-status="${r.id}">${reqOpts}</select>
      <button class="btn small danger" data-req-del="${r.id}">✕</button>
    </div>`;
  }).join('') || '<div class="empty">No requirements yet — add prerequisites, exams, essays…</div>';
  const catOpts = REQ_CATEGORIES.map((c) => `<option>${c}</option>`).join('');
  return `
    <div class="progress-label" style="margin-bottom:6px;"><span>Checklist progress</span><span>${p.req_done}/${p.req_total} done (${pct}%)</span></div>
    <div class="progress" style="margin-bottom:14px;"><div style="width:${pct}%"></div></div>
    ${rows}
    <form id="add-req" class="form-grid mt">
      <div class="field"><label>New item *</label><input name="label" required placeholder="e.g. Microbiology"></div>
      <div class="field"><label>Category</label><select name="category">${catOpts}</select></div>
      <div class="field"><label>Due date</label><input name="due_date" type="date"></div>
      <div class="field"><label>Notes</label><input name="notes" placeholder="optional"></div>
      <div class="full"><button class="btn small">+ Add requirement</button></div>
    </form>`;
}

function renderLorsTab(p) {
  const rows = p.lors.map((l) => {
    const lorOpts = LOR_STATUSES.map((s) => `<option ${s === l.status ? 'selected' : ''}>${s}</option>`).join('');
    return `<div class="lor-row">
      <div class="grow">
        <strong>${esc(l.name)}</strong> <span class="muted">${esc(l.relationship)}</span><br>
        <span class="muted" style="font-size:12px;">${esc([l.email, l.requested_date && `requested ${fmtDate(l.requested_date)}`, l.submitted_date && `submitted ${fmtDate(l.submitted_date)}`, l.notes].filter(Boolean).join(' · '))}</span>
      </div>
      <select data-lor-status="${l.id}">${lorOpts}</select>
      <button class="btn small danger" data-lor-del="${l.id}">✕</button>
    </div>`;
  }).join('') || '<div class="empty">No recommenders yet.</div>';
  return `
    ${rows}
    <form id="add-lor" class="form-grid mt">
      <div class="field"><label>Name *</label><input name="name" required placeholder="Dr. Jane Smith"></div>
      <div class="field"><label>Relationship</label><input name="relationship" placeholder="Professor, employer…"></div>
      <div class="field"><label>Email</label><input name="email" type="email" placeholder="name@school.edu"></div>
      <div class="field"><label>Requested date</label><input name="requested_date" type="date"></div>
      <div class="full"><button class="btn small">+ Add recommender</button></div>
    </form>`;
}

function renderNotesTab(p) {
  const rows = p.activity.map((n) => `
    <div class="note-row">
      <span class="note-kind ${n.kind}">${n.kind === 'system' ? 'auto' : 'note'}</span>
      <span class="note-body">${esc(n.body)}</span>
      <span class="note-time">${fmtTime(n.created_at)}</span>
      ${n.kind === 'note' ? `<button class="btn small danger" data-note-del="${n.id}">✕</button>` : ''}
    </div>`).join('') || '<div class="empty">No activity yet.</div>';
  return `
    <div style="max-height:260px; overflow-y:auto; margin-bottom:12px;">${rows}</div>
    <form id="add-note">
      <textarea name="body" required placeholder="Add a note… (e.g. emailed admissions office)"></textarea>
      <div class="mt"><button class="btn small">Add note</button></div>
    </form>`;
}

function wireDetail(p) {
  const saveBtn = $('#save-program');
  if (saveBtn) saveBtn.addEventListener('click', () => saveProgramForm(p.id));
  const delBtn = $('#delete-program');
  if (delBtn) delBtn.addEventListener('click', async () => {
    if (!confirm(`Delete "${p.school}" and all its requirements, LORs and notes?`)) return;
    try {
      await api(`/api/programs/${p.id}`, { method: 'DELETE' });
      toast('Program deleted');
      closeModal();
      await reloadAll();
      render();
    } catch (e) { toast(e.message, true); }
  });
  $$('[data-req-status]').forEach((sel) => sel.addEventListener('change', async () => {
    try {
      await api(`/api/requirements/${sel.dataset.reqStatus}`, { method: 'PATCH', body: { status: sel.value } });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  }));
  $$('[data-req-due]').forEach((inp) => inp.addEventListener('change', async () => {
    try {
      await api(`/api/requirements/${inp.dataset.reqDue}`, { method: 'PATCH', body: { due_date: inp.value } });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  }));
  $$('[data-req-grade]').forEach((inp) => inp.addEventListener('change', async () => {
    try {
      await api(`/api/requirements/${inp.dataset.reqGrade}`, { method: 'PATCH', body: { grade: inp.value } });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  }));
  $$('[data-req-del]').forEach((b) => b.addEventListener('click', async () => {
    try { await api(`/api/requirements/${b.dataset.reqDel}`, { method: 'DELETE' }); await reloadAll(); await renderDetail(); }
    catch (e) { toast(e.message, true); }
  }));
  const addReq = $('#add-req');
  if (addReq) addReq.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const fd = new FormData(addReq);
    try {
      await api(`/api/programs/${p.id}/requirements`, { method: 'POST', body: Object.fromEntries(fd.entries()) });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  });
  $$('[data-lor-status]').forEach((sel) => sel.addEventListener('change', async () => {
    try {
      await api(`/api/lors/${sel.dataset.lorStatus}`, { method: 'PATCH', body: { status: sel.value } });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  }));
  $$('[data-lor-del]').forEach((b) => b.addEventListener('click', async () => {
    try { await api(`/api/lors/${b.dataset.lorDel}`, { method: 'DELETE' }); await reloadAll(); await renderDetail(); }
    catch (e) { toast(e.message, true); }
  }));
  const addLor = $('#add-lor');
  if (addLor) addLor.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const fd = new FormData(addLor);
    try {
      await api(`/api/programs/${p.id}/lors`, { method: 'POST', body: Object.fromEntries(fd.entries()) });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  });
  const addNote = $('#add-note');
  if (addNote) addNote.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const fd = new FormData(addNote);
    try {
      await api(`/api/programs/${p.id}/notes`, { method: 'POST', body: { body: fd.get('body') } });
      await reloadAll(); await renderDetail();
    } catch (e) { toast(e.message, true); }
  });
  $$('[data-note-del]').forEach((b) => b.addEventListener('click', async () => {
    try { await api(`/api/notes/${b.dataset.noteDel}`, { method: 'DELETE' }); await reloadAll(); await renderDetail(); }
    catch (e) { toast(e.message, true); }
  }));
}

function renderDashboard() {
  const d = state.dash;
  if (!d) return '';
  const stat = (num, lbl) => `<div class="stat"><div class="num">${num}</div><div class="lbl">${lbl}</div></div>`;
  const upcomingRows = d.upcoming.slice(0, 8).map((u) => {
    const urg = { cls: u.days_until < 0 ? 'urg-overdue' : u.days_until <= 7 ? 'urg-soon' : u.days_until <= 30 ? 'urg-month' : 'urg-later', label: u.days_until < 0 ? `overdue ${-u.days_until}d` : u.days_until === 0 ? 'today' : `${u.days_until}d` };
    return `<div class="row-item" data-open="${u.id}" style="cursor:pointer;">
      <div><strong>${esc(u.school)}</strong> <span class="badge">${esc(u.program_type)}</span><br><span class="meta">${esc(u.status)}</span></div>
      <div style="text-align:right;"><div>${esc(fmtDate(u.deadline))}</div><span class="chip ${urg.cls}">${urg.label}</span></div>
    </div>`;
  }).join('') || '<div class="empty">No deadlines set yet.</div>';

  const reqRows = d.reqDue.slice(0, 8).map((r) => {
    const urg = { cls: r.days_until < 0 ? 'urg-overdue' : r.days_until <= 7 ? 'urg-soon' : r.days_until <= 30 ? 'urg-month' : 'urg-later', label: r.days_until < 0 ? `overdue ${-r.days_until}d` : r.days_until === 0 ? 'today' : `${r.days_until}d` };
    return `<div class="row-item"><div><strong>${esc(r.label)}</strong><br><span class="meta">${esc(r.school)}</span></div>
      <div style="text-align:right;"><div>${esc(fmtDate(r.due_date))}</div><span class="chip ${urg.cls}">${urg.label}</span></div></div>`;
  }).join('') || '<div class="empty">No upcoming requirement due dates.</div>';

  const actRows = d.activity.map((n) => `<div class="row-item"><div><span class="note-kind ${n.kind}">${n.kind === 'system' ? 'auto' : 'note'}</span> ${esc(n.body)}<br><span class="meta">${esc(n.school)} · ${fmtTime(n.created_at)}</span></div></div>`).join('') || '<div class="empty">No activity yet.</div>';

  return `
    <h2>Dashboard</h2>
    <div class="sub">${esc(fmtDate(d.today))} · ${d.total} program${d.total === 1 ? '' : 's'} tracked</div>
    <div class="toolbar"><button class="btn" id="new-program">+ Add program</button></div>
    <div class="stats">
      ${stat(d.total, 'Programs')}
      ${stat(d.submitted, 'Submitted / in review')}
      ${stat(d.acceptanceRate === null ? '—' : d.acceptanceRate + '%', 'Acceptance rate')}
      ${stat(`${d.checklist.done}/${d.checklist.total}`, 'Requirements done')}
      ${stat(d.dueSoon.length + d.overdue.length, 'Due within 14d / overdue')}
    </div>
    <div class="grid-2">
      <div class="panel"><h3>⏰ Program deadlines</h3>${upcomingRows}</div>
      <div class="panel"><h3>✅ Checklist due soon</h3>${reqRows}</div>
    </div>
    <div class="panel mt"><h3>🕘 Recent activity</h3>${actRows}</div>
  `;
}

function sortedFilteredPrograms() {
  let list = [...state.programs];
  const f = state.filters;
  if (f.status) list = list.filter((p) => p.status === f.status);
  if (f.q) {
    const q = f.q.toLowerCase();
    list = list.filter((p) => [p.school, p.program_type, p.location, p.status].join(' ').toLowerCase().includes(q));
  }
  const sorters = {
    deadline: (a, b) => (a.deadline === '') - (b.deadline === '') || a.deadline.localeCompare(b.deadline) || a.priority - b.priority,
    priority: (a, b) => a.priority - b.priority || a.deadline.localeCompare(b.deadline),
    school: (a, b) => a.school.localeCompare(b.school),
    status: (a, b) => a.status.localeCompare(b.status),
    updated: (a, b) => b.updated_at.localeCompare(a.updated_at),
  };
  return list.sort(sorters[f.sort] || sorters.deadline);
}

function renderPrograms() {
  const statusOpts = ['<option value="">All statuses</option>', ...state.statuses.map((s) => `<option value="${esc(s)}" ${state.filters.status === s ? 'selected' : ''}>${esc(s)}</option>`)].join('');
  const list = sortedFilteredPrograms();
  const cards = list.map((p) => {
    const u = urgency(p.deadline);
    const pct = p.req_total ? Math.round((p.req_done / p.req_total) * 100) : 0;
    return `<div class="card">
      <div class="card-top">
        <div>
          <div class="card-title">${esc(p.school)}</div>
          <div class="card-sub">${esc([p.program_type, p.location].filter(Boolean).join(' · ')) || '—'}</div>
        </div>
        <span class="stars">${stars(p.priority)}</span>
      </div>
      <div class="flex">
        ${statusSelect(p.status, p.id)}
        ${p.deadline ? `<span class="chip ${u.cls}">${esc(fmtDate(p.deadline))} · ${esc(u.label)}</span>` : '<span class="chip urg-none">no deadline</span>'}
      </div>
      ${p.url ? `<div class="card-sub"><a href="${esc(p.url)}" target="_blank" rel="noopener">application portal ↗</a></div>` : ''}
      ${p.test_score || p.gpa ? `<div class="card-sub">${p.gpa ? `GPA ${esc(p.gpa)}` : ''}${p.gpa && p.test_score ? ' · ' : ''}${p.test_score ? esc(p.test_score) : ''}</div>` : ''}
      <div>
        <div class="progress-label"><span>Requirements ${p.req_done}/${p.req_total}</span><span>LORs ${p.lor_done}/${p.lor_total}</span></div>
        <div class="progress"><div style="width:${pct}%"></div></div>
      </div>
      <div class="card-actions">
        <button class="btn small" data-open="${p.id}">Open</button>
        <button class="btn small danger" data-del="${p.id}">Delete</button>
      </div>
    </div>`;
  }).join('') || '<div class="empty">No programs match. Click “+ Add program” to start tracking.</div>';

  return `
    <h2>Programs</h2>
    <div class="sub">Every nursing school application in one pipeline</div>
    <div class="toolbar">
      <input type="text" id="f-q" placeholder="Search school, type, location…" value="${esc(state.filters.q)}" style="min-width:240px;">
      <select id="f-status">${statusOpts}</select>
      <select id="f-sort">
        <option value="deadline" ${state.filters.sort === 'deadline' ? 'selected' : ''}>Sort: deadline</option>
        <option value="priority" ${state.filters.sort === 'priority' ? 'selected' : ''}>Sort: priority</option>
        <option value="school" ${state.filters.sort === 'school' ? 'selected' : ''}>Sort: school</option>
        <option value="status" ${state.filters.sort === 'status' ? 'selected' : ''}>Sort: status</option>
        <option value="updated" ${state.filters.sort === 'updated' ? 'selected' : ''}>Sort: recently updated</option>
      </select>
      <button class="btn" id="new-program">+ Add program</button>
    </div>
    <div class="cards">${cards}</div>
  `;
}

function renderDocuments() {
  const progOpts = ['<option value="">— not linked —</option>', ...state.programs.map((p) => `<option value="${p.id}">${esc(p.school)}</option>`)].join('');
  const cards = state.documents.map((d) => `
    <div class="doc-card">
      <div class="doc-icon">${DOC_ICONS[d.type] || '📎'}</div>
      <div class="doc-name">${esc(d.name)}</div>
      <div class="doc-meta">
        <span class="badge">${esc(d.type)}</span>
        <span class="st-pill ${statusClass(d.status === 'Ready' || d.status === 'Final' || d.status === 'Current' ? 'Accepted' : d.status === 'Submitted' ? 'Submitted' : 'In Progress')}">${esc(d.status)}</span>
        <span class="badge">${esc(d.version)}</span>
      </div>
      <div class="doc-meta">${d.program_school ? `Linked: <strong>${esc(d.program_school)}</strong>` : 'Not linked to a program'}</div>
      ${d.notes ? `<div class="doc-meta">${esc(d.notes)}</div>` : ''}
      ${d.file_name ? `<div class="doc-meta">📎 <a href="/api/documents/${d.id}/file">${esc(d.file_name)}</a></div>` : '<div class="doc-meta muted">no file attached</div>'}
      <div class="doc-actions">
        <label class="btn small secondary" style="cursor:pointer;">Upload file<input type="file" hidden data-upload="${d.id}"></label>
        ${d.file_name ? `<a class="btn small secondary" href="/api/documents/${d.id}/file">Download</a>` : ''}
        <button class="btn small secondary" data-doc-edit="${d.id}">Edit</button>
        <button class="btn small danger" data-doc-del="${d.id}">Delete</button>
      </div>
    </div>`).join('') || '<div class="empty">No documents yet.</div>';

  return `
    <h2>Documents</h2>
    <div class="sub">Personal statements, essays, transcripts, test scores, certifications — versioned and linked to programs</div>
    <div class="toolbar"><button class="btn" id="new-doc">+ Add document</button></div>
    <div class="doc-grid">${cards}</div>
    <datalist id="prog-list">${progOpts}</datalist>
  `;
}

function openDocModal(d = null) {
  const typeOpts = DOC_TYPES.map((t) => `<option ${t === (d?.type || 'Personal Statement') ? 'selected' : ''}>${t}</option>`).join('');
  const stOpts = DOC_STATUSES.map((s) => `<option ${s === (d?.status || 'Draft') ? 'selected' : ''}>${s}</option>`).join('');
  const progOpts = ['<option value="">— not linked —</option>', ...state.programs.map((p) => `<option value="${p.id}" ${d && d.program_id === p.id ? 'selected' : ''}>${esc(p.school)}</option>`)].join('');
  openModal(`
    <button class="modal-close" data-close>✕</button>
    <h3>${d ? 'Edit document' : 'Add document'}</h3>
    <form id="doc-form" class="form-grid">
      <div class="field full"><label>Name *</label><input name="name" required value="${esc(d?.name || '')}"></div>
      <div class="field"><label>Type</label><select name="type">${typeOpts}</select></div>
      <div class="field"><label>Status</label><select name="status">${stOpts}</select></div>
      <div class="field"><label>Version</label><input name="version" value="${esc(d?.version || 'v1')}"></div>
      <div class="field"><label>Linked program</label><select name="program_id">${progOpts}</select></div>
      <div class="field full"><label>Notes</label><textarea name="notes">${esc(d?.notes || '')}</textarea></div>
    </form>
    <div class="form-actions">
      <button class="btn secondary" data-close>Cancel</button>
      <button class="btn" id="save-doc">${d ? 'Save' : 'Add'}</button>
    </div>
  `);
  $('#save-doc').addEventListener('click', async () => {
    const fd = new FormData($('#doc-form'));
    const body = Object.fromEntries(fd.entries());
    try {
      if (d) await api(`/api/documents/${d.id}`, { method: 'PATCH', body });
      else await api('/api/documents', { method: 'POST', body });
      toast(d ? 'Document saved' : 'Document added');
      closeModal();
      await reloadAll();
      render();
    } catch (e) { toast(e.message, true); }
  });
}

function renderCalendar() {
  if (!state.cal) {
    const t = new Date();
    state.cal = { y: t.getFullYear(), m: t.getMonth(), selected: todayStr() };
  }
  const { y, m, selected } = state.cal;
  const events = {};
  for (const u of state.dash.upcoming) {
    (events[u.deadline] = events[u.deadline] || []).push({ kind: 'deadline', label: `${u.school} — deadline`, id: u.id, days: u.days_until });
  }
  for (const r of state.dash.reqDue) {
    (events[r.due_date] = events[r.due_date] || []).push({ kind: 'req', label: `${r.label} (${r.school})`, id: r.program_id, days: r.days_until });
  }
  const first = new Date(y, m, 1);
  const startDow = (first.getDay() + 6) % 7;
  const daysInMonth = new Date(y, m + 1, 0).getDate();
  const prevDays = new Date(y, m, 0).getDate();
  const cells = [];
  const dows = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => `<div class="cal-dow">${d}</div>`).join('');
  const today = todayStr();
  for (let i = 0; i < 42; i++) {
    const dayNum = i - startDow + 1;
    let cls = 'cal-cell', dateStr = '', label = '';
    if (dayNum < 1) {
      const d = prevDays + dayNum;
      const pm = m === 0 ? 11 : m - 1;
      const py = m === 0 ? y - 1 : y;
      dateStr = `${py}-${String(pm + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      cls += ' other-month'; label = d;
    } else if (dayNum > daysInMonth) {
      const d = dayNum - daysInMonth;
      const nm = m === 11 ? 0 : m + 1;
      const ny = m === 11 ? y + 1 : y;
      dateStr = `${ny}-${String(nm + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      cls += ' other-month'; label = d;
    } else {
      dateStr = `${y}-${String(m + 1).padStart(2, '0')}-${String(dayNum).padStart(2, '0')}`;
      label = dayNum;
      if (dateStr === today) cls += ' today';
      if (dateStr === selected) cls += ' selected';
    }
    const evs = (events[dateStr] || []).map((e) => {
      const overdue = e.days < 0 ? ' overdue' : '';
      return `<span class="cal-ev ${e.kind}${overdue}" title="${esc(e.label)}">${esc(e.label.length > 26 ? e.label.slice(0, 25) + '…' : e.label)}</span>`;
    }).join('');
    cells.push(`<div class="${cls}" data-date="${dateStr}"><div class="cal-day-num">${label}</div>${evs}</div>`);
  }
  const selEvents = (events[selected] || []).map((e) => {
    const urg = e.days < 0 ? `overdue ${-e.days}d` : e.days === 0 ? 'today' : `in ${e.days}d`;
    return `<div class="row-item" data-open="${e.id}" style="cursor:pointer;">
      <div><span class="badge">${e.kind === 'deadline' ? '⏰ deadline' : '✅ checklist'}</span> <strong>${esc(e.label)}</strong></div>
      <span class="chip ${e.days < 0 ? 'urg-overdue' : e.days <= 7 ? 'urg-soon' : 'urg-month'}">${urg}</span>
    </div>`;
  }).join('') || '<div class="empty">Nothing due on this day.</div>';

  return `
    <h2>Calendar</h2>
    <div class="sub">Deadlines and checklist due dates at a glance</div>
    <div class="calendar-head">
      <button class="btn small secondary" id="cal-prev">←</button>
      <h3>${MONTHS[m]} ${y}</h3>
      <button class="btn small secondary" id="cal-next">→</button>
      <button class="btn small secondary" id="cal-today">Today</button>
    </div>
    <div class="panel">
      <div class="cal-grid">${dows}${cells.join('')}</div>
    </div>
    <div class="panel mt">
      <h3>${esc(fmtDate(selected))}</h3>
      ${selEvents}
    </div>
  `;
}

function renderData() {
  const chips = state.statuses.map((s, i) => `
    <div class="row">
      <span class="muted" style="width:20px;">${i + 1}.</span>
      <input type="text" value="${esc(s)}" data-status-idx="${i}">
      <button class="btn small danger" data-status-del="${i}">✕</button>
    </div>`).join('');
  const dirRows = (state.catalog || []).map((c) => `
    <div class="row-item">
      <div><strong>${esc(c.name)}</strong> <span class="badge">${esc(c.program_types)}</span><br>
      <span class="meta">${esc(c.location)} · ${esc(c.exam || 'no exam listed')}</span><br>
      <span class="meta">📅 ${esc(c.app_opens || '?')} → ${esc(c.app_closes || 'rolling')} · 💰 ${esc(c.fee || '—')}</span></div>
      <button class="btn small danger" data-cat-del="${c.id}">Delete</button>
    </div>`).join('') || '<div class="empty">Directory is empty.</div>';
  return `
    <h2>Data & pipeline</h2>
    <div class="sub">Customize the status pipeline, manage the school directory, and back up your data</div>
    <div class="grid-2">
      <div class="panel">
        <h3>Application status pipeline</h3>
        <div class="status-editor" id="status-editor">${chips}</div>
        <div class="flex">
          <input type="text" id="new-status" placeholder="New status…" style="flex:1;">
          <button class="btn small secondary" id="add-status">+ Add</button>
        </div>
        <div class="mt"><button class="btn" id="save-statuses">Save pipeline</button></div>
      </div>
      <div class="panel">
        <h3>Backup &amp; restore</h3>
        <div class="flex" style="margin-bottom:10px;">
          <button class="btn secondary" id="export-btn">⬇ Export JSON</button>
        </div>
        <div class="flex" style="margin-bottom:10px;">
          <label class="btn secondary" style="cursor:pointer;">⬆ Import JSON<input type="file" id="import-file" accept="application/json" hidden></label>
        </div>
        <div class="flex">
          <button class="btn secondary" id="seed-btn">Load demo data</button>
        </div>
        <div class="danger-zone">
          <h4>Danger zone</h4>
          <button class="btn danger" id="wipe-btn">Wipe all data</button>
        </div>
      </div>
    </div>
    <div class="panel mt">
      <h3>🏫 School directory (auto-fill source, ${state.catalog.length} entries)</h3>
      <div class="sub" style="margin-bottom:10px;">Used by the “Auto-fill from school directory” search when adding a program. Built-in entries can be edited via the API; add your own below.</div>
      <div style="max-height:220px; overflow-y:auto; margin-bottom:14px;">${dirRows}</div>
      <form id="add-cat" class="form-grid">
        <div class="field"><label>School name *</label><input name="name" required placeholder="e.g. Oregon State University College of Nursing"></div>
        <div class="field"><label>Aliases (comma separated)</label><input name="aliases" placeholder="OSU, Oregon State"></div>
        <div class="field"><label>Program types</label><input name="program_types" placeholder="BSN / ABSN"></div>
        <div class="field"><label>Location</label><input name="location" placeholder="Corvallis, OR"></div>
        <div class="field"><label>Portal URL</label><input name="url" type="url" placeholder="https://…"></div>
        <div class="field"><label>Entrance exam</label><input name="exam" placeholder="TEAS / HESI A2"></div>
        <div class="field"><label>LORs required</label><input name="lors_required" type="number" min="0" value="2"></div>
        <div class="field"><label>Essay required</label><select name="essay"><option value="0">No</option><option value="1" selected>Yes</option></select></div>
        <div class="field"><label>Application opens</label><input name="app_opens" type="date"></div>
        <div class="field"><label>Application closes</label><input name="app_closes" type="date"></div>
        <div class="field"><label>Application fee</label><input name="fee" placeholder="$60"></div>
        <div class="field full"><label>Prerequisites (one per line — “Label, Category”)</label><textarea name="prereqs" placeholder="Anatomy & Physiology I + II, Prerequisite&#10;Microbiology, Prerequisite&#10;Statistics, Prerequisite"></textarea></div>
        <div class="field full"><label>Notes (typical deadline etc. — always verify)</label><input name="notes" placeholder="Typical deadline: …"></div>
        <div class="full"><button class="btn small">+ Add to directory</button></div>
      </form>
    </div>
  `;
}

function render() {
  const main = $('#main');
  $$('.tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === state.tab));
  if (state.tab === 'dashboard') main.innerHTML = renderDashboard();
  else if (state.tab === 'programs') main.innerHTML = renderPrograms();
  else if (state.tab === 'documents') main.innerHTML = renderDocuments();
  else if (state.tab === 'calendar') main.innerHTML = renderCalendar();
  else if (state.tab === 'data') main.innerHTML = renderData();
  wireMain();
}

function wireMain() {
  const newBtn = $('#new-program');
  if (newBtn) newBtn.addEventListener('click', openNewProgramModal);

  const fq = $('#f-q');
  if (fq) fq.addEventListener('input', () => { state.filters.q = fq.value; render(); $('#f-q').focus(); });
  const fs = $('#f-status');
  if (fs) fs.addEventListener('change', () => { state.filters.status = fs.value; render(); });
  const fsort = $('#f-sort');
  if (fsort) fsort.addEventListener('change', () => { state.filters.sort = fsort.value; render(); });

  $$('[data-open]').forEach((el) => el.addEventListener('click', () => openDetail(Number(el.dataset.open))));
  $$('[data-del]').forEach((b) => b.addEventListener('click', async () => {
    const p = state.programs.find((x) => x.id === Number(b.dataset.del));
    if (!confirm(`Delete "${p.school}" and all its data?`)) return;
    try { await api(`/api/programs/${b.dataset.del}`, { method: 'DELETE' }); toast('Deleted'); await reloadAll(); render(); }
    catch (e) { toast(e.message, true); }
  }));
  $$('[data-status-select]').forEach((sel) => sel.addEventListener('change', async () => {
    try {
      await api(`/api/programs/${sel.dataset.statusSelect}`, { method: 'PATCH', body: { status: sel.value } });
      await reloadAll(); render();
      if (state.detailId) await renderDetail();
    } catch (e) { toast(e.message, true); }
  }));

  const newDoc = $('#new-doc');
  if (newDoc) newDoc.addEventListener('click', () => openDocModal(null));
  $$('[data-doc-edit]').forEach((b) => b.addEventListener('click', () => {
    const d = state.documents.find((x) => x.id === Number(b.dataset.docEdit));
    openDocModal(d);
  }));
  $$('[data-doc-del]').forEach((b) => b.addEventListener('click', async () => {
    if (!confirm('Delete this document?')) return;
    try { await api(`/api/documents/${b.dataset.docDel}`, { method: 'DELETE' }); toast('Deleted'); await reloadAll(); render(); }
    catch (e) { toast(e.message, true); }
  }));
  $$('[data-upload]').forEach((inp) => inp.addEventListener('change', async () => {
    const file = inp.files[0];
    if (!file) return;
    try {
      await api(`/api/documents/${inp.dataset.upload}/file`, {
        method: 'POST',
        raw: await file.arrayBuffer(),
        headers: { 'Content-Type': 'application/octet-stream', 'X-File-Name': file.name },
      });
      toast(`Uploaded ${file.name}`);
      await reloadAll(); render();
    } catch (e) { toast(e.message, true); }
  }));

  const prev = $('#cal-prev'), next = $('#cal-next'), todayBtn = $('#cal-today');
  if (prev) prev.addEventListener('click', () => { state.cal.m--; if (state.cal.m < 0) { state.cal.m = 11; state.cal.y--; } render(); });
  if (next) next.addEventListener('click', () => { state.cal.m++; if (state.cal.m > 11) { state.cal.m = 0; state.cal.y++; } render(); });
  if (todayBtn) todayBtn.addEventListener('click', () => {
    const t = new Date();
    state.cal = { y: t.getFullYear(), m: t.getMonth(), selected: todayStr() };
    render();
  });
  $$('.cal-cell').forEach((c) => c.addEventListener('click', () => { state.cal.selected = c.dataset.date; render(); }));

  const addSt = $('#add-status');
  if (addSt) addSt.addEventListener('click', () => {
    const v = $('#new-status').value.trim();
    if (!v) return;
    state.statuses.push(v);
    $('#new-status').value = '';
    render();
  });
  $$('[data-status-del]').forEach((b) => b.addEventListener('click', () => {
    state.statuses.splice(Number(b.dataset.statusDel), 1);
    render();
  }));
  const saveSt = $('#save-statuses');
  if (saveSt) saveSt.addEventListener('click', async () => {
    const labels = $$('#status-editor input').map((i) => i.value.trim()).filter(Boolean);
    if (!labels.length) { toast('Pipeline cannot be empty', true); return; }
    try {
      await api('/api/statuses', { method: 'PUT', body: { labels } });
      toast('Pipeline saved');
      await reloadAll(); render();
    } catch (e) { toast(e.message, true); }
  });
  const exp = $('#export-btn');
  if (exp) exp.addEventListener('click', async () => {
    const data = await api('/api/export');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `nursetrack-export-${todayStr()}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast('Exported');
  });
  const imp = $('#import-file');
  if (imp) imp.addEventListener('change', async () => {
    const file = imp.files[0];
    if (!file) return;
    if (!confirm('Import replaces ALL current data. Continue?')) { imp.value = ''; return; }
    try {
      const text = await file.text();
      await api('/api/import', { method: 'POST', body: JSON.parse(text) });
      toast('Import complete');
      await reloadAll(); render();
    } catch (e) { toast(e.message, true); }
    imp.value = '';
  });
  const seed = $('#seed-btn');
  if (seed) seed.addEventListener('click', async () => {
    try { await api('/api/seed-demo', { method: 'POST' }); toast('Demo data loaded'); await reloadAll(); render(); }
    catch (e) { toast(e.message, true); }
  });
  const wipe = $('#wipe-btn');
  if (wipe) wipe.addEventListener('click', async () => {
    if (!confirm('Wipe ALL data? This cannot be undone. Export first!')) return;
    try { await api('/api/data', { method: 'DELETE' }); toast('All data wiped'); await reloadAll(); render(); }
    catch (e) { toast(e.message, true); }
  });

  $$('[data-cat-del]').forEach((b) => b.addEventListener('click', async () => {
    if (!confirm('Remove this entry from the school directory?')) return;
    try { await api(`/api/catalog/${b.dataset.catDel}`, { method: 'DELETE' }); toast('Directory entry deleted'); await reloadAll(); render(); }
    catch (e) { toast(e.message, true); }
  }));
  const addCat = $('#add-cat');
  if (addCat) addCat.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const fd = new FormData(addCat);
    try {
      await api('/api/catalog', { method: 'POST', body: Object.fromEntries(fd.entries()) });
      toast('Added to school directory');
      await reloadAll(); render();
    } catch (e) { toast(e.message, true); }
  });
}

$('#tabs').addEventListener('click', (e) => {
  const btn = e.target.closest('.tab');
  if (!btn) return;
  state.tab = btn.dataset.tab;
  if (state.tab === 'calendar' || state.tab === 'dashboard') loadDashboard().then(render);
  else render();
});

$('#modal-root').addEventListener('click', (e) => {
  if (e.target.closest('[data-close]')) closeModal();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !$('#modal-root').classList.contains('hidden')) closeModal();
});

(async function init() {
  await reloadAll();
  render();
})();
