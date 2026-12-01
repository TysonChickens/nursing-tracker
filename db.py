import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get('DATA_DIR') or (Path(__file__).resolve().parent / 'data'))
UPLOAD_DIR = DATA_DIR / 'uploads'
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(str(DATA_DIR / 'tracker.db'), check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute('PRAGMA journal_mode=WAL')
conn.execute('PRAGMA foreign_keys=ON')
lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS statuses (
  label TEXT PRIMARY KEY,
  ord INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS programs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  school TEXT NOT NULL,
  program_type TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  deadline TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Not Started',
  priority INTEGER NOT NULL DEFAULT 2,
  gpa TEXT NOT NULL DEFAULT '',
  test_score TEXT NOT NULL DEFAULT '',
  applied_date TEXT NOT NULL DEFAULT '',
  decision_date TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requirements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  program_id INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'Prerequisite',
  status TEXT NOT NULL DEFAULT 'Needed',
  grade TEXT NOT NULL DEFAULT '',
  term TEXT NOT NULL DEFAULT '',
  due_date TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS lors (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  program_id INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  relationship TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Not Requested',
  requested_date TEXT NOT NULL DEFAULT '',
  submitted_date TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  type TEXT NOT NULL DEFAULT 'Other',
  program_id INTEGER REFERENCES programs(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'Draft',
  version TEXT NOT NULL DEFAULT 'v1',
  notes TEXT NOT NULL DEFAULT '',
  file_name TEXT NOT NULL DEFAULT '',
  file_path TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  program_id INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'note',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS school_catalog (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  aliases TEXT NOT NULL DEFAULT '[]',
  program_types TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  exam TEXT NOT NULL DEFAULT '',
  prereqs TEXT NOT NULL DEFAULT '[]',
  lors_required INTEGER NOT NULL DEFAULT 0,
  essay INTEGER NOT NULL DEFAULT 0,
  app_opens TEXT NOT NULL DEFAULT '',
  app_closes TEXT NOT NULL DEFAULT '',
  fee TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  custom INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
"""

DEFAULT_STATUSES = [
    'Not Started', 'In Progress', 'Requirements Met', 'Submitted', 'Under Review',
    'Interview', 'Accepted', 'Waitlisted', 'Rejected', 'Withdrawn',
]

def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')

def q(sql, args=()):
    with lock:
        cur = conn.execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
        conn.commit()
        return rows

def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None

def run(sql, args=()):
    with lock:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid, cur.rowcount

def add_note(program_id, body, kind='system'):
    run('INSERT INTO notes (program_id, body, kind, created_at) VALUES (?, ?, ?, ?)',
        (program_id, body, kind, now()))

def seed_statuses():
    for i, s in enumerate(DEFAULT_STATUSES):
        run('INSERT OR IGNORE INTO statuses (label, ord) VALUES (?, ?)', (s, i))

PREREQ_STD = [
    {'label': 'Anatomy & Physiology I + II', 'category': 'Prerequisite'},
    {'label': 'Microbiology', 'category': 'Prerequisite'},
    {'label': 'General Chemistry', 'category': 'Prerequisite'},
    {'label': 'Statistics', 'category': 'Prerequisite'},
    {'label': 'Psychology', 'category': 'Prerequisite'},
    {'label': 'English Composition', 'category': 'Prerequisite'},
    {'label': 'Nutrition', 'category': 'Prerequisite'},
]

CATALOG_ENTRIES = [
    ('University of Washington School of Nursing', ['UW', 'UW Seattle'], 'BSN', 'Seattle, WA', 'https://nursing.uw.edu/', 'Not required for UW BSN', 2, 1, 'Verified 2026-12-01: official site is nursing.uw.edu (washington.edu/nursing is not the school site). UW BSN page states no School of Nursing application fee and TEAS not required; typical BSN deadline Feb 1 — verify current cycle on nursing.uw.edu.'),
    ('Seattle University College of Nursing', ['Seattle U', 'Seattle University'], 'ABSN / BSN / MSN', 'Seattle, WA', 'https://www.seattleu.edu/nursing', 'TEAS', 2, 1, 'ABSN applications typically due mid-January (rolling). Verify on portal.'),
    ('Johns Hopkins University School of Nursing', ['JHU', 'Johns Hopkins'], 'MSN (entry) / ABSN', 'Baltimore, MD', 'https://nursing.jhu.edu', 'None listed (verify)', 3, 1, 'MSN-Entry typical deadline: mid-December. Verify on portal.'),
    ('UCLA School of Nursing', ['UCLA'], 'BSN', 'Los Angeles, CA', 'https://www.nursing.ucla.edu', 'TEAS', 2, 1, 'Typical deadline: Dec 1. Verify on portal.'),
    ('UCSF School of Nursing', ['UCSF'], 'BSN / MSN', 'San Francisco, CA', 'https://nursing.ucsf.edu', 'None listed (verify)', 2, 1, 'Typical deadline: January. Verify on portal.'),
    ('Emory University Nell Hodgson Woodruff School of Nursing', ['Emory'], 'BSN / ABSN / MSN', 'Atlanta, GA', 'https://www.nursing.emory.edu', 'TEAS or HESI', 2, 1, 'Deadlines vary by program — verify on portal.'),
    ('Duke University School of Nursing', ['Duke'], 'BSN / MSN', 'Durham, NC', 'https://www.nursing.duke.edu', 'None listed (verify)', 2, 1, 'Typical BSN deadline: January. Verify on portal.'),
    ('Yale School of Nursing', ['Yale'], 'MSN', 'New Haven, CT', 'https://nursing.yale.edu', 'None listed (verify)', 3, 1, 'Verify current deadline on portal.'),
    ('University of Michigan School of Nursing', ['Michigan', 'UMich'], 'BSN', 'Ann Arbor, MI', 'https://www.nursing.umich.edu', 'None listed (verify)', 2, 1, 'Typical deadline: Dec 1. Verify on portal.'),
    ('UNC School of Nursing', ['UNC', 'UNC Chapel Hill'], 'BSN', 'Chapel Hill, NC', 'https://www.nursing.unc.edu', 'TEAS', 2, 1, 'Typical deadline: February. Verify on portal.'),
    ('UT Austin School of Nursing', ['UT Austin', 'University of Texas'], 'BSN', 'Austin, TX', 'https://www.nursing.utexas.edu', 'TEAS', 2, 1, 'Typical deadline: December. Verify on portal.'),
    ('Ohio State University College of Nursing', ['Ohio State', 'OSU'], 'BSN', 'Columbus, OH', 'https://nursing.osu.edu/', 'TEAS', 2, 1, 'Corrected: canonical site is nursing.osu.edu (the www.nursing.osu.edu variant 404s). Typical deadline: November. Verify on portal.'),
    ('Vanderbilt University School of Nursing', ['Vanderbilt'], 'MSN', 'Nashville, TN', 'https://www.nursing.vanderbilt.edu', 'None listed (verify)', 3, 1, 'Verify current deadline on portal.'),
    ('University of Pennsylvania School of Nursing', ['Penn Nursing', 'UPenn'], 'BSN', 'Philadelphia, PA', 'https://www.nursing.upenn.edu', 'None listed (verify)', 2, 1, 'Typical deadline: January. Verify on portal.'),
    ('Columbia University School of Nursing', ['Columbia'], 'MSN', 'New York, NY', 'https://www.nursing.columbia.edu', 'None listed (verify)', 3, 1, 'Verify current deadline on portal.'),
    ('NYU Rory Meyers College of Nursing', ['NYU'], 'BSN / MSN', 'New York, NY', 'https://www.nursing.nyu.edu', 'None listed (verify)', 2, 1, 'Verify current deadline on portal.'),
    ('Mayo Clinic College of Medicine & Science (School of Health Sciences)', ['Mayo'], 'DNAP / graduate only — Mayo has no BSN (no school of nursing)', 'Rochester, MN', 'https://college.mayo.edu/', 'None listed (verify)', 2, 1, 'Verified 2026-12-01: Mayo Clinic states it has no school of nursing and no undergraduate nursing degree; DNAP is offered via the School of Health Sciences (college.mayo.edu).'),
    ('Rush University College of Nursing', ['Rush'], 'MSN / DNP / PhD (graduate only)', 'Chicago, IL', 'https://www.rushu.rush.edu/college-nursing', 'None (applies via NursingCAS)', 2, 1, 'Verified 2026-12-01: Rush College of Nursing is graduate-only and applies via NursingCAS (rushu.rush.edu/college-nursing). Verify current deadline on portal.'),
    ('Case Western Reserve University Frances Payne Bolton School of Nursing', ['Case Western'], 'BSN', 'Cleveland, OH', 'https://nursing.case.edu', 'TEAS or HESI', 2, 1, 'Verify current deadline on portal.'),
]

ADN_PREREQS = [
    {'label': 'Anatomy & Physiology I + II', 'category': 'Prerequisite'},
    {'label': 'Microbiology', 'category': 'Prerequisite'},
    {'label': 'Psychology', 'category': 'Prerequisite'},
    {'label': 'English Composition', 'category': 'Prerequisite'},
    {'label': 'College Math', 'category': 'Prerequisite'},
    {'label': 'TEAS / HESI entrance exam', 'category': 'Entrance exam'},
]

OREGON_ENTRIES = [
    ('Oregon Health & Science University School of Nursing', ['OHSU'], 'BSN / ABSN / MSN / DNP', 'Portland, OR (+ regional: Ashland, Klamath Falls, La Grande, Monmouth)', 'https://www.ohsu.edu/school-of-nursing/admissions', 'None for ABSN (verify BSN)', '2026-08-06', '2027-02-15', '$70 ugrad / $90 grad (NursingCAS)', 2, 1, 'Canonical portal is ohsu.edu/school-of-nursing/admissions (ohsu.edu/nursing 404s \u2014 do not use). Verified 2026-12-01 live (ohsu.edu/school-of-nursing/admissions + NursingCAS): 2026-27 NursingCAS cycle opened Aug 6, 2026. 3-yr BSN Portland fall 2027: Feb 15, 2027; Ashland/Klamath Falls/La Grande/Monmouth: priority Feb 15, 2027, final Apr 15, 2027. ABSN: Portland & Bend Jan 5, 2027; Ashland priority Jan 5, final Feb 1, 2027. Fee $70 ugrad / $90 grad.'),
    ('University of Portland School of Nursing', ['UP', 'UPortland'], 'BSN / MSN / DNP', 'Portland, OR', 'https://nursing.up.edu', 'None listed (test-optional through Fall 2027)', '2026-08-01', '2027-02-15', '$0 (no fee through Fall 2027)', 1, 1, 'Verified 2026-12-01 (nursing.up.edu / up.edu FAQ): first-year BSN final deadline Feb 15, 2027 (Early Action Dec 1, 2026); transfer BSN Fall 2027 application opened Aug 1, 2026 and closes Jan 15, 2027; no application fee for entry terms through Fall 2027.'),
    ('George Fox University School of Nursing', ['George Fox'], 'BSN / ABSN / DNP', 'Newberg, OR (nursing courses in Portland)', 'https://www.georgefox.edu/nursing', 'verify', '', '2027-02-01', 'verify', 2, 1, 'Verified 2026-12-01 (georgefox.edu/admission/application-deadlines + NursingCAS program pages): BSN admits fall and spring; fall 2027 application deadline Feb 1, 2027 (spring 2027 cycle closed); graduate NursingCAS cycle opened Sept 2026, deadline Feb 1, 2027 for fall 2027. Exact BSN open date and fee not published — check the admissions page.'),
    ('Linfield University School of Nursing', ['Linfield'], 'BSN / ABSN / MEPN', 'Portland, OR (nursing campus; HQ McMinnville)', 'https://www.linfield.edu/admission/nursing-admission', 'verify', '2026-08-06', '2027-02-01', '$65 NursingCAS (ABSN per catalog; $85 MEPN)', 2, 1, 'Verified 2026-12-01 (catalog.linfield.edu + linfield.edu): ABSN summer-2027-intake deadline Feb 1, 2027 via NursingCAS; catalog fee $65 (ABSN) / $85 (MEPN) — NursingCAS standard fees $70 ugrad / $90 grad may apply. Traditional BSN has fall and spring starts (72 seats/cohort).'),
    ('Warner Pacific University School of Nursing', ['Warner Pacific'], 'BSN', 'Portland, OR', 'https://www.warnerpacific.edu/programs/nursing-bsn/', 'verify', '', '', '$0 application fee ($200 tuition deposit only after acceptance)', 2, 1, 'Verified 2026-12-01 live (warnerpacific.edu/programs/nursing-bsn/): BSN application via Slate; fall (late Aug) and spring (mid-Jan) starts; no application fee — a $200 tuition deposit is due only after acceptance. Essay + 2 recommenders required.'),
    ('Oregon Institute of Technology — Nursing (Oregon Tech)', ['Oregon Tech', 'OIT'], 'BSN (degree awarded by OHSU via OIT partnership)', 'Klamath Falls, OR (+ Portland-Metro)', 'https://www.oit.edu/academics/degrees/nursing', 'None (via OHSU NursingCAS)', '2026-08-06', '2027-02-15', '$70 (NursingCAS)', 2, 1, 'Verified 2026-12-01 live (oit.edu/academics/degrees/nursing): BSN degree is awarded by OHSU; apply through OHSU NursingCAS. Klamath Falls (regional campus): priority deadline Feb 15, 2027, final Apr 15, 2027.'),
    ('Portland Community College — Nursing', ['PCC'], 'ADN (OCNE)', 'Portland, OR', 'https://www.pcc.edu/programs/nursing/aas-nursing/apply/', 'HSRT-AD in Phase II (ALEKS math placement required)', '2026-12-02', '2027-02-15', '$70 (NCAS application fee)', 0, 0, 'Corrected 2026-12-01 from the live pcc.edu apply page: the PCC Nursing Fall 2027 NCAS application opens Dec 2, 2026 and the deadline is Feb 15, 2027 8:59pm PST with a $70 NCAS fee. Dec 14, 2026 is only the PCC general admission deadline (applying to PCC itself is free). Point-based Phase I; top 80-100 advance to Phase II (HSRT-AD + panel interview); ~40 seats from 400+ applicants; cohort starts Sept 20, 2027.', ADN_PREREQS),
    ('Clackamas Community College — Nursing', ['CCC'], 'ADN (OCNE)', 'Oregon City, OR', 'https://www.clackamas.edu/academics/degrees-certificates/nursing-rn', 'None listed (point-based)', '2026-09-01', '2027-02-16', '$70 NursingCAS (first ugrad program; $55 each additional)', 0, 0, 'Verified 2026-12-01 live (clackamas.edu nursing-rn page): NursingCAS application opens Sep 1, 2026 (CCC-specific sections open in December); deadline Feb 16, 2027. 30-36 seats/fall; 56-point Phase I, top 70-100 to interview/essay; no TEAS/HESI listed for 2026-27.', ADN_PREREQS),
    ('Chemeketa Community College — Nursing', ['Chemeketa'], 'ADN', 'Salem, OR', 'https://www.chemeketa.edu/programs-classes/program-finder/nursing/', 'Kaplan entrance exam ($100/test)', '2027-02-01', '2027-02-05', 'verify (Kaplan exam $100/test is separate)', 0, 0, 'Verified 2026-12-01 live (chemeketa.edu nursing page): 2027 Nursing Application Guide window is 8am Feb 1, 2027 - 5pm Feb 5, 2027. Kaplan entrance exam worth 20 application points, $100/test; testing date assigned after the window closes.', ADN_PREREQS),
    ('Lane Community College — Nursing', ['LCC'], 'ADN (OCNE) / RN-BSN', 'Eugene, OR', 'https://www.lanecc.edu/programs-academics/areas-study/health-medical-and-fitness/registered-nurse/program-study', 'verify', '', '', 'verify ($25 deposit in the 2026 cycle)', 0, 0, 'As of 2026-12-01 the Fall 2027 ADN window is not yet published (lanecc.edu program page verified live). The 2026 cycle used a Target-X LCC portal with a $25 deposit. Cohort ~85 seats/yr, fall start; 3.0 continuing GPA required.', ADN_PREREQS),
    ('Mt. Hood Community College — Nursing', ['MHCC'], 'ADN (OCNE)', 'Gresham, OR', 'https://www.mhcc.edu/NursingApply/', 'verify', '2026-11-02', '2027-02-15', 'verify', 0, 0, 'Verified 2026-12-01 (mhcc.edu/NursingApply "How to Get Started"): Fall 2027 / Winter 2028 applications accepted Nov 2, 2026 through Feb 15, 2027; early-application bonus if submitted by Jan 15, 2027; ~72 seats/year.', ADN_PREREQS),
    ('Rogue Community College — Nursing', ['RCC'], 'ADN (OCNE)', 'Grants Pass, OR', 'https://www.roguecc.edu/degrees-and-programs/degrees-and-certificates/health-professions-public-safety-pathway/nursing/', 'Essay in Phase II', '2026-12-01', '2027-02-15', '$100 ADN / $60 PN (RCC Marketplace)', 0, 0, 'Verified 2026-12-01 (roguecc.edu nursing pages): ADN application window Dec 1, 2026 - Feb 15, 2027 11:59pm, classes begin fall 2027; ADN fee $100, PN $60; two-phase point system + essay; 3.0 prereq GPA; ~32 fall + 24 spring seats.', ADN_PREREQS),
    ('Southwestern Oregon Community College — Nursing', ['SWOCC'], 'ADN (OCNE)', 'Coos Bay, OR', 'https://www.socc.edu/nursing', 'Kaplan exam + essay in Phase 2', '2027-01-02', '2027-02-15', '$50 nonrefundable application fee', 0, 0, 'Verified 2026-12-01 live (socc.edu/nursing FAQ): Fall 2027 applications accepted Jan 2, 2027 through Feb 15, 2027 by 5pm; $50 non-refundable application fee; OCNE; essay + Kaplan exam in April for selected applicants; provisional acceptance in June.', ADN_PREREQS),
    ('Columbia Gorge Community College — Nursing', ['CGCC'], 'ADN (OCNE)', 'The Dalles, OR', 'https://www.cgcc.edu/nursing', 'verify', '', '', '$50 non-refundable processing fee (2026-27 packet)', 0, 0, 'Verified 2026-12-01 live (cgcc.edu/nursing + cgcc.edu/nursing-admissions): application typically available in October, deadline in February (2026-27 cycle: Feb 26, 2026) with $50 non-refundable fee paid via my.cgcc.edu; ~30 seats. Fall 2027 packet not yet posted — check cgcc.edu/nursing-admissions.', ADN_PREREQS),
    ('Clatsop Community College — Nursing', ['Clatsop CC'], 'ADN (OCNE)', 'Astoria, OR', 'https://www.clatsopcc.edu/study/nursing/', 'TEAS required (~$120 paid to ATI)', '2027-01-04', '2027-02-16', 'TEAS ~$120 via ATI (no school fee listed)', 0, 0, 'Verified 2026-12-01 live (clatsopcc.edu/study/nursing): 2027 Nursing Program Application accepted on/after Jan 4, 2027; Fall 2027 deadline Feb 16, 2027; TEAS mandatory (scores dated on/after Aug 16, 2026); 24 seats; info sessions Nov 2026 - Jan 2027.', ADN_PREREQS),
    ('Klamath Community College — Nursing', ['KCC'], 'LPN / ADN / RN-BSN (BSNCCC)', 'Klamath Falls, OR', 'https://www.klamathcc.edu/nursing', 'verify', '', '', 'verify', 0, 0, 'Verified 2026-12-01 live (klamathcc.edu/nursing): RN-transition program ON HOLD for 2027 (resumes 2028); RN-to-BSN (BSNCCC) applications open June 2027; LPN and RN programs use a points system posted when applications open.', ADN_PREREQS),
    ('Blue Mountain Community College — Nursing', ['BMCC'], 'ADN (OCNE)', 'Pendleton, OR', 'https://www.bluecc.edu/nursing', 'verify', '2027-01-04', '2027-02-16', '$50.00 nonrefundable', 0, 0, 'Verified 2026-12-01 live (bluecc.edu/nursing): Fall 2027 application period Jan 4, 2027 8am - Feb 16, 2027 5pm with $50.00 nonrefundable fee due at application; Step 2 interview Apr 2, 2027; min 3.0 GPA + 28 prereq credits.', ADN_PREREQS),
    ('Linn-Benton Community College — Nursing', ['LBCC'], 'ADN (lottery) / RN-BSN (BSNCCC)', 'Albany, OR (Healthcare Occupations Center, Lebanon)', 'https://www.linnbenton.edu/nursing', 'HESI A2 required', '', '', 'verify', 0, 0, 'Verified 2026-12-01 live (linnbenton.edu/nursing): ADN applications are generally accepted during spring term for the fall cohort — exact 2027 dates vary annually, check the Nursing Application Guide; lottery-based selection with in-district priority; HESI A2 + approved healthcare credential required; RN-to-BSN via BSNCCC.', ADN_PREREQS),
    ('Central Oregon Community College — Nursing', ['COCC'], 'ADN', 'Bend, OR (+ Madras)', 'https://cocc.edu/programs/nursing/', 'TEAS or HSRT-AD required', '2027-03-01', '2027-04-30', 'verify', 0, 0, 'Verified 2026-12-01 (cocc.edu/programs/nursing/nursing-program-application-information): Fall 2027 nursing application opens Mar 1, 2027 8:00am, closes Apr 30, 2027 5:00pm; TEAS or HSRT-AD required; 48 seats Bend + 8 Madras.', ADN_PREREQS),
    ('Umpqua Community College — Nursing', ['UCC'], 'ADN / LPN / LPN-to-RN advanced placement (OCNE)', 'Roseburg, OR', 'https://www.umpqua.edu/nursing', 'verify', '', '', 'verify', 0, 0, '2027 window not published as of 2026-12-01 (umpqua.edu/nursing verified live). Apply page: umpqua.edu/academics/find-your-path/rn-apply/; RN AAS with OHSU bachelor’s transfer option; LPN-to-RN advanced placement via OCNE.', ADN_PREREQS),
    ('Oregon Coast Community College — Nursing', ['OCC', 'OCCC'], 'ADN (AAS) / LPN-to-RN / RN-BSN (BSNCCC)', 'Newport, OR (+ Lincoln City)', 'https://oregoncoast.edu/academics/programs/nursing-allied-health/aas-nursing-degree/', 'verify', '', '', '$200 application fee (+$200 seat deposit if accepted)', 0, 0, 'Corrected 2026-12-01: Oregon Coast CC’s official domain is oregoncoast.edu (orcoastcc.edu not verifiable). Verified live: AAS Nursing application typically opens in January and closes end of March for the fall cohort — confirm exact 2027 dates on the nursing page; $200 application fee; LPN-to-RN not accepting applications in 2027; RN-to-BSN (BSNCCC) 2nd cohort applications open June 2027.', ADN_PREREQS),
]

def seed_catalog():
    t = now()
    for e in CATALOG_ENTRIES:
        run("""INSERT INTO school_catalog (name, aliases, program_types, location, url, exam, prereqs, lors_required, essay, app_opens, app_closes, fee, notes, custom, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""", (
            e[0], json.dumps(e[1]), e[2], e[3], e[4], e[5], json.dumps(PREREQ_STD), e[6], e[7], '', '', '', e[8], t))
    for e in OREGON_ENTRIES:
        prereqs = e[12] if len(e) > 12 else PREREQ_STD
        run("""INSERT INTO school_catalog (name, aliases, program_types, location, url, exam, prereqs, lors_required, essay, app_opens, app_closes, fee, notes, custom, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""", (
            e[0], json.dumps(e[1]), e[2], e[3], e[4], e[5], json.dumps(prereqs), e[9], e[10], e[6], e[7], e[8], e[11], t))

def seed_demo():
    t = now()
    pid = run("""INSERT INTO programs
        (school, program_type, location, url, deadline, status, priority, gpa, test_score, applied_date, decision_date, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        'Seattle University', 'ABSN', 'Seattle, WA', 'https://www.seattleu.edu/nursing',
        '2026-01-15', 'In Progress', 1, '3.82', 'TEAS 88', '', '',
        'Rolling admissions; essay required.', t, t))[0]
    for r in [
        (pid, 'Microbiology', 'Prerequisite', 'Completed', 'A-', 'Fall 2024', '', ''),
        (pid, 'Anatomy & Physiology I + II', 'Prerequisite', 'In Progress', '', 'Winter 2026', '2026-03-20', 'Lab included'),
        (pid, 'TEAS exam', 'Entrance exam', 'Needed', '', '', '2025-12-10', 'Register at least 2 weeks ahead'),
        (pid, 'Personal statement', 'Essay', 'In Progress', '', '', '2026-01-05', ''),
        (pid, '2 letters of recommendation', 'LOR', 'In Progress', '', '', '2026-01-10', ''),
    ]:
        run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', r)
    run('INSERT INTO lors (program_id, name, email, relationship, status, requested_date, submitted_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'Dr. Maya Chen', 'mchen@example.edu', 'Professor, A&P', 'Submitted', '2025-11-01', '2025-11-20', ''))
    run('INSERT INTO lors (program_id, name, email, relationship, status, requested_date, submitted_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'James Ortiz, RN', 'jortiz@example.org', 'Clinical supervisor', 'Requested', '2025-12-01', '', 'Waiting on reply'))
    add_note(pid, 'Program added to tracker')
    add_note(pid, 'Confirmed ABSN requires TEAS (min 78) and 2 LORs', 'note')

    pid = run("""INSERT INTO programs
        (school, program_type, location, url, deadline, status, priority, gpa, test_score, applied_date, decision_date, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        'University of Washington', 'BSN', 'Seattle, WA', 'https://nursing.uw.edu/',
        '2026-02-01', 'Not Started', 2, '3.82', '', '', '',
        'Competitive; strong science GPA helps.', t, t))[0]
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'Chemistry', 'Prerequisite', 'Needed', '', '', '2026-01-20', ''))
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'Statistics', 'Prerequisite', 'Completed', 'B+', 'Spring 2025', '', ''))
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'Personal statement', 'Essay', 'Needed', '', '', '2026-01-25', ''))
    add_note(pid, 'Program added to tracker')

    pid = run("""INSERT INTO programs
        (school, program_type, location, url, deadline, status, priority, gpa, test_score, applied_date, decision_date, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        'Johns Hopkins University', 'MSN — Entry to Nursing', 'Baltimore, MD', 'https://nursing.jhu.edu',
        '2025-12-15', 'Submitted', 1, '3.82', 'TEAS 91', '2025-11-28', '',
        'Interview invites typically in January.', t, t))[0]
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'All prerequisites', 'Prerequisite', 'Completed', '', '', '', 'Verified via transcript'))
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, '3 letters of recommendation', 'LOR', 'Completed', '', '', '', ''))
    run('INSERT INTO lors (program_id, name, email, relationship, status, requested_date, submitted_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'Dr. Priya Nair', 'pnair@example.edu', 'Professor', 'Submitted', '2025-10-01', '2025-10-25', ''))
    add_note(pid, 'Program added to tracker')
    add_note(pid, 'Application submitted — status changed to Submitted')

    pid = run("""INSERT INTO programs
        (school, program_type, location, url, deadline, status, priority, gpa, test_score, applied_date, decision_date, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
        'Oregon Health & Science University', 'ABSN', 'Portland, OR', 'https://www.ohsu.edu/school-of-nursing/admissions',
        '2026-03-01', 'Under Review', 3, '3.82', 'HESI A2 86', '2026-01-02', '',
        'Uses HESI instead of TEAS.', t, t))[0]
    run('INSERT INTO requirements (program_id, label, category, status, grade, term, due_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (pid, 'HESI A2 exam', 'Entrance exam', 'Completed', '86', 'Fall 2025', '', ''))
    add_note(pid, 'Program added to tracker')

    for d in [
        ('Personal statement — draft', 'Personal Statement', 1, 'Draft', 'v2', 'Focus on rural health experience'),
        ('Personal statement — JHU final', 'Personal Statement', 3, 'Submitted', 'v5', 'Submitted with application'),
        ('Resume — nursing', 'Resume/CV', None, 'Final', 'v3', 'Updated with CNA hours'),
        ('Unofficial transcript', 'Transcript', None, 'Ready', 'v1', 'Order official copy before deadlines'),
        ('TEAS score report', 'Test Scores', 1, 'Needed', 'v1', 'Upload once exam is taken'),
        ('BLS certification card', 'Certification', None, 'Current', 'v2025', 'Expires 2027-05'),
        ('Immunization records (MMR, Tdap, Hep B)', 'Immunization Records', None, 'In Progress', 'v1', 'Titer results pending'),
    ]:
        run('INSERT INTO documents (name, type, program_id, status, version, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (d[0], d[1], d[2], d[3], d[4], d[5], t, t))

with lock:
    conn.executescript(SCHEMA)
    conn.commit()
    for col, ddl in (('app_opens', "ALTER TABLE school_catalog ADD COLUMN app_opens TEXT NOT NULL DEFAULT ''"),
                     ('app_closes', "ALTER TABLE school_catalog ADD COLUMN app_closes TEXT NOT NULL DEFAULT ''"),
                     ('fee', "ALTER TABLE school_catalog ADD COLUMN fee TEXT NOT NULL DEFAULT ''")):
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError:
            pass
    conn.commit()

seed_statuses()
if not q('SELECT COUNT(*) AS c FROM school_catalog')[0]['c']:
    seed_catalog()
if os.environ.get('SEED_DEMO', '1') != '0' and not q('SELECT COUNT(*) AS c FROM programs')[0]['c']:
    seed_demo()
