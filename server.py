#!/usr/bin/env python3
"""NurseTrack — nursing school application tracker. Pure Python standard library."""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import db
from db import q, one, run, add_note, seed_demo, seed_statuses, seed_catalog, now, UPLOAD_DIR, DEFAULT_STATUSES

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / 'public'
HOST = os.environ.get('HOST', '127.0.0.1')
PORT = int(os.environ.get('PORT', '8000'))

MIME = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.ico': 'image/x-icon',
}

class ApiError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

def clean(v, fallback=''):
    if v is None:
        return fallback
    return str(v).strip() if not isinstance(v, str) else v.strip()

def clean_date(v):
    s = clean(v)
    return s if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s) else ''

def get_program(pid):
    return one('SELECT * FROM programs WHERE id = ?', (pid,))

def program_with_meta(pid):
    p = get_program(pid)
    if not p:
        return None
    reqs = q('SELECT * FROM requirements WHERE program_id = ? ORDER BY id', (pid,))
    lors = q('SELECT * FROM lors WHERE program_id = ? ORDER BY id', (pid,))
    notes = q('SELECT * FROM notes WHERE program_id = ? ORDER BY created_at DESC, id DESC', (pid,))
    done = ('Completed', 'Waived', 'N/A')
    p['requirements'] = reqs
    p['lors'] = lors
    p['activity'] = notes
    p['req_total'] = len(reqs)
    p['req_done'] = sum(1 for r in reqs if r['status'] in done)
    p['lor_done'] = sum(1 for l in lors if l['status'] == 'Submitted')
    return p

def list_programs(query):
    sql = """SELECT p.*,
        (SELECT COUNT(*) FROM requirements r WHERE r.program_id = p.id) AS req_total,
        (SELECT COUNT(*) FROM requirements r WHERE r.program_id = p.id AND r.status IN ('Completed','Waived','N/A')) AS req_done,
        (SELECT COUNT(*) FROM lors l WHERE l.program_id = p.id AND l.status = 'Submitted') AS lor_done,
        (SELECT COUNT(*) FROM lors l WHERE l.program_id = p.id) AS lor_total
        FROM programs p WHERE 1=1"""
    args = []
    if query.get('status'):
        sql += ' AND p.status = ?'
        args.append(query['status'])
    if query.get('q'):
        sql += ' AND (p.school LIKE ? OR p.program_type LIKE ? OR p.location LIKE ? OR p.status LIKE ?)'
        like = '%' + query['q'] + '%'
        args += [like, like, like, like]
    sort = query.get('sort', 'deadline')
    orders = {
        'deadline': "CASE WHEN p.deadline = '' THEN 1 ELSE 0 END, p.deadline ASC, p.priority ASC",
        'priority': 'p.priority ASC, p.deadline ASC',
        'school': 'p.school COLLATE NOCASE ASC',
        'status': 'p.status ASC',
        'updated': 'p.updated_at DESC',
    }
    sql += ' ORDER BY ' + orders.get(sort, orders['deadline']) + ', p.id DESC'
    return q(sql, args)

def validate_program(body, partial):
    out = {}
    for k in ('school', 'program_type', 'location', 'url', 'status', 'gpa', 'test_score', 'notes'):
        if k in body:
            out[k] = clean(body[k])
    for k in ('deadline', 'applied_date', 'decision_date'):
        if k in body:
            out[k] = clean_date(body[k])
    if 'priority' in body:
        try:
            p = int(body['priority'])
        except (TypeError, ValueError):
            p = 2
        out['priority'] = p if p in (1, 2, 3) else 2
    if not partial and not out.get('school'):
        raise ApiError(400, 'School name is required')
    return out

def create_program(body):
    f = validate_program(body, False)
    f.setdefault('status', 'Not Started')
    t = now()
    cols = list(f.keys())
    pid = run('INSERT INTO programs (%s, created_at, updated_at) VALUES (%s, ?, ?)' % (
        ', '.join(cols), ', '.join(['?'] * len(cols))), (*[f[c] for c in cols], t, t))[0]
    add_note(pid, 'Added "%s" to tracker' % f['school'])
    return program_with_meta(pid)

def update_program(pid, body):
    existing = get_program(pid)
    if not existing:
        return None
    f = validate_program(body, True)
    if f:
        f['updated_at'] = now()
        cols = list(f.keys())
        run('UPDATE programs SET %s WHERE id = ?' % ', '.join('%s = ?' % c for c in cols),
            (*[f[c] for c in cols], pid))
    if 'status' in body and clean(body['status']) != existing['status']:
        add_note(pid, 'Status changed from "%s" to "%s"' % (existing['status'], clean(body['status'])))
    return program_with_meta(pid)

def dashboard():
    today = now()[:10]
    programs = q('SELECT * FROM programs')
    by_status = {}
    for p in programs:
        by_status[p['status']] = by_status.get(p['status'], 0) + 1
    upcoming = q("""SELECT id, school, program_type, deadline, status, priority,
        CAST(julianday(deadline) - julianday(?) AS INTEGER) AS days_until
        FROM programs WHERE deadline != '' ORDER BY deadline ASC""", (today,))
    req_due = q("""SELECT r.id, r.label, r.due_date, r.status, r.program_id, p.school,
        CAST(julianday(r.due_date) - julianday(?) AS INTEGER) AS days_until
        FROM requirements r JOIN programs p ON p.id = r.program_id
        WHERE r.due_date != '' AND r.status NOT IN ('Completed','Waived','N/A')
        ORDER BY r.due_date ASC""", (today,))
    activity = q("""SELECT n.id, n.body, n.kind, n.created_at, n.program_id, p.school
        FROM notes n JOIN programs p ON p.id = n.program_id
        ORDER BY n.created_at DESC, n.id DESC LIMIT 15""")
    decided = [p for p in programs if p['status'] in ('Accepted', 'Rejected', 'Waitlisted')]
    accepted = sum(1 for p in programs if p['status'] == 'Accepted')
    submitted_statuses = ('Submitted', 'Under Review', 'Interview', 'Accepted', 'Waitlisted', 'Rejected')
    submitted = sum(1 for p in programs if p['status'] in submitted_statuses)
    checklist = one('SELECT COUNT(*) AS total, SUM(CASE WHEN status IN (\'Completed\',\'Waived\',\'N/A\') THEN 1 ELSE 0 END) AS done FROM requirements')
    return {
        'today': today,
        'total': len(programs),
        'byStatus': by_status,
        'upcoming': upcoming,
        'overdue': [u for u in upcoming if u['days_until'] < 0],
        'dueSoon': [u for u in upcoming if 0 <= u['days_until'] <= 14],
        'reqDue': req_due,
        'reqDueSoon': [r for r in req_due if r['days_until'] <= 14],
        'activity': activity,
        'accepted': accepted,
        'decided': len(decided),
        'submitted': submitted,
        'acceptanceRate': round(accepted / len(decided) * 100) if decided else None,
        'checklist': {'total': checklist['total'] or 0, 'done': checklist['done'] or 0},
    }

def all_tables():
    return {
        'exported_at': now(),
        'statuses': q('SELECT label, ord FROM statuses ORDER BY ord'),
        'programs': q('SELECT * FROM programs ORDER BY id'),
        'requirements': q('SELECT * FROM requirements ORDER BY id'),
        'lors': q('SELECT * FROM lors ORDER BY id'),
        'documents': q('SELECT * FROM documents ORDER BY id'),
        'notes': q('SELECT * FROM notes ORDER BY id'),
        'school_catalog': q('SELECT * FROM school_catalog ORDER BY name'),
    }

def wipe_all():
    with db.lock:
        for t in ('notes', 'lors', 'requirements', 'documents', 'programs', 'statuses', 'school_catalog'):
            db.conn.execute('DELETE FROM %s' % t)
    for f in UPLOAD_DIR.iterdir():
        if f.is_file():
            f.unlink(missing_ok=True)

def import_all(data):
    if not isinstance(data, dict) or not isinstance(data.get('programs'), list):
        raise ApiError(400, 'Invalid export file: missing programs array')
    t = now()
    with db.lock:
        try:
            db.conn.execute('BEGIN')
            wipe_all()
            statuses = data.get('statuses') if isinstance(data.get('statuses'), list) and data['statuses'] else None
            if statuses:
                for i, s in enumerate(statuses):
                    db.conn.execute('INSERT INTO statuses (label, ord) VALUES (?, ?)',
                                    (clean(s.get('label')), s.get('ord') if isinstance(s.get('ord'), int) else i))
            else:
                for i, s in enumerate(DEFAULT_STATUSES):
                    db.conn.execute('INSERT INTO statuses (label, ord) VALUES (?, ?)', (s, i))
            for p in data['programs']:
                pid = p.get('id')
                priority = p.get('priority')
                priority = priority if priority in (1, 2, 3) else 2
                db.conn.execute("""INSERT INTO programs
                    (id, school, program_type, location, url, deadline, status, priority, gpa, test_score, applied_date, decision_date, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
                    int(pid) if pid is not None else None, clean(p.get('school'), 'Unknown'), clean(p.get('program_type')),
                    clean(p.get('location')), clean(p.get('url')), clean_date(p.get('deadline')),
                    clean(p.get('status'), 'Not Started'), priority, clean(p.get('gpa')), clean(p.get('test_score')),
                    clean_date(p.get('applied_date')), clean_date(p.get('decision_date')), clean(p.get('notes')),
                    clean(p.get('created_at'), t) or t, clean(p.get('updated_at'), t) or t))
            table_cols = {
                'requirements': ['id', 'program_id', 'label', 'category', 'status', 'grade', 'term', 'due_date', 'notes'],
                'lors': ['id', 'program_id', 'name', 'email', 'relationship', 'status', 'requested_date', 'submitted_date', 'notes'],
                'documents': ['id', 'name', 'type', 'program_id', 'status', 'version', 'notes', 'file_name', 'file_path', 'created_at', 'updated_at'],
                'notes': ['id', 'program_id', 'body', 'kind', 'created_at'],
                'school_catalog': ['id', 'name', 'aliases', 'program_types', 'location', 'url', 'exam', 'prereqs', 'lors_required', 'essay', 'app_opens', 'app_closes', 'fee', 'notes', 'custom', 'created_at'],
            }
            date_cols = {'due_date', 'requested_date', 'submitted_date', 'created_at', 'updated_at', 'app_opens', 'app_closes'}
            id_cols = {'id', 'program_id', 'lors_required', 'essay', 'custom'}
            for table, cols in table_cols.items():
                rows = data.get(table)
                if not isinstance(rows, list):
                    rows = []
                for r in rows:
                    vals = []
                    for c in cols:
                        v = r.get(c)
                        if c in id_cols:
                            vals.append(int(v) if v is not None else None)
                        elif c in date_cols:
                            vals.append(clean_date(v) or clean(v))
                        else:
                            vals.append('' if v is None else str(v))
                    db.conn.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ', '.join(cols), ', '.join(['?'] * len(cols))), vals)
            db.conn.execute('COMMIT')
        except Exception:
            db.conn.execute('ROLLBACK')
            raise
    if not q('SELECT COUNT(*) AS c FROM school_catalog')[0]['c']:
        seed_catalog()

ROUTES = []
def route(method, pattern, raw=False):
    def deco(fn):
        keys = []
        def repl(m):
            keys.append(m.group(1))
            return '([^/]+)'
        rx = re.compile('^' + re.sub(r':([^/]+)', repl, pattern) + '$')
        ROUTES.append((method, rx, keys, fn, raw))
        return fn
    return deco

@route('GET', '/api/health')
def health(h, params, query):
    return {'ok': True, 'service': 'nursing-tracker', 'impl': 'python', 'time': now()}

@route('GET', '/api/statuses')
def get_statuses(h, params, query):
    return {'program': [s['label'] for s in q('SELECT label FROM statuses ORDER BY ord')], 'defaultProgram': DEFAULT_STATUSES}

@route('PUT', '/api/statuses')
def put_statuses(h, params, query):
    body = h.read_json()
    labels = body.get('labels')
    if not isinstance(labels, list) or not labels:
        raise ApiError(400, 'labels must be a non-empty array')
    with db.lock:
        db.conn.execute('DELETE FROM statuses')
        for i, l in enumerate(labels):
            db.conn.execute('INSERT INTO statuses (label, ord) VALUES (?, ?)', (clean(l), i))
        db.conn.commit()
    return {'program': [s['label'] for s in q('SELECT label FROM statuses ORDER BY ord')]}

@route('GET', '/api/programs')
def list_progs(h, params, query):
    return list_programs(query)

@route('POST', '/api/programs')
def post_program(h, params, query):
    return create_program(h.read_json())

@route('GET', r'/api/programs/(\d+)')
def get_program_route(h, params, query):
    p = program_with_meta(int(params[0]))
    if not p:
        raise ApiError(404, 'Program not found')
    return p

@route('PATCH', r'/api/programs/(\d+)')
def patch_program(h, params, query):
    p = update_program(int(params[0]), h.read_json())
    if not p:
        raise ApiError(404, 'Program not found')
    return p

@route('DELETE', r'/api/programs/(\d+)')
def delete_program(h, params, query):
    _, changes = run('DELETE FROM programs WHERE id = ?', (int(params[0]),))
    if not changes:
        raise ApiError(404, 'Program not found')
    return {'deleted': True}

@route('POST', r'/api/programs/(\d+)/requirements')
def post_requirement(h, params, query):
    pid = int(params[0])
    if not get_program(pid):
        raise ApiError(404, 'Program not found')
    body = h.read_json()
    label = clean(body.get('label'))
    if not label:
        raise ApiError(400, 'label is required')
    rid = run("""INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (
        pid, label, clean(body.get('category'), 'Prerequisite'), clean(body.get('status'), 'Needed'),
        clean(body.get('grade')), clean(body.get('term')), clean_date(body.get('due_date')), clean(body.get('notes'))))[0]
    return one('SELECT * FROM requirements WHERE id = ?', (rid,))

@route('PATCH', r'/api/requirements/(\d+)')
def patch_requirement(h, params, query):
    rid = int(params[0])
    cur = one('SELECT * FROM requirements WHERE id = ?', (rid,))
    if not cur:
        raise ApiError(404, 'Requirement not found')
    body = h.read_json()
    f = {
        'label': clean(body['label']) if 'label' in body else cur['label'],
        'category': clean(body['category']) if 'category' in body else cur['category'],
        'status': clean(body['status']) if 'status' in body else cur['status'],
        'grade': clean(body['grade']) if 'grade' in body else cur['grade'],
        'term': clean(body['term']) if 'term' in body else cur['term'],
        'due_date': clean_date(body['due_date']) if 'due_date' in body else cur['due_date'],
        'notes': clean(body['notes']) if 'notes' in body else cur['notes'],
    }
    run('UPDATE requirements SET label=?, category=?, status=?, grade=?, term=?, due_date=?, notes=? WHERE id=?',
        (f['label'], f['category'], f['status'], f['grade'], f['term'], f['due_date'], f['notes'], rid))
    return one('SELECT * FROM requirements WHERE id = ?', (rid,))

@route('DELETE', r'/api/requirements/(\d+)')
def delete_requirement(h, params, query):
    _, changes = run('DELETE FROM requirements WHERE id = ?', (int(params[0]),))
    if not changes:
        raise ApiError(404, 'Requirement not found')
    return {'deleted': True}

@route('POST', r'/api/programs/(\d+)/lors')
def post_lor(h, params, query):
    pid = int(params[0])
    if not get_program(pid):
        raise ApiError(404, 'Program not found')
    body = h.read_json()
    name = clean(body.get('name'))
    if not name:
        raise ApiError(400, 'name is required')
    lid = run("""INSERT INTO lors (program_id, name, email, relationship, status, requested_date, submitted_date, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (
        pid, name, clean(body.get('email')), clean(body.get('relationship')), clean(body.get('status'), 'Not Requested'),
        clean_date(body.get('requested_date')), clean_date(body.get('submitted_date')), clean(body.get('notes'))))[0]
    return one('SELECT * FROM lors WHERE id = ?', (lid,))

@route('PATCH', r'/api/lors/(\d+)')
def patch_lor(h, params, query):
    lid = int(params[0])
    cur = one('SELECT * FROM lors WHERE id = ?', (lid,))
    if not cur:
        raise ApiError(404, 'LOR not found')
    body = h.read_json()
    f = {
        'name': clean(body['name']) if 'name' in body else cur['name'],
        'email': clean(body['email']) if 'email' in body else cur['email'],
        'relationship': clean(body['relationship']) if 'relationship' in body else cur['relationship'],
        'status': clean(body['status']) if 'status' in body else cur['status'],
        'requested_date': clean_date(body['requested_date']) if 'requested_date' in body else cur['requested_date'],
        'submitted_date': clean_date(body['submitted_date']) if 'submitted_date' in body else cur['submitted_date'],
        'notes': clean(body['notes']) if 'notes' in body else cur['notes'],
    }
    run('UPDATE lors SET name=?, email=?, relationship=?, status=?, requested_date=?, submitted_date=?, notes=? WHERE id=?',
        (f['name'], f['email'], f['relationship'], f['status'], f['requested_date'], f['submitted_date'], f['notes'], lid))
    return one('SELECT * FROM lors WHERE id = ?', (lid,))

@route('DELETE', r'/api/lors/(\d+)')
def delete_lor(h, params, query):
    _, changes = run('DELETE FROM lors WHERE id = ?', (int(params[0]),))
    if not changes:
        raise ApiError(404, 'LOR not found')
    return {'deleted': True}

@route('POST', r'/api/programs/(\d+)/notes')
def post_note(h, params, query):
    pid = int(params[0])
    if not get_program(pid):
        raise ApiError(404, 'Program not found')
    body = h.read_json()
    text = clean(body.get('body'))
    if not text:
        raise ApiError(400, 'body is required')
    nid = run('INSERT INTO notes (program_id, body, kind, created_at) VALUES (?, ?, ?, ?)',
              (pid, text, 'note', now()))[0]
    return one('SELECT * FROM notes WHERE id = ?', (nid,))

@route('DELETE', r'/api/notes/(\d+)')
def delete_note(h, params, query):
    _, changes = run('DELETE FROM notes WHERE id = ?', (int(params[0]),))
    if not changes:
        raise ApiError(404, 'Note not found')
    return {'deleted': True}

@route('GET', '/api/documents')
def list_documents(h, params, query):
    return q('SELECT d.*, p.school AS program_school FROM documents d LEFT JOIN programs p ON p.id = d.program_id ORDER BY d.updated_at DESC, d.id DESC')

@route('POST', '/api/documents')
def post_document(h, params, query):
    body = h.read_json()
    name = clean(body.get('name'))
    if not name:
        raise ApiError(400, 'name is required')
    t = now()
    pid = body.get('program_id')
    pid = int(pid) if pid not in (None, '') else None
    did = run("""INSERT INTO documents (name, type, program_id, status, version, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (
        name, clean(body.get('type'), 'Other'), pid, clean(body.get('status'), 'Draft'),
        clean(body.get('version'), 'v1'), clean(body.get('notes')), t, t))[0]
    return one('SELECT * FROM documents WHERE id = ?', (did,))

@route('PATCH', r'/api/documents/(\d+)')
def patch_document(h, params, query):
    did = int(params[0])
    cur = one('SELECT * FROM documents WHERE id = ?', (did,))
    if not cur:
        raise ApiError(404, 'Document not found')
    body = h.read_json()
    pid = cur['program_id']
    if 'program_id' in body:
        v = body['program_id']
        pid = int(v) if v not in (None, '') else None
    f = {
        'name': clean(body['name']) if 'name' in body else cur['name'],
        'type': clean(body['type']) if 'type' in body else cur['type'],
        'program_id': pid,
        'status': clean(body['status']) if 'status' in body else cur['status'],
        'version': clean(body['version']) if 'version' in body else cur['version'],
        'notes': clean(body['notes']) if 'notes' in body else cur['notes'],
        'updated_at': now(),
    }
    run('UPDATE documents SET name=?, type=?, program_id=?, status=?, version=?, notes=?, updated_at=? WHERE id=?',
        (f['name'], f['type'], f['program_id'], f['status'], f['version'], f['notes'], f['updated_at'], did))
    return one('SELECT * FROM documents WHERE id = ?', (did,))

@route('DELETE', r'/api/documents/(\d+)')
def delete_document(h, params, query):
    did = int(params[0])
    cur = one('SELECT * FROM documents WHERE id = ?', (did,))
    if not cur:
        raise ApiError(404, 'Document not found')
    if cur['file_path']:
        (UPLOAD_DIR / cur['file_path']).unlink(missing_ok=True)
    run('DELETE FROM documents WHERE id = ?', (did,))
    return {'deleted': True}

@route('POST', r'/api/documents/(\d+)/file')
def post_document_file(h, params, query):
    did = int(params[0])
    cur = one('SELECT * FROM documents WHERE id = ?', (did,))
    if not cur:
        raise ApiError(404, 'Document not found')
    buf = h.read_raw()
    if not buf:
        raise ApiError(400, 'Empty file')
    orig = re.sub(r'[^\w.\- ]+', '_', clean(h.headers.get('X-File-Name'), 'upload.bin'))[:120]
    stored = '%d_%d_%s' % (did, int(time.time() * 1000), orig)
    (UPLOAD_DIR / stored).write_bytes(buf)
    run('UPDATE documents SET file_name=?, file_path=?, updated_at=? WHERE id=?', (orig, stored, now(), did))
    return one('SELECT * FROM documents WHERE id = ?', (did,))

@route('GET', r'/api/documents/(\d+)/file', raw=True)
def get_document_file(h, params, query):
    did = int(params[0])
    cur = one('SELECT * FROM documents WHERE id = ?', (did,))
    if not cur or not cur['file_path']:
        raise ApiError(404, 'No file attached')
    full = (UPLOAD_DIR / cur['file_path']).resolve()
    if not str(full).startswith(str(UPLOAD_DIR.resolve())) or not full.is_file():
        raise ApiError(404, 'File missing')
    data = full.read_bytes()
    h.send_response(200)
    h.send_header('Content-Type', 'application/octet-stream')
    h.send_header('Content-Disposition', 'attachment; filename="%s"' % cur['file_name'].replace('"', ''))
    h.send_header('Content-Length', str(len(data)))
    h.end_headers()
    h.wfile.write(data)

@route('GET', '/api/dashboard')
def get_dashboard(h, params, query):
    return dashboard()

@route('GET', '/api/export')
def get_export(h, params, query):
    return all_tables()

@route('POST', '/api/import')
def post_import(h, params, query):
    import_all(h.read_json())
    return {'imported': True, 'programs': one('SELECT COUNT(*) AS c FROM programs')['c']}

@route('POST', '/api/seed-demo')
def post_seed(h, params, query):
    seed_demo()
    return {'seeded': True, 'programs': one('SELECT COUNT(*) AS c FROM programs')['c']}

@route('DELETE', '/api/data')
def delete_data(h, params, query):
    wipe_all()
    seed_statuses()
    seed_catalog()
    return {'wiped': True}

def norm_text(s):
    return re.sub(r'[^a-z0-9 ]', '', (s or '').lower()).strip()

def _to_int(v, fallback=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return fallback

def catalog_full(cid):
    r = one('SELECT * FROM school_catalog WHERE id = ?', (cid,))
    if not r:
        return None
    try:
        r['aliases'] = json.loads(r['aliases'] or '[]')
    except Exception:
        r['aliases'] = []
    try:
        r['prereqs'] = json.loads(r['prereqs'] or '[]')
    except Exception:
        r['prereqs'] = []
    r['lors_required'] = int(r['lors_required'] or 0)
    r['essay'] = int(r['essay'] or 0)
    r['custom'] = int(r['custom'] or 0)
    return r

def catalog_search(qstr, limit=12):
    rows = q('SELECT * FROM school_catalog')
    nq = norm_text(qstr)
    if not nq:
        return [{k: r[k] for k in ('id', 'name', 'program_types', 'location', 'url', 'exam', 'app_opens', 'app_closes', 'fee')} for r in sorted(rows, key=lambda r: r['name'].lower())[:200]]
    scored = []
    for r in rows:
        name = norm_text(r['name'])
        try:
            aliases = [norm_text(a) for a in json.loads(r['aliases'] or '[]')]
        except Exception:
            aliases = []
        loc = norm_text(r['location'])
        score = None
        if name.startswith(nq):
            score = 0
        elif nq in name:
            score = 1
        elif any(nq in a for a in aliases):
            score = 2
        elif any(a.startswith(nq) for a in aliases):
            score = 1.5
        elif nq.split() and all(tok in name for tok in nq.split()):
            score = 3
        elif nq in loc or (nq == 'or' and loc.endswith(' or')) or (nq == 'oregon' and ' or' in ' ' + loc):
            score = 4
        if score is not None:
            scored.append((score, r))
    scored.sort(key=lambda x: (x[0], x[1]['name'].lower()))
    return [{k: r[k] for k in ('id', 'name', 'program_types', 'location', 'url', 'exam', 'app_opens', 'app_closes', 'fee')} for _, r in scored[:limit]]

def normalize_catalog_fields(body):
    aliases = body.get('aliases')
    if isinstance(aliases, str):
        aliases = [a.strip() for a in aliases.split(',') if a.strip()]
    if not isinstance(aliases, list):
        aliases = []
    prereqs = body.get('prereqs')
    if isinstance(prereqs, str):
        out = []
        for line in prereqs.splitlines():
            line = line.strip()
            if not line:
                continue
            if ',' in line:
                lab, cat = line.split(',', 1)
                out.append({'label': lab.strip(), 'category': cat.strip() or 'Prerequisite'})
            else:
                out.append({'label': line, 'category': 'Prerequisite'})
        prereqs = out
    if not isinstance(prereqs, list):
        prereqs = []
    norm = []
    for p in prereqs:
        if isinstance(p, dict) and clean(p.get('label')):
            norm.append({'label': clean(p['label']), 'category': clean(p.get('category'), 'Prerequisite')})
        elif isinstance(p, str) and p.strip():
            norm.append({'label': p.strip(), 'category': 'Prerequisite'})
    return {
        'aliases': json.dumps(aliases),
        'prereqs': json.dumps(norm),
        'program_types': clean(body.get('program_types')),
        'location': clean(body.get('location')),
        'url': clean(body.get('url')),
        'exam': clean(body.get('exam')),
        'lors_required': _to_int(body.get('lors_required'), 0),
        'essay': 1 if body.get('essay') in (1, '1', True, 'true') else 0,
        'app_opens': clean_date(body.get('app_opens')),
        'app_closes': clean_date(body.get('app_closes')),
        'fee': clean(body.get('fee')),
        'notes': clean(body.get('notes')),
    }

@route('GET', '/api/catalog')
def list_catalog(h, params, query):
    try:
        limit = int(query.get('limit', '12'))
    except ValueError:
        limit = 12
    return catalog_search(query.get('q', ''), limit)

@route('GET', r'/api/catalog/(\d+)')
def get_catalog(h, params, query):
    r = catalog_full(int(params[0]))
    if not r:
        raise ApiError(404, 'Directory entry not found')
    return r

@route('POST', '/api/catalog')
def post_catalog(h, params, query):
    body = h.read_json()
    name = clean(body.get('name'))
    if not name:
        raise ApiError(400, 'name is required')
    f = normalize_catalog_fields(body)
    cid = run("""INSERT INTO school_catalog (name, aliases, program_types, location, url, exam, prereqs, lors_required, essay, app_opens, app_closes, fee, notes, custom, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""", (
        name, f['aliases'], f['program_types'], f['location'], f['url'], f['exam'], f['prereqs'],
        f['lors_required'], f['essay'], f['app_opens'], f['app_closes'], f['fee'], f['notes'], now()))[0]
    return catalog_full(cid)

@route('PATCH', r'/api/catalog/(\d+)')
def patch_catalog(h, params, query):
    cid = int(params[0])
    cur = one('SELECT * FROM school_catalog WHERE id = ?', (cid,))
    if not cur:
        raise ApiError(404, 'Directory entry not found')
    body = h.read_json()
    f = normalize_catalog_fields(body)
    merged = {
        'name': clean(body['name']) if 'name' in body and clean(body['name']) else cur['name'],
        'aliases': f['aliases'] if 'aliases' in body else cur['aliases'],
        'program_types': f['program_types'] if 'program_types' in body else cur['program_types'],
        'location': f['location'] if 'location' in body else cur['location'],
        'url': f['url'] if 'url' in body else cur['url'],
        'exam': f['exam'] if 'exam' in body else cur['exam'],
        'prereqs': f['prereqs'] if 'prereqs' in body else cur['prereqs'],
        'lors_required': f['lors_required'] if 'lors_required' in body else cur['lors_required'],
        'essay': f['essay'] if 'essay' in body else cur['essay'],
        'app_opens': f['app_opens'] if 'app_opens' in body else cur['app_opens'],
        'app_closes': f['app_closes'] if 'app_closes' in body else cur['app_closes'],
        'fee': f['fee'] if 'fee' in body else cur['fee'],
        'notes': f['notes'] if 'notes' in body else cur['notes'],
    }
    run("""UPDATE school_catalog SET name=?, aliases=?, program_types=?, location=?, url=?, exam=?, prereqs=?, lors_required=?, essay=?, app_opens=?, app_closes=?, fee=?, notes=? WHERE id=?""", (
        merged['name'], merged['aliases'], merged['program_types'], merged['location'], merged['url'], merged['exam'],
        merged['prereqs'], merged['lors_required'], merged['essay'], merged['app_opens'], merged['app_closes'], merged['fee'], merged['notes'], cid))
    return catalog_full(cid)

@route('DELETE', r'/api/catalog/(\d+)')
def delete_catalog(h, params, query):
    _, changes = run('DELETE FROM school_catalog WHERE id = ?', (int(params[0]),))
    if not changes:
        raise ApiError(404, 'Directory entry not found')
    return {'deleted': True}

@route('POST', '/api/programs/from-catalog')
def post_from_catalog(h, params, query):
    body = h.read_json()
    cid = body.get('catalog_id')
    cat = one('SELECT * FROM school_catalog WHERE id = ?', (int(cid),)) if cid not in (None, '') else None
    if not cat:
        raise ApiError(404, 'Directory entry not found')
    try:
        prereqs = json.loads(cat['prereqs'] or '[]')
    except Exception:
        prereqs = []
    payload = {
        'school': clean(body.get('school')) or cat['name'],
        'program_type': clean(body.get('program_type')) or cat['program_types'],
        'location': clean(body.get('location')) or cat['location'],
        'url': clean(body.get('url')) or cat['url'],
        'deadline': clean_date(body.get('deadline')) or clean_date(cat.get('app_closes')),
        'status': clean(body.get('status')) or 'Not Started',
        'priority': body.get('priority', 2),
        'gpa': clean(body.get('gpa')),
        'test_score': clean(body.get('test_score')),
        'notes': clean(body.get('notes')),
    }
    extra = []
    if cat['exam']:
        extra.append('Entrance exam: %s' % cat['exam'])
    if int(cat['lors_required'] or 0):
        extra.append('%d letters of recommendation' % int(cat['lors_required']))
    if int(cat['essay'] or 0):
        extra.append('Essay / personal statement required')
    window_bits = []
    if cat.get('app_opens'):
        window_bits.append('opens %s' % cat['app_opens'])
    if cat.get('app_closes'):
        window_bits.append('closes %s' % cat['app_closes'])
    if window_bits:
        extra.append('Application window: ' + ', '.join(window_bits))
    if cat.get('fee'):
        extra.append('Application fee: %s' % cat['fee'])
    if cat['notes']:
        extra.append(cat['notes'])
    extra.append('Auto-filled from the built-in school directory — verify all details on the official portal.')
    if extra:
        payload['notes'] = ((payload['notes'] + '\n') if payload['notes'] else '') + '\n'.join(extra)
    prog = create_program(payload)
    pid = prog['id']
    if body.get('make_checklist', True):
        for p in prereqs:
            label = p['label'] if isinstance(p, dict) else str(p)
            category = p.get('category', 'Prerequisite') if isinstance(p, dict) else 'Prerequisite'
            run('INSERT INTO requirements (program_id, label, category, status, notes) VALUES (?, ?, ?, ?, ?)',
                (pid, label, category, 'Needed', 'From school directory — verify'))
        if int(cat['essay'] or 0):
            run('INSERT INTO requirements (program_id, label, category, status, notes) VALUES (?, ?, ?, ?, ?)',
                (pid, 'Personal statement', 'Essay', 'Needed', ''))
        if int(cat['lors_required'] or 0):
            run('INSERT INTO requirements (program_id, label, category, status, notes) VALUES (?, ?, ?, ?, ?)',
                (pid, '%d letters of recommendation' % int(cat['lors_required']), 'LOR', 'Needed', ''))
    add_note(pid, 'Auto-filled from school directory: %s' % cat['name'])
    return program_with_meta(pid)

class Handler(BaseHTTPRequestHandler):
    server_version = 'NurseTrack/1.0'
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def read_json(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length > 2 * 1024 * 1024:
            raise ApiError(413, 'Payload too large')
        data = self.rfile.read(length) if length else b''
        if not data:
            return {}
        try:
            return json.loads(data.decode('utf-8'))
        except Exception:
            raise ApiError(400, 'Invalid JSON body')

    def read_raw(self, limit=25 * 1024 * 1024):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length > limit:
            raise ApiError(413, 'Payload too large')
        return self.rfile.read(length) if length else b''

    def send_json(self, code, obj):
        data = json.dumps(obj).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve_static(self, path):
        rel = 'index.html' if path == '/' else path.lstrip('/')
        full = (PUBLIC_DIR / rel).resolve()
        if not str(full).startswith(str(PUBLIC_DIR.resolve())):
            self.send_response(403)
            self.send_header('Content-Length', '9')
            self.end_headers()
            self.wfile.write(b'Forbidden')
            return
        if not full.is_file():
            if '.' in full.name:
                self.send_response(404)
                self.send_header('Content-Length', '9')
                self.end_headers()
                self.wfile.write(b'Not found')
                return
            full = PUBLIC_DIR / 'index.html'
        data = full.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', MIME.get(full.suffix.lower(), 'application/octet-stream'))
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(data)

    def handle_api(self, method):
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith('/api/'):
            self.serve_static(path)
            return
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            for m, rx, keys, fn, raw in ROUTES:
                if m != method:
                    continue
                match = rx.match(path)
                if not match:
                    continue
                params = list(match.groups())
                result = fn(self, params, query)
                if raw:
                    return
                self.send_json(200, result)
                return
            self.send_json(404, {'error': 'Unknown API endpoint'})
        except ApiError as e:
            self.send_json(e.code, {'error': e.message})
        except BrokenPipeError:
            pass
        except Exception as e:
            try:
                self.send_json(500, {'error': str(e)})
            except Exception:
                pass

    def do_GET(self):
        self.handle_api('GET')

    def do_POST(self):
        self.handle_api('POST')

    def do_PATCH(self):
        self.handle_api('PATCH')

    def do_PUT(self):
        self.handle_api('PUT')

    def do_DELETE(self):
        self.handle_api('DELETE')

def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print('Nursing Tracker (Python) running at http://%s:%d' % (HOST, PORT))
    print('Open that address in a browser. Press Ctrl+C to stop.')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()
