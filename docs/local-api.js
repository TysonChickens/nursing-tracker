window.LocalAPI = (function () {
  const KEY = 'nursetrack-static-v1';
  const DEFAULT_STATUSES = ['Not Started', 'In Progress', 'Requirements Met', 'Submitted', 'Under Review', 'Interview', 'Accepted', 'Waitlisted', 'Rejected', 'Withdrawn'];
  let state = null;

  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function persist() { localStorage.setItem(KEY, JSON.stringify(state)); }
  function load() {
    try {
      const raw = localStorage.getItem(KEY);
      if (raw) { state = JSON.parse(raw); return; }
    } catch (e) { /* reseed */ }
    state = clone(window.NT_SEED);
    persist();
  }
  function nextId(table) {
    let m = 0;
    for (const r of state[table]) m = Math.max(m, Number(r.id) || 0);
    return m + 1;
  }
  function now() { return new Date().toISOString(); }
  function clean(v, fb) { if (v === null || v === undefined) return fb === undefined ? '' : fb; return String(v).trim(); }
  function cleanDate(v) { const s = clean(v); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : ''; }
  function toInt(v, fb) { const n = parseInt(v, 10); return Number.isFinite(n) ? n : fb; }
  function err(code, message) { const e = new Error(message); e.code = code; throw e; }
  function normText(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9 ]/g, '').trim(); }

  function getProgram(id) { return state.programs.find((p) => p.id === Number(id)) || null; }
  function programWithMeta(id) {
    const p = getProgram(id);
    if (!p) return null;
    const q = clone(p);
    const reqs = state.requirements.filter((r) => r.program_id === p.id);
    const lors = state.lors.filter((l) => l.program_id === p.id);
    const notes = state.notes.filter((n) => n.program_id === p.id).sort((a, b) => (b.created_at || '').localeCompare(a.created_at || '') || b.id - a.id);
    const done = ['Completed', 'Waived', 'N/A'];
    q.requirements = reqs;
    q.lors = lors;
    q.activity = notes;
    q.req_total = reqs.length;
    q.req_done = reqs.filter((r) => done.includes(r.status)).length;
    q.lor_done = lors.filter((l) => l.status === 'Submitted').length;
    return q;
  }
  function addNote(pid, body, kind) {
    state.notes.push({ id: nextId('notes'), program_id: pid, body, kind: kind || 'system', created_at: now() });
  }
  function listPrograms(query) {
    let list = state.programs.map((p) => {
      const reqs = state.requirements.filter((r) => r.program_id === p.id);
      const lors = state.lors.filter((l) => l.program_id === p.id);
      const done = ['Completed', 'Waived', 'N/A'];
      return Object.assign(clone(p), {
        req_total: reqs.length,
        req_done: reqs.filter((r) => done.includes(r.status)).length,
        lor_done: lors.filter((l) => l.status === 'Submitted').length,
        lor_total: lors.length,
      });
    });
    if (query.status) list = list.filter((p) => p.status === query.status);
    if (query.q) {
      const q = query.q.toLowerCase();
      list = list.filter((p) => [p.school, p.program_type, p.location, p.status].join(' ').toLowerCase().includes(q));
    }
    const sort = query.sort || 'deadline';
    const cmp = {
      deadline: (a, b) => (a.deadline === '') - (b.deadline === '') || a.deadline.localeCompare(b.deadline) || a.priority - b.priority,
      priority: (a, b) => a.priority - b.priority || a.deadline.localeCompare(b.deadline),
      school: (a, b) => a.school.localeCompare(b.school),
      status: (a, b) => a.status.localeCompare(b.status),
      updated: (a, b) => (b.updated_at || '').localeCompare(a.updated_at || ''),
    }[sort] || ((a, b) => a.id - b.id);
    return list.sort((a, b) => cmp(a, b) || b.id - a.id);
  }
  function validateProgram(body, partial) {
    const out = {};
    for (const k of ['school', 'program_type', 'location', 'url', 'status', 'gpa', 'test_score', 'notes']) if (k in body) out[k] = clean(body[k]);
    for (const k of ['deadline', 'applied_date', 'decision_date']) if (k in body) out[k] = cleanDate(body[k]);
    if ('priority' in body) { const p = toInt(body.priority, 2); out.priority = [1, 2, 3].includes(p) ? p : 2; }
    if (!partial && !out.school) err(400, 'School name is required');
    return out;
  }
  function createProgram(body) {
    const f = validateProgram(body, false);
    if (!f.status) f.status = 'Not Started';
    const t = now();
    const p = Object.assign({ id: nextId('programs'), program_type: '', location: '', url: '', deadline: '', priority: 2, gpa: '', test_score: '', applied_date: '', decision_date: '', notes: '', created_at: t, updated_at: t }, f);
    state.programs.push(p);
    addNote(p.id, 'Added "' + p.school + '" to tracker');
    persist();
    return programWithMeta(p.id);
  }
  function updateProgram(id, body) {
    const p = getProgram(id);
    if (!p) return null;
    const f = validateProgram(body, true);
    Object.assign(p, f, { updated_at: now() });
    if ('status' in body && clean(body.status) !== undefined) {
      const ns = clean(body.status);
      if (ns !== (f.status !== undefined ? undefined : undefined)) { /* noop guard */ }
    }
    persist();
    return programWithMeta(id);
  }
  function dashboard() {
    const today = now().slice(0, 10);
    const daysUntil = (d) => d ? Math.round((new Date(d + 'T00:00:00') - new Date(today + 'T00:00:00')) / 86400000) : null;
    const programs = state.programs;
    const byStatus = {};
    for (const p of programs) byStatus[p.status] = (byStatus[p.status] || 0) + 1;
    const upcoming = programs.filter((p) => p.deadline).map((p) => Object.assign(clone(p), { days_until: daysUntil(p.deadline) })).sort((a, b) => a.deadline.localeCompare(b.deadline));
    const reqDue = [];
    for (const r of state.requirements) {
      if (!r.due_date || ['Completed', 'Waived', 'N/A'].includes(r.status)) continue;
      const p = getProgram(r.program_id);
      reqDue.push(Object.assign(clone(r), { school: p ? p.school : '', days_until: daysUntil(r.due_date) }));
    }
    reqDue.sort((a, b) => a.due_date.localeCompare(b.due_date));
    const activity = state.notes.map((n) => Object.assign(clone(n), { school: (getProgram(n.program_id) || {}).school || '' }))
      .sort((a, b) => (b.created_at || '').localeCompare(a.created_at || '') || b.id - a.id).slice(0, 15);
    const decided = programs.filter((p) => ['Accepted', 'Rejected', 'Waitlisted'].includes(p.status));
    const accepted = programs.filter((p) => p.status === 'Accepted').length;
    const submittedStatuses = ['Submitted', 'Under Review', 'Interview', 'Accepted', 'Waitlisted', 'Rejected'];
    const submitted = programs.filter((p) => submittedStatuses.includes(p.status)).length;
    const total = state.requirements.length;
    const done = state.requirements.filter((r) => ['Completed', 'Waived', 'N/A'].includes(r.status)).length;
    return {
      today, total: programs.length, byStatus, upcoming,
      overdue: upcoming.filter((u) => u.days_until < 0),
      dueSoon: upcoming.filter((u) => u.days_until >= 0 && u.days_until <= 14),
      reqDue, reqDueSoon: reqDue.filter((r) => r.days_until <= 14),
      activity, accepted, decided: decided.length, submitted,
      acceptanceRate: decided.length ? Math.round(accepted / decided.length * 100) : null,
      checklist: { total, done },
    };
  }
  function catalogFull(id) {
    const r = state.school_catalog.find((c) => c.id === Number(id));
    if (!r) return null;
    const q = clone(r);
    try { q.aliases = JSON.parse(q.aliases || '[]'); } catch (e) { q.aliases = []; }
    try { q.prereqs = JSON.parse(q.prereqs || '[]'); } catch (e) { q.prereqs = []; }
    q.lors_required = toInt(q.lors_required, 0);
    q.essay = toInt(q.essay, 0);
    q.custom = toInt(q.custom, 0);
    return q;
  }
  const SUMMARY_KEYS = ['id', 'name', 'program_types', 'location', 'url', 'exam', 'app_opens', 'app_closes', 'fee'];
  function catalogSearch(qstr, limit) {
    const nq = normText(qstr);
    const rows = state.school_catalog;
    if (!nq) return rows.slice().sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase())).slice(0, 200).map((r) => { const o = {}; for (const k of SUMMARY_KEYS) o[k] = r[k]; return o; });
    const scored = [];
    for (const r of rows) {
      const name = normText(r.name);
      let aliases = [];
      try { aliases = JSON.parse(r.aliases || '[]').map(normText); } catch (e) { /* */ }
      const loc = normText(r.location);
      let score = null;
      if (name.startsWith(nq)) score = 0;
      else if (name.includes(nq)) score = 1;
      else if (aliases.some((a) => a.includes(nq))) score = 2;
      else if (aliases.some((a) => a.startsWith(nq))) score = 1.5;
      else if (nq.split(' ').filter(Boolean).every((tok) => name.includes(tok))) score = 3;
      else if (loc.includes(nq) || (nq === 'or' && loc.endsWith(' or')) || (nq === 'oregon' && (' ' + loc).includes(' or'))) score = 4;
      if (score !== null) scored.push([score, r]);
    }
    scored.sort((a, b) => a[0] - b[0] || a[1].name.toLowerCase().localeCompare(b[1].name.toLowerCase()));
    return scored.slice(0, limit).map(([, r]) => { const o = {}; for (const k of SUMMARY_KEYS) o[k] = r[k]; return o; });
  }
  function normalizeCatalog(body) {
    let aliases = body.aliases;
    if (typeof aliases === 'string') aliases = aliases.split(',').map((s) => s.trim()).filter(Boolean);
    if (!Array.isArray(aliases)) aliases = [];
    let prereqs = body.prereqs;
    if (typeof prereqs === 'string') {
      prereqs = prereqs.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
        if (l.includes(',')) { const i = l.indexOf(','); return { label: l.slice(0, i).trim(), category: l.slice(i + 1).trim() || 'Prerequisite' }; }
        return { label: l, category: 'Prerequisite' };
      });
    }
    if (!Array.isArray(prereqs)) prereqs = [];
    const norm = [];
    for (const p of prereqs) {
      if (p && typeof p === 'object' && clean(p.label)) norm.push({ label: clean(p.label), category: clean(p.category, 'Prerequisite') });
      else if (typeof p === 'string' && p.trim()) norm.push({ label: p.trim(), category: 'Prerequisite' });
    }
    return {
      aliases: JSON.stringify(aliases), prereqs: JSON.stringify(norm),
      program_types: clean(body.program_types), location: clean(body.location), url: clean(body.url), exam: clean(body.exam),
      lors_required: toInt(body.lors_required, 0), essay: [1, '1', true, 'true'].includes(body.essay) ? 1 : 0,
      app_opens: cleanDate(body.app_opens), app_closes: cleanDate(body.app_closes), fee: clean(body.fee), notes: clean(body.notes),
    };
  }
  function bufToB64(buf) {
    const bytes = new Uint8Array(buf);
    let bin = '';
    const CHUNK = 0x8000;
    for (let i = 0; i < bytes.length; i += CHUNK) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CHUNK));
    return btoa(bin);
  }
  function b64ToBlob(b64, mime) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: mime || 'application/octet-stream' });
  }
  function downloadFile(id, label) {
    const d = state.documents.find((x) => x.id === Number(id));
    if (!d || !d.file_data) { alert('No file attached'); return; }
    const url = URL.createObjectURL(b64ToBlob(d.file_data, 'application/octet-stream'));
    const a = document.createElement('a');
    a.href = url;
    a.download = d.file_name || label || 'file';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  function handle(method, path, body, raw, headers) {
    if (!state) load();
    headers = headers || {};
    const qIndex = path.indexOf('?');
    const p = qIndex >= 0 ? path.slice(0, qIndex) : path;
    const query = Object.fromEntries(new URLSearchParams(qIndex >= 0 ? path.slice(qIndex + 1) : ''));
    const seg = p.split('/').filter(Boolean);
    const is = (...s) => seg.length === s.length && s.every((x, i) => x === seg[i] || (x.startsWith(':') ));
    const num = (i) => Number(seg[i]);

    if (method === 'GET' && p === '/api/health') return { ok: true, service: 'nursing-tracker', impl: 'static-localStorage', time: now() };

    if (p === '/api/statuses' && method === 'GET') return { program: state.statuses.slice().sort((a, b) => a.ord - b.ord).map((s) => s.label), defaultProgram: DEFAULT_STATUSES };
    if (p === '/api/statuses' && method === 'PUT') {
      if (!Array.isArray(body.labels) || !body.labels.length) err(400, 'labels must be a non-empty array');
      state.statuses = body.labels.map((l, i) => ({ label: clean(l), ord: i }));
      persist();
      return { program: state.statuses.map((s) => s.label) };
    }

    if (p === '/api/programs' && method === 'GET') return listPrograms(query);
    if (p === '/api/programs' && method === 'POST') return createProgram(body || {});
    if (seg[1] === 'programs' && seg.length === 3 && /^\d+$/.test(seg[2])) {
      const id = num(2);
      if (method === 'GET') { const r = programWithMeta(id); if (!r) err(404, 'Program not found'); return r; }
      if (method === 'PATCH') {
        const existing = getProgram(id);
        if (!existing) err(404, 'Program not found');
        const prev = existing.status;
        const r = updateProgram(id, body || {});
        if (body && 'status' in body && clean(body.status) !== prev) addNote(id, 'Status changed from "' + prev + '" to "' + clean(body.status) + '"');
        persist();
        return r;
      }
      if (method === 'DELETE') {
        const i = state.programs.findIndex((x) => x.id === id);
        if (i < 0) err(404, 'Program not found');
        state.programs.splice(i, 1);
        state.requirements = state.requirements.filter((r) => r.program_id !== id);
        state.lors = state.lors.filter((l) => l.program_id !== id);
        state.notes = state.notes.filter((n) => n.program_id !== id);
        state.documents.forEach((d) => { if (d.program_id === id) d.program_id = null; });
        persist();
        return { deleted: true };
      }
    }
    if (seg[1] === 'programs' && seg.length === 4 && seg[3] === 'requirements' && method === 'POST') {
      const pid = num(2);
      if (!getProgram(pid)) err(404, 'Program not found');
      const label = clean(body && body.label);
      if (!label) err(400, 'label is required');
      const r = { id: nextId('requirements'), program_id: pid, label, category: clean(body.category, 'Prerequisite'), status: clean(body.status, 'Needed'), grade: clean(body.grade), term: clean(body.term), due_date: cleanDate(body.due_date), notes: clean(body.notes) };
      state.requirements.push(r); persist();
      return clone(r);
    }
    if (seg[1] === 'requirements' && seg.length === 3 && /^\d+$/.test(seg[2])) {
      const id = num(2);
      const cur = state.requirements.find((r) => r.id === id);
      if (!cur) err(404, 'Requirement not found');
      if (method === 'PATCH') {
        const b = body || {};
        ['label', 'category', 'status', 'grade', 'term', 'notes'].forEach((k) => { if (k in b) cur[k] = clean(b[k]); });
        if ('due_date' in b) cur.due_date = cleanDate(b.due_date);
        persist(); return clone(cur);
      }
      if (method === 'DELETE') { state.requirements = state.requirements.filter((r) => r.id !== id); persist(); return { deleted: true }; }
    }
    if (seg[1] === 'programs' && seg.length === 4 && seg[3] === 'lors' && method === 'POST') {
      const pid = num(2);
      if (!getProgram(pid)) err(404, 'Program not found');
      const name = clean(body && body.name);
      if (!name) err(400, 'name is required');
      const l = { id: nextId('lors'), program_id: pid, name, email: clean(body.email), relationship: clean(body.relationship), status: clean(body.status, 'Not Requested'), requested_date: cleanDate(body.requested_date), submitted_date: cleanDate(body.submitted_date), notes: clean(body.notes) };
      state.lors.push(l); persist(); return clone(l);
    }
    if (seg[1] === 'lors' && seg.length === 3 && /^\d+$/.test(seg[2])) {
      const id = num(2);
      const cur = state.lors.find((l) => l.id === id);
      if (!cur) err(404, 'LOR not found');
      if (method === 'PATCH') {
        const b = body || {};
        ['name', 'email', 'relationship', 'status', 'notes'].forEach((k) => { if (k in b) cur[k] = clean(b[k]); });
        ['requested_date', 'submitted_date'].forEach((k) => { if (k in b) cur[k] = cleanDate(b[k]); });
        persist(); return clone(cur);
      }
      if (method === 'DELETE') { state.lors = state.lors.filter((l) => l.id !== id); persist(); return { deleted: true }; }
    }
    if (seg[1] === 'programs' && seg.length === 4 && seg[3] === 'notes' && method === 'POST') {
      const pid = num(2);
      if (!getProgram(pid)) err(404, 'Program not found');
      const text = clean(body && body.body);
      if (!text) err(400, 'body is required');
      const n = { id: nextId('notes'), program_id: pid, body: text, kind: 'note', created_at: now() };
      state.notes.push(n); persist(); return clone(n);
    }
    if (seg[1] === 'notes' && seg.length === 3 && method === 'DELETE') {
      const id = num(2);
      if (!state.notes.some((n) => n.id === id)) err(404, 'Note not found');
      state.notes = state.notes.filter((n) => n.id !== id); persist(); return { deleted: true };
    }

    if (p === '/api/documents' && method === 'GET') {
      return state.documents.map((d) => Object.assign(clone(d), { program_school: (getProgram(d.program_id) || {}).school || null }))
        .sort((a, b) => (b.updated_at || '').localeCompare(a.updated_at || '') || b.id - a.id);
    }
    if (p === '/api/documents' && method === 'POST') {
      const name = clean(body && body.name);
      if (!name) err(400, 'name is required');
      let pid = body && body.program_id;
      pid = (pid === null || pid === undefined || pid === '') ? null : Number(pid);
      const t = now();
      const d = { id: nextId('documents'), name, type: clean(body.type, 'Other'), program_id: pid, status: clean(body.status, 'Draft'), version: clean(body.version, 'v1'), notes: clean(body.notes), file_name: '', file_path: '', file_data: '', created_at: t, updated_at: t };
      state.documents.push(d); persist(); return clone(d);
    }
    if (seg[1] === 'documents' && seg.length === 3 && /^\d+$/.test(seg[2])) {
      const id = num(2);
      const cur = state.documents.find((d) => d.id === id);
      if (!cur) err(404, 'Document not found');
      if (method === 'PATCH') {
        const b = body || {};
        ['name', 'type', 'status', 'version', 'notes'].forEach((k) => { if (k in b) cur[k] = clean(b[k]); });
        if ('program_id' in b) { const v = b.program_id; cur.program_id = (v === null || v === undefined || v === '') ? null : Number(v); }
        cur.updated_at = now(); persist(); return clone(cur);
      }
      if (method === 'DELETE') { state.documents = state.documents.filter((d) => d.id !== id); persist(); return { deleted: true }; }
    }
    if (seg[1] === 'documents' && seg.length === 4 && seg[3] === 'file' && method === 'POST') {
      const id = num(2);
      const cur = state.documents.find((d) => d.id === id);
      if (!cur) err(404, 'Document not found');
      if (!raw) err(400, 'Empty file');
      cur.file_name = clean(headers['X-File-Name'] || headers['x-file-name'], 'upload.bin').replace(/[^\w.\- ]+/g, '_').slice(0, 120);
      cur.file_path = cur.file_name;
      cur.file_data = bufToB64(raw);
      cur.updated_at = now(); persist();
      const out = clone(cur); delete out.file_data;
      return out;
    }

    if (p === '/api/catalog' && method === 'GET') return catalogSearch(query.q || '', toInt(query.limit, 12) || 12);
    if (p === '/api/catalog' && method === 'POST') {
      const name = clean(body && body.name);
      if (!name) err(400, 'name is required');
      const f = normalizeCatalog(body || {});
      const c = Object.assign({ id: nextId('school_catalog'), name, custom: 1, created_at: now() }, f);
      state.school_catalog.push(c); persist();
      return catalogFull(c.id);
    }
    if (seg[1] === 'catalog' && seg.length === 3 && /^\d+$/.test(seg[2])) {
      const id = num(2);
      const cur = state.school_catalog.find((c) => c.id === id);
      if (!cur) err(404, 'Directory entry not found');
      if (method === 'GET') return catalogFull(id);
      if (method === 'PATCH') {
        const b = body || {};
        const f = normalizeCatalog(b);
        if (b.name !== undefined && clean(b.name)) cur.name = clean(b.name);
        for (const k of ['aliases', 'prereqs', 'program_types', 'location', 'url', 'exam', 'lors_required', 'essay', 'app_opens', 'app_closes', 'fee', 'notes']) {
          if (k in b) cur[k] = f[k];
        }
        persist(); return catalogFull(id);
      }
      if (method === 'DELETE') { state.school_catalog = state.school_catalog.filter((c) => c.id !== id); persist(); return { deleted: true }; }
    }

    if (p === '/api/programs/from-catalog' && method === 'POST') {
      const cid = body && body.catalog_id;
      const cat = state.school_catalog.find((c) => c.id === Number(cid));
      if (!cat) err(404, 'Directory entry not found');
      let prereqs = [];
      try { prereqs = JSON.parse(cat.prereqs || '[]'); } catch (e) { /* */ }
      const payload = {
        school: clean(body.school) || cat.name,
        program_type: clean(body.program_type) || cat.program_types,
        location: clean(body.location) || cat.location,
        url: clean(body.url) || cat.url,
        deadline: cleanDate(body.deadline) || cleanDate(cat.app_closes),
        status: clean(body.status) || 'Not Started',
        priority: body.priority !== undefined ? body.priority : 2,
        gpa: clean(body.gpa),
        test_score: clean(body.test_score),
        notes: clean(body.notes),
      };
      const extra = [];
      if (cat.exam) extra.push('Entrance exam: ' + cat.exam);
      if (toInt(cat.lors_required, 0)) extra.push(toInt(cat.lors_required, 0) + ' letters of recommendation');
      if (toInt(cat.essay, 0)) extra.push('Essay / personal statement required');
      const wb = [];
      if (cat.app_opens) wb.push('opens ' + cat.app_opens);
      if (cat.app_closes) wb.push('closes ' + cat.app_closes);
      if (wb.length) extra.push('Application window: ' + wb.join(', '));
      if (cat.fee) extra.push('Application fee: ' + cat.fee);
      if (cat.notes) extra.push(cat.notes);
      extra.push('Auto-filled from the built-in school directory — verify all details on the official portal.');
      payload.notes = (payload.notes ? payload.notes + '\n' : '') + extra.join('\n');
      const prog = createProgram(payload);
      const pid = prog.id;
      if (!body || body.make_checklist !== false) {
        for (const p of prereqs) {
          const label = (p && typeof p === 'object') ? p.label : String(p);
          const category = (p && typeof p === 'object') ? (p.category || 'Prerequisite') : 'Prerequisite';
          state.requirements.push({ id: nextId('requirements'), program_id: pid, label, category, status: 'Needed', grade: '', term: '', due_date: '', notes: 'From school directory — verify' });
        }
        if (toInt(cat.essay, 0)) state.requirements.push({ id: nextId('requirements'), program_id: pid, label: 'Personal statement', category: 'Essay', status: 'Needed', grade: '', term: '', due_date: '', notes: '' });
        if (toInt(cat.lors_required, 0)) state.requirements.push({ id: nextId('requirements'), program_id: pid, label: toInt(cat.lors_required, 0) + ' letters of recommendation', category: 'LOR', status: 'Needed', grade: '', term: '', due_date: '', notes: '' });
      }
      addNote(pid, 'Auto-filled from school directory: ' + cat.name);
      persist();
      return programWithMeta(pid);
    }

    if (p === '/api/dashboard' && method === 'GET') return dashboard();
    if (p === '/api/export' && method === 'GET') { return Object.assign({ exported_at: now() }, clone(state)); }
    if (p === '/api/import' && method === 'POST') {
      if (!body || !Array.isArray(body.programs)) err(400, 'Invalid export file: missing programs array');
      state = clone(body);
      for (const t of ['statuses', 'school_catalog', 'programs', 'requirements', 'lors', 'documents', 'notes']) if (!Array.isArray(state[t])) state[t] = [];
      persist();
      return { imported: true, programs: state.programs.length };
    }
    if (p === '/api/seed-demo' && method === 'POST') {
      const seed = clone(window.NT_SEED);
      const remap = {};
      for (const p of seed.programs) { const nid = nextId('programs'); remap[p.id] = nid; p.id = nid; p.created_at = now(); p.updated_at = now(); state.programs.push(p); }
      for (const t of ['requirements', 'lors', 'notes']) {
        for (const r of seed[t]) { const nr = clone(r); nr.id = nextId(t); if (remap[nr.program_id]) nr.program_id = remap[nr.program_id]; nr.created_at = nr.created_at || now(); state[t].push(nr); }
      }
      for (const d of seed.documents) { const nd = clone(d); nd.id = nextId('documents'); nd.created_at = now(); nd.updated_at = now(); state.documents.push(nd); }
      persist();
      return { seeded: true, programs: state.programs.length };
    }
    if (p === '/api/data' && method === 'DELETE') {
      const seed = clone(window.NT_SEED);
      state = { statuses: seed.statuses, school_catalog: seed.school_catalog, programs: [], requirements: [], lors: [], documents: [], notes: [] };
      persist();
      return { wiped: true };
    }

    err(404, 'Unknown API endpoint');
  }

  return { handle, downloadFile, _state: () => state };
})();
