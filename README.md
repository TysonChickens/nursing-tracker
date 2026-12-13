# NurseTrack (Python) — Nursing School Application Tracker

A nursing school application tracker (BSN / ABSN / MSN / DNP / ADN) that runs on **any computer with Python 3.9+** — macOS (including Apple Silicon, where Python 3 is a native arm64 build), Windows, and Linux. **No pip installs, no build step, no dependencies** — only the Python standard library (`http.server` + `sqlite3`).

## Run on a Mac (Apple Silicon or Intel)

```bash
cd nursing-tracker-py
python3 server.py
# then open http://127.0.0.1:8000 in Safari/Chrome
```

Or make it double-clickable:

```bash
chmod +x run.sh
./run.sh        # double-clicking run.command also works on macOS
```

If `python3` is missing on the Mac, install it once from python.org (the macOS installer is a universal2/arm64 build) or via `xcode-select --install`. The app then needs nothing else.

On Windows: `python server.py` (Python from python.org, "Add to PATH"). On Linux: `python3 server.py`.

Environment variables: `PORT` (default 8000), `HOST` (default 127.0.0.1), `DATA_DIR`, `SEED_DEMO=0` to start empty.

Data lives in `./data/tracker.db` (SQLite) with uploaded files in `./data/uploads/`.

## Features

- Dashboard with deadline radar (overdue / due soon), acceptance rate, checklist completion, recent activity
- Customizable status pipeline (Not Started → … → Submitted → Interview → Accepted / Waitlisted / Rejected / Withdrawn)
- Per-program requirement checklists (prerequisites, TEAS/HESI, essays, fees) with grades, terms, due dates
- Letters of recommendation tracking per program
- Documents vault (statements, essays, transcripts, test scores, certifications) with versions, statuses, linked program, and file attachments
- Activity timeline (status changes auto-logged) + notes per program
- Month calendar of deadlines and checklist due dates
- **Offline school directory with auto-fill** — 40+ built-in programs, including **all major nursing programs in Oregon** (OHSU, University of Portland, George Fox, Linfield, Warner Pacific, Oregon Tech, and the ADN programs at PCC, Clackamas, Clatsop, Mt. Hood, Lane, Umpqua, Rogue, SWOCC, Columbia Gorge, Klamath, Blue Mountain, Chemeketa, Linn-Benton, COCC, Oregon Coast — 21 programs; OSU excluded because it awards no nursing degree). Each entry carries **application open date, close date, and fee**, plus portal URL, entrance exam, LOR/essay requirements and a starter prerequisite checklist. Type a school name in “Add program” (or click 🎓 Oregon) → details auto-fill, deadline included; extend or correct entries from the Data tab. All dates/fees are best-known typical-cycle values — every entry says “verify on the official portal”.
- Search / filter / sort; one-click JSON export & import (no vendor lock-in; export includes the directory)

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET/POST | `/api/programs` | list (filters: `status`, `q`, `sort`) / create |
| GET/PATCH/DELETE | `/api/programs/:id` | detail (with requirements, LORs, notes) / update / delete |
| POST | `/api/programs/:id/requirements` | add checklist item |
| PATCH/DELETE | `/api/requirements/:id` | update / delete checklist item |
| POST | `/api/programs/:id/lors` | add recommender |
| PATCH/DELETE | `/api/lors/:id` | update / delete recommender |
| POST | `/api/programs/:id/notes`, DELETE `/api/notes/:id` | notes & activity |
| GET/POST | `/api/documents`, PATCH/DELETE `/api/documents/:id` | document metadata |
| POST/GET | `/api/documents/:id/file` | attach / download file (header `X-File-Name` on upload) |
| GET/PUT | `/api/statuses` | read / replace status pipeline |
| GET | `/api/catalog?q=&limit=` | search school directory (`q=or` / `oregon` lists Oregon programs) |
| GET/POST | `/api/catalog`, GET/PATCH/DELETE `/api/catalog/:id` | directory entries (fields: name, aliases, program_types, location, url, exam, prereqs, lors_required, essay, **app_opens, app_closes, fee**, notes) |
| POST | `/api/programs/from-catalog` | create a program auto-filled from a directory entry (optionally pre-filling its checklist; `deadline` defaults to the entry's `app_closes`) |
| GET | `/api/dashboard` | stats, upcoming deadlines, activity |
| GET/POST | `/api/export` / `/api/import` | full JSON backup / restore |
| POST | `/api/seed-demo` | load demo data |
| DELETE | `/api/data` | wipe everything |

## GitHub Pages (static, client-only edition)

`docs/` is a fully static build of the same app — no server, no database. All data lives in the visitor's browser (`localStorage`), file attachments are stored as base64 in the same store, and the Oregon school directory is bundled in `docs/seed-data.js`. Export/import JSON works and carries attachments.

To publish on GitHub Pages:

1. Push this repo to GitHub
2. Repo → **Settings → Pages → Source: Deploy from a branch → Branch: `main` (or your default), Folder: `/docs`** → Save
3. Your app goes live at **https://tysonchickens.github.io/nursing-tracker/**

Regenerate `docs/` after changing the server app with: `python3 tools/make_static.py`

Caveats of the static edition: each browser keeps its own private data (clearing site data wipes it — export a JSON backup first); localStorage caps total data at ~5 MB per origin, which is plenty for documents but not for huge scans.

## Layout

```
server.py     stdlib HTTP server + REST API + static files (local edition)
db.py         SQLite schema, default pipeline, demo seed, Oregon catalog
public/       frontend for the local edition
tools/make_static.py   regenerates the static build
docs/         static client-only build (GitHub Pages edition)
run.sh        launcher (python3 server.py)
data/         runtime database + uploads (gitignored)
```
