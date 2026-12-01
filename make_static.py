#!/usr/bin/env python3
"""Generate the static (GitHub Pages) build in docs/ from the live seed data."""
import json
import os
import shutil
import sys
import tempfile

os.environ['DATA_DIR'] = tempfile.mkdtemp(prefix='nt-gen-')
os.environ['SEED_DEMO'] = '1'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import db  # noqa: E402

docs = os.path.join(ROOT, 'docs')
os.makedirs(docs, exist_ok=True)

seed = {
    'statuses': db.q('SELECT label, ord FROM statuses ORDER BY ord'),
    'school_catalog': db.q('SELECT * FROM school_catalog ORDER BY name'),
    'programs': db.q('SELECT * FROM programs ORDER BY id'),
    'requirements': db.q('SELECT * FROM requirements ORDER BY id'),
    'lors': db.q('SELECT * FROM lors ORDER BY id'),
    'documents': db.q('SELECT * FROM documents ORDER BY id'),
    'notes': db.q('SELECT * FROM notes ORDER BY id'),
}
with open(os.path.join(docs, 'seed-data.js'), 'w') as f:
    f.write('window.NT_SEED = ' + json.dumps(seed) + ';\n')

shutil.copy(os.path.join(ROOT, 'public', 'styles.css'), os.path.join(docs, 'styles.css'))

app_src = open(os.path.join(ROOT, 'public', 'app.js')).read()
old_api = """async function api(path, opts = {}) {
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
}"""
new_api = """async function api(path, opts = {}) {
  const { method = 'GET', body, raw, headers = {} } = opts;
  try {
    return window.LocalAPI.handle(method, path, body, raw, headers);
  } catch (e) {
    throw new Error(e.message || String(e));
  }
}

document.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a[href^="/api/documents/"]');
  if (!a || !a.getAttribute('href').endsWith('/file')) return;
  e.preventDefault();
  const id = Number(a.getAttribute('href').split('/')[3]);
  window.LocalAPI.downloadFile(id, a.textContent);
});"""
if old_api not in app_src:
    raise SystemExit('api() block not found in public/app.js — update make_static.py patch')
app_src = app_src.replace(old_api, new_api)
with open(os.path.join(docs, 'app.js'), 'w') as f:
    f.write(app_src)

print('generated docs/: seed-data.js (%d catalog, %d programs), styles.css, app.js (patched)' % (
    len(seed['school_catalog']), len(seed['programs'])))
