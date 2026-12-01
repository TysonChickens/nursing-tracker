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
shutil.copy(os.path.join(ROOT, 'public', 'app.js'), os.path.join(docs, 'app.js'))

print('generated docs/: seed-data.js (%d catalog, %d programs), styles.css, app.js' % (
    len(seed['school_catalog']), len(seed['programs'])))
